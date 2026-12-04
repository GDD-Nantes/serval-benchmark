#!/usr/bin/env python3
"""Evaluate the runs of a working directory (environment variable WORK; FED: largerdfbench or fedshop200; T: the
timeout; ENGINES: the engines evaluated) and write REPORT.md and results.csv there. Called by the Snakefile (rule
evaluate).

Outcome of a run (engine as it is, timeout T):
  correct   the answers equal those of the ground truth (scripts/ground_truth.py): the iri form of the query with
            SERVICE evaluated as GRAPH on its members (reference/<q>-<form>.graph.json; LargeRDFBench since
            2026-12-01, FedShop200 since 2026-12-04), compared as multisets (since 2026-12-04: an answer must occur
            as often as in the reference); or, where there is none, the flat version of the query the engine received
            (no SERVICE, no VALUES binding a service variable, no GRAPH), evaluated centrally over the union of the
            graphs (reference/<q>-<form>.flat.json; the campaign of 2026-11), compared as sets, since the union counts
            a triple once even when several members hold it. Duplicates are wrong under a DISTINCT of the query
            received (after its prologue). Numeric literals are compared by value ("32" and "32.0" as xsd:decimal are
            the same answer: Virtuoso rewrites the lexical form of the decimals it receives); the order of the answers
            is never compared. For a query with LIMIT, the answers must be included in the ground truth without LIMIT
            (as multisets: no answer more often than there) and number at most LIMIT, and either fill the LIMIT or be
            all the answers (ties in ORDER BY make the exact prefix engine-dependent). When the ground truth without
            LIMIT could not be computed (reference/<q>-<form>.graph-nolimit.invalid: LargeRDFBench C5), the inclusion
            is checked on the endpoint instead: in the answers of the iri query with SERVICE as GRAPH, restricted to
            the run's answers (answers_of_graph, since 2026-12-04; until then in those of the base query,
            answers_of_base, which reads the union of the graphs and can accept a row built from other members). When the query received has a LIMIT that is not its last clause, the
            answers must be included in the ground truth without any LIMIT, and not be empty when the ground truth is
            not (unless reference/<q>-<form>.empty-ok says that the LIMIT may keep only rows that contribute to no
            answer). The value of a GROUP_CONCAT aggregate with an explicit separator is compared with its parts
            sorted, since SPARQL 1.1 leaves their order undefined.
  wrong     the engine returned answers that differ from the reference
  error     non-zero exit, or no parseable result
  timeout   the engine was killed after T seconds
Requests and transferred bytes come from the endpoint proxy log (UTC timestamps), per run time window: response bytes
always, request bytes when the log has them.

Usage: WORK=... FED=... T=... ENGINES="..." python3 scripts/evaluate.py <proxy log> [<endpoint setting>]
The endpoint setting (e.g., QLever options and the proxy cap; default: `setting` of config/config.yaml) is copied into
the report.
"""
import csv
import json
import os
import re
import sys
import urllib.request
from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path

HERE = Path(__file__).resolve().parent
WORK = Path(os.environ.get("WORK", HERE)).resolve()
LOG = SETTING = None  # the proxy log and the endpoint setting, from the command line (arguments()); the module can be
# imported for its functions (scripts/failures.py)


def arguments():
    global LOG, SETTING
    if len(sys.argv) not in (2, 3):
        sys.exit(__doc__)
    LOG = Path(sys.argv[1])
    # the endpoint setting: the argument, else the description of config/config.yaml
    SETTING = sys.argv[2] if len(sys.argv) == 3 else " ".join(
        __import__("yaml").safe_load(open(HERE.parent / "config" / "config.yaml"))["setting"].split())


FED = os.environ.get("FED", "fedshop200")
TIMEOUT = float(os.environ.get("T", 120))  # the timeout of the runs, in seconds
# DATA_DESCRIPTION replaces the description of the backend, e.g., for Virtuoso
DATA = os.environ.get("DATA_DESCRIPTION") or {"fedshop200": "local QLever index of FedShop200 (43,159,410 quads in 200 graphs)",
        "largerdfbench": "local QLever index of the LargeRDFBench Interoperable Edition (DMKG 2026, "
                         "doi:10.5281/zenodo.22140177; 1,003,737,267 triples in 13 graphs as stored by "
                         "QLever, which merges numeric literals of equal value)"}[FED]
