"""Static interactive map (single HTML file) of the site summary."""
from __future__ import annotations

import html

import folium
import pandas as pd

COLORS = {
    "gas": "#d9480f", "coal": "#495057", "diesel": "#862e9c",
    "nuclear": "#1971c2", "smr": "#4dabf7", "battery": "#f59f00",
    "solar": "#fab005", "wind": "#20c997", "hydro": "#1098ad", "geothermal": "#c2255c",
    "fuel_cell": "#5c940d", "grid": "#868e96", "other": "#adb5bd", "": "#ced4da",
}


def _popup(row: pd.Series, claims: pd.DataFrame | None) -> str:
    title = html.escape(f"{row['name']} — {row['operator']}")
    parts = [f"<b>{title}</b><br><small>{html.escape(str(row['city']))}, {html.escape(str(row['country']))}</small><hr>"]
    srcs = row["energy_sources"] or "no grounded evidence yet"
    parts.append(f"<b>Energy:</b> {html.escape(srcs)}<br>")
    if pd.notna(row.get("stated_capacity_mw")) and row.get("stated_capacity_mw"):
        parts.append(f"<b>Stated capacity:</b> {row['stated_capacity_mw']:,.0f} MW<br>")
    if row["opposition"]:
        parts.append(f"<b style='color:#c92a2a'>Opposition:</b> {html.escape(row['opposition_types'])}<br>")
    if claims is not None and len(claims):
        ev = claims[(claims.site_id == row.site_id) & claims.grounded].sort_values(
            "model_confidence", ascending=False).head(4)
        if len(ev):
            parts.append("<hr><small>")
            for _, c in ev.iterrows():
                q = html.escape(c.quote[:220])
                parts.append(f"[{c.label}] “{q}” <a href='{html.escape(c.url)}' target='_blank'>{html.escape(str(c.domain))}</a><br><br>")
            parts.append("</small>")
    return "".join(parts)


def build_map(summary: pd.DataFrame, claims: pd.DataFrame | None = None) -> folium.Map:
    m = folium.Map(location=[25, -30], zoom_start=2, tiles=None)
    folium.TileLayer(
        "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}",
        attr="Tiles &copy; Esri &mdash; Esri, HERE, Garmin, &copy; OpenStreetMap contributors",
        name="Light gray", control=False, max_zoom=16,
    ).add_to(m)
    layers = {
        "All sites": folium.FeatureGroup(name="All sites").add_to(m),
        "Opposition documented": folium.FeatureGroup(name="Opposition documented").add_to(m),
    }
    for _, r in summary.iterrows():
        color = COLORS.get(r["primary_source"], "#ced4da")
        folium.CircleMarker(
            [r["lat"], r["lon"]], radius=7 + min(r.get("n_outlets", 0), 8),
            color=color, fill=True, fill_opacity=0.85, weight=1,
            popup=folium.Popup(_popup(r, claims), max_width=380),
            tooltip=f"{r['name']} · {r['primary_source'] or '—'}",
        ).add_to(layers["All sites"])
        if r["opposition"]:
            folium.CircleMarker([r["lat"], r["lon"]], radius=16, color="#c92a2a",
                                fill=False, weight=2.5, dash_array="4").add_to(layers["Opposition documented"])

    legend = "".join(
        f"<div><span style='display:inline-block;width:10px;height:10px;border-radius:50%;background:{c};margin-right:6px'></span>{k}</div>"
        for k, c in COLORS.items() if k and k in set(summary["primary_source"])
    )
    m.get_root().html.add_child(folium.Element(
        "<div style='position:fixed;bottom:24px;left:24px;z-index:9999;background:white;padding:10px 12px;"
        "border-radius:8px;box-shadow:0 1px 4px rgba(0,0,0,.2);font:12px sans-serif'>"
        f"<b>Primary energy source</b>{legend}<div style='margin-top:6px'>"
        "<span style='display:inline-block;width:10px;height:10px;border:2px dashed #c92a2a;border-radius:50%;margin-right:6px'></span>"
        "opposition documented</div></div>"))
    folium.LayerControl(collapsed=False).add_to(m)
    if len(summary):
        m.fit_bounds([[summary["lat"].min() - 4, summary["lon"].min() - 6],
                      [summary["lat"].max() + 4, summary["lon"].max() + 6]])
    return m
