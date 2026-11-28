"""Download pages and pull out the main text, with an on-disk cache."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import requests


CACHE_DIR = Path("data/cache/pages")
BROWSER_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/131.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}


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
        r = s.get(url, timeout=25, headers=BROWSER_HEADERS, allow_redirects=True)
        r.raise_for_status()
        rec["text"] = extract_text(r.text)
        rec["ok"] = len(rec["text"]) > 200
        if not rec["ok"]:
            rec["error"] = "no main text"
    except requests.RequestException as e:
        rec["error"] = type(e).__name__
    path.write_text(json.dumps(rec))
    return rec
