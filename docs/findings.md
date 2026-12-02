# What powers the AI build-out: early findings from 27 data center sites

*Research note · November 2026 · data and code: this repository*

## Summary

Across 27 large data center projects in the US, Ireland, Spain, Chile, Uruguay, Mexico and Malaysia, three patterns stand out:

1. **Natural gas is the default answer to the speed problem.** Gas is planned or in use at 14 of 27 sites (gold labels), more than any other dedicated source. The pipeline found verified capacity figures for six of them, totalling roughly **9.9 GW** of stated gas-fired capacity. Much of it sits behind the meter or off-grid, built so the data center does not have to wait for transmission upgrades.
2. **Nuclear splits into two very different bets.** Deals for existing reactors (the Three Mile Island restart, co-location at Susquehanna) deliver power this decade. New-build nuclear (Fermi America's Amarillo campus, Meta's Ohio plans) is dated to the 2030s. Treating both as "nuclear exposure" would mix near-term supply with long-dated options.
3. **Opposition runs through legal and regulatory channels, and not only against fossil projects.** Lawsuits and permit challenges account for 19 of 44 verified opposition claims. Every site without fossil generation in the sample still faced documented opposition, over water, electricity rates or land use. For investors this is schedule and permitting risk, not just reputational risk.

A related gap shows up in official data. **Most dedicated gas generation does not appear in the official US generator inventory.** Of 12 US sites with gas planned or in use, only 5 have a matching planned or recently built gas generator within 10 km in EIA-860M (see the [README](../README.md#cross-check-with-official-data-eia-860m)). Off-grid and behind-the-meter plants are easy to miss in grid-oriented statistics.

A fourth finding concerns the data rather than the world. **News alone under-reports grid supply.** For 10 of 27 sites the pipeline found no verified energy evidence at all, and grid connections, the most common source in the gold labels (15 sites), are rarely written up as news.

## 1. Gas leads, and much of it is dedicated

![Stated gas capacity by site](figures/gas_capacity.png)

The largest figures come from projects that build their own power plant next to the campus. Homer City (4.5 GW) converts a retired coal plant. At Colossus, gas turbines were running before permits were settled. Fuel cells are a newer variant of the same idea: they run on gas but are permitted differently. They appear at Hilliard (73 MW) and Cheyenne (702 MW), and recent reports say Project Jupiter is switching from turbines to fuel cells.

*Note:* figures are the largest number stated in a verified quote for each site. Some may include co-located non-gas capacity. Project Jade's 2.7 GW, for example, covers turbines and fuel cells together.

## 2. The overall source mix

![Energy sources by number of sites](figures/sources.png)

Grid supply and gas dominate. Batteries, solar and nuclear each appear at about four sites. Three of the four battery sites pair them with on-site generation. The fourth (Saline Township) uses them alongside grid supply.

## 3. How opposition shows up

![Opposition by type](figures/opposition_types.png)

Objections at public hearings, protests, lawsuits and permit challenges occur in roughly equal numbers. Two outcomes in the sample show that this can change projects, not just slow them:

- Prince William Digital Gateway's rezonings were voided in court.
- A gas plant planned for data centers in Quincy, Washington was cancelled.

## Why this matters for investors

- **Carbon lock-in is site-specific.** The same hyperscaler can be grid-plus-renewables in one location and running on-site gas turbines in another. Company-level disclosures average this away. Site-level mapping does not.
- **Permitting risk is measurable.** Each opposition claim is a dated, sourced event (a lawsuit filed, a permit appealed). Tracked over time, they could feed a site-level risk signal.
- **Coverage is itself a signal.** Sites with little reporting are not necessarily low-risk. They are often outside the US, where reporting is in other languages.

## Limitations

- **The sample is newsworthy by construction.** These sites were chosen because they are well-known, which inflates the opposition rate (24 of 27). The counts describe this sample, not data centers in general.
- **Figures come from public statements.** Announced capacity is not built capacity, and plans change, as with the gas plan at Project Jupiter.
- **Pipeline accuracy is moderate.** On held-out sites it reaches 0.58 F1 for energy sources and 0.80 precision for opposition (see the [README](../README.md#held-out-results)). Every number here can be traced to a quote and a URL in `data/out*/claims.csv`.

## Method in one paragraph

For each site, the pipeline collects news articles and extracts claims about energy sources and opposition with an LLM. It keeps a claim only if its supporting quote is found verbatim in the source and the claim refers to that site. Results are aggregated per site, with confidence combined across independent outlets. Figures in this note are regenerated by `python scripts/make_findings_figures.py`.
