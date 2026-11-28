import pandas as pd
import pytest

from dcmap.aggregate import noisy_or, summarise
from dcmap.evaluate import ece, evaluate


def claim(site, label, conf, domain, kind="energy", grounded=True, mw=None):
    return {"site_id": site, "url": f"https://{domain}/{label}", "kind": kind, "label": label,
            "status": "planned", "capacity_mw": mw, "quote": "q" * 20, "model_confidence": conf,
            "grounding_score": 100.0 if grounded else 40.0, "grounded": grounded,
            "published": None, "domain": domain}


def test_noisy_or():
    assert noisy_or([]) == 0.0
    assert noisy_or([0.5, 0.5]) == 0.75


def test_syndicated_copies_count_once(sites_df):
    # same outlet three times should not inflate confidence
    claims = pd.DataFrame([claim("s1", "gas", 0.4, "wire.example") for _ in range(3)])
    s = summarise(claims, sites_df)
    assert s.set_index("site_id").loc["s1", "p_gas"] == pytest.approx(0.4)


def test_independent_outlets_reinforce(sites_df):
    claims = pd.DataFrame([claim("s1", "gas", 0.4, "a.example"), claim("s1", "gas", 0.4, "b.example")])
    s = summarise(claims, sites_df).set_index("site_id")
    assert s.loc["s1", "p_gas"] == pytest.approx(0.64)
    assert s.loc["s1", "energy_sources"] == "gas"


def test_ungrounded_claims_ignored_and_flags(sites_df):
    claims = pd.DataFrame([
        claim("s1", "gas", 0.9, "a.example", mw=450),
        claim("s1", "battery", 0.8, "a.example", mw=200),
        claim("s1", "nuclear", 0.9, "b.example", grounded=False),
        claim("s1", "lawsuit", 0.9, "c.example", kind="opposition"),
    ])
    s = summarise(claims, sites_df).set_index("site_id")
    r = s.loc["s1"]
    assert r.energy_sources == "battery;gas"
    assert r.primary_source == "gas"
    assert r.stated_capacity_mw == 650
    assert r.has_fossil and r.has_onsite_battery and not r.has_clean_firm
    assert r.opposition and r.opposition_types == "lawsuit"
    assert s.loc["s2", "energy_sources"] == "" and not s.loc["s2", "opposition"]


def test_evaluate_metrics(sites_df):
    claims = pd.DataFrame([
        claim("s1", "gas", 0.9, "a.example"),
        claim("s1", "solar", 0.7, "a.example"),          # false positive
        claim("s2", "lawsuit", 0.8, "b.example", kind="opposition"),
    ])
    pred = summarise(claims, sites_df)
    gold = pd.DataFrame([
        {"site_id": "s1", "energy_sources": "gas;battery", "opposition": 1},  # battery missed, opp missed
        {"site_id": "s2", "energy_sources": "", "opposition": 1},
    ])
    r = evaluate(pred, gold)
    assert r["energy_micro"]["tp"] == 1 and r["energy_micro"]["fp"] == 1 and r["energy_micro"]["fn"] == 1
    assert r["opposition"]["tp"] == 1 and r["opposition"]["fn"] == 1
    assert len(r["threshold_sweep"]) == 9


def test_ece_perfect_and_bad():
    import numpy as np
    assert ece(np.array([1.0, 1.0]), np.array([1, 1])) == 0.0
    assert ece(np.array([0.9, 0.9]), np.array([0, 0])) == pytest.approx(0.9)


def test_cancelled_plans_are_not_counted(sites_df):
    c = claim("s1", "gas", 0.9, "a.example")
    c["status"] = "cancelled"
    s = summarise(pd.DataFrame([c, claim("s1", "hydro", 0.9, "a.example")]), sites_df).set_index("site_id")
    assert s.loc["s1", "energy_sources"] == "hydro"


def test_claims_for_other_facilities_are_dropped(sites_df):
    a = claim("s1", "gas", 0.9, "a.example")
    b = claim("s1", "battery", 0.9, "a.example")
    b["site_match"] = False
    s = summarise(pd.DataFrame([a, b]), sites_df).set_index("site_id")
    assert s.loc["s1", "energy_sources"] == "gas"
