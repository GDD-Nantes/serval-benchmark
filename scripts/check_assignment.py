#!/usr/bin/env python3
"""Compare the source assignment of the queries with their flat version (rule check_assignment).

The flat version of a query, without SERVICE, over the union of the members (scripts/ground_truth.py), has the answers
of an exact source assignment. This script evaluates each query with its SERVICE clauses replaced by GRAPH clauses on
the same members, which has exactly the answers of those SERVICE clauses (no federation has a blank node that two
clauses join on), and compares them with the flat version as sets (without LIMIT when the query has one, since ties
make the prefix arbitrary): a member missing from the assignment loses answers, an OPTIONAL or a FILTER inside SERVICE
can add some. Since 2026-12-01 (LargeRDFBench) and 2026-12-04 (FedShop200), the reference answers are those of the
queries as GRAPH (scripts/ground_truth.py), and this script reports how they differ from the flat version. Two forms carry the assignment with
constant endpoints and are checked:
  svc   LargeRDFBench as written: the assignment of its authors;
  pure  the SERVICE-IRI queries: the exact assignment of FeDivers, the same as the GP-aware queries they are unfolded
        from (the result-aware queries describe the same assignment as the GP-aware ones on these workloads).
The queries are sent to the backend directly (QLever or Virtuoso, not through the proxy). Run it with the federation's endpoint started, and not
while engines run.

Writes output/<fed>/truth/reference/<q>-<form>.graph-check.json (the answers as GRAPH, without LIMIT; a name that
evaluate.py does not read: until 2026-12-04 they were written as <q>-<form>.graph.json, the name of the GRAPH
references with LIMIT of scripts/ground_truth.py) and output/<fed>/truth/assignment.md.
Usage: python3 scripts/check_assignment.py FEDERATION
"""
import argparse
import json
import re
import urllib.request

from common import federation, path, step
from endpoint import backend_url

SERVICE = re.compile(r"SERVICE\s+<http://localhost:\d+/\?default-graph-uri=([^>]+)>", re.I)
LIMIT = re.compile(r"\bLIMIT\s+\d+(?=(?:\s*\})*\s*$)", re.IGNORECASE)


def sparql(url, query):
    req = urllib.request.Request(url, data=query.encode("utf-8"), method="POST", headers={
        "Content-Type": "application/sparql-query", "Accept": "application/sparql-results+json"})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(req, timeout=660) as resp:
        return resp.read()


def answers(data):
    return {tuple(sorted((k, v["type"], v["value"]) for k, v in r.items() if not k.startswith("__g")))
            for r in json.loads(data, strict=False)["results"]["bindings"]}  # DrugBank has control characters


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("federation")
    a = p.parse_args()
    url = backend_url(a.federation)
    work = path("output") / a.federation / "truth"
    lines = [f"# Source assignment of {a.federation}: SERVICE as GRAPH against the flat version", ""]
    for form, label in (("svc", "as written"), ("pure", "SERVICE-IRI")):
        files = sorted((work / "queries").glob(f"*-{form}.rq"))
        if not files:
            continue
        lines += [f"## {label} ({len(files)} queries)", ""]
        for qf in files:
            q = qf.stem[:-len(form) - 1]
            graph = SERVICE.sub(lambda m: f"GRAPH <{m.group(1)}>", qf.read_text())
            limited = LIMIT.search(graph.strip()) is not None
            truth = work / "reference" / f"{q}-{form}.flat{'-nolimit' if limited else ''}.json"
            try:
                data = sparql(url, LIMIT.sub("", graph.rstrip()) if limited else graph)
                (work / "reference" / f"{q}-{form}.graph-check.json").write_bytes(data)
                got = answers(data)
                ref = answers(truth.read_bytes())
            except Exception as error:  # noqa: BLE001 - timeout, rejected query, no reference without LIMIT
                lines.append(f"- {q}: not compared ({str(error)[:120]})")
                continue
            verdict = "same answers" if got == ref else f"DIFFERENT: {len(ref - got)} missing, {len(got - ref)} extra"
            lines.append(f"- {q}: {verdict} ({len(got)} distinct answers as GRAPH, {len(ref)} in the flat version"
                         f"{', without LIMIT' if limited else ''})")
            print(lines[-1], flush=True)
        lines.append("")
    (work / "assignment.md").write_text("\n".join(lines))
    step(f"{work / 'assignment.md'}")


if __name__ == "__main__":
    main()
