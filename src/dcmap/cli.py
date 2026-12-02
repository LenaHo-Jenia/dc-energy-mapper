"""Command line entry point.

    dcmap discover  --sites data/sites_seed.csv --out data/out
    dcmap extract   --sites data/sites_seed.csv --out data/out
    dcmap summarise --sites data/sites_seed.csv --out data/out
    dcmap map       --out data/out
    dcmap run       (all of the above)
    dcmap evaluate  --pred data/out/site_summary.csv --gold data/labels_gold.csv
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import pandas as pd

from .schema import GroundedClaim
from . import agreement as agreement_mod
from . import eia as eia_mod
from . import aggregate, discover, evaluate, extract, fetch, mapviz, sites


def cmd_discover(a):
    s = sites.load_sites(a.sites)
    if a.limit:
        s = s.head(a.limit)
    extra = pd.read_csv(a.extra_urls) if a.extra_urls else None
    docs = discover.discover(s, extra_urls=extra)
    docs.to_csv(a.out / "documents.csv", index=False)
    if docs.empty:
        raise SystemExit("[discover] no documents found - check network access / rate limits")
    print(f"[discover] {len(docs)} documents for {docs.site_id.nunique()} sites")


def cmd_extract(a):
    s = sites.load_sites(a.sites).set_index("site_id")
    docs = pd.read_csv(a.out / "documents.csv")
    claims, t0, failed, llm_errors = [], time.time(), 0, 0
    for i, d in enumerate(docs.to_dict("records"), 1):
        page = fetch.fetch(d["url"])
        if not page["ok"]:
            failed += 1
            continue
        site = {"site_id": d["site_id"], **s.loc[d["site_id"]].to_dict()}
        try:
            found = extract.extract_document(site, {**d, "text": page["text"]}, threshold=a.grounding,
                                             llm=extract.cached_llm(extract.openai_llm))
        except RuntimeError as e:
            llm_errors += 1
            print(f"[extract] {d['url']}: {e}", flush=True)
            if llm_errors >= 5 and not claims:
                raise SystemExit("[extract] LLM endpoint is failing - stopping")
            continue
        claims.extend(c.model_dump() for c in found)
        if i % 10 == 0:
            print(f"[extract] {i}/{len(docs)} docs, {len(claims)} claims, {time.time() - t0:.0f}s", flush=True)
    df = pd.DataFrame(claims, columns=list(GroundedClaim.model_fields))
    df.to_csv(a.out / "claims.csv", index=False)
    print(f"[extract] {len(df)} claims ({failed} pages unreadable, {llm_errors} LLM errors)")
    print(json.dumps(evaluate.grounding_report(df), indent=2))


def cmd_summarise(a):
    s = sites.load_sites(a.sites)
    claims = pd.read_csv(a.out / "claims.csv")
    summ = aggregate.summarise(claims, s, min_conf=a.min_conf)
    summ.to_csv(a.out / "site_summary.csv", index=False)
    print(f"[summarise] {(summ.energy_sources != '').sum()}/{len(summ)} sites with grounded energy evidence, "
          f"{summ.opposition.sum()} with documented opposition")


def cmd_map(a):
    summ = aggregate.load_summary(a.out / "site_summary.csv")
    claims_path = a.out / "claims.csv"
    claims = pd.read_csv(claims_path) if claims_path.exists() else None
    m = mapviz.build_map(summ, claims)
    m.save(str(a.out / "map.html"))
    print(f"[map] wrote {a.out / 'map.html'}")


def cmd_evaluate(a):
    pred = aggregate.load_summary(a.pred)
    gold = pd.read_csv(a.gold, keep_default_na=False)
    if gold.empty:
        raise SystemExit(f"{a.gold} has no rows yet - label some sites first (docs/labeling_guide.md)")
    report = evaluate.evaluate(pred, gold, threshold=a.threshold)
    claims_path = Path(a.pred).parent / "claims.csv"
    if claims_path.exists():
        report["grounding"] = evaluate.grounding_report(pd.read_csv(claims_path))
    out = Path(a.pred).parent / "eval_report.json"
    out.write_text(json.dumps(report, indent=2))
    print(json.dumps({k: report[k] for k in ["n_sites", "energy_micro", "opposition", "ece_energy"]}, indent=2))
    print(f"[evaluate] full report: {out}")


def cmd_agreement(a):
    gold = pd.concat([pd.read_csv(p, keep_default_na=False) for p in a.a])
    other = pd.read_csv(a.b, keep_default_na=False)
    report = agreement_mod.agreement(gold, other)
    print(json.dumps(report, indent=2))


def cmd_eia(a):
    sites_all = pd.concat([sites.load_sites(p) for p in a.sites], ignore_index=True)
    sites_all = sites_all[sites_all["country"].astype(str).str.upper() == "US"]
    gold = pd.concat([pd.read_csv(p, keep_default_na=False) for p in a.gold], ignore_index=True)
    gold = gold[gold["site_id"].isin(sites_all["site_id"])]
    news = pd.concat([aggregate.load_summary(p) for p in a.news], ignore_index=True).set_index("site_id")
    gens = eia_mod.load_generators(eia_mod.download())
    print(f"[eia] {len(gens)} planned or recently built generators, {len(sites_all)} US sites", flush=True)

    report = {"n_sites": int(len(gold)), "labels": eia_mod.LABELS_EIA_CAN_SEE, "by_radius": {}}
    for radius in a.radius:
        m = eia_mod.match(sites_all, gens, radius_km=radius)
        lab = eia_mod.site_labels(m, sites_all).set_index("site_id")
        news_l = news["energy_sources"].reindex(lab.index).fillna("")
        firm = lab["eia_sources"].map(lambda x: ";".join(t for t in x.split(";") if t in eia_mod.FIRM))

        def union(a, b):
            return pd.Series({sid: ";".join(sorted(set(filter(None, (a[sid] + ";" + b[sid]).split(";")))))
                              for sid in lab.index})

        report["by_radius"][str(radius)] = evaluate.compare_label_sources(
            gold, {"news": news_l, "eia_all": lab["eia_sources"], "eia_firm": firm,
                   "news_or_eia_all": union(news_l, lab["eia_sources"]), "news_or_eia_firm": union(news_l, firm)},
            eia_mod.LABELS_EIA_CAN_SEE)
        if radius == a.radius[0]:
            m.to_csv(a.out / "eia_matches.csv", index=False)
            lab.join(news_l.rename("news_sources")).join(
                gold.set_index("site_id")["energy_sources"].rename("gold_sources")).to_csv(a.out / "eia_site_labels.csv")
    (a.out / "eia_report.json").write_text(json.dumps(report, indent=2))
    print(json.dumps(report["by_radius"], indent=2))


def cmd_run(a):
    for f in (cmd_discover, cmd_extract, cmd_summarise, cmd_map):
        f(a)


def main(argv=None):
    p = argparse.ArgumentParser(prog="dcmap")
    sub = p.add_subparsers(dest="cmd", required=True)

    def common(sp, need_sites=True):
        if need_sites:
            sp.add_argument("--sites", default="data/sites_seed.csv")
        sp.add_argument("--out", type=Path, default=Path("data/out"))

    for name, fn in [("discover", cmd_discover), ("extract", cmd_extract),
                     ("summarise", cmd_summarise), ("run", cmd_run)]:
        sp = sub.add_parser(name)
        common(sp)
        sp.add_argument("--limit", type=int, default=0, help="only the first N sites")
        sp.add_argument("--extra-urls", default=None, help="CSV with site_id,url to add")
        sp.add_argument("--grounding", type=float, default=90.0, help="min fuzzy score for a quote")
        sp.add_argument("--min-conf", type=float, default=0.5)
        sp.set_defaults(fn=fn)

    sp = sub.add_parser("map")
    common(sp, need_sites=False)
    sp.set_defaults(fn=cmd_map)

    sp = sub.add_parser("evaluate")
    sp.add_argument("--pred", required=True)
    sp.add_argument("--gold", required=True)
    sp.add_argument("--threshold", type=float, default=0.5)
    sp.set_defaults(fn=cmd_evaluate)

    sp = sub.add_parser("eia", help="cross-check US sites against EIA-860M generators")
    sp.add_argument("--sites", nargs="+", default=["data/sites_seed.csv", "data/sites_holdout.csv", "data/sites_holdout2.csv"])
    sp.add_argument("--gold", nargs="+", default=["data/labels_gold.csv", "data/labels_holdout.csv", "data/labels_holdout2.csv"])
    sp.add_argument("--news", nargs="+", default=["data/out/site_summary.csv", "data/out_holdout/site_summary.csv",
                                                   "data/out_holdout2/site_summary.csv"])
    sp.add_argument("--radius", nargs="+", type=float, default=[10.0, 5.0, 25.0])
    sp.add_argument("--out", type=Path, default=Path("data/out_eia"))
    sp.set_defaults(fn=cmd_eia)

    sp = sub.add_parser("agreement", help="Cohen's kappa between two label files")
    sp.add_argument("--a", nargs="+", default=["data/labels_gold.csv", "data/labels_holdout.csv"])
    sp.add_argument("--b", default="data/labels_annotator2.csv")
    sp.set_defaults(fn=cmd_agreement)

    a = p.parse_args(argv)
    if hasattr(a, "out"):
        a.out.mkdir(parents=True, exist_ok=True)
    a.fn(a)


if __name__ == "__main__":
    main()
