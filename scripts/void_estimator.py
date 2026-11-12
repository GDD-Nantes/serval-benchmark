#!/usr/bin/env python3
"""Cardinality estimates of SERVICE clauses from the VoID descriptions of the members (2026-11-10).

The estimator follows the VoID-based cost model of SPLENDID (Görlitz and Staab, COLD 2011) and the System R
join formula (Selinger et al., SIGMOD 1979), refined with class-specific property partitions:

  Statistics of a member (VoID, W3C Interest Group Note of 2011-03-03, Sect. 4.5-4.6): void:triples,
  void:distinctSubjects, void:distinctObjects of the dataset; a void:propertyPartition per property p (triples T(p),
  distinct subjects DS(p), distinct objects DO(p): "the partition is itself a dataset", described "with VoID's usual
  statistical features"); a void:classPartition per class C (void:entities E(C)). All are computed by `stats` and
  exported as VoID (Turtle) by `void`. Extension, not in the note's examples (a class partition being a dataset,
  it can have property partitions): the property partitions of each class partition (T(C,p), DS(C,p), DO(C,p)),
  exported with `void --nested` only. Measured on SERVAL (2026-11-10): FedShop200 VoID 613 MB with them, 20 MB without
  (189,442 class partitions, 3.19 M nested property partitions); the estimates are identical on FedShop200's 2,714
  block-member pairs and differ on 3 of LargeRDFBench's 77 (one better, two slightly worse).

  Triple pattern t on a member (SPLENDID):
    ?s p ?o -> T(p); s p ?o -> T(p)/DS(p); ?s p o -> T(p)/DO(p); s p o -> T(p)/(DS(p)DO(p)) (at most 1);
    ?s rdf:type C -> E(C); a variable predicate uses the statistics of the whole dataset;
    a property or class absent from the member -> 0 (exact).
  Typed star (refinement, a class-level version of the characteristic sets of Neumann and Moerkotte, ICDE 2011,
  used for federations by Odyssey, ISWC 2017): the patterns { ?s rdf:type C . ?s p1 o1 . ... ?s pk ok } of one
  subject variable with a class C give E(C) * prod_i T(C,p_i)/E(C) (divided by DO(C,p_i) when o_i is a constant):
  the correlation of a class with its properties is kept, the independence of the properties is assumed.
  Joins (System R, independence and containment of value sets): |R join S| = |R| |S| / prod_x max(V_R(x), V_S(x))
    over the shared variables x, where V(x) is the number of distinct values of x (DS or DO of the pattern that
    binds it, bounded by the cardinality); the patterns of a BGP are joined greedily, smallest first, connected
    before cartesian products.
  FILTER (System R defaults, no statistics on values): = with a constant 1/V(x) (1/10 if V unknown), != 1 - 1/V(x),
    <, <=, >, >= 1/3, REGEX/CONTAINS/STRSTARTS/STRENDS 1/10, other conditions 1/3; && multiplies, || is
    1 - prod(1 - s), ! is 1 - s. OPTIONAL: max(|L|, |L join R|). UNION: sum. VALUES: its rows. LIMIT n: at most n.
  A SERVICE clause with several members: the sum of its estimates on each member.

Usage:
  void_estimator.py stats BASE GRAPHS OUT.json [--no-classes]   statistics of every member graph (GRAPHS: one graph
                                                                IRI per line), from the endpoint BASE (union of the
                                                                graphs, GRAPH queries)
  void_estimator.py void STATS.json OUT.ttl [--nested]          the statistics as VoID descriptions (Turtle); with --nested,
                                                                also the property partitions of the class partitions
  void_estimator.py blocks QUERY.rq                             the SERVICE blocks of a GP-aware query and their members
  void_estimator.py evaluate STATS.json QUERIES OUT.csv BASE    for every block of every *-jou.rq and every member:
                                                                VoID estimate, exact count (COUNT at the member, as
                                                                the probes of HeFQUIN) and the time of that count
"""
import csv
import json
import math
import re
import sys
import urllib.parse
import urllib.error
import urllib.request

from rdflib import BNode, URIRef, Literal, Variable
from rdflib.plugins.sparql import prepareQuery
from rdflib.plugins.sparql.parserutils import CompValue

