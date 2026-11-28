from pathlib import Path

import pandas as pd
import pytest

from dcmap.discover import build_query, dedupe_articles
from dcmap.sites import find_duplicates, haversine_km, load_sites, normalise_columns

ROOT = Path(__file__).resolve().parents[1]


def test_seed_file_loads():
    s = load_sites(ROOT / "data" / "sites_seed.csv")
    assert len(s) >= 10 and s.site_id.is_unique
    assert s.lat.between(-90, 90).all() and s.lon.between(-180, 180).all()


def test_vendor_style_columns_are_mapped():
    df = pd.DataFrame({"Facility_Name": ["A"], "Latitude": [1.0], "Longitude": [2.0], "Owner": ["X"], "City": ["C"]})
    out = normalise_columns(df)
    assert out.loc[0, "name"] == "A" and out.loc[0, "operator"] == "X"
    assert out.loc[0, "search_terms"] == "X C data center"
    assert out.loc[0, "site_id"]


def test_missing_coordinates_raise():
    with pytest.raises(ValueError):
        normalise_columns(pd.DataFrame({"name": ["A"]}))


def test_haversine_known_distance():
    # Paris -> London ~ 344 km
    assert haversine_km(48.8566, 2.3522, 51.5074, -0.1278) == pytest.approx(344, abs=5)


def test_find_duplicates():
    df = normalise_columns(pd.DataFrame([
        {"site_id": "a", "name": "Ashburn Campus 1", "operator": "BigCloud", "lat": 39.040, "lon": -77.490},
        {"site_id": "b", "name": "Ashburn Campus 1", "operator": "BigCloud Inc", "lat": 39.045, "lon": -77.492},
        {"site_id": "c", "name": "Ashburn Campus 1", "operator": "BigCloud", "lat": 41.0, "lon": -77.49},
        {"site_id": "d", "name": "Totally Different", "operator": "Other", "lat": 39.041, "lon": -77.491},
    ]))
    assert find_duplicates(df) == [("a", "b")]


def test_query_and_dedupe():
    q = build_query("xAI Colossus Memphis")
    assert q.startswith('"xAI Colossus Memphis" (') and '"natural gas"' in q
    arts = [
        {"url": "https://a.com/x?utm=1", "title": "Big News"},
        {"url": "https://a.com/x?utm=2", "title": "Other title"},
        {"url": "https://b.com/y", "title": "big   news"},
        {"url": "https://c.com/z", "title": "Fresh"},
    ]
    assert [a["url"] for a in dedupe_articles(arts)] == ["https://a.com/x?utm=1", "https://c.com/z"]
