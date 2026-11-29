import pandas as pd
import pytest

from dcmap.agreement import agreement, cohen_kappa


def test_kappa_values():
    assert cohen_kappa([1, 0, 1, 0], [1, 0, 1, 0]) == 1.0
    assert cohen_kappa([1, 1, 0, 0], [0, 0, 1, 1]) == -1.0
    assert cohen_kappa([], []) is None
    # po = 0.8, pe = 0.5 -> kappa = 0.6
    assert cohen_kappa([1, 1, 1, 1, 1, 0, 0, 0, 0, 0], [1, 1, 1, 1, 0, 1, 0, 0, 0, 0]) == 0.6


def test_agreement_report_skips_blank_rows():
    a = pd.DataFrame([{"site_id": "x", "energy_sources": "gas;grid", "opposition": 1},
                      {"site_id": "y", "energy_sources": "nuclear", "opposition": 0},
                      {"site_id": "z", "energy_sources": "solar", "opposition": 1}])
    b = pd.DataFrame([{"site_id": "x", "energy_sources": "gas", "opposition": 1},
                      {"site_id": "y", "energy_sources": "nuclear", "opposition": 0},
                      {"site_id": "z", "energy_sources": "", "opposition": ""}])
    r = agreement(a, b)
    assert r["n_sites"] == 2
    assert r["opposition_kappa"] == 1.0
    assert r["energy_per_label"]["grid"] == {"kappa": 0.0, "a": 1, "b": 0, "both": 0}
    assert [d["site_id"] for d in r["disagreements"]] == ["x"]
