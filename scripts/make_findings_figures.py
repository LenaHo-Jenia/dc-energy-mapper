"""Figures for the working paper (docs/paper) and its web version (docs/findings.md).

Built from committed outputs only: gold labels for the three site sets and
the pipeline's verified claims. Run from the repository root:

    python scripts/make_findings_figures.py
"""
from pathlib import Path

import matplotlib
import matplotlib.ticker

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
import pandas as pd

OUT = Path("docs/figures")
SETS = [("data/sites_seed.csv", "data/labels_gold.csv", "data/out"),
        ("data/sites_holdout.csv", "data/labels_holdout.csv", "data/out_holdout"),
        ("data/sites_holdout2.csv", "data/labels_holdout2.csv", "data/out_holdout2")]

INK, MUTED, RULE, ACCENT = "#1a1a1a", "#5c5c5c", "#d9d9d9", "#1f4e79"
NICE = {"grid": "Grid supply", "gas": "Natural gas", "battery": "Battery storage", "solar": "Solar",
        "nuclear": "Nuclear", "fuel_cell": "Fuel cells", "diesel": "Diesel (prime or disputed)",
        "hydro": "Hydropower", "wind": "Wind", "geothermal": "Geothermal",
        "public_hearing_objection": "Objections at public hearings", "protest": "Protests",
        "lawsuit": "Lawsuits", "permit_challenge": "Permit challenges", "zoning_dispute": "Zoning disputes",
        "moratorium": "Moratoria", "petition": "Petitions"}


def setup_style():
    for f in Path("/usr/share/texmf/fonts/opentype/public/tex-gyre").glob("texgyrepagella-*.otf"):
        font_manager.fontManager.addfont(str(f))
    family = "TeX Gyre Pagella" if any("Pagella" in f.name for f in font_manager.fontManager.ttflist) else "serif"
    plt.rcParams.update({
        "font.family": family, "font.size": 9.5, "axes.edgecolor": RULE, "axes.linewidth": 0.8,
        "axes.labelcolor": MUTED, "xtick.color": MUTED, "ytick.color": INK, "xtick.major.size": 0,
        "ytick.major.size": 0, "axes.titlesize": 10, "savefig.bbox": "tight", "savefig.pad_inches": 0.05,
        "pdf.fonttype": 3,
    })


def load():
    sites = pd.concat([pd.read_csv(s) for s, _, _ in SETS])
    gold = pd.concat([pd.read_csv(g, keep_default_na=False) for _, g, _ in SETS])
    claims = pd.concat([pd.read_csv(f"{o}/claims.csv") for _, _, o in SETS])
    keep = claims["grounded"] & (claims["site_match"].astype(str).str.lower() != "false") \
        & (claims["status"].fillna("") != "cancelled")
    return sites, gold, claims[keep]


def hbar(series: pd.Series, xlabel: str, name: str, fmt="{:,.0f}", width=5.6):
    series = series.sort_values()
    fig, ax = plt.subplots(figsize=(width, 0.27 * len(series) + 0.55))
    bars = ax.barh(range(len(series)), series.values, color=ACCENT, height=0.58)
    ax.set_yticks(range(len(series)), series.index)
    for b, v in zip(bars, series.values):
        ax.text(b.get_width() + series.max() * 0.012, b.get_y() + b.get_height() / 2, fmt.format(v),
                va="center", color=INK, fontsize=8.5)
    ax.set_xlabel(xlabel)
    ax.xaxis.set_major_locator(matplotlib.ticker.MaxNLocator(integer=True, steps=[1, 2, 5, 10]))
    ax.xaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v:,.0f}"))
    ax.xaxis.grid(True, color=RULE, linewidth=0.6)
    ax.set_axisbelow(True)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.set_xlim(0, series.max() * 1.14)
    for ext in ("png",):
        fig.savefig(OUT / f"{name}.{ext}", dpi=300, transparent=True)
    plt.close(fig)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    setup_style()
    sites, gold, claims = load()
    sites = sites.set_index("site_id")
    names = {sid: (r["name"] if r["city"] in r["name"] else f'{r["name"]}, {r["city"]}') for sid, r in sites.iterrows()}

    src = pd.Series([t for x in gold["energy_sources"] for t in x.split(";") if t]).value_counts()
    hbar(src.rename(index=NICE), f"Number of sites (n = {len(gold)}, gold labels)", "fig1_sources")

    gas = claims[(claims.kind == "energy") & (claims.label == "gas")].groupby("site_id")["capacity_mw"].max().dropna()
    gas.index = [names.get(i, i) for i in gas.index]
    hbar(gas, "Stated capacity (MW), largest figure in a verified quote", "fig2_gas_capacity")

    opp = claims[claims.kind == "opposition"]["label"].value_counts()
    hbar(opp.rename(index=NICE), "Verified claims", "fig3_opposition_types")


if __name__ == "__main__":
    main()