RDF_TYPE = URIRef("http://www.w3.org/1999/02/22-rdf-syntax-ns#type")
EQ_DEFAULT, RANGE, MATCH, OTHER = 1 / 10, 1 / 3, 1 / 10, 1 / 3


# ---------------------------------------------------------------- statistics
class Member:
    """VoID statistics of one member graph."""

    def __init__(self, d):
        self.graph = d["graph"]
        self.triples, self.ds, self.do = d["triples"], d["distinctSubjects"], d["distinctObjects"]
        self.properties = d["properties"]          # p -> {triples, distinctSubjects, distinctObjects}
        self.classes = d.get("classes", {})       # C -> {entities, properties: p -> {...}}
        # typed stars need class-specific property partitions (nested in the class partitions); a description
        # with class partitions only (the examples of the VoID note) uses void:entities for rdf:type alone
        self.nested = any(c.get("properties") for c in self.classes.values())

    def prop(self, p):
        return self.properties.get(str(p))


# ---------------------------------------------------------------- estimates
def is_var(x):
    """Variables and blank nodes of a pattern (a blank node in a BGP is a variable)."""
    return isinstance(x, (Variable, BNode))


class Est:
    """An estimated relation: cardinality and distinct values per variable."""

    def __init__(self, card, distinct=None):
        self.card = max(card, 0.0)
        self.v = {x: max(min(n, self.card), 0.0) for x, n in (distinct or {}).items()}

    def bound(self):
        for x in self.v:
            self.v[x] = min(self.v[x], self.card)
        return self


def join(r, s):
    shared = set(r.v) & set(s.v)
    card = r.card * s.card
    for x in shared:
        denominator = max(r.v[x], s.v[x], 1.0)
        card /= denominator
    v = {**r.v, **s.v}
    for x in shared:
        v[x] = min(r.v[x], s.v[x])
    return Est(card, v).bound()


def triple_estimate(t, m):
    s, p, o = t
    if is_var(p):
        T, DS, DO = m.triples, m.ds, m.do
        v = {p: len(m.properties)}
    else:
        if p == RDF_TYPE and not is_var(o):
            c = m.classes.get(str(o))
            n = c["entities"] if c else 0
            return Est(n, {s: n} if is_var(s) else {})
        stats = m.prop(p)
        if not stats:
            return Est(0)
        T, DS, DO = stats["triples"], stats["distinctSubjects"], stats["distinctObjects"]
        v = {}
    sv, ov = is_var(s), is_var(o)
    if sv and ov:
        card = T if s != o else T / max(DS, DO, 1)
        v.update({s: DS, o: DO})
    elif sv:
        card = T / max(DO, 1)
        v[s] = DS
    elif ov:
        card = T / max(DS, 1)
        v[o] = DO
    else:
        card = min(1.0, T / max(DS * DO, 1))
    return Est(card, v).bound()


def typed_star(subject, cls, patterns, m):
    """E(C) * prod T(C,p)/E(C) over the star's other patterns (class-specific partitions)."""
    c = m.classes.get(str(cls))
    if not c or not c["entities"]:
        return Est(0)
    n = c["entities"]
    est = Est(n, {subject: n})
    for (s, p, o) in patterns:
        if p == RDF_TYPE and not is_var(o):
            if o == cls:
                continue
            other = m.classes.get(str(o))      # another class: independence over the subjects of the dataset
            est.card *= min(1.0, (other["entities"] if other else 0) / max(m.ds, 1))
            continue
        if is_var(p):
            est = join(est, triple_estimate((s, p, o), m))
            continue
        stats = c["properties"].get(str(p))
        if not stats:
            return Est(0)
        per_entity = stats["triples"] / n
        if is_var(o):
            est.card *= per_entity
            est.v[o] = min(est.v.get(o, math.inf), stats["distinctObjects"])
        else:
            est.card *= per_entity / max(stats["distinctObjects"], 1)
    est.v[subject] = min(est.v[subject], est.card)
    return est.bound()


