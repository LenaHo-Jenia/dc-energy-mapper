"""Roll document-level claims up to one row per site.

Confidence that a site has a given energy source is combined across
*independent outlets* with a noisy-OR: 1 - prod(1 - c_d), where c_d is the
best grounded claim from domain d. Ten syndicated copies of one wire story
therefore count once, while two unrelated outlets reinforce each other.
"""
from __future__ import annotations

import pandas as pd

from .schema import EnergySource

ENERGY_LABELS = [e.value for e in EnergySource]
FOSSIL = {"gas", "coal", "diesel"}
CLEAN_FIRM = {"nuclear", "smr", "geothermal", "hydro"}


TEXT_COLS = ["site_id", "name", "operator", "city", "region", "country",
             "energy_sources", "primary_source", "opposition_types"]
BOOL_COLS = ["has_fossil", "has_clean_firm", "has_onsite_battery", "opposition"]


def load_summary(path) -> pd.DataFrame:
    """Read site_summary.csv back with sensible dtypes (empty strings, real bools)."""
    df = pd.read_csv(path)
    for c in TEXT_COLS:
        if c in df:
            df[c] = df[c].fillna("").astype(str)
    for c in BOOL_COLS:
        if c in df:
            df[c] = df[c].astype(str).str.lower().eq("true")
    if "stated_capacity_mw" in df:
        df["stated_capacity_mw"] = pd.to_numeric(df["stated_capacity_mw"], errors="coerce")
    return df


def noisy_or(confidences) -> float:
    p = 1.0
    for c in confidences:
        p *= 1.0 - float(c)
    return round(1.0 - p, 4)


def _per_domain_best(df: pd.DataFrame) -> pd.Series:
    return df.groupby("domain")["model_confidence"].max()


def summarise(claims: pd.DataFrame, sites: pd.DataFrame, min_conf: float = 0.5) -> pd.DataFrame:
    if len(claims) and "site_match" in claims:
        claims = claims[claims["site_match"].astype(str).str.lower() != "false"]
    g = claims[claims["grounded"]].copy() if len(claims) else claims
    if len(g):
        g["domain"] = g["domain"].fillna(g["url"])

    rows = []
    for _, site in sites.iterrows():
        sid = site["site_id"]
        sc = g[g["site_id"] == sid] if len(g) else g
        # a cancelled plan is not a planned energy source
        en = sc[(sc["kind"] == "energy") & (sc["status"].fillna("") != "cancelled")] if len(sc) else sc
        op = sc[sc["kind"] == "opposition"] if len(sc) else sc

        row = {k: site[k] for k in ["site_id", "name", "operator", "city", "region", "country", "lat", "lon"]}
        found = {}
        for label, grp in (en.groupby("label") if len(en) else []):
            conf = noisy_or(_per_domain_best(grp))
            row[f"p_{label}"] = conf
            if conf >= min_conf:
                cap = grp["capacity_mw"].dropna()
                # outlets repeat the same headline figure; the max is the stated plan, not a sum
                found[label] = {"conf": conf, "mw": float(cap.max()) if len(cap) else None,
                                "n_sources": grp["domain"].nunique()}

        row["energy_sources"] = ";".join(sorted(found))
        row["primary_source"] = max(found, key=lambda k: (found[k]["mw"] or 0, found[k]["conf"])) if found else ""
        row["stated_capacity_mw"] = sum(v["mw"] or 0 for v in found.values()) or None
        row["has_fossil"] = bool(FOSSIL & found.keys())
        row["has_clean_firm"] = bool(CLEAN_FIRM & found.keys())
        row["has_onsite_battery"] = "battery" in found

        p_opp = noisy_or(_per_domain_best(op)) if len(op) else 0.0
        row["p_opposition"] = p_opp
        row["opposition"] = p_opp >= min_conf
        row["opposition_types"] = ";".join(sorted(op["label"].unique())) if len(op) else ""
        row["n_documents"] = sc["url"].nunique() if len(sc) else 0
        row["n_outlets"] = sc["domain"].nunique() if len(sc) else 0
        rows.append(row)

    out = pd.DataFrame(rows)
    for label in ENERGY_LABELS:
        col = f"p_{label}"
        if col not in out:
            out[col] = 0.0
        out[col] = out[col].fillna(0.0)
    return out
