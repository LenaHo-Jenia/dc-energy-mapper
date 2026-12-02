# Data Center Energy Mapper

**What will power the AI build-out, and who is pushing back?**

`dcmap` is a pipeline that takes a list of data center locations, finds public reporting about each one, and uses an LLM to extract two things:

1. **Energy sources** planned or in use at the site (gas turbines, batteries, nuclear restarts, SMRs, renewables, grid), with status and stated capacity.
2. **Documented social opposition** (protests, lawsuits, permit challenges, zoning fights, moratoria).

Every data point is tied to a **verbatim quote that is checked against the source text**. If the model paraphrases or invents a sentence, the claim is flagged and kept out of the results.

**Working paper:** [*Powering the AI Build-Out: evidence-grounded mapping of energy sources and local opposition at 36 data center sites*](docs/paper/paper.pdf) ([web version](docs/findings.md)) · **[Interactive map](https://lenaho-jenia.github.io/dc-energy-mapper/data/out/map.html)**

![tests](https://github.com/LenaHo-Jenia/dc-energy-mapper/actions/workflows/tests.yml/badge.svg)

---

## Why

Data center electricity demand is growing faster than grids can connect it, and operators are increasingly building their own on-site generation. For investors this creates questions that disclosures do not answer in a structured way: which sites lock in new gas capacity, which depend on nuclear deals, and which face local resistance that could delay or block them. The information exists, but it is scattered across local news, utility filings and press releases.

## Results on the seed set

15 well-known sites in the US, Ireland, Malaysia and Mexico. Sources are Bing News RSS, and the models are `openai/gpt-oss-120b` via Groq (falling back to `gpt-oss-20b` when the daily quota runs out). Scores are measured against [`data/labels_gold.csv`](data/labels_gold.csv), where every label links to its source.

![map](docs/map.png)

| | v1 (first run) | v2 (current) |
|---|---|---|
| Candidate articles / readable | 102 / 62 | 135 / 81 |
| Claims extracted | 76 | 107 (9 dropped as being about another facility) |
| **Quotes verified in source text** | 97.4% | **100%** |
| **Opposition detection** (P / R / F1) | 0.92 / 0.79 / 0.85 | **1.00 / 0.79 / 0.88** |
| **Energy sources, all labels** (P / R / F1) | 0.48 / 0.48 / 0.48 | **0.56 / 0.65 / 0.60** |
| Energy sources, excluding `grid` | 0.55 / 0.73 / 0.63 | 0.63 / 0.80 / 0.71 |
| Gas F1 / nuclear recall / fuel-cell F1 | 0.71 / 1.00 / 0.67 | 0.77 / 1.00 / 0.80 |
| Calibration error (ECE, energy) | 0.50 | 0.40 |

### What changed between v1 and v2

The v1 error analysis pointed to four causes. Each one got a targeted fix:

1. **Grid was almost never reported.** The prompt treated "grid" more narrowly than the labeling guide does. It now uses the guide's definition (a named utility serving the site, a substation or transmission line built for it), and grid recall rose from 0 to 3 of 8.
2. **Spill-over from multi-project articles.** The model now names the facility each quote is about, and [`linking.py`](src/dcmap/linking.py) drops claims that point to a different project. This removed 9 claims, including the batteries and fuel cells wrongly attributed to Susquehanna.
3. **Thin coverage.** A third query per site ("utility electricity"), 10 articles instead of 8, and browser-like request headers raised readable articles from 62 to 81.
4. **Provider limits.** Model replies are now cached, and the pipeline switches model when a daily quota is hit, so a run cut short resumes instead of starting over.

### Caveats

- **This is a development set.** The fixes were designed after looking at errors on these same 15 sites, so v2 scores are optimistic. A fair estimate needs a held-out set of sites that was labelled before running the pipeline, and that is the next step.
- **Small numbers.** With 23 true (site, source) pairs, one label moves F1 by about 0.03.
- **Not fully deterministic.** Replies vary slightly between runs and models even at temperature 0.
- **Remaining errors.** Grid is still the weakest label (it produces 5 false positives and 5 false negatives), and four sites have only one or two readable outlets. Utility filings and interconnection queues would help with both. Confidences are still overconfident (ECE 0.40), so evidence should be scored by source type rather than by the model's self-reported confidence.

## Held-out results

To get an honest estimate, 12 **new** sites ([`data/sites_holdout.csv`](data/sites_holdout.csv)) were labelled and committed ([`data/labels_holdout.csv`](data/labels_holdout.csv), commit `8a8265d`) **before** the pipeline was run on them. The code was not changed afterwards. The set covers 8 US sites plus Chile, Spain, Uruguay and a second Texas cluster.

| | Dev set (15 sites, v2) | **Held-out (12 sites)** |
|---|---|---|
| Quotes verified in source text | 100% | **98.1%** |
| Energy sources (P / R / F1) | 0.56 / 0.65 / 0.60 | **0.69 / 0.50 / 0.58** |
| Opposition detection (P / R / F1) | 1.00 / 0.79 / 0.88 | **0.80 / 0.40 / 0.53** |
| Calibration error (ECE, energy) | 0.40 | 0.27 |
| Sites with any grounded evidence | 15 / 15 | 7 / 12 |

**Reading the gap**

- **Energy extraction generalises; recall does not.** Energy F1 barely moves (0.60 → 0.58), and precision is higher on new sites. The fixes from v1 to v2 were not overfitted to the dev set.
- **Opposition recall drops sharply (0.79 → 0.40) because of coverage, not the extractor.** Of the 6 missed cases, 3 are outside the US (Cerrillos, Aragon, Uruguay), where the reporting is mostly in Spanish and the English-only queries found nothing usable. Opposition precision stays high (0.80).
- **The facility filter is too strict for dedicated power plants.** Plants with their own names ("Socrates North/South" for Meta Prometheus, "McCloud" for Meta El Paso, "ABI-1" for Vantage Frontier) are treated as other facilities, so 14 of 54 claims were dropped. As a diagnostic only, not a score: without the filter, energy F1 would be 0.61 (P 0.62 / R 0.59). The filter traded recall for precision. The fix is to link power plants named in the same article as the site, and it must be measured on a fresh set.
- **A gold label may be outdated.** For Project Jupiter, the pipeline found a report that the natural-gas plan was blocked and that fuel cells are planned instead. The gold label (`gas;battery`) was left unchanged, because editing labels after seeing predictions would invalidate the held-out score. It is listed here for re-checking.
- **43 of 90 pages were unreadable** (paywalls and bot blocking), the same rate as on the dev set.

**Next steps, in order of expected gain:** Spanish and Portuguese queries for non-US sites; linking named power plants back to their site; and utility filings and interconnection queues as structured sources for grid supply.

## Second held-out set (v3)

The held-out analysis above pointed to two fixes: **local-language news queries** (Spanish and Portuguese, using the matching Bing market) and **linking power plants built for a site** (the model marks a facility as `serves_site`). These were implemented as v3 and evaluated on a second set of 9 new sites, including Spain and Brazil. The sites were labelled and committed (`aa8518f`) before v3 was written.

| | Held-out 1 (v2, 12 sites) | **Held-out 2 (v3, 9 sites)** |
|---|---|---|
| Opposition detection (P / R / F1) | 0.80 / 0.40 / 0.53 | **0.83 / 1.00 / 0.91** |
| Energy sources (P / R / F1), strict | 0.69 / 0.50 / 0.58 | **0.33 / 0.44 / 0.38** |
| Energy sources, after adjudicating false positives | – | 0.67 / 0.62 / 0.64 |
| Quotes verified in source text | 98.1% | 98.0% |
| Non-English documents used | 0 | 27 of 71 |

**What happened**

- **The coverage fix worked for opposition.** Spanish and Portuguese queries surfaced the Talavera objections and the Anacé protests and lawsuit at Pecém, so all 5 sites with documented opposition were found. With only 5 positive sites, this is encouraging rather than conclusive.
- **Strict energy precision fell, mostly because the pipeline found evidence the labels missed.** Each of the 8 energy false positives was reviewed against its quote ([`data/adjudication_holdout2.csv`](data/adjudication_holdout2.csv)). Four are correct and were missed by the 15-minute labeling search:
  - a geothermal PPA for Google's The Dalles campus announced on 17 November 2026;
  - a dedicated solar plant for Meta Talavera, reported only in Spanish;
  - two grid connections.

  The other four are real errors: company-level PPAs attributed to one site, a "100% renewable" claim labelled as a source, and backup diesel.

  The gold file was **not** edited. The strict row is the official score, and the adjudicated row is reported separately so both can be checked. Adjudication only corrects false positives, so it cannot fix labels the pipeline also missed.
- **Remaining misses are about thin news coverage.** Three US sites (AWS Madison, Stargate Milam, QTS Fayetteville) produced no energy evidence. The Milam query returned a single article.

## Cross-check with official data (EIA-860M)

News is one source. To test the pipeline against an independent, structured source, every US site (27 across all three sets) was matched with [EIA-860M](https://www.eia.gov/electricity/data/eia860m/), the US monthly inventory of generators of 1 MW or more. Planned generators and those built since 2023 within a radius of the site were counted ([`eia.py`](src/dcmap/eia.py), run by the `eia` workflow on the October 2026 file).

Scores on the labels EIA can observe (gas, nuclear, fuel cells, solar, batteries, wind, hydro, geothermal, coal), at a 10 km radius:

| Source | Precision | Recall | F1 |
|---|---|---|---|
| News pipeline | 0.71 | 0.63 | 0.67 |
| EIA, all generators nearby | 0.39 | 0.33 | 0.36 |
| EIA, firm sources only (gas, nuclear, fuel cells) | **0.86** | 0.22 | 0.35 |
| News + EIA firm sources | 0.69 | **0.67** | **0.68** |

**What it shows**

- **Nearby solar and battery projects are mostly noise.** They are ordinary grid-scale projects that happen to be near a data center. Firm generation within 10 km, on the other hand, is almost always the site's own plant (6 of 7 correct), for example Fermi America's "Project Matador Gas Plant" and the gas plants at Homer City and Richland Parish.
- **Most dedicated gas generation is invisible in the official inventory.** Of the 12 US sites whose gold label includes gas, only 5 have a planned or recently built gas generator within 10 km in EIA-860M. Colossus, Vantage Frontier, Project Jupiter, Cheyenne, Prometheus, Rainier and Abilene do not. Off-grid and behind-the-meter plants can be missing from a grid-oriented inventory, or registered under a different location. For investors this is a disclosure gap: official generator data alone understates fossil lock-in at data centers, and news-based extraction fills part of that gap.
- **The sources are complementary, but only slightly so on this sample.** Adding EIA firm generation to the news pipeline recovers one more gas site (Mount Pleasant) and adds one false positive (an unrelated gas plant near Lordstown). The combined score is the same at 10 and 25 km; at 5 km EIA recall collapses because plant coordinates are often a few km from the campus.

*Caveat:* this comparison uses all 27 US sites, including held-out ones. It is an analysis of two sources, not a new held-out score.

## Pipeline

```mermaid
flowchart LR
    A[Site list<br/>name, operator, lat/lon] --> B[Discover<br/>GDELT news API<br/>+ manual URLs]
    B --> C[Fetch & clean<br/>trafilatura, cached]
    C --> D[LLM extraction<br/>JSON schema, per site]
    D --> E{Quote found<br/>in source?}
    E -- yes --> F[Grounded claims]
    E -- no --> G[Flagged, excluded]
    F --> H[Site rollup<br/>noisy-OR across outlets]
    H --> I[Map / dashboard]
    H --> J[Evaluation vs<br/>hand labels]
```

| Stage | Module | Notes |
|---|---|---|
| Site loading & dedup | `sites.py` | Accepts loosely named columns, so a larger vendor inventory (~13k rows) loads unchanged. Near-duplicates are found with a spatial grid, haversine distance and fuzzy name matching. |
| Discovery | `discover.py` | GDELT DOC 2.0 queries anchored on the site plus energy and opposition terms. Syndicated copies are removed by title and URL. |
| Fetching | `fetch.py` | Main-text extraction with an on-disk cache, so reruns cost nothing. |
| Extraction | `extract.py` | Works with any OpenAI-compatible endpoint. Uses a strict JSON schema validated by Pydantic, retries once on invalid output, and returns `is_about_site` so off-topic articles are dropped. |
| Grounding | `grounding.py` | Normalises Unicode, quotes and whitespace, then fuzzy-matches each quote against the document (with a windowed search for long pages). The score is stored so the threshold can be tuned. |
| Aggregation | `aggregate.py` | Site-level probability per source = noisy-OR of the best claim from each **distinct outlet**. Ten reprints of one wire story count once. |
| Evaluation | `evaluate.py` | Micro and per-label P/R/F1, opposition detection, a threshold sweep, expected calibration error, and the quote-grounding rate (a hallucination proxy). |
| Visualisation | `mapviz.py`, `app/` | A Folium map with evidence popups and a Streamlit explorer with filters and per-site evidence cards. |

## Design choices

- **Evidence first.** A claim without a quote that can be found in the source does not count. This makes every point on the map auditable by a human in one click, which matters more for research use than raw recall.
- **Independence-aware confidence.** News is heavily syndicated. Combining confidence per outlet rather than per article stops one press release from looking like broad corroboration.
- **SMR kept separate from nuclear.** Restarts and PPAs with existing plants are near-term. SMR announcements are mostly long-dated options and should not be read the same way.
- **Model-agnostic.** The LLM call is one function (`LLMFn`). Tests inject a fake model, and swapping providers only means changing `.env`.

## Quick start

```bash
git clone https://github.com/LenaHo-Jenia/dc-energy-mapper && cd dc-energy-mapper
python -m venv .venv && source .venv/bin/activate
make install
cp .env.example .env        # add an API key for any OpenAI-compatible endpoint

make run                    # discover -> fetch -> extract -> summarise -> map
open data/out/map.html
make app                    # interactive explorer
```

To run it in the cloud instead, add an `LLM_API_KEY` repository secret (a free [Groq](https://console.groq.com/keys) key works). The `pipeline` workflow then runs discovery, extraction, evaluation and a map screenshot, and commits the results to `data/out/`.

Run individual steps with `dcmap discover|extract|summarise|map|evaluate --help`. Add hand-picked sources (utility IRPs, PUC dockets, company releases) with `--extra-urls my_urls.csv` (columns `site_id,url`).

### Outputs (`data/out/`)

| File | Content |
|---|---|
| `documents.csv` | candidate articles per site |
| `claims.csv` | every extracted claim with quote, model confidence, grounding score and source URL |
| `site_summary.csv` | one row per site: sources, probabilities, stated MW, fossil / clean-firm / battery flags, opposition |
| `map.html` | standalone interactive map |
| `eval_report.json` | metrics against the gold labels |

## Evaluation

Label a sample of sites by hand following [`docs/labeling_guide.md`](docs/labeling_guide.md) in `data/labels_gold.csv`, then:

```bash
make eval
```

The report includes:

- **Energy source P/R/F1**, micro-averaged over (site, source) pairs and per source
- **Opposition detection** P/R/F1
- **Threshold sweep** to choose the operating point
- **ECE** to check whether a "0.8" really means right about 80% of the time
- **Grounding rate**, the share of model quotes found verbatim in the source

## Scaling to the full inventory

The seed list has 15 well-known sites so the whole pipeline runs in minutes. The same code is built for a ~13k-site inventory:

- `sites.find_duplicates` merges duplicate locations before any API cost is spent
- Fetch and extraction are cached by URL hash, so reruns and incremental updates are cheap
- Discovery can be restricted to sites with announced expansions or large stated loads first
- Cost is roughly *(articles per site) × (tokens per article)*. With a small model and 8 articles per site, a full pass costs tens of dollars, not thousands.

## Limitations and next steps

- **Single-annotator labels.** All gold labels were compiled by one annotator, following [`docs/labeling_guide.md`](docs/labeling_guide.md), with a source link for every label. Inter-annotator agreement has not been measured yet. The tooling is ready (`dcmap agreement`, Cohen's kappa) along with a 10-site sheet for an independent second annotator ([`docs/annotation_round2.md`](docs/annotation_round2.md)). The adjudication of the second held-out set suggests label recall is the weaker side: a 15-minute search misses some recent or non-English evidence.
- News coverage is uneven: large US projects are well reported, and many sites in Asia and LATAM are not. Spanish and Portuguese queries (v3) helped. Other languages are the next step.
- Utility integrated resource plans and interconnection queues are the most authoritative source for planned capacity and should be added as structured inputs.
- "Opposition" is recorded when documented, not weighted by severity. A natural extension is linking it to outcomes (delays, cancellations, conditions imposed).
- Entity resolution between article mentions and inventory rows is currently done by query anchoring. A dedicated linking step would improve precision for clusters such as Northern Virginia.

## Tests

```bash
make test
```

The tests cover grounding (exact, normalised, paraphrase rejection, long documents), extraction with a fake LLM (hallucinated quote detection, retry on bad JSON, off-topic docs), the aggregation maths, the evaluation metrics, column mapping and duplicate detection.

## License

MIT
