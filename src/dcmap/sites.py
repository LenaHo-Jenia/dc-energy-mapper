"""Loading and de-duplicating data center locations.

The seed file is a small hand-made list. The same loader accepts a larger
inventory (e.g. a vendor export of ~13k locations) as long as it has a name and
coordinates; column names are matched loosely.
"""
from __future__ import annotations

import math
import re
from pathlib import Path

import pandas as pd
from rapidfuzz import fuzz

COLUMN_ALIASES = {
    "site_id": ["site_id", "id", "facility_id", "location_id"],
    "name": ["name", "facility_name", "site_name", "data_center_name"],
    "operator": ["operator", "owner", "company", "issuer_name"],
    "city": ["city", "municipality", "town"],
    "region": ["region", "state", "province"],
    "country": ["country", "country_code", "iso2"],
    "lat": ["lat", "latitude", "y"],
    "lon": ["lon", "lng", "longitude", "x"],
    "search_terms": ["search_terms", "query"],
}


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", str(text).lower()).strip("-")[:60]


def normalise_columns(df: pd.DataFrame) -> pd.DataFrame:
    lower = {c.lower().strip(): c for c in df.columns}
    rename = {}
    for target, aliases in COLUMN_ALIASES.items():
        for a in aliases:
            if a in lower:
                rename[lower[a]] = target
                break
    df = df.rename(columns=rename)
    missing = {"name", "lat", "lon"} - set(df.columns)
    if missing:
        raise ValueError(f"site file is missing required columns: {sorted(missing)}")
    for col in COLUMN_ALIASES:
        if col not in df.columns:
            df[col] = ""
    df = df.fillna("")
    df["site_id"] = [
        sid if sid else _slug(f"{n}-{c}") for sid, n, c in zip(df["site_id"], df["name"], df["city"])
    ]
    empty = df["search_terms"].astype(str).str.strip() == ""
    df.loc[empty, "search_terms"] = (
        df.loc[empty, "operator"].astype(str) + " " + df.loc[empty, "city"].astype(str) + " data center"
    ).str.strip()
    df["lat"] = df["lat"].astype(float)
    df["lon"] = df["lon"].astype(float)
    return df[list(COLUMN_ALIASES)]


def load_sites(path: str | Path) -> pd.DataFrame:
    return normalise_columns(pd.read_csv(path))


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = p2 - p1
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def find_duplicates(df: pd.DataFrame, km: float = 2.0, name_sim: int = 85) -> list[tuple[str, str]]:
    """Pairs of site_ids that are probably the same facility.

    Two rows match if they are within `km` of each other and their
    operator+name strings are similar. O(n^2) within a coarse grid cell, which
    is fine for tens of thousands of rows.
    """
    pairs: list[tuple[str, str]] = []
    cells: dict[tuple[int, int], list[int]] = {}
    for i, (lat, lon) in enumerate(zip(df["lat"], df["lon"])):
        cells.setdefault((int(lat * 10), int(lon * 10)), []).append(i)

    labels = (df["operator"].astype(str) + " " + df["name"].astype(str)).str.lower().tolist()
    ids = df["site_id"].tolist()
    lats, lons = df["lat"].tolist(), df["lon"].tolist()
    for (cx, cy), members in cells.items():
        neighbours = [
            j
            for dx in (-1, 0, 1)
            for dy in (-1, 0, 1)
            for j in cells.get((cx + dx, cy + dy), [])
        ]
        for i in members:
            for j in neighbours:
                if j <= i:
                    continue
                if haversine_km(lats[i], lons[i], lats[j], lons[j]) > km:
                    continue
                if fuzz.token_set_ratio(labels[i], labels[j]) >= name_sim:
                    pairs.append((ids[i], ids[j]))
    return pairs