# the engines evaluated
ENGINES = os.environ.get("ENGINES", "fedx fedx-modified hefquin jena rdf4j comunica").split()
NAMES = {"jena": "Jena 6.3.0", "rdf4j": "RDF4J 6.1.0", "fedx": "FedX 6.1.0", "fedx-modified": "FeDivers-exec",
         "hefquin": "HeFQUIN 0.0.14", "hefquin-patched": "HeFQUIN 0.0.14 (patched)", "comunica-dev": "Comunica (dev.)", "comunica": "Comunica 5.5.1",
         "qlever": "QLever v0.6.0", "virtuoso": "Virtuoso 7.2.17"}


GROUP_CONCAT = re.compile(r"GROUP_CONCAT\s*\([^;()]*;\s*SEPARATOR\s*=\s*(['\"])(.*?)\1\s*\)\s*AS\s*\?(\w+)", re.I)


def canonical(var, value, concat):
    """The value of a GROUP_CONCAT aggregate (concat: {variable: separator}) with its parts sorted: SPARQL 1.1
    leaves the order of the concatenated values undefined."""
    sep = concat.get(var)
    return sep.join(sorted(value.split(sep))) if sep else value


XSD = "http://www.w3.org/2001/XMLSchema#"
NUMERIC = {XSD + t for t in ("integer", "decimal", "double", "float", "int", "long", "short", "byte", "nonNegativeInteger",
                             "positiveInteger", "negativeInteger", "nonPositiveInteger", "unsignedLong", "unsignedInt",
                             "unsignedShort", "unsignedByte")}


def number(value):
    """The canonical form of a numeric literal's value: "32", "32.0" and "3.2E1" are the same number. Virtuoso
    rewrites the lexical form of the decimals it receives ("32.0" -> "32"), and QLever stores numeric literals of
    equal value once: the lexical form of a number is not part of the answer."""
    try:
        d = Decimal(value.strip())
    except InvalidOperation:
        return value
    return "0" if d == 0 else str(d.normalize())


def row(b, concat=None):
    # ?__g… are the service variables of the Value/Service queries; a query with SELECT * also
    # projects them (LargeRDFBench C9), but the base query has no such variables
    return tuple(sorted((k, number(v["value"]) if v.get("datatype") in NUMERIC else canonical(k, v["value"], concat or {}))
                        for k, v in b.items() if not k.startswith("__g")))


def rows(path, concat=None):
    return [row(b, concat) for b in json.loads(Path(path).read_text())["results"]["bindings"]]


PROLOGUE = r"\s*((PREFIX|BASE)[^\n]*\n\s*|#[^\n]*\n\s*)*"  # before the SELECT of a query with a prologue


