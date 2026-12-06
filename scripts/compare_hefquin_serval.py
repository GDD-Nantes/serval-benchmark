#!/usr/bin/env python3
"""Compare HeFQUIN-serval (branch hefquin-serval) with the engines of the campaign of 2026-12, case by case, on one federation.
Median run of the repetitions as scripts/summarize.py (combine). Reads only; prints Markdown.

Usage: python3 scripts/compare_hefquin_serval.py CAMPAIGN BRANCH FED
  CAMPAIGN  the results of the campaign: results/ (or output-2026-12 on the server)
  BRANCH    those of HeFQUIN-serval: results-hefquin-serval/ (or output-hefquin-serval-0.0.15 on the server)
  FED       fedshop200 or largerdfbench
results-hefquin-serval/compare-FED.md were written by it.
"""
import csv
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import CONFIG, reported_forms  # noqa: E402
from summarize import NAMES, combine, load  # noqa: E402

camp, branch, fed = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
n = CONFIG["federations"][fed]["repetitions"]
forms = [f for f in ("pure", "svc", "jou", "uoj") if f in reported_forms(fed)]
old = [r for r in combine([load(camp / fed / f"r{i}") for i in range(1, n + 1)]) if r["form"] in forms]
new = [r for r in combine([load(branch / fed / f"r{i}") for i in range(1, n + 1)])
       if r["form"] in forms and r["engine"] == "hefquin-serval"]
rows = old + new
engines = [e for e in CONFIG["engines"]["list"] if any(r["engine"] == e for r in rows)]
LABEL = {"pure": "Iri", "jou": "Jou", "uoj": "Uoj", "svc": "Iri (as written)"}

print(f"# hefquin-serval on {fed}: {len(new)} queries, {n} repetitions (median run)\n")
for form in forms:
    rs = [r for r in rows if r["form"] == form]
    print(f"## {LABEL.get(form, form)} ({len({r['query'] for r in rs})} queries)\n")
    print("| Engine | correct | W | E | T | median (s) | total (s) |\n|---|---|---|---|---|---|---|")
    best = {e: {} for e in ("with", "without")}
    for e in engines:
        mine = [r for r in rs if r["engine"] == e]
        c = Counter(r["outcome"] for r in mine)
        t = [r["time"] for r in mine if r["outcome"] == "correct"]
        for r in mine:
            if r["outcome"] != "correct":
                continue
            for k in ("with", "without") if e != "hefquin-serval" else ("with",):
                if r["query"] not in best[k] or r["time"] < best[k][r["query"]]:
                    best[k][r["query"]] = r["time"]
        print(f"| {NAMES.get(e, e)} | {c['correct']} | {c['wrong']} | {c['error']} | {c['timeout']} | "
              f"{statistics.median(t) if t else float('nan'):.2f} | {sum(t):.0f} |")
    for k in ("without", "with"):
        v = list(best[k].values())
        print(f"| Virtual best engine, {k} hefquin-serval | {len(v)} | | | | "
              f"{statistics.median(v) if v else float('nan'):.2f} | {sum(v):.0f} |")
    print()
    h = {r["query"]: r for r in rs if r["engine"] == "hefquin"}
    s = {r["query"]: r for r in rs if r["engine"] == "hefquin-serval"}
    moves = defaultdict(list)
    for q in sorted(set(h) | set(s)):
        a, b = h.get(q, {}).get("outcome", "-"), s.get(q, {}).get("outcome", "-")
        moves[(a, b)].append(q)
    print("| HeFQUIN 0.0.14 → hefquin-serval | queries | |\n|---|---|---|")
    for (a, b), qs in sorted(moves.items(), key=lambda kv: (kv[0][0] != kv[0][1], kv[0])):
        print(f"| {a} → {b} | {len(qs)} | {' '.join(qs[:40])}{' …' if len(qs) > 40 else ''} |")
    both = [q for q in h if h[q]["outcome"] == "correct" and q in s and s[q]["outcome"] == "correct"]
    if both:
        ratio = [s[q]["time"] / h[q]["time"] for q in both if h[q]["time"]]
        print(f"\nBoth correct on {len(both)} queries: total {sum(h[q]['time'] for q in both):.1f} s (0.14) against "
              f"{sum(s[q]['time'] for q in both):.1f} s (serval); median ratio serval/0.14 "
              f"{statistics.median(ratio):.2f}")
    print()

print("## Why hefquin-serval fails (repetition 1, scripts/failures.py)\n")
reasons = defaultdict(list)
for r in csv.DictReader(open(branch / fed / "r1" / "failures.csv")):
    if r["engine"] == "hefquin-serval":
        reasons[(r["outcome"], (r["message"] or r["detail"] or "-")[:150])].append(f"{r['query']}-{r['form']}")
print("| outcome | reason | runs | |\n|---|---|---|---|")
for (o, m), qs in sorted(reasons.items(), key=lambda kv: -len(kv[1])):
    print(f"| {o} | {m.replace('|', '/')} | {len(qs)} | {' '.join(sorted(qs)[:12])}{' …' if len(qs) > 12 else ''} |")
