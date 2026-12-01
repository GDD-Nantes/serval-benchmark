#!/usr/bin/env python3
"""Audit of the runs judged wrong (2026-11-12, Pascal Molli: "ça m'inquiète les wrong answers -> pas de duplicates, de
limit, de requêtes sans order by ??").

For every run whose outcome is "wrong" in WORKDIR/results.csv, compares the engine's answers (runs/<q>-<f>-<e>.json)
with the reference that evaluate.py used (reference/<q>-<f>.flat.json and .flat-nolimit.json; else the older
reference/<q>.json and <q>-nolimit.json), and reports what could make the verdict an artefact of the check:

  rows / distinct     answers of the engine, with and without duplicates (the service variables ?__g... ignored)
  truth / nolimit     distinct answers of the reference, with and without LIMIT
  common / extra / missing
                      distinct answers shared with the reference; outside the reference without LIMIT; of the
                      reference not returned
  dup-distinct        duplicates while the query received is SELECT DISTINCT (judged wrong for that alone)
  bnode               a blank node in the answers or in the reference (labels are compared as strings)
  numeric             the difference disappears once numeric literals are compared as numbers (a formatting
                      difference, e.g. 2.50 vs 2.5); datatypes and language tags are never compared, as in evaluate.py
  features            final LIMIT, inner LIMIT, ORDER BY, DISTINCT, aggregate, OPTIONAL, negation of the query received
  kind                empty (no answer, the reference has some), subset (only missing answers), extra (answers outside
                      the reference), size (LIMIT queries: included but too few), duplicates

Usage: audit_wrong.py WORKDIR... [-o audit.csv]   (reads files only)
"""
import argparse
import csv
import json
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from evaluate import reference_file  # noqa: E402

GROUP_CONCAT = re.compile(r"GROUP_CONCAT\s*\([^;()]*;\s*SEPARATOR\s*=\s*(['\"])(.*?)\1\s*\)\s*AS\s*\?(\w+)", re.I)
MAX_BYTES = 300 * 10**6  # larger answer files are skipped (memory)
NUMERIC = re.compile(r"^[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?$")


def load(path):
    data = json.loads(Path(path).read_text())
    return data["results"]["bindings"]


def key(b, concat, loose=False):
    out = []
    for k, v in b.items():
        if k.startswith("__g"):
            continue
        value = v.get("value", "")
        sep = concat.get(k)
        if sep:
            value = sep.join(sorted(value.split(sep)))
        if loose and v.get("type") in ("literal", "typed-literal") and NUMERIC.match(value.strip()):
            value = repr(float(value))
        out.append((k, value))
    return tuple(sorted(out))


def features(text):
    limits = re.findall(r"\bLIMIT\s+\d+", text, re.I)
    final = re.search(r"\bLIMIT\s+\d+\s*(OFFSET\s+\d+\s*)?$", text.strip(), re.I) is not None
    f = []
    if final:
        f.append("LIMIT")
    if len(limits) > int(final):
        f.append("inner-LIMIT")
    for name, pat in (("ORDER", r"\bORDER\s+BY\b"), ("DISTINCT", r"\bSELECT\s+DISTINCT\b"),
                      ("aggregate", r"\b(COUNT|SUM|AVG|MIN|MAX|SAMPLE|GROUP_CONCAT)\s*\("),
                      ("OPTIONAL", r"\bOPTIONAL\b"), ("negation", r"\bMINUS\b|\bNOT\s+EXISTS\b")):
        if re.search(pat, text, re.I):
            f.append(name)
    return f


def audit(work):
    work = Path(work)
    out = []
    for r in csv.DictReader(open(work / "results.csv")):
        if r["outcome"] != "wrong":
            continue
        q, f, e = r["query"], r["form"], r["engine"]
        row = {"work": work.name, "query": q, "form": f, "engine": e}
        received = (work / "queries" / f"{q}-{f}.rq").read_text()
        concat = {var: sep for _, sep, var in GROUP_CONCAT.findall(received)}
        ref = work / "reference"
        truth, nolimit = reference_file(ref.parent, q, f), reference_file(ref.parent, q, f, nolimit=True)
        if not truth.exists():
            truth, nolimit = ref / f"{q}.json", ref / f"{q}-nolimit.json"
        run = work / "runs" / f"{q}-{f}-{e}.json"
        if run.exists() and run.stat().st_size > MAX_BYTES:
            row["kind"] = f"skipped: {run.stat().st_size // 10**6} MB of answers"
            out.append(row)
            continue
        try:
            got = load(run)
            t = load(truth)
        except Exception as ex:  # noqa: BLE001
            row["kind"] = f"unreadable: {str(ex)[:80]}"
            out.append(row)
            continue
        n = load(nolimit) if nolimit.exists() else t
        G, T, N = ({key(b, concat) for b in x} for x in (got, t, n))
        GL, TL, NL = ({key(b, concat, True) for b in x} for x in (got, t, n))
        dup = re.search(r"\bSELECT\s+DISTINCT\b", received, re.I) and len(Counter(key(b, concat) for b in got)) != len(got)
        bnode = any(v.get("type") == "bnode" for x in (got, t) for b in x for v in b.values())
        feats = features(received)
        if dup:
            kind = "duplicates"
        elif not G and T:
            kind = "empty"
        elif G - N:
            kind = "extra"
        elif G < T:
            kind = "subset"
        else:
            kind = "size" if "LIMIT" in feats else "other"
        example = sorted(G - N)[:1] or sorted(T - G)[:1]
        row.update({"rows": len(got), "distinct": len(G), "truth": len(T), "nolimit": len(N) if nolimit.exists() else "",
                    "common": len(G & T), "extra": len(G - N), "missing": len(T - G), "dup-distinct": bool(dup),
                    "bnode": bnode, "numeric": (G != T and GL == TL) or (bool(G - N) and not GL - NL),
                    "features": " ".join(feats), "kind": kind, "example": str(example)[:200]})
        out.append(row)
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("workdirs", nargs="+")
    p.add_argument("-o")
    a = p.parse_args()
    rows = [r for w in a.workdirs if (Path(w) / "results.csv").exists() for r in audit(w)]
    fields = ["work", "query", "form", "engine", "kind", "rows", "distinct", "truth", "nolimit", "common", "extra",
              "missing", "dup-distinct", "bnode", "numeric", "features", "example"]
    w = csv.DictWriter(open(a.o, "w", newline="") if a.o else sys.stdout, fieldnames=fields, extrasaction="ignore")
    w.writeheader()
    w.writerows(rows)
    print(f"{len(rows)} wrong runs; kinds: {dict(Counter(r.get('kind', '').split(':')[0] for r in rows))}; "
          f"bnode {sum(bool(r.get('bnode')) for r in rows)}, numeric-only {sum(bool(r.get('numeric')) for r in rows)}, "
          f"duplicates under DISTINCT {sum(bool(r.get('dup-distinct')) for r in rows)}", file=sys.stderr)


if __name__ == "__main__":
    main()
