#!/usr/bin/env python3
"""Why each failed run of a repetition failed (rule evaluate, after evaluate.py): one line per run that is not
correct, with the message of the engine (from runs/<query>-<form>-<engine>.err) and, for wrong answers, how they differ
from the reference answers, computed with the functions of scripts/evaluate.py, which judged the run.

Writes WORKDIR/failures.csv: query, form, engine, outcome, exit code, message, detail. Messages are cleaned of the
noise of the runtimes (JVM and Docker warnings, logger set-up, stack frames, colors, timestamps) and of local paths,
and cut at 500 characters; the log lines of a timeout or of wrong answers are kept only when they report an error.
The explorer of the results (scripts/explore.py) shows them.

Usage: python3 scripts/failures.py WORKDIR...      e.g. output/fedshop200/r1
"""
import csv
import json
import re
import sys
from pathlib import Path

import evaluate as ev  # its functions only: it reads its arguments in main()

NOISE = re.compile(r"^(WARNING: Your kernel|Picked up JAVA_TOOL_OPTIONS|SLF4J|time_ms=|with http|Starting query execution|"
                   r"Starting prepareTupleQuery|\s+at |\s*\.\.\. \d+ more|Caused by: \S+$|.*MapDBCache - Failed to persist)")
ANSI = re.compile(r"\x1b\[[0-9;]*m")
STAMP = re.compile(r"^\[?\d{4}-\d\d-\d\dT[\d:.]+Z\]?\s*|^\d\d:\d\d:\d\d\.\d+\s*")
CLASS = re.compile(r"^(?:Exception in thread \"[^\"]*\" )?((?:[\w$]+\.)*([\w$]+(?:Exception|Error))): ")
FIRST = re.compile(r"exception|error|not supported|unsupported|failed|cannot|invalid", re.I)


def clean(s):
    s = re.sub(r"/GDD/\S*|/home/\S*|/Users/\S*", "…", s)
    return s if len(s) <= 500 else s[:499] + "…"


def short_exception(line):
    """'a.b.XException: a.b.XException: message' -> 'XException: message'."""
    line = re.sub(r'^Exception in thread "[^"]*" ', "", line)
    name = None
    while True:
        m = CLASS.match(line)
        if not m:
            break
        name, line = m.group(2), line[m.end():]
    return (name + ": " + line) if name else line


def message(text):
    """The message of the engine in its standard error, or ''."""
    m = re.search(r'"exception"\s*:\s*"((?:[^"\\]|\\.)*)"', text)  # QLever's JSON error
    if m:
        return clean(json.loads('"%s"' % m.group(1)))
    lines = [STAMP.sub("", ANSI.sub("", l)).strip() for l in text.splitlines()]
    lines = [l for l in lines if l and not NOISE.match(l)]
    if not lines:
        return ""
    summary = next((i for i, l in enumerate(lines) if re.match(r"Exception 1: ", l)), None)  # HeFQUIN's summary
    k = summary if summary is not None else next((i for i, l in enumerate(lines) if FIRST.search(l)), 0)
    out = short_exception(lines[k])
    if " - " in out:  # FedX: "@ <endpoint> - a.b.XException: a.b.YException: message"
        head, rest = out.split(" - ", 1)
        out = head + " - " + short_exception(rest)
    if (out.endswith(":") or out.startswith("Attention:")) and k + 1 < len(lines):
        # HeFQUIN: "The given query is not supported by HeFQUIN:", "Attention: ... was caught when executing the query plan"
        out += " " + short_exception(lines[k + 1])
    return clean(out)


def wrong_detail(work, q, f, e):
    received = (work / "queries" / f"{q}-{f}.rq").read_text()
    concat = {var: sep for _, sep, var in ev.GROUP_CONCAT.findall(received)}
    try:
        got = ev.rows(work / "runs" / f"{q}-{f}-{e}.json", concat)
    except Exception:
        return "its answers could not be read"
    ref_file = work / "reference" / f"{q}-{f}.flat.json"
    if not ref_file.exists():
        return f"{len(got)} rows returned"
    ref = set(ev.rows(ref_file, concat))
    nolimit = work / "reference" / f"{q}-{f}.flat-nolimit.json"
    full = set(ev.rows(nolimit, concat)) if nolimit.exists() else ref
    distinct = re.match(ev.PROLOGUE + r"SELECT\s+DISTINCT\b", received, re.I) is not None
    parts = [f"{len(got)} rows returned ({len(set(got))} distinct); the reference has {len(ref)} distinct rows"]
    if distinct and len(set(got)) != len(got):
        parts.append(f"{len(got) - len(set(got))} duplicate rows under SELECT DISTINCT")
    extra, missing = len(set(got) - full), len(ref - set(got))
    if extra:
        parts.append(f"{extra} returned rows are not reference answers")
    if missing and not re.search(r"\bLIMIT\s+\d+\s*$", received.strip(), re.I):
        parts.append(f"{missing} reference rows are missing")
    return "; ".join(parts)


def why(work, q, f, e, outcome):
    """(message, detail) of a run that is not correct (scripts/rerun.py also uses it)."""
    err = work / "runs" / f"{q}-{f}-{e}.err"
    msg = message(err.read_text(errors="replace")) if err.exists() else ""
    detail = ""
    if outcome == "wrong":
        detail = wrong_detail(work, q, f, e)
    elif outcome == "timeout":
        detail = "stopped by the timeout"
    if outcome != "error" and not FIRST.search(msg):  # only log lines, no error
        msg = ""
    return msg, detail


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    for arg in sys.argv[1:]:
        work = Path(arg).resolve()
        codes = {}
        if (work / "runs" / "runs.csv").exists():
            for r in csv.DictReader(open(work / "runs" / "runs.csv")):
                codes[(r["query"], r["form"], r["engine"])] = r.get("exit") or r.get("rc") or r.get("code") or ""
        out = []
        for r in csv.DictReader(open(work / "results.csv")):
            if r["outcome"] == "correct":
                continue
            q, f, e = r["query"], r["form"], r["engine"]
            msg, detail = why(work, q, f, e, r["outcome"])
            out.append({"query": q, "form": f, "engine": e, "outcome": r["outcome"], "exit": codes.get((q, f, e), ""),
                        "message": msg, "detail": detail})
        with open(work / "failures.csv", "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=["query", "form", "engine", "outcome", "exit", "message", "detail"])
            w.writeheader()
            w.writerows(out)
        print(f"{work}: {len(out)} failed runs, {sum(1 for o in out if o['message'])} with a message", file=sys.stderr)


if __name__ == "__main__":
    main()
