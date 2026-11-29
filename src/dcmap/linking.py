"""Check that a claim is about the target site and not another project in the same article.

The model names the facility each quote is about. A claim is kept if that name
shares a distinctive token with the site's name, operator, place or search
terms (e.g. "xAI's Southaven turbines" matches operator "xAI"), or if the
model left the field empty, or if the model marks the facility as infrastructure
serving the site (e.g. "Socrates North power plant" for Meta's Prometheus). Regional clusters (operator "Multiple") accept any
facility, since the unit of analysis is the area. Generic words are ignored so that "data center"
alone never counts as a match.
"""
from __future__ import annotations

import re

from rapidfuzz import fuzz

GENERIC = {
    "data", "center", "centre", "centers", "centres", "campus", "cluster", "multiple", "county",
    "park", "project", "site", "facility", "power", "plant", "energy", "the", "and", "new",
    "region", "city", "state", "company", "corp", "inc", "llc", "web", "services",
}


def _tokens(text: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9]+", str(text).lower()) if len(t) >= 3 and t not in GENERIC}


def matches_site(facility: str | None, site: dict, serves_site: bool | None = None) -> bool:
    if serves_site:
        return True  # a named power plant / substation built for this site
    if str(site.get("operator", "")).strip().lower() == "multiple":
        return True  # regional clusters: any facility in the area counts
    facility = (facility or "").strip()
    if not facility or facility.lower() in {"this site", "the site", "unknown", "n/a"}:
        return True
    site_text = " ".join(str(site.get(k, "")) for k in ("name", "operator", "city", "region", "search_terms"))
    if _tokens(facility) & _tokens(site_text):
        return True
    return fuzz.partial_ratio(facility.lower(), str(site.get("name", "")).lower()) >= 85
