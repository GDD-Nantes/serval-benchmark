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

With --blank-nodes, checks instead that SERVICE as GRAPH, the query of the reference answers, has the semantics of
SERVICE (since 2026-12-04), and writes output/<fed>/truth/blank-nodes.md. The scope of a blank node is the response of
one endpoint, whereas GRAPH reads the node of the store: the two differ only if a blank node that comes through two
different responses is compared (join, FILTER, DISTINCT, GROUP BY). Sufficient condition, checked from the data, the
queries and the references:
  1. in each form of a query, at most one SERVICE clause may address a member that has blank nodes (the members of a
     variable endpoint are read from the VALUES clauses that bind it);
  2. no GRAPH reference answer holds a blank node, so that the comparison of answers by value is sound.
It also reports, for each clause on such a member, how many solutions of its body (as GRAPH on that member) bind a
blank node.
Usage: python3 scripts/check_assignment.py FEDERATION [--blank-nodes]
"""
import argparse
import json
import re
import urllib.request
from collections import defaultdict

from common import federation, path, step
from endpoint import TOKEN, backend_url, running_backend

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


# the member endpoints of the SERVAL proxy, <http://localhost:PORT/?default-graph-uri=G>
MEMBER = re.compile(r"<http://localhost:\d+/\?default-graph-uri=([^<>\s]+)>")
CLAUSE = re.compile(r"\bSERVICE\s+(?:SILENT\s+)?(<[^<>\s]*>|[?$]\w+)\s*\{", re.I)
VALUES = re.compile(r"\bVALUES\s*([?$]\w+|\((?:\s*[?$]\w+)*\s*\))\s*\{", re.I)
TERM = re.compile(r"""<[^<>\s]*>|"(?:[^"\\]|\\.)*"(?:@[\w-]+|\^\^(?:<[^<>\s]*>|[\w:.-]+))?"""
                  r"""|'(?:[^'\\]|\\.)*'(?:@[\w-]+|\^\^(?:<[^<>\s]*>|[\w:.-]+))?|[^\s()]+""")


def braces(text, start):
    """The text inside the braces that open at text[start]."""
    depth = 0
    for i in range(start, len(text)):
        depth += {"{": 1, "}": -1}.get(text[i], 0)
        if depth == 0:
            return text[start + 1:i]
    raise ValueError("unbalanced braces")


def endpoint_values(text):
    """{variable: the members its VALUES clauses may bind it to}."""
    out = defaultdict(set)
    for m in VALUES.finditer(text):
        names = re.findall(r"[?$](\w+)", m.group(1))
        data = braces(text, m.end() - 1)
        if m.group(1).startswith("("):
            rows = [TERM.findall(r) for r in re.findall(r"\(([^()]*)\)", data)]
        else:
            rows = [[t] for t in TERM.findall(data)]
        for row in rows:
            for name, t in zip(names, row):
                if MEMBER.fullmatch(t):
                    out[name].add(MEMBER.fullmatch(t).group(1))
    return out


def clauses(text):
    """[(members, body)] of the SERVICE clauses of a query: members is the set of graphs the clause may address (None
    if the query does not say: a variable endpoint without VALUES)."""
    values = endpoint_values(text)
    out = []
    for m in CLAUSE.finditer(text):
        ep = m.group(1)
        if ep.startswith("<"):
            members = {MEMBER.fullmatch(ep).group(1)} if MEMBER.fullmatch(ep) else set()
        else:
            members = values.get(ep[1:])
        out.append((members, braces(text, m.end() - 1)))
    return out


