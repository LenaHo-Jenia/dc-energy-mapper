"""Download pages and pull out the main text, with an on-disk cache."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import requests

from .config import settings

CACHE_DIR = Path("data/cache/pages")


def _key(url: str) -> str:
    return hashlib.sha1(url.encode()).hexdigest()


def extract_text(html: str) -> str:
    import trafilatura

    text = trafilatura.extract(html, include_comments=False, include_tables=True, favor_precision=True)
    return text or ""


def fetch(url: str, cache_dir: Path = CACHE_DIR, session: requests.Session | None = None) -> dict:
    cache_dir.mkdir(parents=True, exist_ok=True)
    path = cache_dir / f"{_key(url)}.json"
    if path.exists():
        return json.loads(path.read_text())

    s = session or requests.Session()
    rec = {"url": url, "ok": False, "text": "", "error": None}
    try:
        r = s.get(url, timeout=25, headers={"User-Agent": settings.user_agent})
        r.raise_for_status()
        rec["text"] = extract_text(r.text)
        rec["ok"] = len(rec["text"]) > 200
        if not rec["ok"]:
            rec["error"] = "no main text"
    except requests.RequestException as e:
        rec["error"] = type(e).__name__
    path.write_text(json.dumps(rec))
    return rec
