#!/usr/bin/env python3
"""Pruned result-aware queries: keep only the combinations of members that produce answers.

In the result-aware (UoJ) queries of SERVAL, the rows of a VALUES clause are combinations of members, one per service
variable. On the current workloads these rows are, but for one OPTIONAL part (LargeRDFBench C3), the full cross
product of the members of each graph pattern (2026-11-10). This script finds, for each result-aware query, the
combinations that produce at least one answer, and writes the query with the other rows removed.

The combinations are found centrally, in one query on the endpoint (the combinations query): each SERVICE ?g { P }
becomes GRAPH ?g { P }, the endpoint IRIs of the VALUES rows become the IRIs of the member graphs
(...?default-graph-uri=G -> G), every sub-query also projects the service variables it contains, the top-level
projection becomes SELECT DISTINCT over the service variables, and ORDER BY, LIMIT and OFFSET are removed, so that the
combinations of all the answers are kept (without LIMIT, a superset of those of the answers with LIMIT: no
contributing combination is pruned). A row of a VALUES table is kept when some answer binds every variable of the
table to the graphs of the row (UNDEF in a row matches anything); for the table of an OPTIONAL part, which repeats
outer service variables, this keeps the combinations where the optional part matches.

Usage:
  prune_combinations.py query FILE                 print the combinations query of a result-aware query
  prune_combinations.py run QUERIES OUT [BASE [TIMEOUT]]
                                                   for every result-aware query of QUERIES (queries/<fed>/result-aware,
                                                   or the *-uoj.rq of a working directory), evaluate its combinations query at
                                                   BASE (default http://localhost:7003/, the union of the graphs;
                                                   client timeout TIMEOUT seconds, default 600), write the pruned
                                                   query to OUT/queries/, the answers of the combinations query to
                                                   OUT/answers/, and OUT/pruning.csv (with the endpoint's error
                                                   message when the combinations query fails); resumes: the
                                                   queries already in OUT/pruning.csv are skipped

The combinations queries are evaluated centrally over all the graphs, some of them with large intermediate results: run
them on a QLever instance of the federation's index with more memory than the endpoint's 6 GB (e.g. -m 32 GB, one query
at a time), not on the endpoint of a campaign.
"""
import csv
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

ENDPOINT_IRI = re.compile(r"<[^<>]*[?&]default-graph-uri=([^<>&]+)>")
SERVICE = re.compile(r"\bSERVICE\s+(?:SILENT\s+)?(\?\w+)", re.I)
MODIFIERS = re.compile(r"\bORDER\s+BY\b(?:\s*(?:ASC|DESC)\s*\([^()]*(?:\([^()]*\)[^()]*)*\)|\s*\?\w+|\s*\([^()]*\))+"
                       r"|\bLIMIT\s+\d+|\bOFFSET\s+\d+", re.I)
TERM = re.compile(r"<[^<>]*>|UNDEF")


def blank(text):
    """The text with IRIs, string literals and comments replaced by spaces of the same length (for brace matching)."""
    out = re.sub(r'"""[\s\S]*?"""|\'\'\'[\s\S]*?\'\'\'|"(?:[^"\\\n]|\\.)*"|\'(?:[^\'\\\n]|\\.)*\'|<[^<>\s]*>|#[^\n]*',
                 lambda m: " " * len(m.group()), text)
    assert len(out) == len(text)
    return out


def group_end(blanked, open_at):
    depth = 0
    for i in range(open_at, len(blanked)):
        depth += {"{": 1, "}": -1}.get(blanked[i], 0)
        if depth == 0:
            return i
    raise ValueError("unbalanced braces")


def split_prologue(text):
    lines = text.splitlines(keepends=True)
    i = 0
    while i < len(lines) and (not lines[i].strip() or re.match(r"\s*(PREFIX|BASE)\b", lines[i], re.I)):
        i += 1
    return "".join(lines[:i]), "".join(lines[i:])


def values_tables(text):
    """[(start, end, variables, rows)] of every VALUES clause; start/end delimit its block { ... }."""
    b = blank(text)
    out = []
    for m in re.finditer(r"\bVALUES\s*(\(([^)]*)\)|(\?\w+))\s*\{", b, re.I):
        variables = re.findall(r"\?\w+", m.group(2) if m.group(2) is not None else m.group(3))
        start = m.end() - 1
        end = group_end(b, start)
        body = text[start + 1:end]
        if m.group(3):
            rows = [(t,) for t in TERM.findall(body)]
        else:
            rows = [tuple(TERM.findall(r)) for r in re.findall(r"\(([^()]*)\)", body)]
        out.append((start, end, variables, rows))
    return out


def combinations_query(text):
    prologue, body = split_prologue(text)
    service_vars = sorted(set(SERVICE.findall(body)), key=body.index)
    body = SERVICE.sub(lambda m: f"GRAPH {m.group(1)}", body)
    body = ENDPOINT_IRI.sub(lambda m: f"<{urllib.parse.unquote(m.group(1))}>", body)
    # solution modifiers, outside IRIs and strings
    b = blank(body)
    cuts = [(m.start(), m.end()) for m in MODIFIERS.finditer(b)]
    for s, e in reversed(cuts):
        body = body[:s] + " " * (e - s) + body[e:]
    # projections: every SELECT also projects the service variables of its WHERE group; the top one only them
    b = blank(body)
    selects = list(re.finditer(r"\bSELECT\s+((?:DISTINCT|REDUCED)\s+)?([\s\S]*?)\bWHERE\s*\{", b, re.I))
    for k, m in reversed(list(enumerate(selects))):
        open_at = m.end() - 1
        inner = body[open_at:group_end(b, open_at) + 1]
        wanted = [v for v in service_vars if re.search(re.escape(v) + r"\b", inner)]
        if k == 0:
            projection = "SELECT DISTINCT " + " ".join(service_vars) + " WHERE {"
        else:
            current = body[m.start(2):m.end(2)]
            if current.strip() == "*":
                continue
            missing = [v for v in wanted if not re.search(re.escape(v) + r"\b", current)]
            projection = body[m.start():m.end(2)].rstrip() + "".join(" " + v for v in missing) + " WHERE {"
        body = body[:m.start()] + projection + body[m.end():]
    return prologue + body, service_vars


