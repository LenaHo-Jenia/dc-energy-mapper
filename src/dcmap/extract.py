"""LLM extraction of energy and opposition claims from one document."""
from __future__ import annotations

import json
import re
import time
from pathlib import Path
from typing import Callable
import hashlib

from pydantic import ValidationError

from .config import settings
from .grounding import is_grounded
from .linking import matches_site
from .schema import DocumentExtraction, GroundedClaim

SYSTEM_PROMPT = """You are an analyst building a dataset on how data centers are powered.
You read one document about one specific data center site and return JSON only.

Rules:
- Only report facts about THIS site (given below). Ignore other facilities and generic industry talk.
- Every claim needs `quote`: one sentence copied verbatim from the document that supports it. Do not paraphrase.
- Every claim needs `facility`: the facility or project the quote is about, named as in the document
  (e.g. "Colossus 2", "Amazon's Hilliard campus", "McCloud power plant"). Set `serves_site` to true when
  that facility is a power plant, substation, pipeline or other infrastructure built for or supplying
  THIS site. If a document covers several projects, only report claims whose quote is about THIS site.
- The document may be in any language. Copy quotes verbatim in the document's original language.
- energy: sources that power or are planned to power the site.
  "grid": the site is or will be supplied through the local utility / transmission grid - e.g. a named
  utility serving it, a substation or transmission line built for it, an interconnection agreement.
  Report grid even when on-site generation also exists.
  Routine backup diesel generators are not a source unless they are prime power or the subject of a dispute.
  Use "smr" for small modular reactors; "nuclear" for conventional plants (incl. restarts).
  Use status "cancelled" for plans that were dropped or rejected.
  `on_site` is true for co-located / behind-the-meter generation.
  `capacity_mw` only if a number is stated for that source (convert GW to MW).
- opposition: documented actions by residents, groups or officials against the site or its power supply
  (protests, lawsuits, permit challenges, zoning fights, objections at hearings, petitions, moratoria).
  Opinion pieces by the author alone do not count.
- confidence: your probability (0-1) that the claim is correct and about this site.
- If the document is not about this site, set is_about_site=false and return empty lists.

JSON shape:
{"is_about_site": bool,
 "energy": [{"source": "gas|battery|nuclear|smr|solar|wind|hydro|geothermal|coal|diesel|fuel_cell|grid|other", "facility": str, "serves_site": bool|null,
             "status": "operating|under_construction|planned|proposed|cancelled|unknown",
             "capacity_mw": number|null, "on_site": bool|null, "quote": str, "confidence": number}],
 "opposition": [{"type": "protest|lawsuit|permit_challenge|zoning_dispute|public_hearing_objection|petition|moratorium|other", "facility": str, "serves_site": bool|null,
                 "actors": [str], "concerns": [str], "quote": str, "confidence": number}]}"""

MAX_CHARS = 9000


def build_user_prompt(site: dict, text: str) -> str:
    where = ", ".join(x for x in [site.get("city"), site.get("region"), site.get("country")] if x)
    return (
        f"SITE: {site.get('name')} | operator: {site.get('operator') or 'unknown'} | location: {where}\n\n"
        f"DOCUMENT:\n{text[:MAX_CHARS]}"
    )


LLMFn = Callable[[str, str], str]


_last_call = 0.0
_resolved_model: str | None = None
_fallbacks: list[str] = []  # other served models to rotate to when one hits its quota
LLM_CACHE = Path("data/cache/llm")

# fallbacks if the configured model is not served by the provider
PREFERRED_MODELS = [
    "openai/gpt-oss-120b", "openai/gpt-oss-20b", "qwen/qwen3-32b",
    "meta-llama/llama-4-scout-17b-16e-instruct", "llama-3.1-8b-instant", "gpt-4o-mini",
]


def resolve_model() -> str:
    """Use the configured model if the provider lists it, otherwise the best available fallback."""
    global _resolved_model
    if _resolved_model:
        return _resolved_model
    import requests

    _resolved_model = settings.llm_model
    try:
        r = requests.get(settings.llm_base_url.rstrip("/") + "/models", timeout=30,
                         headers={"Authorization": f"Bearer {settings.llm_api_key}"})
        available = {m["id"] for m in r.json().get("data", [])} if r.ok else set()
    except (requests.RequestException, ValueError):
        available = set()
    if available and settings.llm_model not in available:
        pick = next((m for m in PREFERRED_MODELS if m in available), None)
        if pick:
            print(f"[llm] {settings.llm_model} not available, using {pick}", flush=True)
            _resolved_model = pick
    _fallbacks[:] = [m for m in PREFERRED_MODELS if m in available and m != _resolved_model]
    return _resolved_model