def outcome(q, f, e, rc, seconds):
    # 124: stopped by `timeout` (SIGTERM); 137: killed (SIGKILL) 10 s later, when the engine ignored SIGTERM
    if rc == 124 or (rc == 137 and seconds >= TIMEOUT):
        return "timeout", None
    received = (WORK / "queries" / f"{q}-{f}.rq").read_text()
    concat = {var: sep for _, sep, var in GROUP_CONCAT.findall(received)}

    def rows_(path):
        return rows(path, concat)
    try:
        got = rows_(WORK / "runs" / f"{q}-{f}-{e}.json")
    except Exception:
        return "error", None
    if rc != 0:
        return "error", len(got)
    base_file = HERE.parent / "queries" / FED / "base" / f"{q}.sparql"
    base = base_file.read_text() if base_file.exists() else received
    run = WORK / "runs" / f"{q}-{f}-{e}.json"
    limited = re.search(r"\bLIMIT\s+\d+\s*$", base.strip(), re.I) is not None
    truth = reference_file(WORK, q, f)
    inner_limit = len(re.findall(r"\bLIMIT\s+\d+", received, re.I)) > int(limited)
    # The GRAPH references keep the multiplicities of the query: answers are compared with them as multisets (since
    # 2026-12-04). The flat references count a triple once even when several members hold it: sets.
    bags = ".graph" in truth.name

    def same(a, b):
        return Counter(a) == Counter(b) if bags else set(a) == set(b)

    def within(a, b):
        return not Counter(a) - Counter(b) if bags else set(a) <= set(b)
    # DISTINCT of the query the engine received, after its prologue (PREFIX, BASE, comments: LargeRDFBench's queries as
    # written; until 2026-12-04 the prologue was not skipped when the query has a base query, so duplicates under
    # DISTINCT went undetected in them): Fedivers may keep a DISTINCT in a sub-query that also projects the service
    # variables, and then one row per combination of sources is right
    distinct = re.match(PROLOGUE + r"SELECT\s+DISTINCT\b", received, re.I) is not None
    if truth.exists() and inner_limit:
        if distinct and len(set(got)) != len(got):
            return "wrong", len(got)
        nolimit = reference_file(WORK, q, f, nolimit=True)
        full = rows_(nolimit if nolimit.exists() else truth)  # without it: inclusion in the answers with LIMIT
        # an empty answer is correct when the LIMIT may keep only rows that contribute to no answer
        # (reference/<q>-<f>.empty-ok)
        empty_ok = (WORK / "reference" / f"{q}-{f}.empty-ok").exists()
        ok = within(got, full) and (len(got) > 0 or not rows_(truth) or empty_ok)
        return ("correct" if ok else "wrong"), len(got)
    alt = WORK / "reference" / f"{q}-{f}.alt.json"
    if truth.exists() and alt.exists() and not limited:
        ok = same(got, rows_(truth)) or same(got, rows_(alt))
        return ("correct" if ok else "wrong"), len(got)
    if truth.exists():
        if distinct and len(set(got)) != len(got):
            return "wrong", len(got)
        ref = rows_(truth)
        full = reference_file(WORK, q, f, nolimit=True)
        if bags and ".graph" not in full.name:  # never a flat reference against a GRAPH one
            full = truth.with_name(f"{q}-{f}.graph-nolimit.json")
        if not limited:
            ok = same(got, ref)
        else:
            limit = int(re.search(r"\bLIMIT\s+(\d+)\s*$", base.strip(), re.I)[1])
            available = rows_(full) if full.exists() else ref
            included = within(got, available) if full.exists() else (
                answers_of_graph(q, run, got, concat) if bags else answers_of_base(base, run, got))
            ok = included and len(got) <= limit and (len(got) == limit or same(got, available))
        return ("correct" if ok else "wrong"), len(got)
    ref = rows_(WORK / "reference" / f"{q}.json")
    nolimit = WORK / "reference" / f"{q}-nolimit.json"
    distinct = re.search(r"\bSELECT\s+DISTINCT\b", base, re.I) is not None
    if distinct and len(set(got)) != len(got):
        return "wrong", len(got)
    if limited:
        ok = len(got) == len(ref) and (set(got) <= set(rows_(nolimit)) if nolimit.exists() else
                                       answers_of_base(base, run, got))
    else:
        ok = Counter(got) == Counter(ref) if not distinct else set(got) == set(ref)
    return ("correct" if ok else "wrong"), len(got)


def reference_file(work, q, f, nolimit=False):
    """The reference answers of query q in form f (scripts/ground_truth.py): reference/<q>-<f>.graph.json, the query
    with SERVICE evaluated as GRAPH (LargeRDFBench since 2026-12-01, FedShop200 since 2026-12-04), else
    reference/<q>-<f>.flat.json, its flat version (the campaign of 2026-11); -nolimit: the same without the final
    LIMIT."""
    kind = "-nolimit" if nolimit else ""
    graph = Path(work) / "reference" / f"{q}-{f}.graph{kind}.json"
    return graph if graph.exists() else Path(work) / "reference" / f"{q}-{f}.flat{kind}.json"


