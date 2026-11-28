"""Find candidate documents for each site.

Default source is the GDELT DOC 2.0 API (free, no key, global news coverage).
Extra URLs (utility filings, press releases, PUC dockets...) can be added per
site through a CSV with columns `site_id,url`.
"""
from __future__ import annotations

import time
from urllib.parse import urlparse

import pandas as pd
import requests

from .config import settings

GDELT_URL = "https://api.gdeltproject.org/api/v2/doc/doc"

# Terms that make an article worth fetching for either research question.
ENERGY_TERMS = [
    "natural gas", "gas turbine", "power plant", "nuclear", "reactor", "battery",
    "megawatt", "gigawatt", "substation", "utility", "power purchase",
]
OPPOSITION_TERMS = ["residents", "opposition", "lawsuit", "protest", "rezoning", "permit", "hearing"]


def build_query(search_terms: str, extra: list[str] | None = None) -> str:
    terms = extra or (ENERGY_TERMS[:6] + OPPOSITION_TERMS[:3])
    anchor = f'"{search_terms}"' if " " in search_terms else search_terms
    ors = " OR ".join(f'"{t}"' if " " in t else t for t in terms)
    return f"{anchor} ({ors})"


def gdelt_search(query: str, timespan: str | None = None, max_records: int = 50,
                 session: requests.Session | None = None) -> list[dict]:
    s = session or requests.Session()
    params = {
        "query": query,
        "mode": "ArtList",
        "format": "json",
        "maxrecords": max_records,
        "timespan": timespan or settings.gdelt_timespan,
        "sort": "HybridRel",
    }
    for attempt in range(3):
        r = s.get(GDELT_URL, params=params, timeout=30,
                  headers={"User-Agent": settings.user_agent})
        if r.status_code == 429:  # GDELT asks for ~5s between calls
            time.sleep(6 * (attempt + 1))
            continue
        r.raise_for_status()
        try:
            return r.json().get("articles", [])
        except ValueError:  # GDELT returns plain text on malformed queries
            return []
    return []


def dedupe_articles(articles: list[dict]) -> list[dict]:
    """Drop syndicated copies: same title, or same URL ignoring query string."""
    seen_titles, seen_urls, out = set(), set(), []
    for a in articles:
        title = " ".join(str(a.get("title", "")).lower().split())
        p = urlparse(a.get("url", ""))
        key = f"{p.netloc}{p.path}"
        if title in seen_titles or key in seen_urls:
            continue
        seen_titles.add(title)
        seen_urls.add(key)
        out.append(a)
    return out


def discover(sites: pd.DataFrame, extra_urls: pd.DataFrame | None = None,
             per_site: int | None = None, pause: float = 5.5) -> pd.DataFrame:
    per_site = per_site or settings.max_articles_per_site
    rows = []
    with requests.Session() as s:
        for _, site in sites.iterrows():
            try:
                arts = gdelt_search(build_query(site["search_terms"]), session=s)
            except requests.RequestException as e:
                print(f"[discover] {site['site_id']}: {e}")
                arts = []
            # prefer English for the first pass; other languages are kept as backup
            arts.sort(key=lambda a: a.get("language", "") != "English")
            for a in dedupe_articles(arts)[:per_site]:
                rows.append({
                    "site_id": site["site_id"],
                    "url": a.get("url"),
                    "title": a.get("title", ""),
                    "published": a.get("seendate", ""),
                    "domain": a.get("domain", urlparse(a.get("url", "")).netloc),
                    "language": a.get("language", ""),
                    "origin": "gdelt",
                })
            time.sleep(pause)

    out = pd.DataFrame(rows, columns=["site_id", "url", "title", "published", "domain", "language", "origin"])
    if extra_urls is not None and len(extra_urls):
        extra = extra_urls.copy()
        extra["origin"] = "manual"
        extra["domain"] = extra["url"].map(lambda u: urlparse(u).netloc)
        out = pd.concat([out, extra], ignore_index=True)
    return out.drop_duplicates(["site_id", "url"]).reset_index(drop=True)
