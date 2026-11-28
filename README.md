# Data Center Energy Mapper

**What will power the AI build-out, and who is pushing back?**

`dcmap` is a pipeline that takes a list of data center locations, finds public reporting about each one, and uses an LLM to extract two things:

1. **Energy sources** planned or in use at the site (gas turbines, batteries, nuclear restarts, SMRs, renewables, grid), with status and stated capacity.
2. **Documented social opposition** (protests, lawsuits, permit challenges, zoning fights, moratoria).

Every data point is tied to a **verbatim quote that is checked against the source text**. If the model paraphrases or invents a sentence, the claim is flagged and kept out of the results.

![tests](https://github.com/LenaHo-Jenia/dc-energy-mapper/actions/workflows/tests.yml/badge.svg)

---

## Why

Data center electricity demand is growing faster than grids can connect it, and operators are increasingly building their own on-site generation. For investors this creates questions that disclosures do not answer in a structured way: which sites lock in new gas capacity, which depend on nuclear deals, and which face local resistance that could delay or block them. The information exists, but it is scattered across local news, utility filings and press releases.

## Results on the seed set

First full run on 15 well-known sites in the US, Ireland, Malaysia and Mexico (model: `openai/gpt-oss-120b` via Groq; sources: Bing News RSS). Scores are measured against the labels in [`data/labels_gold.csv`](data/labels_gold.csv), each of which links to its source.

![map](docs/map.png)

| | |
|---|---|
| Candidate articles found | 102 (62 readable, 40 blocked or paywalled) |
| Claims extracted | 76 (45 energy, 31 opposition) |
| **Quotes verified in source text** | **97.4%** (2 of 76 flagged as not found and excluded) |
| **Opposition detection** | **P 0.92 · R 0.79 · F1 0.85** |
| Energy sources, all labels | P 0.48 · R 0.48 · F1 0.48 |
| Energy sources, excluding `grid` | P 0.55 · R 0.73 · F1 0.63 |
| Gas / nuclear / hydro recall | 0.71 / 1.00 / 1.00 |
| Calibration (ECE, energy) | 0.50 |

**What the errors show**

- **"Grid" is almost never reported.** News covers *new* generation (turbines, reactor deals) and rarely states that a site simply buys from the utility. Grid accounts for 8 of the 12 false negatives. This is a limitation of news as a source, not of the extractor, and it is the main argument for adding utility filings and interconnection queues as inputs.
- **Coverage drives recall.** Sites with few readable articles (Mount Pleasant, Loudoun, Johor, Querétaro: one outlet each) get no energy evidence at all. Sites with four or five outlets are mostly right. Opposition is easier to find because it is newsworthy by nature.
- **Spill-over between sites.** Some false positives (e.g. batteries and fuel cells at Susquehanna) come from articles that discuss several projects at once. A per-claim entity-linking step is the next fix.
- **Confidences are not calibrated.** The model reports 0.8 to 0.95 for almost everything, so the noisy-OR probability saturates and the threshold sweep is flat. Scoring evidence by source type and specificity would be more informative than self-reported confidence.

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

- News coverage is uneven: large US projects are well reported, and many sites in Asia and LATAM are not. Non-English sources (GDELT covers 65+ languages) are the next step.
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
