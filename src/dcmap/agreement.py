"""Inter-annotator agreement between two label files (same format as labels_gold.csv).

Energy labels are compared as binary decisions per (site, source); opposition as
one binary decision per site. Reports raw agreement and Cohen's kappa, which
corrects for agreement expected by chance.
"""
from __future__ import annotations

import pandas as pd

from .aggregate import ENERGY_LABELS
from .evaluate import _split


def cohen_kappa(a: list[int], b: list[int]) -> float | None:
    n = len(a)
    if n == 0:
        return None
    po = sum(x == y for x, y in zip(a, b)) / n
    pa1, pb1 = sum(a) / n, sum(b) / n
    pe = pa1 * pb1 + (1 - pa1) * (1 - pb1)
    if pe == 1:
        return 1.0 if po == 1 else 0.0
    return round((po - pe) / (1 - pe), 3)


def agreement(a: pd.DataFrame, b: pd.DataFrame) -> dict:
    b = b[b["opposition"].astype(str).str.strip() != ""]  # only rows the second annotator filled in
    m = a.merge(b, on="site_id", suffixes=("_a", "_b"))
    if m.empty:
        return {"n_sites": 0}

    ea, eb, per_label = [], [], {}
    for label in ENERGY_LABELS:
        xa = [int(label in _split(v)) for v in m["energy_sources_a"]]
        xb = [int(label in _split(v)) for v in m["energy_sources_b"]]
        ea += xa
        eb += xb
        if any(xa) or any(xb):
            per_label[label] = {"kappa": cohen_kappa(xa, xb), "a": sum(xa), "b": sum(xb),
                                "both": sum(x and y for x, y in zip(xa, xb))}

    oa = m["opposition_a"].astype(int).tolist()
    ob = m["opposition_b"].astype(int).tolist()
    disagreements = [
        {"site_id": r.site_id, "a": r.energy_sources_a, "b": r.energy_sources_b,
         "opp_a": int(r.opposition_a), "opp_b": int(r.opposition_b)}
        for r in m.itertuples()
        if _split(r.energy_sources_a) != _split(r.energy_sources_b) or int(r.opposition_a) != int(r.opposition_b)
    ]
    return {
        "n_sites": len(m),
        "energy_kappa": cohen_kappa(ea, eb),
        "energy_exact_site_match": round(sum(_split(x) == _split(y) for x, y in
                                             zip(m["energy_sources_a"], m["energy_sources_b"])) / len(m), 3),
        "energy_per_label": per_label,
        "opposition_kappa": cohen_kappa(oa, ob),
        "opposition_agreement": round(sum(x == y for x, y in zip(oa, ob)) / len(m), 3),
        "disagreements": disagreements,
    }