def bgp_estimate(triples, m):
    """Typed stars first, then the other patterns, joined greedily (smallest first, connected first)."""
    parts, used = [], set()
    by_subject = {}
    for t in triples:
        by_subject.setdefault(t[0], []).append(t)
    if m.nested:
        for s, ts in by_subject.items():
            if not is_var(s):
                continue
            classes = [t[2] for t in ts if t[1] == RDF_TYPE and not is_var(t[2])
                       and str(t[2]) in m.classes]
            if classes:
                cls = min(classes, key=lambda c: m.classes[str(c)]["entities"])
                star = [t for t in ts if not is_var(t[1])]
                parts.append(typed_star(s, cls, star, m))
                used.update(star)
    parts += [triple_estimate(t, m) for t in triples if t not in used]
    if not parts:
        return Est(1)
    if any(p.card == 0 for p in parts):
        return Est(0)
    current = min(parts, key=lambda e: e.card)
    rest = [p for p in parts if p is not current]
    while rest:
        connected = [p for p in rest if set(p.v) & set(current.v)]
        nxt = min(connected or rest, key=lambda e: e.card)
        rest.remove(nxt)
        current = join(current, nxt)
    return current


def filter_selectivity(expr, est):
    name = getattr(expr, "name", "")
    if name == "ConditionalAndExpression":
        s = filter_selectivity(expr.expr, est)
        for other in expr.other:
            s *= filter_selectivity(other, est)
        return s
    if name == "ConditionalOrExpression":
        keep = 1 - filter_selectivity(expr.expr, est)
        for other in expr.other:
            keep *= 1 - filter_selectivity(other, est)
        return 1 - keep
    if name == "UnaryNot":
        return 1 - filter_selectivity(expr.expr, est)
    if name == "RelationalExpression":
        op = expr.op
        variables = [x for x in (expr.expr, expr.other) if isinstance(x, Variable)]
        constants = [x for x in (expr.expr, expr.other) if isinstance(x, (URIRef, Literal))]
        if op in ("=", "!="):
            v = est.v.get(variables[0]) if variables and constants else None
            eq = 1 / v if v else EQ_DEFAULT
            return eq if op == "=" else 1 - eq
        if op in ("<", "<=", ">", ">="):
            return RANGE
        return OTHER
    if name in ("Builtin_REGEX", "Builtin_CONTAINS", "Builtin_STRSTARTS", "Builtin_STRENDS"):
        return MATCH
    return OTHER


def estimate(node, m):
    """Estimate of an rdflib algebra node on member m."""
    name = getattr(node, "name", None)
    if name == "BGP":
        return bgp_estimate([tuple(t) for t in node.triples], m)
    if name == "Join":
        return join(estimate(node.p1, m), estimate(node.p2, m))
    if name == "LeftJoin":
        left = estimate(node.p1, m)
        right = estimate(node.p2, m)
        both = join(left, right)
        if node.expr is not None and getattr(node.expr, "name", "") != "TrueFilter":
            both.card *= filter_selectivity(node.expr, both)
        return both if both.card > left.card else Est(left.card, {**right.v, **left.v}).bound()
    if name == "Union":
        a, b = estimate(node.p1, m), estimate(node.p2, m)
        return Est(a.card + b.card, {x: a.v.get(x, 0) + b.v.get(x, 0) for x in set(a.v) | set(b.v)})
    if name == "Filter":
        inner = estimate(node.p, m)
        inner.card *= filter_selectivity(node.expr, inner)
        return inner.bound()
    if name == "Slice":
        inner = estimate(node.p, m)
        if node.length is not None:
            inner.card = min(inner.card, node.length)
        return inner.bound()
    if name == "values":
        rows = node.res
        return Est(len(rows), {x: len({r.get(x) for r in rows}) for r in rows[:1] for x in r})
    if name in ("Project", "Distinct", "Reduced", "OrderBy", "ToMultiSet", "Extend", "Group", "AggregateJoin",
                "SelectQuery", "Graph"):
        return estimate(node.p, m)
    raise ValueError(f"unsupported algebra node {name}")


def parse_pattern(body, prologue=""):
    """The algebra of the graph pattern `body` (the text of a SERVICE clause, braces included)."""
    query = prepareQuery(prologue + "\nSELECT * WHERE " + body)
    return query.algebra


# ---------------------------------------------------------------- queries
def blank(text):
    return re.sub(r'"(?:[^"\\\n]|\\.)*"|<[^<>\s]*>|#[^\n]*', lambda m: " " * len(m.group()), text)


