"""LLM extraction of energy and opposition claims from one document."""
from __future__ import annotations

import json
import time
from typing import Callable

from pydantic import ValidationError

from .config import settings
from .grounding import is_grounded
from .schema import DocumentExtraction, GroundedClaim

SYSTEM_PROMPT = """You are an analyst building a dataset on how data centers are powered.
You read one document about one specific data center site and return JSON only.

Rules:
- Only report facts about THIS site (given below). Ignore other facilities and generic industry talk.
- Every claim needs `quote`: one sentence copied verbatim from the document that supports it. Do not paraphrase.
- energy: sources that power or are planned to power the site. Use "grid" only when the document
  explicitly says the site draws from the utility grid without a named dedicated source.
  Use "smr" for small modular reactors; "nuclear" for conventional plants (incl. restarts).
  `on_site` is true for co-located / behind-the-meter generation.
  `capacity_mw` only if a number is stated for that source (convert GW to MW).
- opposition: documented actions by residents, groups or officials against the site or its power supply
  (protests, lawsuits, permit challenges, zoning fights, objections at hearings, petitions, moratoria).
  Opinion pieces by the author alone do not count.
- confidence: your probability (0-1) that the claim is correct and about this site.
- If the document is not about this site, set is_about_site=false and return empty lists.

JSON shape:
{"is_about_site": bool,
 "energy": [{"source": "gas|battery|nuclear|smr|solar|wind|hydro|geothermal|coal|diesel|fuel_cell|grid|other",
             "status": "operating|under_construction|planned|proposed|cancelled|unknown",
             "capacity_mw": number|null, "on_site": bool|null, "quote": str, "confidence": number}],
 "opposition": [{"type": "protest|lawsuit|permit_challenge|zoning_dispute|public_hearing_objection|petition|moratorium|other",
                 "actors": [str], "concerns": [str], "quote": str, "confidence": number}]}"""

MAX_CHARS = 14000


def build_user_prompt(site: dict, text: str) -> str:
    where = ", ".join(x for x in [site.get("city"), site.get("region"), site.get("country")] if x)
    return (
        f"SITE: {site.get('name')} | operator: {site.get('operator') or 'unknown'} | location: {where}\n\n"
        f"DOCUMENT:\n{text[:MAX_CHARS]}"
    )


LLMFn = Callable[[str, str], str]


_last_call = 0.0


def openai_llm(system: str, user: str) -> str:
    """POST to any OpenAI-compatible /chat/completions endpoint.

    Plain HTTP rather than the SDK, because some gateways (e.g. GitHub Models)
    answer with content types the SDK does not parse. Requests are spaced by
    LLM_MIN_INTERVAL and retried on 429/5xx.
    """
    global _last_call
    import requests

    url = settings.llm_base_url.rstrip("/") + "/chat/completions"
    headers = {"Authorization": f"Bearer {settings.llm_api_key}", "Content-Type": "application/json",
               "Accept": "application/json"}
    if "models.github.ai" in url:
        headers.update({"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"})
    body = {"model": settings.llm_model, "temperature": 0,
            "response_format": {"type": "json_object"},
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}

    for attempt in range(6):
        wait = settings.llm_min_interval - (time.monotonic() - _last_call)
        if wait > 0:
            time.sleep(wait)
        _last_call = time.monotonic()
        r = requests.post(url, json=body, headers=headers, timeout=120)
        if r.status_code == 400 and "response_format" in r.text:
            body.pop("response_format")  # provider without JSON mode; the prompt asks for JSON anyway
            continue
        if r.status_code == 429 or r.status_code >= 500:
            delay = float(r.headers.get("retry-after", 0) or 0) or min(60, 5 * 2 ** attempt)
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
    raw = raw.strip()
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
                                 grounded=ok, **common))
    for c in result.opposition:
        ok, score = is_grounded(c.quote, text, threshold)
        out.append(GroundedClaim(kind="opposition", label=c.type.value, quote=c.quote,
                                 model_confidence=c.confidence, grounding_score=score,
                                 grounded=ok, **common))
    return out
