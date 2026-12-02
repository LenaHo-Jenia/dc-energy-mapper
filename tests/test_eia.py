import pandas as pd
import pytest

from dcmap import eia
from dcmap.evaluate import compare_label_sources


def test_label_mapping():
    assert eia.label_for("Natural Gas Fired Combined Cycle") == "gas"
    assert eia.label_for("Batteries") == "battery"
    assert eia.label_for("Solar Photovoltaic") == "solar"
    assert eia.label_for("Onshore Wind Turbine") == "wind"
    assert eia.label_for("Other Natural Gas", "FC") == "fuel_cell"
    assert eia.label_for("Wood/Wood Waste Biomass") is None


def test_header_detection_and_normalise(tmp_path):
    path = tmp_path / "g.xlsx"
    title = pd.DataFrame([["U.S. Energy Information Administration"], ["Form EIA-860M"]])
    data = pd.DataFrame({
        "Entity Name": ["Utility A", "Utility B"], "Plant Name": ["Gas One", "Far Solar"],
        "Nameplate Capacity (MW)": [400, 100], "Technology": ["Natural Gas Fired Combustion Turbine", "Solar Photovoltaic"],
        "Prime Mover Code": ["GT", "PV"], "Planned Operation Year": [2027, 2028],
        "Status": ["(U) Under construction", "(P) Planned"], "Latitude": [35.06, 40.0], "Longitude": [-90.10, -100.0],
    })
    with pd.ExcelWriter(path) as w:
        for sheet in ("Planned", "Operating"):
            title.to_excel(w, sheet_name=sheet, header=False, index=False)
            data.to_excel(w, sheet_name=sheet, startrow=2, index=False)
    gens = eia.load_generators(path)
    assert set(gens["label"]) == {"gas", "solar"} and len(gens) == 4  # planned + recent operating
    sites = pd.DataFrame([{"site_id": "m", "lat": 35.06, "lon": -90.13}])
    m = eia.match(sites, gens, radius_km=10)
    assert set(m["plant"]) == {"Gas One"} and (m["distance_km"] < 3).all()
    lab = eia.site_labels(m, sites)
    assert lab.loc[0, "eia_sources"] == "gas" and lab.loc[0, "eia_mw"] == "gas:800"


def test_compare_label_sources():
    gold = pd.DataFrame([{"site_id": "a", "energy_sources": "gas;grid"}, {"site_id": "b", "energy_sources": "solar"}])
    r = compare_label_sources(gold, {"x": pd.Series({"a": "gas;battery", "b": ""})}, ["gas", "battery", "solar"])
    assert r["x"]["tp"] == 1 and r["x"]["fp"] == 1 and r["x"]["fn"] == 1