def cached_llm(llm: "LLMFn") -> "LLMFn":
    """Wrap an LLM call with an on-disk cache keyed by the prompt, so interrupted runs can resume."""
    def wrapper(system: str, user: str) -> str:
        LLM_CACHE.mkdir(parents=True, exist_ok=True)
        path = LLM_CACHE / (hashlib.sha1((system + "\x00" + user).encode()).hexdigest() + ".json")
        if path.exists():
            return json.loads(path.read_text())["reply"]
        reply = llm(system, user)
        path.write_text(json.dumps({"reply": reply}))
        return reply
    return wrapper


def openai_llm(system: str, user: str) -> str:
    """POST to any OpenAI-compatible /chat/completions endpoint.

    Plain HTTP rather than the SDK keeps the dependency list short and works
    with any provider that speaks the chat-completions format. Requests are spaced by
    LLM_MIN_INTERVAL and retried on 429/5xx.
    """
    global _last_call, _resolved_model
    import requests

    url = settings.llm_base_url.rstrip("/") + "/chat/completions"
    headers = {"Authorization": f"Bearer {settings.llm_api_key}", "Content-Type": "application/json",
               "Accept": "application/json"}
    body = {"model": resolve_model(), "temperature": 0,
            "response_format": {"type": "json_object"},
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}

    for attempt in range(8):
        wait = settings.llm_min_interval - (time.monotonic() - _last_call)
        if wait > 0:
            time.sleep(wait)
        _last_call = time.monotonic()
        r = requests.post(url, json=body, headers=headers, timeout=120)
        if r.status_code == 400 and "response_format" in r.text:
            body.pop("response_format")  # provider without JSON mode; the prompt asks for JSON anyway
            continue
        if r.status_code == 429 or r.status_code >= 500:
            delay = float(r.headers.get("retry-after", 0) or 0) or min(90, 10 * 2 ** attempt)
            if r.status_code == 429 and delay > 60 and _fallbacks:
                # long wait = daily quota for this model; quotas are per model, so switch
                _resolved_model = _fallbacks.pop(0)
                body["model"] = _resolved_model
                print(f"[llm] quota reached, switching to {_resolved_model}", flush=True)
                continue
            print(f"[llm] {r.status_code}, retrying in {delay:.0f}s", flush=True)
            time.sleep(delay)
            continue
        if not r.ok:
            raise RuntimeError(f"LLM endpoint returned {r.status_code}: {r.text[:300]}")
        try:
            return r.json()["choices"][0]["message"]["content"] or "{}"
        except (ValueError, KeyError, IndexError):
            raise RuntimeError(f"unexpected LLM reply ({r.headers.get('content-type')}): {r.text[:300]}")
    raise RuntimeError("LLM endpoint kept failing after retries")


def parse(raw: str) -> DocumentExtraction:
    raw = re.sub(r"<think>.*?</think>", "", raw, flags=re.S).strip()  # reasoning models
    if raw.startswith("```"):
        raw = raw.strip("`").removeprefix("json").strip()
    return DocumentExtraction.model_validate(json.loads(raw))


def extract_document(site: dict, doc: dict, llm: LLMFn = openai_llm,
                     threshold: float = 90.0) -> list[GroundedClaim]:
    """Run the model on one document and verify every quote against the text."""
    text = doc.get("text", "")
    if not text:
        return []
    user = build_user_prompt(site, text)
    try:
        result = parse(llm(SYSTEM_PROMPT, user))
    except (ValidationError, json.JSONDecodeError) as e:
        # one retry with the error shown to the model
        try:
            result = parse(llm(SYSTEM_PROMPT, user + f"\n\nYour previous answer was invalid ({e}). Return valid JSON."))
        except (ValidationError, json.JSONDecodeError):
            return []

    if not result.is_about_site:
        return []

    out: list[GroundedClaim] = []
    common = dict(site_id=site["site_id"], url=doc["url"],
                  published=doc.get("published"), domain=doc.get("domain"))
    for c in result.energy:
        ok, score = is_grounded(c.quote, text, threshold)
        out.append(GroundedClaim(kind="energy", label=c.source.value, status=c.status.value,
                                 capacity_mw=c.capacity_mw, quote=c.quote,
                                 model_confidence=c.confidence, grounding_score=score,
                                 grounded=ok, facility=c.facility,
                                 site_match=matches_site(c.facility, site, c.serves_site), **common))
    for c in result.opposition:
        ok, score = is_grounded(c.quote, text, threshold)
        out.append(GroundedClaim(kind="opposition", label=c.type.value, quote=c.quote,
                                 model_confidence=c.confidence, grounding_score=score,
                                 grounded=ok, facility=c.facility,
                                 site_match=matches_site(c.facility, site, c.serves_site), **common))
    return out
