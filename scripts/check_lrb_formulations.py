#!/usr/bin/env python3
"""Check the LargeRDFBench formulations generated from the queries as written (scripts/lrb_formulations.py), and compute
their reference answers: each query with every SERVICE evaluated as GRAPH on its member.

For each query, on the backend of the federation, queried directly (scripts/endpoint.py: QLever or Virtuoso):
  1. the four forms (as-written, service-iri, gp-aware, result-aware) with SERVICE <m> as GRAPH <g> and SERVICE ?__gN as
     GRAPH ?__gN (the VALUES rows naming the member graphs): their answers must be equal as bags (the service
     variables ?__gN left out). These answers are the reference answers of the query: the answers that its source
     assignment defines, with the multiplicities of each member and each UNION;
  2. evaluating SERVICE as GRAPH is exact unless two SERVICE clauses can join on a blank node, which GRAPH allows (the
     same node in one graph) but SERVICE does not (a blank node of one answer cannot be named in another request): the
     query is flagged when two of its SERVICE clauses each have a member that holds blank nodes;
  3. the flat query (scripts/ground_truth.py: without source assignment, over the union of the graphs) as a check, compared
     as sets: it differs where the source assignment of the authors loses answers, or where several members hold the
     same answer.

Usage: python3 scripts/check_lrb_formulations.py DIR
  DIR  the output of scripts/lrb_formulations.py; receives, for the backend of largerdfbench that runs (B: qlever or
       virtuoso, queried directly), reference-B/<query>.tsv (the reference answers, without the final LIMIT of the
       query, as the inclusion checks of scripts/evaluate.py need) and check-B.md.
       QLever cannot evaluate some Value/Service forms as GRAPH ?g within the endpoint's memory (FQ8).

The answers are read as SPARQL JSON results and written as SPARQL TSV results: the TSV of Virtuoso 7.2.7 is not the
standard one (variable names and IRIs written as quoted strings, datatypes and language tags dropped), so the answers of
the two backends could not be compared from it. An answer that took the backend's time limit (600 s) is reported as not
computed: QLever then ends its JSON with an error message (invalid JSON), but Virtuoso 7.2.7 may return the answers found
so far with status 200 and no X-SQL-State header (L5, 2026-12-01).
"""
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from endpoint import backend_url, running_backend  # noqa: E402
import ground_truth  # noqa: E402

FORMS = ("as-written", "service-iri", "gp-aware", "result-aware")
MEMBER = re.compile(r"<http://localhost:\d+/\?default-graph-uri=([^<>\s]+)>")


def as_graph(text):
    return re.sub(r"\bSERVICE(\s+SILENT)?\s+", "GRAPH ", MEMBER.sub(r"<\1>", text), flags=re.I)


def no_limit(text):
    """The query without its final LIMIT: with LIMIT, the answers are an arbitrary prefix (ties, no ORDER BY)."""
    return ground_truth.LIMIT.sub("", text.rstrip())


def escape(value):
    return value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n").replace("\r", "\\r").replace("\t", "\\t")


def term(b):
    """A term of SPARQL JSON results in the syntax of SPARQL TSV results; '' when unbound."""
    if b is None:
        return ""
    if b["type"] == "uri":
        return f"<{b['value']}>"
    if b["type"] == "bnode":
        return "_:" + re.sub(r"\W", "_", b["value"])
    text = f'"{escape(b["value"])}"'
    if b.get("xml:lang"):
        return f"{text}@{b['xml:lang']}"
    return f"{text}^^<{b['datatype']}>" if b.get("datatype") else text


LIMIT_S = 600  # the backends' time limit per query (QLever -s 600s, Virtuoso MaxQueryExecutionTime = 600)


def select(url, query, timeout=900):
    """(variables, rows) of a SELECT query, each row a tuple of terms, or (None, error message)."""
    start = time.time()
    data = urllib.parse.urlencode({"query": query}).encode()
    request = urllib.request.Request(url, data=data, headers={"Accept": "application/sparql-results+json"})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(request, timeout=timeout) as response:
            body = response.read()
            state = response.headers.get("X-SQL-State")
        if state:  # Virtuoso: partial answers of a query stopped by its time limit (S1TAT), with status 200
            return None, f"partial answers (X-SQL-State {state}: stopped by the backend's time limit)"
        d = json.loads(body)
    except Exception as e:  # noqa: BLE001 - the error is reported
        text = e.read().decode("utf-8", "replace")[:300] if hasattr(e, "read") else ""
        return None, f"{type(e).__name__}: {e} {text}".strip()
    if time.time() - start >= LIMIT_S - 1:
        return None, f"time limit reached ({time.time() - start:.0f} s): the answers may be partial"
    names = d["head"]["vars"]
    return names, [tuple(term(b.get(v)) for v in names) for b in d["results"]["bindings"]]


