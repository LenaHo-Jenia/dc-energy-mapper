# Second-annotator round (inter-annotator agreement)

Purpose: measure how reliable the gold labels are. A second person labels 10 sites
independently and Cohen's kappa is computed against the existing labels.

1. Open `data/labels_annotator2.csv`. It lists 10 sites (5 from the dev set, 5 from the held-out set).
2. **Do not open `labels_gold.csv`, `labels_holdout.csv` or any pipeline output first.**
3. For each site, follow [`labeling_guide.md`](labeling_guide.md) (about 15 minutes per site) and fill in
   `energy_sources`, `opposition` (0/1), `evidence_urls` and `notes`.
4. Run:

   ```bash
   dcmap agreement
   ```

   This prints kappa for energy labels (per (site, source) pair and per source), kappa for opposition,
   and the list of sites where the two annotators disagree.
5. Discuss the disagreements and record what caused each one (an ambiguous guideline, a missed source,
   outdated information) in the `notes` column. If a guideline was ambiguous, fix
   `labeling_guide.md`, not the labels of a held-out set.

Rough reading of kappa: above 0.8 is strong, 0.6–0.8 substantial, 0.4–0.6 moderate.
