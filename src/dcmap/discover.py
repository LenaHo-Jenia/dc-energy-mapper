"""Find candidate documents for each site.

Sources, in order: the GDELT DOC 2.0 API (free, no key, global news coverage)
and Bing News RSS as a fallback when GDELT is rate-limited or returns nothing
(GDELT throttles shared cloud IPs such as CI runners). Extra URLs (utility filings, press releases, PUC dockets...) can be added per
site through a CSV with columns `site_id,url`.
"""
from __future__ import annotations

import time
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from urllib.parse import parse_qs, quote_plus, urlparse

import pandas as pd
import requests

from .config import settings

GDELT_URL = "https://api.gdeltproject.org/api/v2/doc/doc"
BING_RSS = "https://www.bing.com/news/search?q={q}&format=rss&count=30"

# Local-language queries for sites outside the English-speaking press.
# language code -> (language name, query templates)
LOCAL_QUERIES = {
    "es": ("Spanish", ["{t} energía", "{t} electricidad", "{t} oposición vecinos"]),
    "pt": ("Portuguese", ["{t} energia", "{t} eletricidade", "{t} protesto"]),
}
COUNTRY_LANG = {"ES": ("es", "es-ES"), "MX": ("es", "es-MX"), "CL": ("es", "es-CL"), "AR": ("es", "es-AR"),
                "UY": ("es", "es-XL"), "CO": ("es", "es-XL"), "PE": ("es", "es-XL"),
                "BR": ("pt", "pt-BR"), "PT": ("pt", "pt-PT")}
ENGLISH_TEMPLATES = ["{t} power", "{t} utility electricity", "{t} opposition"]


def queries_for(site) -> list[tuple[str, str | None, str]]:
    """(query, bing market, language) tuples: local language first, then English."""
    t = site["search_terms"]
    out = []
    lang_mkt = COUNTRY_LANG.get(str(site.get("country", "")).upper())
    if lang_mkt:
        lang, mkt = lang_mkt
        language, templates = LOCAL_QUERIES[lang]
        out += [(tpl.format(t=t), mkt, language) for tpl in templates]
    out += [(tpl.format(t=t), None, "English") for tpl in ENGLISH_TEMPLATES]
    return out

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
    for attempt in range(2):
        r = s.get(GDELT_URL, params=params, timeout=30,
                  headers={"User-Agent": settings.user_agent})
        if r.status_code == 429:  # GDELT asks for ~5s between calls
            time.sleep(6)
            continue
        r.raise_for_status()
        try:
            return r.json().get("articles", [])
        except ValueError:  # GDELT returns plain text on malformed queries
            print(f"[discover] gdelt: non-JSON reply: {r.text[:120]!r}", flush=True)
            return []
    print("[discover] gdelt: rate limited", flush=True)
    return []


def _unwrap_bing(link: str) -> str:
    """Bing RSS links go through a click-tracking redirect; the target is in `url=`."""
    qs = parse_qs(urlparse(link).query)
    return qs.get("url", [link])[0]


def parse_bing_rss(xml_text: str, language: str = "English") -> list[dict]:
    out = []
    root = ET.fromstring(xml_text)
    for item in root.iter("item"):
        url = _unwrap_bing(item.findtext("link", ""))
        date = item.findtext("pubDate", "")
        try:
            date = parsedate_to_datetime(date).strftime("%Y%m%dT%H%M%SZ") if date else ""
        except (TypeError, ValueError):
            pass
        out.append({"url": url, "title": item.findtext("title", ""), "seendate": date,
                    "domain": urlparse(url).netloc, "language": language})
    return out


def bing_news_search(query: str, session: requests.Session | None = None,
                     market: str | None = None, language: str = "English") -> list[dict]:
    s = session or requests.Session()
    url = BING_RSS.format(q=quote_plus(query))
    if market:
        url += f"&mkt={market}&setlang={market.split('-')[0]}"
    r = s.get(url, timeout=30, headers={"User-Agent": "Mozilla/5.0 (X11; Linux x86_64)"})
    r.raise_for_status()
    try:
        return parse_bing_rss(r.text, language)
    except ET.ParseError:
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
            arts, source = [], "gdelt"
            if settings.use_gdelt:
                try:
                    arts = gdelt_search(build_query(site["search_terms"]), session=s)
                except requests.RequestException as e:
                    print(f"[discover] {site['site_id']}: gdelt {type(e).__name__}", flush=True)
            if not arts:
                source = "bing"
                for q, mkt, language in queries_for(site):
                    try:
                        arts += bing_news_search(q, session=s, market=mkt, language=language)
                    except requests.RequestException as e:
                        print(f"[discover] {site['site_id']}: bing {type(e).__name__}", flush=True)
            for a in arts:
                a["origin"] = source
            print(f"[discover] {site['site_id']}: {len(arts)} hits via {source}", flush=True)
            if source == "gdelt":  # GDELT mixes languages; prefer English there
                arts.sort(key=lambda a: a.get("language", "") != "English")
            for a in dedupe_articles(arts)[:per_site]:
                rows.append({
                    "site_id": site["site_id"],
                    "url": a.get("url"),
                    "title": a.get("title", ""),
                    "published": a.get("seendate", ""),
                    "domain": a.get("domain", urlparse(a.get("url", "")).netloc),
                    "language": a.get("language", ""),
                    "origin": a.get("origin", "gdelt"),
                })
            time.sleep(pause if settings.use_gdelt else 1.0)

    out = pd.DataFrame(rows, columns=["site_id", "url", "title", "published", "domain", "language", "origin"])
    if extra_urls is not None and len(extra_urls):
        extra = extra_urls.copy()
        extra["origin"] = "manual"
        extra["domain"] = extra["url"].map(lambda u: urlparse(u).netloc)
        out = pd.concat([out, extra], ignore_index=True)
    return out.drop_duplicates(["site_id", "url"]).reset_index(drop=True)
