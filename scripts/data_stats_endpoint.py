#!/usr/bin/env python3
"""Statistics of the members of a federation, computed on its SERVAL endpoint (the QLever server of the federation,
queried directly, not through the proxy, so that the logs of the runs stay untouched): per member (named graph),
distinct triples, distinct subjects, predicates, and objects, classes (distinct objects of rdf:type), and owl:sameAs
triples, the columns of scripts/data_stats.py, which computes them from a dump (FedShop200). For LargeRDFBench, a
dump too large for data_stats.py, whose distinct counts are kept in memory.

QLever stores each quad once, so COUNT(*) counts distinct triples. A distinct count is asked as COUNT(*) over a
SELECT DISTINCT sub-query: QLever a96c6ce plans COUNT(DISTINCT ?x) inside GRAPH <g> as a scan of the whole index,
which exceeds the memory of the endpoint (6 GB).

Usage: python3 scripts/data_stats_endpoint.py FEDERATION OUT.csv [URL]
  URL  the backend's server (default: that of the backend that runs, QLever or Virtuoso: scripts/endpoint.py);
       Virtuoso also stores each quad once
The members are those of endpoint/graphs-FEDERATION.txt.
"""
import csv
import json
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT, federation  # noqa: E402
from endpoint import backend_url  # noqa: E402

RDF_TYPE = "<http://www.w3.org/1999/02/22-rdf-syntax-ns#type>"
SAME_AS = "<http://www.w3.org/2002/07/owl#sameAs>"
QUERIES = {
    "triples": "SELECT (COUNT(*) AS ?n) WHERE {{ GRAPH {g} {{ ?s ?p ?o }} }}",
    "subjects": "SELECT (COUNT(*) AS ?n) WHERE {{ SELECT DISTINCT ?s WHERE {{ GRAPH {g} {{ ?s ?p ?o }} }} }}",
    "predicates": "SELECT (COUNT(*) AS ?n) WHERE {{ SELECT DISTINCT ?p WHERE {{ GRAPH {g} {{ ?s ?p ?o }} }} }}",
    "objects": "SELECT (COUNT(*) AS ?n) WHERE {{ SELECT DISTINCT ?o WHERE {{ GRAPH {g} {{ ?s ?p ?o }} }} }}",
    "classes": "SELECT (COUNT(*) AS ?n) WHERE {{ SELECT DISTINCT ?c WHERE {{ GRAPH {g} {{ ?s " + RDF_TYPE + " ?c }} }} }}",
    "sameas": "SELECT (COUNT(*) AS ?n) WHERE {{ GRAPH {g} {{ ?s " + SAME_AS + " ?o }} }}",
}


def count(url, query):
    request = urllib.request.Request(url, data=urllib.parse.urlencode({"query": query}).encode(),
                                     headers={"Accept": "application/sparql-results+json"})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # localhost: no proxy
    with opener.open(request, timeout=900) as response:
        data = json.load(response)
    if "results" not in data:
        raise SystemExit(f"{query}: {data.get('exception', data)}")
    return int(data["results"]["bindings"][0]["n"]["value"])


def main():
    if len(sys.argv) not in (3, 4):
        sys.exit(__doc__)
    fed, out = sys.argv[1], Path(sys.argv[2])
    url = sys.argv[3] if len(sys.argv) == 4 else backend_url(fed)
    graphs = [g.strip() for g in (ROOT / "endpoint" / f"graphs-{fed}.txt").read_text().split() if g.strip()]
    rows = []
    for g in graphs:
        row, start = {"member": g}, time.time()
        for key, query in QUERIES.items():
            row[key] = count(url, query.format(g=f"<{g}>"))
        rows.append(row)
        print(f"{g}: {row['triples']:,} triples ({time.time() - start:.1f} s)", file=sys.stderr, flush=True)
    rows.sort(key=lambda r: r["member"])
    tmp = out.with_name(out.name + ".part")
    with open(tmp, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["member", *QUERIES])
        w.writeheader()
        w.writerows(rows)
    tmp.replace(out)
    print(f"{out}: {len(rows)} members, {sum(r['triples'] for r in rows):,} triples", file=sys.stderr)


if __name__ == "__main__":
    main()
