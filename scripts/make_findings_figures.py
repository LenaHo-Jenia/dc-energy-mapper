"""Figures for docs/findings.md, built from committed pipeline outputs and gold labels."""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

OUT = Path("docs/figures")
BLUE, TEXT, MUTED, GRID = "#257de0", "#191919", "#666666", "#e6e6e6"
plt.rcParams.update({"font.size": 11, "axes.edgecolor": GRID, "axes.labelcolor": MUTED,
                     "xtick.color": MUTED, "ytick.color": TEXT, "font.family": "DejaVu Sans"})


def load():
    claims = pd.concat([pd.read_csv("data/out/claims.csv"), pd.read_csv("data/out_holdout/claims.csv")])
    keep = claims["grounded"] & (claims["site_match"].astype(str).str.lower() != "false") \
        & (claims["status"].fillna("") != "cancelled")
    gold = pd.concat([pd.read_csv("data/labels_gold.csv", keep_default_na=False),
                      pd.read_csv("data/labels_holdout.csv", keep_default_na=False)])
    sites = pd.concat([pd.read_csv("data/sites_seed.csv"), pd.read_csv("data/sites_holdout.csv")])
    return claims[keep], gold, sites


def hbar(series, title, xlabel, path, fmt="{:,.0f}"):
    series = series.sort_values()
    fig, ax = plt.subplots(figsize=(7.5, 0.42 * len(series) + 1.2))
    bars = ax.barh(series.index, series.values, color=BLUE, height=0.6)
    for b, v in zip(bars, series.values):
        ax.text(b.get_width() + series.max() * 0.01, b.get_y() + b.get_height() / 2, fmt.format(v),
                va="center", color=TEXT, fontsize=10)
    ax.set_title(title, loc="left", color=TEXT, fontsize=12, fontweight="bold")
    ax.set_xlabel(xlabel)
    ax.xaxis.grid(True, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.tick_params(axis="y", length=0)
    ax.set_xlim(0, series.max() * 1.15)
    fig.tight_layout()
    fig.savefig(path, dpi=160)
    plt.close(fig)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    claims, gold, sites = load()
    names = sites.set_index("site_id")["name"]

    gas = claims[(claims.kind == "energy") & (claims.label == "gas")].groupby("site_id").capacity_mw.max().dropna()
    gas.index = [names.get(i, i) for i in gas.index]
    hbar(gas, "Stated gas-fired capacity tied to each site", "MW (largest figure reported in verified quotes)",
         OUT / "gas_capacity.png")

    src = pd.Series([t for x in gold.energy_sources for t in x.split(";") if t]).value_counts()
    hbar(src, f"Energy sources planned or in use ({len(gold)} sites)", "number of sites (gold labels)",
         OUT / "sources.png")

    opp = claims[claims.kind == "opposition"].label.str.replace("_", " ").value_counts()
    hbar(opp, "How opposition shows up", "verified claims", OUT / "opposition_types.png")


if __name__ == "__main__":
    main()
