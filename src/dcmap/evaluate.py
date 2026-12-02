"""Compare site-level predictions with a hand-labelled gold set.

Gold file columns: site_id, energy_sources (semicolon-separated), opposition (0/1).
Reports micro precision/recall/F1 over (site, source) pairs, opposition
detection scores, a threshold sweep, and expected calibration error (ECE) of
the noisy-OR probabilities.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .aggregate import ENERGY_LABELS


def _split(s) -> set[str]:
    return {x.strip().lower() for x in str(s or "").split(";") if x.strip() and str(s) != "nan"}


def prf(tp: int, fp: int, fn: int) -> dict:
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    f = 2 * p * r / (p + r) if p + r else 0.0
    return {"precision": round(p, 3), "recall": round(r, 3), "f1": round(f, 3), "tp": tp, "fp": fp, "fn": fn}


def pair_table(pred: pd.DataFrame, gold: pd.DataFrame) -> pd.DataFrame:
    """One row per (site, energy label) with predicted probability and gold truth."""
    m = gold.merge(pred, on="site_id", how="left", suffixes=("_gold", ""))
    rows = []
    for _, r in m.iterrows():
        truth = _split(r["energy_sources_gold"])
        for label in ENERGY_LABELS:
            p = r.get(f"p_{label}", 0.0)
            rows.append({"site_id": r["site_id"], "label": label,
                         "p": 0.0 if pd.isna(p) else float(p), "y": int(label in truth)})
    return pd.DataFrame(rows)


def ece(p: np.ndarray, y: np.ndarray, bins: int = 10) -> float:
    edges = np.linspace(0, 1, bins + 1)
    total, err = len(p), 0.0
    for lo, hi in zip(edges[:-1], edges[1:]):
        mask = (p > lo) & (p <= hi) if lo > 0 else (p >= lo) & (p <= hi)
        if mask.sum():
            err += mask.sum() / total * abs(p[mask].mean() - y[mask].mean())
    return round(float(err), 4)


def evaluate(pred: pd.DataFrame, gold: pd.DataFrame, threshold: float = 0.5) -> dict:
    gold = gold.copy()
    gold["site_id"] = gold["site_id"].astype(str)
    pred = pred.copy()
    pred["site_id"] = pred["site_id"].astype(str)

    pairs = pair_table(pred, gold)
    # ignore sites where the model found nothing at all *and* gold is empty: they add only TNs
    hit = pairs["p"] >= threshold
    energy = prf(int((hit & (pairs.y == 1)).sum()), int((hit & (pairs.y == 0)).sum()),
                 int((~hit & (pairs.y == 1)).sum()))

    per_label = {}
    for label, grp in pairs.groupby("label"):
        h = grp["p"] >= threshold
        if grp.y.sum() or h.sum():
            per_label[label] = prf(int((h & (grp.y == 1)).sum()), int((h & (grp.y == 0)).sum()),
                                   int((~h & (grp.y == 1)).sum()))

    m = gold.merge(pred[["site_id", "p_opposition"]], on="site_id", how="left").fillna({"p_opposition": 0})
    oh, oy = m["p_opposition"] >= threshold, m["opposition"].astype(int) == 1
    opposition = prf(int((oh & oy).sum()), int((oh & ~oy).sum()), int((~oh & oy).sum()))

    sweep = []
    for t in np.arange(0.1, 1.0, 0.1):
        h = pairs["p"] >= t
        sweep.append({"threshold": round(float(t), 1),
                      **prf(int((h & (pairs.y == 1)).sum()), int((h & (pairs.y == 0)).sum()),
                            int((~h & (pairs.y == 1)).sum()))})

    # calibration only over pairs the system had an opinion on
    scored = pairs[pairs["p"] > 0]
    return {
        "n_sites": int(gold["site_id"].nunique()),
        "threshold": threshold,
        "energy_micro": energy,
        "energy_per_label": per_label,
        "opposition": opposition,
        "ece_energy": ece(scored["p"].to_numpy(), scored["y"].to_numpy()) if len(scored) else None,
        "threshold_sweep": sweep,
    }


def grounding_report(claims: pd.DataFrame) -> dict:
    """How often the model's quotes survived verification - a hallucination proxy."""
    if not len(claims):
        return {"n_claims": 0}
    by_kind = claims.groupby("kind")["grounded"].mean().round(3).to_dict()
    return {"n_claims": int(len(claims)), "grounded_rate": round(float(claims["grounded"].mean()), 3),
            "grounded_rate_by_kind": by_kind}


def compare_label_sources(gold: pd.DataFrame, predictions: dict[str, pd.Series], labels: list[str]) -> dict:
    """P/R/F1 of several prediction sources on a restricted label set.

    `predictions` maps a source name to a Series indexed by site_id holding
    ';'-separated labels. Only sites present in `gold` are scored.
    """
    out = {}
    truth = {r.site_id: _split(r.energy_sources) & set(labels) for r in gold.itertuples()}
    for name, pred in predictions.items():
        tp = fp = fn = 0
        for sid, t in truth.items():
            p = _split(pred.get(sid, "")) & set(labels)
            tp += len(p & t)
            fp += len(p - t)
            fn += len(t - p)
        out[name] = prf(tp, fp, fn)
    return out
