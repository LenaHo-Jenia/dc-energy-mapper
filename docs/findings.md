# Powering the AI Build-Out

**Evidence-grounded mapping of energy sources and local opposition at 36 data center sites**

*Le-Na Ho · Working paper, December 2026.* [PDF version](paper/paper.pdf) · [Data and code](https://github.com/LenaHo-Jenia/dc-energy-mapper) · [Interactive map](https://lenaho-jenia.github.io/dc-energy-mapper/data/out/map.html)

## Abstract

How a data center is powered is decided site by site and reported mostly in local news, utility filings and county hearings, not in corporate disclosures. We build a pipeline that extracts planned energy sources and documented opposition from public reporting, keeping a claim only if its supporting quote is found verbatim in the source.

Applied to 36 large projects in eight countries, it shows that natural gas is planned or in use at 14 sites, frequently as dedicated generation built next to the campus. Of the 12 US sites with gas, only five have a matching planned or recently built gas generator within 10 km in EIA-860M, the official generator inventory. This suggests that grid-oriented statistics understate fossil lock-in at data centers.

Documented opposition appears at 29 of 36 sites, at similar rates with and without fossil generation, and runs largely through courts and permitting. On two held-out sets labelled before evaluation, the pipeline reaches 0.80–0.83 precision for opposition and an F1 of 0.38–0.58 for energy sources (0.64 after adjudicating false positives).

## 1. Data and method

| Set | Sites | Countries | Role |
|---|---|---|---|
| Development | 15 | US (12), Ireland, Malaysia, Mexico | Used to design versions 1 and 2 |
| Held-out 1 | 12 | US (9), Chile, Spain, Uruguay | Labelled before version 2 was run |
| Held-out 2 | 9 | US (6), Brazil (2), Spain | Labelled before version 3 was written |

![Figure 1. Pipeline and validation design](figures/fig0_pipeline.png)
*Figure 1. Pipeline and validation design. Each version was evaluated on sites labelled before it was run.*

For each site, the pipeline retrieves news articles in English and, where relevant, in Spanish or Portuguese. An LLM then returns structured claims about energy sources and opposition events. Three rules decide which claims are kept:

- **Grounding.** Each claim must include a sentence that can be found verbatim in the article.
- **Site linking.** Claims about other projects in the same article are discarded, except for power plants built for the site.
- **Independence.** Evidence is combined across distinct outlets, so syndicated copies count once.

Gold labels follow a written [guide](labeling_guide.md), and each label links to its sources. For the 27 US sites, the claims are also compared with the October 2026 release of [EIA-860M](https://www.eia.gov/electricity/data/eia860m/).

## 2. Results

### 2.1 Gas is the most common dedicated source

![Figure 2](figures/fig1_sources.png)
*Figure 2. Energy sources planned or in use, by number of sites (gold labels; a site can have several).*

Grid supply is the most frequent source (21 of 36 sites), followed by natural gas at 14 sites. In most gas cases the plant is dedicated to the campus rather than part of a utility's general fleet. Across six sites, verified quotes state about 9.9 GW of gas-fired capacity. The largest is a 4.5 GW plant at Homer City, Pennsylvania, on the site of a retired coal station.

![Figure 3](figures/fig2_gas_capacity.png)
*Figure 3. Gas-fired capacity tied to each site, as the largest figure stated in a verified quote. Project Jade's 2.7 GW covers turbines and fuel cells together.*

Nuclear appears in two forms with very different timing. Two sites rely on existing reactors: the restart of Three Mile Island Unit 1, and co-location at Susquehanna. The other two plan new reactors that would not deliver power before the 2030s.

### 2.2 Dedicated gas is often missing from official data

| Site | Location | News pipeline | EIA-860M (≤ 10 km) |
|---|---|---|---|
| Colossus 1 & 2 (xAI) | Memphis, TN | yes | – |
| Hyperion (Meta) | Richland Parish, LA | yes | yes |
| Stargate Abilene | Abilene, TX | yes | – |
| Mount Pleasant (Microsoft) | Mount Pleasant, WI | – | yes |
| Project Jade (Crusoe, Tallgrass) | Cheyenne, WY | yes | – |
| Homer City Energy Campus | Homer City, PA | yes | yes |
| HyperGrid (Fermi America) | Amarillo, TX | yes | yes |
| El Paso data center (Meta) | El Paso, TX | yes | yes* |
| Prometheus (Meta) | New Albany, OH | – | – |
| Project Rainier (AWS) | New Carlisle, IN | – | – |
| Project Jupiter | Santa Teresa, NM | – | – |
| Frontier (Vantage) | Albany, TX | – | – |
| **Found** | | **7 of 12** | **5 of 12** |

*Table 1. US sites with gas planned or in use (gold labels). \* The matched units belong to El Paso Electric's Newman station; the dedicated plant reported in the news is a separate project.*

Only five of the twelve US gas sites have a planned or recently built gas generator nearby in EIA-860M. Off-grid plants, and plants registered at another location, are easy to miss in an inventory built for the power system. News-based extraction recovers seven of the twelve, and the two sources together recover eight. Restricted to firm sources, EIA-860M is precise: six of seven matches correspond to a gold label.

### 2.3 Opposition is widespread and runs through institutions

![Figure 4](figures/fig3_opposition_types.png)
*Figure 4. Types of documented opposition (verified claims; one site can contribute several).*

Documented opposition appears at 29 of 36 sites. The rate is the same for sites with fossil generation (12 of 15) and without it (17 of 21). The grounds documented in the sources go well beyond emissions to water use, electricity rates, transmission lines and land use.

Objections at hearings, lawsuits and permit challenges account for 37 of 56 verified claims. Some have changed outcomes. A Virginia appeals court voided the rezonings for the Prince William Digital Gateway, and a gas plant proposed for data centers in Quincy, Washington, was withdrawn.

## 3. How reliable is the measurement?

| | Development (v2) | Held-out 1 (v2) | Held-out 2 (v3), strict | Held-out 2 (v3), adjudicated |
|---|---|---|---|---|
| Energy sources, P / R / F1 | .56 / .65 / .60 | .69 / .50 / .58 | .33 / .44 / .38 | .67 / .62 / .64 |
| Opposition, P / R / F1 | 1.0 / .79 / .88 | .80 / .40 / .53 | .83 / 1.0 / .91 | – |
| Quotes verified in source | 100% | 98.1% | 98.0% | – |

*Table 2. Scores against gold labels. Adjudication checked each false positive against its quote. Four of eight were correct findings missed by the labelling search, so the gold labels were left unchanged and the strict score is the official one.*

Held-out set 1 exposed two weaknesses. Non-English reporting was missed, and claims about dedicated power plants with their own names were discarded. Version 3 addressed both, and opposition recall on new sites rose from 0.40 to 1.0.

## 4. Limitations

- **Sample.** It is small and selected for visibility, so the counts describe this sample, not data centers in general.
- **Labels.** They come from one annotator with a time-limited search, and inter-annotator agreement has not yet been measured.
- **Capacities.** Stated figures are announcements, not construction records.
- **Confidence.** The model's self-reported confidence is poorly calibrated.
- **EIA matching.** Proximity cannot prove that a plant serves a data center.