def group_end(b, i):
    depth = 0
    for j in range(i, len(b)):
        depth += {"{": 1, "}": -1}.get(b[j], 0)
        if depth == 0:
            return j
    raise ValueError("unbalanced braces")


def blocks(text):
    """[(service variable, members, body)] of a GP-aware query: each VALUES ?g { ... } SERVICE ?g { body }."""
    prologue = "\n".join(l for l in text.splitlines() if re.match(r"\s*(PREFIX|BASE)\b", l, re.I))
    b = blank(text)
    members = {}
    for m in re.finditer(r"\bVALUES\s+(\?\w+)\s*\{", b, re.I):
        end = group_end(b, m.end() - 1)
        members[m.group(1)] = re.findall(r"<[^<>]*>", text[m.end():end])
    out = []
    for m in re.finditer(r"\bSERVICE\s+(?:SILENT\s+)?(\?\w+)\s*\{", b, re.I):
        start = m.end() - 1
        end = group_end(b, start)
        out.append((m.group(1), [x.strip("<>") for x in members.get(m.group(1), [])], text[start:end + 1]))
    return prologue, out


GRAPH_OF = re.compile(r"[?&]default-graph-uri=([^&]+)")


def graph_of(endpoint):
    m = GRAPH_OF.search(endpoint)
    return urllib.parse.unquote(m.group(1)) if m else endpoint