def answers(names, rows):
    """Bag of the answers, the service variables left out."""
    keep = [i for i, v in enumerate(names) if not v.startswith("__g")]
    return Counter(tuple(r[i] for i in keep) for r in rows)


def describe(bag):
    return f"{sum(bag.values()):,} rows, {len(bag):,} distinct"


def blank_graphs(url, graphs):
    out = set()
    for g in graphs:
        h, rows = select(url, f"SELECT ?s WHERE {{ GRAPH <{g}> {{ ?s ?p ?o FILTER(isBlank(?s) || isBlank(?o)) }} }} LIMIT 1")
        if h is not None and rows:
            out.add(g)
    return out


def main():
    d = Path(sys.argv[1])
    backend = running_backend("largerdfbench")
    if backend is None:
        sys.exit("no backend of largerdfbench runs: python3 scripts/endpoint.py start largerdfbench [--backend B]")
    url = backend_url("largerdfbench")
    queries = sorted((f.stem for f in (d / "as-written").glob("*.rq")), key=lambda q: (q[0], int(q[1:])))
    graphs = sorted({g for q in queries for g in MEMBER.findall((d / "as-written" / f"{q}.rq").read_text())})
    blank = blank_graphs(url, graphs)
    (d / f"reference-{backend}").mkdir(exist_ok=True)
    lines = [f"# LargeRDFBench formulations from the queries as written: check on {backend} ({url})", "",
             f"Members with blank nodes: {', '.join(sorted(blank)) or 'none'}.", "",
             "| query | reference (GRAPH) | four forms equal as bags | blank-node joins possible | flat query, as sets |",
             "|---|---|---|---|---|"]
    for q in queries:
        t = time.time()
        results, errors = {}, {}
        for form in FORMS:
            s = time.time()
            h, rows = select(url, no_limit(as_graph((d / form / f"{q}.rq").read_text())))
            print(f"  {q} {form}: {len(rows) if h is not None else 'error'} ({time.time() - s:.0f} s)", flush=True)
            if h is None:
                errors[form] = rows
            else:
                results[form] = answers(h, rows)
                if form == "as-written":
                    (d / f"reference-{backend}" / f"{q}.tsv").write_text(
                        "\n".join(["\t".join("?" + v for v in h)] + ["\t".join(r) for r in rows]) + "\n")
        aw = (d / "as-written" / f"{q}.rq").read_text()
        # the member of each SERVICE clause as written (one per clause); conservative: alternatives count too
        clauses = re.findall(r"\bSERVICE\s+" + MEMBER.pattern, aw, flags=re.I)
        risky = sum(1 for g in clauses if g in blank) >= 2
        if "as-written" in results:
            ref = results["as-written"]
            same = all(results.get(f) == ref for f in FORMS if f in results)
            equal = "yes" if same and not errors else ("no: " + ", ".join(f for f in FORMS if f in results and results[f] != ref)
                                                       if not same else "not all computed")
            reference = describe(ref)
        else:
            equal, reference, ref = "–", "not computed: " + errors["as-written"][:120], None
        h, rows = select(url, no_limit(ground_truth.flat_query(aw)))
        if h is None:
            flat = "not computed: " + rows[:120]
        elif ref is None:
            flat = f"{len(set(answers(h, rows))):,} distinct"
        else:
            fs, rs = set(answers(h, rows)), set(ref)
            flat = "equal" if fs == rs else f"differs: {len(fs - rs):,} only in the flat query, {len(rs - fs):,} only in the reference"
        lines.append(f"| {q} | {reference} | {equal} | {'YES' if risky else 'no'} | {flat} |")
        n = 1
        for form in FORMS:
            if ref is not None and form in results and results[form] != ref:
                a, r = set(results[form]), set(ref)
                lines.append(f"|  | {form}: {describe(results[form])}; {len(a - r):,} distinct answers not in the "
                             f"reference, {len(r - a):,} missing | | | |")
                n += 1
        for form, message in errors.items():
            lines.append(f"|  | {form}: {message[:150]} | | | |")
            n += 1
        print("\n".join(lines[-n:]), f"({time.time() - t:.0f} s)", flush=True)
    (d / f"check-{backend}.md").write_text("\n".join(lines) + "\n")
    print(f"written: {d / f'check-{backend}.md'}")


if __name__ == "__main__":
    main()
