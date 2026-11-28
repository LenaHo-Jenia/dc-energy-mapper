"""Explorer for pipeline output.  Run:  streamlit run app/streamlit_app.py"""
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

from dcmap.aggregate import load_summary
from dcmap.mapviz import COLORS, build_map

OUT = Path("data/out")
st.set_page_config(page_title="Data Center Energy Mapper", layout="wide")


def embed_html(markup: str, height: int):
    # st.iframe replaced components.html in newer Streamlit releases
    if hasattr(st, "iframe"):
        st.iframe(markup, height=height)
    else:
        from streamlit.components.v1 import html
        html(markup, height=height)


@st.cache_data
def load():
    summ = load_summary(OUT / "site_summary.csv")
    claims = pd.read_csv(OUT / "claims.csv") if (OUT / "claims.csv").exists() else pd.DataFrame()
    return summ, claims


if not (OUT / "site_summary.csv").exists():
    st.title("Data Center Energy Mapper")
    st.info("No results yet. Run `make run` (needs an LLM key in `.env`) and reload.")
    st.stop()

summ, claims = load()

st.title("What will power the AI build-out?")
st.caption("Energy sources planned behind data centers and documented local opposition, "
           "extracted from public reporting. Every data point links to a verified quote.")

with st.sidebar:
    st.header("Filters")
    countries = st.multiselect("Country", sorted(summ.country.unique()))
    min_p = st.slider("Min. confidence", 0.0, 1.0, 0.5, 0.05)
    only_opp = st.checkbox("Only sites with documented opposition")

view = summ.copy()
if countries:
    view = view[view.country.isin(countries)]
if only_opp:
    view = view[view.p_opposition >= min_p]

k1, k2, k3, k4 = st.columns(4)
k1.metric("Sites", len(view))
k2.metric("With grounded energy evidence", int((view.energy_sources != "").sum()))
k3.metric("Fossil on-site / planned", int(view.has_fossil.sum()))
k4.metric("Documented opposition", int((view.p_opposition >= min_p).sum()))

left, right = st.columns([3, 2])
with left:
    embed_html(build_map(view, claims if len(claims) else None).get_root().render(), height=540)
with right:
    src_cols = [c for c in view.columns if c.startswith("p_") and c != "p_opposition"]
    mix = (view[src_cols] >= min_p).sum().rename(lambda c: c[2:]).sort_values(ascending=True)
    mix = mix[mix > 0]
    if len(mix):
        fig = px.bar(mix, orientation="h", color=mix.index, color_discrete_map=COLORS,
                     labels={"value": "sites", "index": ""}, title="Sites by energy source")
        fig.update_layout(showlegend=False, height=300, margin=dict(l=0, r=0, t=40, b=0))
        st.plotly_chart(fig, width="stretch")
    if len(claims):
        opp = claims[(claims.kind == "opposition") & claims.grounded]
        if len(opp):
            fig2 = px.pie(opp, names="label", title="Types of opposition", hole=0.5)
            fig2.update_layout(height=260, margin=dict(l=0, r=0, t=40, b=0))
            st.plotly_chart(fig2, width="stretch")

st.subheader("Evidence explorer")
site = st.selectbox("Site", view.site_id, format_func=lambda s: f"{view.set_index('site_id').loc[s, 'name']} ({s})")
if len(claims) and site:
    ev = claims[(claims.site_id == site)].sort_values(["grounded", "model_confidence"], ascending=False)
    for _, c in ev.iterrows():
        badge = "✅ verified" if c.grounded else "⚠️ quote not found in source"
        cap = f" · {c.capacity_mw:,.0f} MW" if pd.notna(c.capacity_mw) else ""
        st.markdown(f"**{c.kind} → {c.label}**{cap} · conf {c.model_confidence:.2f} · {badge}  \n"
                    f"> {c.quote}  \n[{c.domain}]({c.url})")

with st.expander("Site table"):
    st.dataframe(view.drop(columns=[c for c in view.columns if c.startswith("p_") and c != "p_opposition"]),
                 width="stretch")
