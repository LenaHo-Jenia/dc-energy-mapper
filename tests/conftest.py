from pathlib import Path

import pandas as pd
import pytest

FIX = Path(__file__).parent / "fixtures"


@pytest.fixture
def article_text():
    return (FIX / "article_gas_opposition.txt").read_text()


@pytest.fixture
def sites_df():
    return pd.DataFrame([
        {"site_id": "s1", "name": "Northfield Campus", "operator": "ExampleCloud", "city": "Northfield",
         "region": "Ohio", "country": "US", "lat": 40.0, "lon": -82.9, "search_terms": "Northfield data center"},
        {"site_id": "s2", "name": "Lakeside", "operator": "OtherCo", "city": "Lakeside",
         "region": "Oregon", "country": "US", "lat": 45.5, "lon": -122.9, "search_terms": "Lakeside data center"},
    ])
