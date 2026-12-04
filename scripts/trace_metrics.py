#!/usr/bin/env python3
"""Where the time and the work of each run go, from the proxy's trace (2026-11-12, Pascal Molli: "utiliser l'espace du
papier pour des lessons-learned, insight, recommandations basé sur l'analyse des traces du proxy").

The trace (serval_proxy.py --trace) has one record per request: its arrival (start) and completion (end) at the proxy,
the time it waited for the proxy's cap before being forwarded (wait_ms), its member, status, response bytes and query
text. Requests are assigned to runs and classified as in scripts/infer_strategy.py (data request, COUNT or ASK probe,
liveness probe, service description; repeated: the same query to the same member earlier in the run). For each run:

  exec        execution time (exec-times.csv: first request to last answer written); without it, first request to
              the end of the process
  requests    data requests; probes (COUNT, ASK, LIMIT 1); repeated data requests
  busy        time during which at least one request of the run is at the endpoint (queued or served), within the
              execution window; busy_share = busy / exec: the rest is time spent in the engine alone
  work        endpoint work: the sum over requests of their service time (end - start - wait); probe_work and
              repeated_work: the part of it spent on probes and on repeated requests
  wait        the sum of the waits for the proxy's cap (requests beyond 8 in flight queue there)
  after       endpoint work done after the process of the engine ended (requests abandoned by a killed engine)
  bytes       response bytes; answers: rows returned by the engine (results.csv)

Usage: trace_metrics.py runs TRACE WORKDIR... -o runs.csv
       trace_metrics.py summary RUNS.csv... [--markdown FILE] [--latex FILE]   (per engine and formulation group;
                                                                                 the LaTeX table: per engine)
       (RUNS.csv=svc,jou: only the runs of these forms in that file)
"""
import argparse
import csv
import hashlib
import json
import statistics
import sys
from bisect import bisect_right
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from infer_strategy import GROUPS, NAMES, ORDER, Query, classify, load_runs, open_trace, query_file  # noqa: E402


def union_length(intervals, lo, hi):
    """Length of the union of the intervals, clipped to [lo, hi]."""
    total, cur_s, cur_e = 0.0, None, None
    for s, e in sorted((max(s, lo), min(e, hi)) for s, e in intervals if e > lo and s < hi):
        if cur_e is None or s > cur_e:
            if cur_e is not None:
                total += cur_e - cur_s
            cur_s, cur_e = s, e
        else:
            cur_e = max(cur_e, e)
    if cur_e is not None:
        total += cur_e - cur_s
    return total