def term(v):
    if v["type"] == "uri":
        return f"<{v['value']}>"
    esc = {"\\": "\\\\", '"': '\\"', "\n": "\\n", "\r": "\\r", "\t": "\\t"}
    s = re.sub(r'[\\"\x00-\x1f]', lambda m: esc.get(m[0], f"\\u{ord(m[0]):04X}"), v["value"])
    if "xml:lang" in v:
        return f'"{s}"@{v["xml:lang"]}'
    return f'"{s}"^^<{v["datatype"]}>' if "datatype" in v else f'"{s}"'


def restricted(query, path):
    """The query without its final LIMIT, restricted by VALUES (at the start of its WHERE group) to the answers of the
    run in path; None if the run has no answer."""
    bindings = json.loads(Path(path).read_text())["results"]["bindings"]
    if not bindings:
        return None
    if any(v["type"] == "bnode" for b in bindings for v in b.values()):
        raise ValueError("blank nodes cannot be bound in VALUES")
    names = sorted({k for b in bindings for k in b if not k.startswith("__g")})
    distinct = {tuple(term(b[n]) if n in b else "UNDEF" for n in names) for b in bindings}
    values = (f"VALUES ({' '.join('?' + n for n in names)}) {{ "
              + " ".join("(" + " ".join(r) + ")" for r in distinct) + " }")
    body = re.sub(r"\bLIMIT\s+\d+\s*$", "", query.strip(), flags=re.I)
    group = re.search(r"\bSELECT\b[^{]*\{", body, re.I)  # the WHERE group
    return body[:group.end()] + " " + values + " " + body[group.end():]


def found_in(query, url, got, concat=None, seconds=600):
    """True if every answer of the run (got, with its multiplicity) is an answer of the query evaluated at url."""
    req = urllib.request.Request(url, data=query.encode("utf-8"), method="POST", headers={
        "Content-Type": "application/sparql-query", "Accept": "application/sparql-results+json"})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(req, timeout=seconds + 60) as resp:
        data = json.loads(resp.read(), strict=False)
    found = Counter(row(b, concat) for b in data["results"]["bindings"])
    return not Counter(got) - found


def answers_of_graph(q, path, got, concat=None):
    """True if every answer of the run (with its multiplicity) is an answer of the iri query of q with SERVICE as GRAPH
    (scripts/ground_truth.py: iri_query, as_graph), the query of the reference answers, without LIMIT and restricted
    by VALUES to the run's answers, on the backend (as the GRAPH references). Used for LIMIT queries whose reference
    without LIMIT could not be computed (LargeRDFBench C5: QLever's limit of 1 h)."""
    sys.path.insert(0, str(HERE))
    import ground_truth
    try:
        query = restricted(ground_truth.as_graph(ground_truth.iri_query(WORK, q).read_text()), path)
    except ValueError:
        return False  # blank nodes: the GRAPH references have none
    if query is None:
        return True
    url, seconds = ground_truth.graph_settings()
    return found_in(query, url, got, concat, seconds)


def answers_of_base(base, path, got):
    """True if every answer of the run (with its multiplicity) is an answer of the base query.
    The base query without LIMIT, restricted to the run's answers by VALUES, is evaluated on the
    endpoint. Used for LIMIT queries whose answers without LIMIT could not be computed, with flat references (C5 of
    LargeRDFBench until 2026-12-04: stopped by QLever's 600 s timeout)."""
    try:
        query = restricted(base, path)
    except ValueError:
        return False  # blank nodes cannot be bound in VALUES
    return query is None or found_in(query, base_url(), got)


def proxy_windows():
    entries = []
    if not LOG.exists():
        return entries
    for line in LOG.read_text(errors="replace").splitlines():
        parts = line.split("\t")
        if len(parts) < 6:
            continue
        try:
            t = datetime.fromisoformat(parts[0]).replace(tzinfo=timezone.utc).timestamp()
            # column 7 (request bytes) is logged by the SERVAL proxy only
            entries.append((t, parts[2], int(parts[3]), int(parts[4]),
                            int(parts[6]) if len(parts) > 6 else None))
        except ValueError:
            continue
    entries.sort()
    return entries