# ---------------------------------------------------------------- endpoint
def select(base, query, timeout=120):
    """Solutions of a SELECT query at an endpoint; its URL parameters (default-graph-uri) go into the form body."""
    url, _, params = base.partition("?")
    form = urllib.parse.parse_qsl(params) + [("query", query)]
    request = urllib.request.Request(url, data=urllib.parse.urlencode(form).encode(),
                                     headers={"Accept": "application/sparql-results+json"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.load(response)["results"]["bindings"]


def stats(base, graphs_file, out, classes=True, timeout=3600):
    graphs = [l.strip() for l in open(graphs_file) if l.strip()]
    result = {g: {"graph": g, "triples": 0, "distinctSubjects": 0, "distinctObjects": 0, "properties": {},
                  "classes": {}} for g in graphs}
    num = lambda b, k: int(b[k]["value"])

    def grouped(pattern, keys, aggregates):
        """Rows of an aggregate over every graph: one query GROUP BY ?g, or, if it fails (the memory of the
        endpoint on a large federation), one query per graph."""
        try:
            return select(base, f"SELECT ?g {' '.join(keys)} {aggregates} WHERE {{ GRAPH ?g {{ {pattern} }} }} "
                                f"GROUP BY ?g {' '.join(keys)}", timeout=timeout)
        except Exception as e:  # noqa: BLE001
            print(f"one query per graph ({str(e)[:120]})", file=sys.stderr)
            rows = []
            for g in graphs:
                for row in select(base, f"SELECT {' '.join(keys)} {aggregates} WHERE {{ GRAPH <{g}> {{ {pattern} }} }}"
                                        + (f" GROUP BY {' '.join(keys)}" if keys else ""), timeout=timeout):
                    row["g"] = {"value": g}
                    rows.append(row)
            return rows

    spo = "(COUNT(*) AS ?t) (COUNT(DISTINCT ?s) AS ?ds) (COUNT(DISTINCT ?o) AS ?do)"
    for row in grouped("?s ?p ?o", [], spo):
        g = row["g"]["value"]
        if g in result:
            result[g].update(triples=num(row, "t"), distinctSubjects=num(row, "ds"), distinctObjects=num(row, "do"))
    for row in grouped("?s ?p ?o", ["?p"], spo):
        g = row["g"]["value"]
        if g in result:
            result[g]["properties"][row["p"]["value"]] = {"triples": num(row, "t"), "distinctSubjects": num(row, "ds"),
                                                         "distinctObjects": num(row, "do")}
    if classes:
        for row in grouped(f"?s <{RDF_TYPE}> ?c", ["?c"], "(COUNT(DISTINCT ?s) AS ?n)"):
            g = row["g"]["value"]
            if g in result:
                result[g]["classes"][row["c"]["value"]] = {"entities": num(row, "n"), "properties": {}}
        for g in graphs:   # one graph at a time: the join of types and triples can be large
            q = (f"SELECT ?c ?p (COUNT(*) AS ?t) (COUNT(DISTINCT ?s) AS ?ds) (COUNT(DISTINCT ?o) AS ?do) "
                 f"WHERE {{ GRAPH <{g}> {{ ?s <{RDF_TYPE}> ?c . ?s ?p ?o }} }} GROUP BY ?c ?p")
            try:
                for row in select(base, q, timeout=timeout):
                    c = result[g]["classes"].get(row["c"]["value"])
                    if c is not None:
                        c["properties"][row["p"]["value"]] = {"triples": num(row, "t"),
                                                              "distinctSubjects": num(row, "ds"),
                                                              "distinctObjects": num(row, "do")}
            except Exception as e:  # noqa: BLE001 - a graph without class partitions falls back on SPLENDID
                print(f"{g}: no class-specific partitions ({str(e)[:120]})", file=sys.stderr)
                result[g]["classes"] = {}
    json.dump(list(result.values()), open(out, "w"), indent=1)


def to_void(stats_file, out, nested=False):
    lines = ["@prefix void: <http://rdfs.org/ns/void#> .", ""]
    for d in json.load(open(stats_file)):
        g = d["graph"]
        lines.append(f"<{g}#void> a void:Dataset ; void:sparqlEndpoint <{g}> ;")
        lines.append(f"  void:triples {d['triples']} ; void:distinctSubjects {d['distinctSubjects']} ; "
                     f"void:distinctObjects {d['distinctObjects']} ;")
        parts = [f"  void:propertyPartition [ void:property <{p}> ; void:triples {s['triples']} ; "
                 f"void:distinctSubjects {s['distinctSubjects']} ; void:distinctObjects {s['distinctObjects']} ]"
                 for p, s in d["properties"].items()]
        for c, cs in d.get("classes", {}).items():
            inner = "".join(f" ; void:propertyPartition [ void:property <{p}> ; void:triples {s['triples']} ; "
                            f"void:distinctSubjects {s['distinctSubjects']} ; void:distinctObjects "
                            f"{s['distinctObjects']} ]" for p, s in cs["properties"].items())
            parts.append(f"  void:classPartition [ void:class <{c}> ; void:entities {cs['entities']}{inner if nested else ''} ]")
        lines.append(" ;\n".join(parts) + " .\n" if parts else "  .\n")
    open(out, "w").write("\n".join(lines))


def evaluate(stats_file, queries, out, base):
    import glob
    import os
    import time
    members = {d["graph"]: Member(d) for d in json.load(open(stats_file))}
    rows = []
    for path in sorted(glob.glob(os.path.join(queries, "*-jou.rq"))):
        prologue, bs = blocks(open(path).read())
        for k, (var, endpoints, body) in enumerate(bs):
            algebra = parse_pattern(body, prologue)
            for endpoint in endpoints:
                m = members.get(graph_of(endpoint))
                est = estimate(algebra, m).card if m else None
                started = time.time()
                try:
                    exact = int(select(endpoint, prologue + f"\nSELECT (COUNT(*) AS ?n) WHERE {body}")[0]["n"]["value"])
                except Exception as e:  # noqa: BLE001
                    exact = None
                    print(f"{path} block {k} {endpoint}: {str(e)[:100]}", file=sys.stderr)
                rows.append(dict(query=os.path.basename(path)[:-7], block=k, member=graph_of(endpoint),
                                 estimate="" if est is None else round(est, 3), exact="" if exact is None else exact,
                                 count_seconds=round(time.time() - started, 3)))
    with open(out, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def main():
    a = sys.argv[1:]
    if a[:1] == ["stats"] and len(a) >= 4:
        stats(a[1], a[2], a[3], classes="--no-classes" not in a)
    elif a[:1] == ["void"] and len(a) in (3, 4):
        to_void(a[1], a[2], nested="--nested" in a)
    elif a[:1] == ["blocks"] and len(a) == 2:
        prologue, bs = blocks(open(a[1]).read())
        for var, endpoints, body in bs:
            print(var, len(endpoints), "members:", re.sub(r"\s+", " ", body)[:200])
    elif a[:1] == ["evaluate"] and len(a) == 5:
        evaluate(a[1], a[2], a[3], a[4])
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
