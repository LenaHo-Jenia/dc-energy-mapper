# Labeling guide

Gold labels live in `data/labels_gold.csv`, one row per site:

| column | format | example |
|---|---|---|
| `site_id` | must match the site list | `memphis-colossus` |
| `energy_sources` | `;`-separated, from the list below, empty if none found | `gas;battery` |
| `opposition` | `1` if documented opposition exists, else `0` | `1` |
| `evidence_urls` | `;`-separated links you relied on (not used in scoring) | |
| `notes` | free text | |

## Procedure

1. Spend **at most 15 minutes per site**, so labels reflect what a careful analyst finds, not an exhaustive search.
2. Search for the operator, site name and town, combined with "power", "gas", "nuclear", "battery" and "residents".
3. Label a source only if a primary or reputable secondary source says it is **operating, under construction, planned or proposed for this specific site**. Industry-wide statements by the operator do not count.
4. `grid` is used only when the site is explicitly said to draw from the utility without a dedicated named source.
5. Opposition = `1` for organised, documented action (a protest, lawsuit, appeal, petition, objections recorded at a hearing, or a local moratorium). A single critical op-ed is not enough.
6. Label **before** looking at the pipeline output for that site, to avoid anchoring.

## Energy source vocabulary

`gas`, `battery`, `nuclear`, `smr`, `solar`, `wind`, `hydro`, `geothermal`, `coal`, `diesel`, `fuel_cell`, `grid`, `other`

Backup diesel generators are standard at almost every data center. Label `diesel` only when it is reported as a primary or prime-power source, or as the subject of a dispute.