def post(base, query, timeout=600):
    data = urllib.parse.urlencode({"query": query}).encode()
    request = urllib.request.Request(base, data=data, headers={"Accept": "application/sparql-results+json",
                                                               "Content-Type": "application/x-www-form-urlencoded"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            state = response.headers.get("X-SQL-State")
            if state:  # Virtuoso: partial answers of a query stopped by a limit (S1TAT), not an answer to prune with
                raise RuntimeError(f"partial result (X-SQL-State {state})")
            return json.load(response)
    except urllib.error.HTTPError as e:  # keep the endpoint's message (QLever: JSON with "exception")
        body = e.read().decode(errors="replace")
        try:
            body = json.loads(body).get("exception", body)
        except ValueError:
            pass
        raise RuntimeError(f"HTTP {e.code}: {' '.join(body.split())}") from None


def graph_of(term):
    m = ENDPOINT_IRI.fullmatch(term)
    return urllib.parse.unquote(m.group(1)) if m else term.strip("<>")


def prune(text, answers):
    """The query with the rows of its VALUES tables that no answer matches removed, and per-table counts."""
    combos = [{v: b["value"] for v, b in row.items()} for row in answers]
    counts, pieces, last = [], [], 0
    for start, end, variables, rows in values_tables(text):
        names = [v[1:] for v in variables]
        kept = [r for r in rows if any(all(t == "UNDEF" or a.get(n) == graph_of(t) for n, t in zip(names, r))
                                        for a in combos)]
        counts.append((len(rows), len(kept)))
        if len(variables) == 1 and not text[:start].rstrip().endswith(")"):
            block = "{ " + " ".join(r[0] for r in kept) + " }"
        else:
            block = "{\n" + "".join("    ( " + " ".join(r) + " )\n" for r in kept) + "  }"
        pieces.append(text[last:start] + block)
        last = end + 1
    pieces.append(text[last:])
    return "".join(pieces), counts


def run(queries, out, base, timeout=600):
    os.makedirs(os.path.join(out, "queries"), exist_ok=True)
    os.makedirs(os.path.join(out, "answers"), exist_ok=True)
    path = os.path.join(out, "pruning.csv")
    report = list(csv.DictReader(open(path))) if os.path.exists(path) else []
    done = {r["query"] for r in report}
    names = sorted(f for f in os.listdir(queries) if f.endswith("-uoj.rq")) or \
        sorted(f for f in os.listdir(queries) if f.endswith(".rq"))
    for name in names:
        ident = name[:-len("-uoj.rq")] if name.endswith("-uoj.rq") else name[:-len(".rq")]
        if ident in done:
            continue
        text = open(os.path.join(queries, name)).read()
        query, service_vars = combinations_query(text)
        started = time.time()
        try:
            answers = post(base, query, timeout)["results"]["bindings"]
            error = ""
        except Exception as e:  # noqa: BLE001 - reported, the query is left as it is
            answers, error = None, str(e)[:300]
        seconds = round(time.time() - started, 2)
        if answers is None:
            report.append(dict(query=ident, service_vars=len(service_vars), tables="", rows_before="",
                               rows_after="", combinations=error, seconds=seconds))
            print(f"{name}: ERROR {error}", file=sys.stderr, flush=True)
            write(path, report)
            continue
        pruned, counts = prune(text, answers)
        open(os.path.join(out, "queries", name), "w").write(pruned)
        json.dump(answers, open(os.path.join(out, "answers", ident + ".json"), "w"))
        report.append(dict(query=ident, service_vars=len(service_vars), tables=len(counts),
                           rows_before=sum(b for b, _ in counts), rows_after=sum(a for _, a in counts),
                           combinations=len(answers), seconds=seconds))
        print(f"{name}: rows {sum(b for b, _ in counts)} -> {sum(a for _, a in counts)} ({seconds} s)", file=sys.stderr,
              flush=True)
        write(path, report)


def write(path, report):
    """pruning.csv, rewritten after each query (atomic rename)."""
    with open(path + ".tmp", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["query", "service_vars", "tables", "rows_before", "rows_after",
                                           "combinations", "seconds"])
        w.writeheader()
        w.writerows(report)
    os.replace(path + ".tmp", path)


def main():
    if len(sys.argv) >= 3 and sys.argv[1] == "query":
        print(combinations_query(open(sys.argv[2]).read())[0])
    elif len(sys.argv) >= 4 and sys.argv[1] == "run":
        run(sys.argv[2], sys.argv[3], sys.argv[4] if len(sys.argv) > 4 else "http://localhost:7003/",
            float(sys.argv[5]) if len(sys.argv) > 5 else 600)
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
