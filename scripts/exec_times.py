#!/usr/bin/env python3
"""Execution time of every run without the start-up of the engine, from the endpoint proxy logs.

The time of a run (runs/runs.csv) is measured around the engine's process: for engines started as a process per
query (Jena, RDF4J, FedX, HeFQUIN on the JVM, Comunica on Node.js), it includes the start-up of the runtime,
the loading of the engine and the planning of the query; for the servers used as clients (QLever, Virtuoso), which
are already running, it does not. The proxy logs every request with its completion time and duration, so the arrival
of the first request of a run is known. For each run, this script writes:

  wall      end - start of the run (the time of results.csv);
  first     arrival of the first request at the proxy, from the start of the run (start-up, loading, planning);
  last      completion of the last request, from the start of the run;
  answered  last modification of the answer file runs/QUERY-FORM-ENGINE.json, from the start of the run: the
            answers are completely written; what follows is the exit of the process (0.4 s for the JVM of Jena and
            HeFQUIN, 2026-11-10);
  exec      answered - first: the execution time, from the engine's first request to its last answer;
  requests  requests counted in the window of the run, as evaluate.py counts them (completion in [start, end + 1]).

A run without requests gets empty first/last/exec, a run without answer file empty answered/exec. Every count is checked against results.csv: a mismatch means that
the logs given do not match the campaign, and the directory is reported and not written.

Usage: exec_times.py LOGDIR DIR...   (writes DIR/exec-times.csv for each campaign directory DIR)
"""
import bisect
import csv
import os
import sys
from datetime import datetime, timezone


def stamp(text):
    return datetime.fromisoformat(text).replace(tzinfo=timezone.utc).timestamp()


def parse(line):
    """(completion, arrival, path) of a proxy log line, or None."""
    parts = line.split("\t")
    if len(parts) < 6:
        return None
    try:
        end = stamp(parts[0])
        return end, end - float(parts[5]) / 1000, parts[2]
    except ValueError:
        return None


def span(path):
    """Completion times of the first and last parsable lines of a log."""
    with open(path, "rb") as fh:
        first = None
        for raw in fh:
            first = parse(raw.decode(errors="replace"))
            if first:
                break
        size = fh.seek(0, os.SEEK_END)
        fh.seek(max(0, size - 65536))
        tail = fh.read().decode(errors="replace").splitlines()
    last = next((p for p in map(parse, reversed(tail)) if p), None)
    return (first[0], last[0]) if first and last else None


def main():
    logdir, dirs = sys.argv[1], sys.argv[2:]
    runs = []  # one dict per run, all directories together, sorted by start
    for d in dirs:
        for r in csv.DictReader(open(os.path.join(d, "runs", "runs.csv"))):
            runs.append(dict(dir=d, query=r["query"], form=r["form"], engine=r["engine"], s=float(r["start"]),
                             t=float(r["end"]), n=0, first=None, last=None))
    runs.sort(key=lambda r: r["s"])
    starts = [r["s"] for r in runs]
    lo, hi = runs[0]["s"], max(r["t"] for r in runs) + 1
    logs = []
    for name in sorted(os.listdir(logdir)):
        if name.endswith(".log"):
            sp = span(os.path.join(logdir, name))
            if sp and sp[0] <= hi and sp[1] >= lo:
                logs.append(name)
    print("logs overlapping the runs:", " ".join(logs), file=sys.stderr)
    for name in logs:
        with open(os.path.join(logdir, name), errors="replace") as fh:
            for line in fh:
                p = parse(line)
                if not p or "cmd=clear-cache" in p[2]:
                    continue
                end, arrival, _ = p
                i = bisect.bisect_right(starts, end) - 1
                for r in runs[max(0, i - 2): i + 1]:  # the windows [start, end + 1] of consecutive runs can overlap
                    if r["s"] <= end <= r["t"] + 1:
                        r["n"] += 1
                        r["first"] = arrival if r["first"] is None else min(r["first"], arrival)
                        r["last"] = end if r["last"] is None else max(r["last"], end)
    status = 0
    for d in dirs:
        expected = {(x["query"], x["form"], x["engine"]): int(x["requests"] or 0)
                    for x in csv.DictReader(open(os.path.join(d, "results.csv")))}
        mine = [r for r in runs if r["dir"] == d]
        bad = [r for r in mine if (r["query"], r["form"], r["engine"]) in expected
               and expected[(r["query"], r["form"], r["engine"])] != r["n"]]
        if bad:
            status = 1
            print(f"{d}: {len(bad)} of {len(mine)} runs with another request count than results.csv, e.g. "
                  + ", ".join(f"{r['query']}-{r['form']}-{r['engine']} {r['n']} vs "
                              f"{expected[(r['query'], r['form'], r['engine'])]}" for r in bad[:3]), file=sys.stderr)
            continue
        with open(os.path.join(d, "exec-times.csv"), "w", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(["query", "form", "engine", "wall", "first", "last", "answered", "exec", "requests"])
            for r in sorted(mine, key=lambda r: (r["query"], r["form"], r["engine"])):
                f = lambda x: "" if x is None else f"{x - r['s']:.3f}"
                answers = os.path.join(d, "runs", f"{r['query']}-{r['form']}-{r['engine']}.json")
                answered = os.stat(answers).st_mtime if os.path.exists(answers) else None
                w.writerow([r["query"], r["form"], r["engine"], f"{r['t'] - r['s']:.3f}", f(r["first"]), f(r["last"]),
                            f(answered), "" if r["first"] is None or answered is None else f"{answered - r['first']:.3f}",
                            r["n"]])
        print(f"{d}: {len(mine)} runs, counts match results.csv", file=sys.stderr)
    sys.exit(status)


if __name__ == "__main__":
    main()
