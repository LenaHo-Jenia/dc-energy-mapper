"""Cross-check against EIA-860M, the US monthly inventory of electric generators.

EIA-860M lists every generator of 1 MW or more that is operating or planned
(with coordinates, technology, capacity and status). It is an independent,
structured source: if a gas plant is being built next to a data center, it
should appear here whether or not the press covered it. Generators that are
not connected to the grid can be missing, which matters for off-grid campuses.

Matching is spatial: generators within `radius_km` of a site. Proximity is
not proof that a plant serves a data center, so the evaluation reports how
precision changes with the radius.
"""
from __future__ import annotations

import re
from pathlib import Path

import pandas as pd
import requests

from .sites import haversine_km

INDEX_URL = "https://www.eia.gov/electricity/data/eia860m/"
CACHE = Path("data/cache/eia")

# EIA technology / prime mover -> our labels
TECH_MAP = [
    (r"natural gas|other gases|landfill gas", "gas"),
    (r"batter", "battery"),
    (r"solar", "solar"),
    (r"wind", "wind"),
    (r"nuclear", "nuclear"),
    (r"hydroelectric", "hydro"),
    (r"geothermal", "geothermal"),
    (r"coal", "coal"),
    (r"petroleum", "diesel"),
]
# Firm sources are the ones built *for* large loads; solar and battery projects near a
# site are usually ordinary grid-scale projects, so they are reported separately.
FIRM = {"gas", "nuclear", "fuel_cell", "coal"}
LABELS_EIA_CAN_SEE = ["gas", "battery", "solar", "wind", "nuclear", "hydro", "geothermal", "coal", "fuel_cell"]


def candidate_urls(session: requests.Session | None = None) -> list[str]:
    """Workbook links in page order (newest first)."""
    s = session or requests.Session()
    html = s.get(INDEX_URL, timeout=60, headers={"User-Agent": "Mozilla/5.0"}).text
    links = list(dict.fromkeys(re.findall(r'href="([^"]*?[a-z]+_generator\d{4}\.xlsx)"', html)))
    if not links:
        raise RuntimeError("no EIA-860M workbook link found on the index page")
    return [l if l.startswith("http") else requests.compat.urljoin(INDEX_URL, l) for l in links]


def download(dest_dir: Path = CACHE) -> Path:
    """Download the newest workbook that is actually published.

    The index page can link a month before its file exists (the link then
    returns an HTML page), so each candidate is checked for the xlsx (zip) signature.
    """
    dest_dir.mkdir(parents=True, exist_ok=True)
    with requests.Session() as s:
        for url in candidate_urls(s)[:4]:
            path = dest_dir / url.rsplit("/", 1)[-1]
            if not path.exists():
                r = s.get(url, timeout=300, headers={"User-Agent": "Mozilla/5.0"})
                if not (r.ok and r.content[:2] == b"PK"):
                    print(f"[eia] {path.name} not available yet, trying an older month", flush=True)
                    continue
                path.write_bytes(r.content)
            print(f"[eia] using {path.name}", flush=True)
            return path
    raise RuntimeError("could not download an EIA-860M workbook")


def read_sheet(path: Path, sheet: str) -> pd.DataFrame:
    """EIA sheets start with a few title rows; find the real header row."""
    raw = pd.read_excel(path, sheet_name=sheet, header=None, nrows=10)
    header_row = next(i for i, row in raw.iterrows()
                      if any(str(v).strip().lower() in {"plant name", "entity id"} for v in row.values))
    df = pd.read_excel(path, sheet_name=sheet, header=header_row)
    df.columns = [str(c).strip() for c in df.columns]
    return df


def _col(df: pd.DataFrame, *needles: str) -> str:
    for c in df.columns:
        if all(n in c.lower() for n in needles):
            return c
    raise KeyError(f"no column containing {needles}")


def label_for(technology: str, prime_mover: str = "") -> str | None:
    if str(prime_mover).strip().upper() == "FC":
        return "fuel_cell"
    t = str(technology).lower()
    for pattern, label in TECH_MAP:
        if re.search(pattern, t):
            return label
    return None


def normalise(df: pd.DataFrame, kind: str) -> pd.DataFrame:
    pm = next((c for c in df.columns if "prime mover" in c.lower()), None)
    year_col = next((c for c in df.columns if "operat" in c.lower() and "year" in c.lower()), None)
    out = pd.DataFrame({
        "plant": df[_col(df, "plant name")],
        "entity": df[_col(df, "entity name")],
        "technology": df[_col(df, "technology")],
        "prime_mover": df[pm] if pm else "",
        "mw": pd.to_numeric(df[_col(df, "nameplate")], errors="coerce"),
        "lat": pd.to_numeric(df[_col(df, "latitude")], errors="coerce"),
        "lon": pd.to_numeric(df[_col(df, "longitude")], errors="coerce"),
        "status": df[_col(df, "status")] if any("status" in c.lower() for c in df.columns) else "",
        "year": pd.to_numeric(df[year_col], errors="coerce") if year_col else None,
        "kind": kind,
    })
    out["label"] = [label_for(t, p) for t, p in zip(out["technology"], out["prime_mover"])]
    return out.dropna(subset=["lat", "lon"])


def load_generators(path: Path, recent_from: int = 2023) -> pd.DataFrame:
    """Planned generators plus those that started operating recently."""
    planned = normalise(read_sheet(path, "Planned"), "planned")
    operating = normalise(read_sheet(path, "Operating"), "operating")
    operating = operating[operating["year"] >= recent_from]
    return pd.concat([planned, operating], ignore_index=True)


def match(sites: pd.DataFrame, gens: pd.DataFrame, radius_km: float = 10.0, min_mw: float = 5.0) -> pd.DataFrame:
    gens = gens[(gens["mw"] >= min_mw) & gens["label"].notna()]
    rows = []
    for _, s in sites.iterrows():
        # cheap bounding box first (1 degree of latitude is about 111 km)
        box = gens[(gens["lat"].sub(s["lat"]).abs() < radius_km / 100) &
                   (gens["lon"].sub(s["lon"]).abs() < radius_km / 60)]
        for _, g in box.iterrows():
            d = haversine_km(s["lat"], s["lon"], g["lat"], g["lon"])
            if d <= radius_km:
                rows.append({"site_id": s["site_id"], "distance_km": round(d, 2), **g.to_dict()})
    return pd.DataFrame(rows)


def site_labels(matches: pd.DataFrame, sites: pd.DataFrame) -> pd.DataFrame:
    """One row per site: EIA-observed labels and MW by label."""
    out = []
    for sid in sites["site_id"]:
        m = matches[matches["site_id"] == sid] if len(matches) else matches
        mw = m.groupby("label")["mw"].sum().round(1).to_dict() if len(m) else {}
        out.append({"site_id": sid, "eia_sources": ";".join(sorted(mw)),
                    "eia_mw": ";".join(f"{k}:{v:g}" for k, v in sorted(mw.items()))})
    return pd.DataFrame(out)