def runs_table(trace, workdirs, out):
    runs = load_runs(workdirs)
    starts = [r["start"] for r in runs]
    execs, answers, outcomes = {}, {}, {}
    for w in workdirs:
        p = Path(w) / "exec-times.csv"
        if p.exists():
            for r in csv.DictReader(open(p)):
                execs[(str(Path(w)), r["query"], r["form"], r["engine"])] = r
        for r in csv.DictReader(open(Path(w) / "results.csv")):
            k = (str(Path(w)), r["query"], r["form"], r["engine"])
            answers[k], outcomes[k] = r["answers"], r["outcome"]
    reqs = defaultdict(list)
    queries, cache = {}, {}
    for line in open_trace(trace):
        try:
            rec = json.loads(line)
        except ValueError:
            continue
        i = bisect_right(starts, rec["start"]) - 1
        if i < 0 or rec["start"] > runs[i]["end"]:
            continue
        run = runs[i]
        key = query_file(run)
        if key not in queries:
            queries[key] = Query(key.read_text())
        q = rec.get("query") or ""
        ck = (key, hashlib.blake2b(q.encode(), digest_size=8).digest())
        kind = cache.get(ck)
        if kind is None:
            kind = classify(q, queries[key])["kind"] if q else "description"
            cache[ck] = kind
        reqs[i].append((rec["start"], rec["end"], (rec.get("wait_ms") or 0) / 1000, kind,
                        hashlib.blake2b(((rec.get("member") or "") + "\n" + q).encode(), digest_size=8).digest(),
                        rec.get("bytes") or 0))
    fields = ["work", "query", "form", "engine", "outcome", "exit", "exec", "data", "probes", "repeated", "busy",
              "busy_share", "work_s", "probe_work", "repeated_work", "wait", "after", "after_requests", "bytes", "answers"]
    with open(out, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        for i, run in enumerate(runs):
            k = (run["work"], run["query"], run["form"], run["engine"])
            rs = sorted(reqs[i])
            e = execs.get(k)
            if e and e["first"] and e["exec"]:
                lo = run["start"] + float(e["first"])
                hi = lo + float(e["exec"])
            elif rs:
                lo, hi = rs[0][0], run["end"]
            else:
                lo = hi = run["start"]
            seen, work, probe_work, rep_work, rep, data, probes, wait, after, after_n, nbytes = \
                set(), 0.0, 0.0, 0.0, 0, 0, 0, 0.0, 0.0, 0, 0
            for s, en, wt, kind, h, b in rs:
                service = max(0.0, en - s - wt)
                work += service
                wait += wt
                nbytes += b
                if en > run["end"]:
                    after += min(service, en - run["end"])
                    after_n += 1
                if kind == "data":
                    data += 1
                    if h in seen:
                        rep += 1
                        rep_work += service
                    seen.add(h)
                elif kind in ("count", "ask", "ping"):
                    probes += 1
                    probe_work += service
            busy = union_length([(s, en) for s, en, *_ in rs], lo, hi)
            ex = hi - lo
            w.writerow({"work": Path(run["work"]).name, "query": run["query"], "form": run["form"],
                        "engine": run["engine"], "outcome": outcomes.get(k, ""), "exit": run["exit"],
                        "exec": round(ex, 3), "data": data, "probes": probes, "repeated": rep, "busy": round(busy, 3),
                        "busy_share": round(busy / ex, 3) if ex > 0 else "", "work_s": round(work, 3),
                        "probe_work": round(probe_work, 3), "repeated_work": round(rep_work, 3), "wait": round(wait, 3),
                        "after": round(after, 3), "after_requests": after_n, "bytes": nbytes,
                        "answers": answers.get(k, "")})
    print(f"{len(runs)} runs -> {out}", file=sys.stderr)


def read_runs(paths, exclude=()):
    """The rows of the runs.csv files, each given as PATH or PATH=FORM,FORM (only these forms), without the excluded
    engines."""
    rows = []
    for p in paths:
        p, _, forms = p.partition("=")
        keep = set(forms.split(",")) if forms else None
        rows += [r for r in csv.DictReader(open(p)) if r["engine"] not in exclude and (keep is None or r["form"] in keep)]
    return rows


def summary(paths, markdown, exclude=()):
    rows = read_runs(paths, exclude)
    by = defaultdict(list)
    for r in rows:
        engine = "comunica-paths" if r["work"].endswith("comunica-paths") else r["engine"]
        by[(engine, GROUPS.get(r["form"], r["form"]))].append(r)
    med = lambda xs: statistics.median(xs) if xs else float("nan")  # noqa: E731
    out = ["| Engine | Formulation | runs | correct | median busy share (correct) | probe share of work | repeated share "
           "of work | wait / work | median work per exec s | work after the process ended (s, runs) | bytes per answer "
           "(median, correct) |", "|" + "---|" * 11]
    for (engine, group), rs in sorted(by.items(), key=lambda kv: (ORDER.index(kv[0][0]) if kv[0][0] in ORDER else 99,
                                                                  kv[0][1])):
        ok = [r for r in rs if r["outcome"] == "correct" and float(r["exec"] or 0) > 0]
        work = sum(float(r["work_s"]) for r in rs)
        share = lambda k: f"{100 * sum(float(r[k]) for r in rs) / work:.0f}%" if work else "–"  # noqa: E731
        after = [r for r in rs if float(r["after"]) > 0]
        bpa = [int(r["bytes"]) / int(r["answers"]) for r in ok if r["answers"] and int(r["answers"]) > 0]
        out.append(f"| {NAMES.get(engine, engine)} | {group} | {len(rs)} | {len(ok)} | "
                   f"{100 * med([float(r['busy_share']) for r in ok if r['busy_share']]):.0f}% | {share('probe_work')} | "
                   f"{share('repeated_work')} | {sum(float(r['wait']) for r in rs) / work if work else 0:.2f} | "
                   f"{med([float(r['work_s']) / float(r['exec']) for r in ok]):.2f} | "
                   f"{sum(float(r['after']) for r in after):.0f} ({len(after)}) | {med(bpa):.0f} |")
    text = "\n".join(out) + "\n"
    if markdown:
        Path(markdown).write_text(text)
    print(text)


def latex(paths, path, exclude=()):
    """Per engine, over all its runs: data requests, the share of repeated requests and of the endpoint work they
    cost, the share of the work spent on probes, the waits for the proxy's cap per second of work, the median share
    of the execution time with a request at the endpoint (correct runs), the endpoint work, bytes per answer."""
    rows = read_runs(paths, exclude)
    by = defaultdict(list)
    for r in rows:
        by["comunica-paths" if r["work"].endswith("comunica-paths") else r["engine"]].append(r)
    lines = []
    for engine in sorted(by, key=lambda e: ORDER.index(e) if e in ORDER else 99):
        rs = by[engine]
        work = sum(float(r["work_s"]) for r in rs)
        data = sum(int(r["data"]) for r in rs)
        ok = [r for r in rs if r["outcome"] == "correct"]
        busy = [float(r["busy_share"]) for r in ok if r["busy_share"]]
        bpa = [int(r["bytes"]) / int(r["answers"]) for r in ok if r["answers"] and int(r["answers"]) > 0]
        pct = lambda x: f"{100 * x:.0f}\\%"  # noqa: E731
        kb = statistics.median(bpa) / 1000 if bpa else None
        lines.append(" & ".join([
            NAMES.get(engine, engine), f"{data:,}".replace(",", "{,}"),
            pct(sum(int(r["repeated"]) for r in rs) / data) if data else "--",
            pct(sum(float(r["repeated_work"]) for r in rs) / work) if work else "--",
            pct(sum(float(r["probe_work"]) for r in rs) / work) if work else "--",
            f"{sum(float(r['wait']) for r in rs) / work:.1f}" if work else "--",
            pct(statistics.median(busy)) if busy else "--",
            f"{work:,.0f}".replace(",", "{,}"),
            (f"{kb:.1f}" if kb < 10 else f"{kb:.0f}") if kb is not None else "--"]) + " \\\\")
    table = Path(path)
    head = (Path(str(table) + ".head").read_text() if Path(str(table) + ".head").exists() else "")
    if head:  # the caption and header of the table, kept next to it
        table.write_text(head + "\n".join(lines) + "\n\\bottomrule\n\\end{tabular}\n\\end{table}\n")
    else:
        table.write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("runs")
    r.add_argument("trace")
    r.add_argument("workdirs", nargs="+")
    r.add_argument("-o", required=True)
    s = sub.add_parser("summary")
    s.add_argument("paths", nargs="+")
    s.add_argument("--markdown")
    s.add_argument("--latex")
    s.add_argument("--exclude", action="append", default=[], help="leave out this engine (repeatable)")
    a = p.parse_args()
    if a.cmd == "runs":
        runs_table(a.trace, a.workdirs, a.o)
    else:
        summary(a.paths, a.markdown, set(a.exclude))
        if a.latex:
            latex(a.paths, a.latex, set(a.exclude))


if __name__ == "__main__":
    main()