def blank_nodes(fed):
    """The check of SERVICE as GRAPH (module docstring): the lines of truth/blank-nodes.md."""
    work = path("output") / fed / "truth"
    url = backend_url(fed)
    if running_backend(fed) == "qlever":
        url += f"?timeout={federation(fed).get('reference_timeout', 600)}s&access-token={TOKEN}"
    queries = defaultdict(dict)  # q -> form -> text
    for qf in sorted((work / "queries").glob("*.rq")):
        q, form = qf.stem.rsplit("-", 1)
        queries[q][form] = qf.read_text()
    members = sorted({g for forms in queries.values() for text in forms.values() for g in MEMBER.findall(text)})

    def bindings(query):
        return json.loads(sparql(url, query), strict=False)["results"]["bindings"]
    blank = {}
    for g in members:
        test = f"GRAPH <{g}> {{ ?s ?p ?o FILTER(isBlank(?s) || isBlank(?o)) }}"
        if bindings(f"SELECT ?s WHERE {{ {test} }} LIMIT 1"):
            blank[g] = int(bindings(f"SELECT (COUNT(*) AS ?n) WHERE {{ {test} }}")[0]["n"]["value"])
        print(f"{g}: {blank.get(g, 0)} triples with a blank node", flush=True)
    lines = [f"# Blank nodes of {fed}: SERVICE as GRAPH", "",
             "The reference answers are those of the iri queries with SERVICE evaluated as GRAPH. Sufficient condition "
             "for this to be the semantics of SERVICE (`scripts/check_assignment.py --blank-nodes`): (1) in each form "
             "of a query, at most one SERVICE clause may address a member that has blank nodes; (2) no reference "
             "answer holds a blank node.", "", "## Members with blank nodes", ""]
    lines += [f"- {g}: {n:,} triples with a blank node" for g, n in blank.items()] or \
             [f"- none of the {len(members)} members that the queries address"]
    lines += ["", "## Clauses on these members", ""]
    failed, stats = [], {}
    for q, forms in queries.items():
        counts, notes = {}, []
        for form, text in forms.items():
            on_blank = [(ms, body) for ms, body in clauses(text) if ms is None or ms & set(blank)]
            counts[form] = len(on_blank) if blank else 0
            prologue = "".join(re.findall(r"^\s*(?:PREFIX|BASE)[^\n]*\n", text, re.M | re.I))
            for ms, body in on_blank:
                for g in sorted(set(blank) if ms is None else ms & set(blank)):
                    key = (g, " ".join(body.split()))
                    if key not in stats:
                        names = sorted(set(re.findall(r"[?$](\w+)", body)))
                        test = " || ".join(f"COALESCE(isBlank(?{v}), false)" for v in names) or "false"
                        r = bindings(f"{prologue}SELECT (COUNT(*) AS ?n) (SUM(IF({test}, 1, 0)) AS ?b) "
                                     f"WHERE {{ GRAPH <{g}> {{ {body} }} }}")[0]
                        stats[key] = (int(r["n"]["value"]), int(r.get("b", {"value": 0})["value"]))
                    n, b = stats[key]
                    note = f"{g}: {b:,} of {n:,} solutions of the clause bind a blank node"
                    if note not in notes:
                        notes.append(note)
        if any(counts.values()):
            if max(counts.values()) > 1:
                failed.append(q)
            lines.append(f"- {q}: " + ", ".join(f"{f} {n}" for f, n in sorted(counts.items()))
                         + " clause(s); " + "; ".join(notes))
            print(lines[-1], flush=True)
    if not any(line.startswith("- ") for line in lines[lines.index("## Clauses on these members"):]):
        lines.append(f"- none in the {len(queries)} queries")
    refs = sorted(r for r in (work / "reference").glob("*.json") if r.name.endswith((".graph.json", ".graph-nolimit.json")))
    with_blank = [r.name for r in refs if any(v.get("type") == "bnode" for b in json.loads(r.read_text(), strict=False)
                                               ["results"]["bindings"] for v in b.values())]
    lines += ["", "## Reference answers", "",
              f"- {len(refs)} GRAPH reference files, {len(with_blank)} with a blank node"
              + (f": {', '.join(with_blank)}" if with_blank else ""), "", "## Result", ""]
    if failed or with_blank:
        lines.append(f"- NOT SHOWN for: {', '.join(failed + with_blank)}")
    else:
        lines.append(f"- The condition holds for the {len(queries)} queries, in all their forms: SERVICE as GRAPH has "
                     "the semantics of SERVICE.")
    print(lines[-1], flush=True)
    return work, lines


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("federation")
    p.add_argument("--blank-nodes", action="store_true", help="check SERVICE as GRAPH (blank nodes) instead")
    a = p.parse_args()
    if a.blank_nodes:
        work, lines = blank_nodes(a.federation)
        (work / "blank-nodes.md").write_text("\n".join(lines) + "\n")
        step(f"{work / 'blank-nodes.md'}")
        return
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