def main():
    arguments()
    runs = [r for r in csv.DictReader(open(WORK / "runs" / "runs.csv")) if r["engine"] in ENGINES]
    log = proxy_windows()
    times = [x[0] for x in log]
    results = []
    for r in runs:
        q, f, e, rc = r["query"], r["form"], r["engine"], int(r["exit"])
        s, t = float(r["start"]), float(r["end"])
        out, n = outcome(q, f, e, rc, t - s)
        reqs = [x for x in log[bisect_left(times, s):bisect_right(times, t + 1)] if "cmd=clear-cache" not in x[1]]
        results.append(dict(query=q, form=f, engine=e, outcome=out, seconds=round(t - s, 2), answers=n,
                            requests=len(reqs), mb=round(sum(x[3] for x in reqs) / 1e6, 4),
                            non200=sum(x[2] != 200 for x in reqs),
                            req_mb=round(sum(x[4] for x in reqs) / 1e6, 4)
                            if reqs and all(x[4] is not None for x in reqs) else ""))
    with open(WORK / "results.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(results[0]))
        w.writeheader()
        w.writerows(results)
    write_report(results)


def base_url():
    with open(WORK / "runs" / "members.txt") as fh:
        return fh.readline().split("?")[0]


CORRECTNESS_BASE = ("- **Correctness:** answers are compared with the base query evaluated centrally on the same endpoint. "
                    "For queries with `LIMIT`, any result of the right size that is included in the answers without `LIMIT` "
                    "is accepted, because ties in `ORDER BY` make the exact prefix engine-dependent. Numeric literals are compared "
                    "by value.")
CORRECTNESS_TRUTH = ("- **Correctness (reference answers):** the answers of a run are compared, as multisets, with those of the "
                     "iri query with every `SERVICE` evaluated as `GRAPH` on its member, evaluated centrally on the same "
                     "endpoint (`ground_truth.py`; the same for the three formulations). Where a query has no such reference, "
                     "the distinct answers are compared with those of its flat version (no `SERVICE`, no `VALUES`, no `GRAPH`), "
                     "since the union of the graphs counts a triple once even when several members hold it. Duplicates are "
                     "wrong when the query received is `SELECT DISTINCT`. For queries with `LIMIT`, the answers must be "
                     "included in the reference without `LIMIT` and either fill the `LIMIT` or be all its answers, because "
                     "ties in `ORDER BY` make the exact prefix engine-dependent. The service variables `?__g…` are ignored. "
                     "Numeric literals are compared by value (`\"32\"` and `\"32.0\"` as `xsd:decimal` are the same answer).")


def truth_check(queries):
    """Report section comparing the ground truth of each case (the flat Value/Service query) with the
    base query: equal sets of answers mean that the rewriting into a Value/Service query preserves
    the query. The source assignment itself (the VALUES clauses) is not checked: if it missed a
    source, every correct engine would differ from the ground truth on that query."""
    if not any((WORK / "reference").glob("*.flat.json")) and not any((WORK / "reference").glob("*.graph.json")):
        return []
    same, multiplicity, different, missing = 0, [], [], []
    for q in queries:
        for f in ("uoj", "jou"):
            ref = WORK / "reference"
            base_file = HERE.parent / "queries" / FED / "base" / f"{q}.sparql"
            if not base_file.exists():  # no base query: nothing to compare with
                continue
            text = base_file.read_text()
            if re.search(r"\bLIMIT\s+\d+\s*$", text.strip(), re.I):
                truth, base = reference_file(WORK, q, f, nolimit=True), ref / f"{q}-nolimit.json"
            else:
                truth, base = reference_file(WORK, q, f), ref / f"{q}.json"
            if not truth.exists() or not base.exists():
                missing.append(f"{q} {f}")
                continue
            t, b = rows(truth), rows(base)
            if set(t) != set(b):
                different.append(f"{q} {f} ({len(set(t))} distinct answers vs. {len(set(b))})")
            else:
                same += 1
                if Counter(t) != Counter(b):
                    multiplicity.append(f"{q} {f} ({len(t)} rows vs. {len(b)})")
    out = ["## Ground Truth and Base Query", "",
           "The ground truth of each query (the flat Value/Service query) is compared with the base query, both evaluated "
           "over the union of the graphs. Equal sets of answers mean that the rewriting into a Value/Service query "
           "preserves the query. The source assignment itself (the `VALUES` clauses) is not checked by the flat version: "
           "had it missed a source, every correct engine would differ from the ground truth on that query.", "",
           f"- Same distinct answers: {same} queries, of which {len(multiplicity)} with different multiplicities"
           + (": " + ", ".join(multiplicity) if multiplicity else ".")]
    if different:
        out.append("- **Different distinct answers:** " + ", ".join(different))
    if missing:
        out.append("- Not compared (ground truth or answers without `LIMIT` not computed): " + ", ".join(missing))
    return out + [""]


FORMS = (("pure", "SERVICE-IRI"), ("jou", "Join-over-Union (JoU)"), ("uoj", "Union-over-Join (UoJ)"), ("svc", "As Written"))


def query_order(q):
    """C1 < C2 < C10 < S1: the letters, then the number; identifiers starting with a digit first."""
    m = re.search(r"\d+", q)
    return re.match(r"\D*", q)[0], int(m[0]) if m else -1, q


def write_report(results):
    by = {(r["query"], r["form"], r["engine"]): r for r in results}
    queries = sorted({r["query"] for r in results}, key=query_order)
    forms = [(f, label) for f, label in FORMS if any(r["form"] == f for r in results)]
    shape = ("as " + ", ".join(label for _, label in forms) + " queries (`queries/README.md`): the Value/Service and "
             "SERVICE-IRI queries carry the exact (result-aware) source assignment of FeDivers, the queries as written "
             "the source assignment of the authors of LargeRDFBench; no `SILENT`.")
    if FED == "fedshop200":
        instances = sorted({q[-1] for q in queries})
        templates = sorted({q[:-1] for q in queries})
        which = f"{len(instances)} instances of each of {len(templates)} FedShop200 templates (q07 is missing from FeDivers)"
        title = "FedShop200"
    else:
        which = f"the {len(queries)} LargeRDFBench queries (" + ", ".join(queries) + ")"
        title = "LargeRDFBench"
    out = [f"# {title} ({WORK.name}): Engines As They Are on SERVICE Queries", "",
           "Generated by `scripts/evaluate.py` from `runs/runs.csv` and the endpoint proxy log. Do not edit by hand.", "",
           "## Setup", "",
           f"- **Queries:** {which}, {shape}",
           f"- **Endpoints:** SERVAL endpoint: {DATA}, behind the SERVAL proxy at "
           f"`{base_url()}`. Each member is addressed with `default-graph-uri`. Endpoint setting: {SETTING}.",
           "- **Engines (as they are, `engines/README.md`):** " + ", ".join(NAMES.get(e, e) for e in ENGINES) +
           f". One run per engine × query × form; timeout {TIMEOUT:.0f} s. FedX's internal query timeout (30 s by default) "
           "is raised to the same value; no other setting is changed.",
           CORRECTNESS_TRUTH if any((WORK / "reference").glob("*.flat.json")) or any((WORK / "reference").glob("*.graph.json"))
           else CORRECTNESS_BASE,
           "- **Requests and data:** taken from the proxy log within each run's time window. Engines run one at a time, so the windows do not overlap.", ""]
    out += ["## Outcomes per Engine", "",
            "| Engine | correct | wrong | error | timeout | median time of correct runs (s) |", "|---|---|---|---|---|---|"]
    for e in ENGINES:
        rs = [r for r in results if r["engine"] == e]
        if not rs:
            continue
        c = Counter(r["outcome"] for r in rs)
        times = sorted(r["seconds"] for r in rs if r["outcome"] == "correct")
        med = f"{times[len(times) // 2]:.1f}" if times else "–"
        out.append(f"| {NAMES[e]} | {c['correct']} | {c['wrong']} | {c['error']} | {c['timeout']} | {med} |")
    out += ["", f"Total runs: {len(results)} ({len(queries)} queries × {len(forms)} form{'s' * (len(forms) > 1)} × engines).", ""]
    out += truth_check(queries)
    for f, label in forms:
        out += [f"## Per Query: {label}", "",
                "Cell: outcome and time in seconds (✓ correct, ✗ wrong, E error, T timeout); the fastest correct engine is in bold.", "",
                "| Query | " + " | ".join(NAMES[e] for e in ENGINES) + " |", "|---|" + "---|" * len(ENGINES)]
        for q in queries:
            cells, best = [], None
            corr = [by[(q, f, e)] for e in ENGINES if (q, f, e) in by and by[(q, f, e)]["outcome"] == "correct"]
            if corr:
                best = min(corr, key=lambda r: r["seconds"])["engine"]
            for e in ENGINES:
                r = by.get((q, f, e))
                if r is None:
                    cells.append("")
                    continue
                sym = {"correct": "✓", "wrong": "✗", "error": "E", "timeout": "T"}[r["outcome"]]
                cell = f"{sym} {r['seconds']:.1f}"
                cells.append(f"**{cell}**" if e == best else cell)
            out.append(f"| {q} | " + " | ".join(cells) + " |")
        out.append("")
    out += ["## Dominance (correct runs only)", "",
            "Pairwise wins: the row engine is correct and strictly faster than the column engine, or correct while the column engine fails, on the same query and form.", "",
            "| wins of ↓ over → | " + " | ".join(NAMES[e] for e in ENGINES) + " |", "|---|" + "---|" * len(ENGINES)]
    keys = {(r["query"], r["form"]) for r in results}
    for a in ENGINES:
        row = []
        for b in ENGINES:
            if a == b:
                row.append("–")
                continue
            w = 0
            for k in keys:
                ra, rb = by.get((*k, a)), by.get((*k, b))
                if not ra or not rb or ra["outcome"] != "correct":
                    continue
                if rb["outcome"] != "correct" or ra["seconds"] < rb["seconds"]:
                    w += 1
            row.append(str(w))
        out.append(f"| {NAMES[a]} | " + " | ".join(row) + " |")
    vbe = [min((r for r in results if (r["query"], r["form"]) == k and r["outcome"] == "correct"),
               key=lambda r: r["seconds"], default=None) for k in sorted(keys)]
    solved = [v for v in vbe if v]
    out += ["", f"- **Virtual best engine** (per query and form): answers correctly {len(solved)} of {len(keys)} queries; "
            f"total time {sum(v['seconds'] for v in solved):.1f} s.",
            "- **Single engines:** queries answered correctly, with the total time on those queries:"]
    for e in ENGINES:
        rs = [r for r in results if r["engine"] == e and r["outcome"] == "correct"]
        out.append(f"  - {NAMES[e]}: {len(rs)} queries, {sum(r['seconds'] for r in rs):.1f} s")
    out += ["", "## Requests and Transferred Data (correct runs only)", "",
            "| Engine | median requests | max requests | median KB | max KB |", "|---|---|---|---|---|"]
    for e in ENGINES:
        rs = [r for r in results if r["engine"] == e and r["outcome"] == "correct"]
        if not rs:
            continue
        req = sorted(r["requests"] for r in rs)
        kb = sorted(r["mb"] * 1000 for r in rs)
        out.append(f"| {NAMES[e]} | {req[len(req) // 2]} | {req[-1]} | {kb[len(kb) // 2]:.0f} | {kb[-1]:.0f} |")
    out += ["", "## Error Messages (first line, per engine)", ""]
    for e in ENGINES:
        msgs = Counter()
        for r in results:
            if r["engine"] == e and r["outcome"] == "error":
                err = (WORK / "runs" / f"{r['query']}-{r['form']}-{e}.err").read_text(errors="replace")
                err = re.sub(r"\x1b\[[0-9;]*m", "", err)
                lines = [l.strip() for l in err.splitlines()
                         if re.search(r"exception|error|not supported|invalid|failed|unknown", l, re.I) and not l.strip().startswith(("at ", "SLF4J"))]
                msgs[(lines[0][:160] if lines else "(no message)")] += 1
        if msgs:
            out.append(f"- **{NAMES[e]}**")
            for m, n in msgs.most_common(4):
                out.append(f"  - {n}× {m}")
    (WORK / "REPORT.md").write_text("\n".join(out) + "\n")
    print("REPORT.md written")


if __name__ == "__main__":
    main()
