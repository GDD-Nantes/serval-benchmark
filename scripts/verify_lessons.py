#!/usr/bin/env python3
"""Checks of the claims of Section "Lessons Learned from the Traces" that need the request texts (2026-11-12, Pascal
Molli: "on fait ça": verify every claim of the six lessons on the data). For the trace campaign:

  probes      per engine and federation: COUNT probes, their median service time (end - start - wait), the median
              number of triple patterns they contain, the share that carry a constant of no SERVICE clause of the query
              (a binding: probes during the execution, not only at the start), probes per run, distinct probe texts
              per run
  repeated    per engine: the data requests identical to an earlier one of the run (same member, same text), split by
              the binding mechanism of the request (unbound: the clause as it is; substitution: one binding; values: a
              block): an unbound repeat re-sends a clause that the bindings do not change, a bound repeat ships a
              binding (or block) already shipped

Usage: verify_lessons.py TRACE WORKDIR... [-- TRACE WORKDIR...]   (prints Markdown tables)
       e.g. verify_lessons.py output/fedshop200/endpoint/trace.jsonl output/fedshop200/r1 \
              -- output/largerdfbench/endpoint/trace.jsonl output/largerdfbench/r1
"""
import hashlib
import json
import re
import statistics
import sys
from bisect import bisect_right
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from infer_strategy import NAMES, ORDER, Query, classify, lexical_set, load_runs, open_trace, query_file, strip_prologue  # noqa: E402



def triples(text):
    m = re.search(r"WHERE\s*\{(.*)\}", text, re.S | re.I)
    body = m.group(1) if m else text
    body = re.sub(r'"(?:[^"\\]|\\.)*"|<[^>]*>', "x", body)
    return max(1, len(re.findall(r"\s[.;](?=\s|$)", body.strip())) + 1)


def federation(trace, workdirs, probes, repeats):
    runs = load_runs(workdirs)
    starts = [r["start"] for r in runs]
    queries, seen = {}, defaultdict(set)
    fed = "FedShop200" if "fedshop" in str(trace) else "LargeRDFBench"
    for line in open_trace(trace):
        try:
            rec = json.loads(line)
        except ValueError:
            continue
        i = bisect_right(starts, rec["start"]) - 1
        if i < 0 or rec["start"] > runs[i]["end"]:
            continue
        run = runs[i]
        engine = "comunica-paths" if run["work"].endswith("comunica-paths") else run["engine"]
        if engine not in ORDER:  # engines outside the paper
            continue
        key = query_file(run)
        if key not in queries:
            queries[key] = Query(key.read_text())
        q = rec.get("query") or ""
        if not q:
            continue
        c = classify(q, queries[key])
        service = max(0.0, rec["end"] - rec["start"] - (rec.get("wait_ms") or 0) / 1000)
        if c["kind"] == "count":
            prefixes, body = strip_prologue(q)
            bound = bool(lexical_set(body, prefixes) - queries[key].constants)
            probes[(engine, fed)].append((i, service, triples(q), bound, hashlib.blake2b(q.encode(), digest_size=8).digest()))
        elif c["kind"] == "data":
            h = hashlib.blake2b(((rec.get("member") or "") + "\n" + q).encode(), digest_size=8).digest()
            repeats[engine][(c["mechanism"], h in seen[i])] += 1
            seen[i].add(h)


def main():
    args, groups, cur = sys.argv[1:], [], []
    for a in args + ["--"]:
        if a == "--":
            if cur:
                groups.append((cur[0], cur[1:]))
            cur = []
        else:
            cur.append(a)
    probes, repeats = defaultdict(list), defaultdict(Counter)
    for trace, workdirs in groups:
        federation(trace, workdirs, probes, repeats)
    order = lambda e: ORDER.index(e) if e in ORDER else 99  # noqa: E731
    print("| Engine | Federation | COUNT probes | median service ms | median triple patterns | share with >= 3 | "
          "share bound | median per run | median distinct per run |\n|" + "---|" * 9)
    for (e, fed), ps in sorted(probes.items(), key=lambda kv: (order(kv[0][0]), kv[0][1])):
        per_run, distinct = Counter(p[0] for p in ps), defaultdict(set)
        for p in ps:
            distinct[p[0]].add(p[4])
        print(f"| {NAMES.get(e, e)} | {fed} | {len(ps)} | {1000 * statistics.median(p[1] for p in ps):.0f} | "
              f"{statistics.median(p[2] for p in ps):.0f} | {100 * sum(p[2] >= 3 for p in ps) / len(ps):.0f}% | "
              f"{100 * sum(p[3] for p in ps) / len(ps):.0f}% | {statistics.median(per_run.values()):.0f} | "
              f"{statistics.median(len(v) for v in distinct.values()):.0f} |")
    print("\n| Engine | data requests | repeated | repeated unbound | repeated substitution | repeated values |\n|" + "---|" * 6)
    for e, c in sorted(repeats.items(), key=lambda kv: order(kv[0])):
        n, rep = sum(c.values()), sum(v for (m, r), v in c.items() if r)
        share = lambda m: f"{100 * c[(m, True)] / rep:.0f}%" if rep else "--"  # noqa: E731
        print(f"| {NAMES.get(e, e)} | {n} | {rep} ({100 * rep / n:.0f}%) | {share('unbound')} | {share('substitution')} | "
              f"{share('values')} |")


if __name__ == "__main__":
    main()
