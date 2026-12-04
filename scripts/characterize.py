"""Characterize the queries of SERVAL: what an executor receives.

For each federation (FedShop200: its 18 templates; LargeRDFBench: S1-S14, C1-C10, L1-L8), from the workloads as the
engines receive them (queries/<fed>/{base,gp-aware,result-aware}, and the iri queries: queries/fedshop200/service-iri,
queries/largerdfbench/as-written):
  - from the base query: triple patterns, shape, and SPARQL features;
  - from the var-jou version (gp-aware): SERVICE clauses, endpoints per clause, and what the SERVICE clauses contain
    (triple patterns, FILTER, OPTIONAL, UNION, sub-queries);
  - from the var-uoj version (result-aware): combinations of endpoints (rows of the multi-variable VALUES clauses);
  - from the iri version: SERVICE clauses;
  - the size of each formulation.
Shape of the base query, on its triple patterns joined by shared subjects or objects (variables or IRIs): star (one
term shared by all triple patterns), path (the triple patterns form a chain), hybrid (otherwise).

With --queries DIR, the queries are read from DIR/<fed>/... instead of queries/.

Usage: python3 scripts/characterize.py [--queries DIR] [--latex OUT.tex]   (prints a summary; writes the LaTeX table with
       --latex)
"""
import re
import statistics
import sys
from pathlib import Path

from rdflib.plugins.sparql import prepareQuery
from rdflib.term import URIRef, Variable

sys.path.insert(0, str(Path(__file__).resolve().parent))
from unfold_values import body_end  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SERVICE_VAR = re.compile(r"SERVICE\s+(\?\w+)\s*\{")
SERVICE_ANY = re.compile(r"SERVICE\s+(?:\?\w+|<[^>]*>)\s*\{")
VALUES1 = re.compile(r"VALUES\s+(\?\w+)\s*\{([^{}]*)\}")
VALUESN = re.compile(r"VALUES\s*\(([^)]*)\)\s*\{", re.S)
IRI = re.compile(r"<[^<>\s]+>")


def walk(node, out, depth=0):
    """Collect triple patterns and features from rdflib's algebra."""
    name = getattr(node, "name", None)
    if name == "BGP":
        out["tps"] += node.triples
    elif name == "Filter":
        out["filter"] = True
    elif name == "LeftJoin":
        out["optional"] = True
    elif name == "Union":
        out["union"] = True
    elif name == "Project" and depth > 0:
        out["subquery"] = True
    elif name in ("OrderBy",):
        out["orderby"] = True
    elif name in ("Distinct", "Reduced"):
        out["distinct"] = True
    elif name == "Slice":
        out["limit"] = True
    if name == "Project":
        depth += 1
    if isinstance(node, dict):
        for v in node.values():
            walk(v, out, depth)
    elif isinstance(node, (list, tuple)):
        for v in node:
            walk(v, out, depth)


def shape(tps):
    # join nodes: subjects and objects that are variables or IRIs (literals do not join triple patterns)
    vs = [{t for t in (tp[0], tp[2]) if isinstance(t, (Variable, URIRef))} for tp in tps]
    if len(tps) <= 1:
        return "star"
    if set.intersection(*vs):
        return "star"
    n = len(tps)
    adj = [[j for j in range(n) if j != i and vs[i] & vs[j]] for i in range(n)]
    degrees = [len(a) for a in adj]
    if max(degrees) <= 2 and sum(d == 1 for d in degrees) == 2 and sum(degrees) == 2 * (n - 1):
        return "path"
    return "hybrid"


def base_profile(text):
    out = {"tps": [], "filter": False, "optional": False, "union": False, "subquery": False,
           "orderby": False, "distinct": False, "limit": False}
    walk(prepareQuery(text).algebra, out)
    out["shape"] = shape(out["tps"])
    return out


def service_bodies(text, pattern):
    for m in pattern.finditer(text):
        end = body_end(text, m.end())
        yield text[m.end():end - 1]


PROLOGUE = re.compile(r"^[ \t]*(?:PREFIX|BASE)\b[^\n]*$", re.I | re.M)


def body_profile(body, prologue=""):
    """The profile of the body of a SERVICE clause, parsed with the PREFIX and BASE declarations of its query (the
    LargeRDFBench queries as written use prefixed names, e.g. drugbank: in C9)."""
    out = {"tps": [], "filter": False, "optional": False, "union": False, "subquery": False,
           "orderby": False, "distinct": False, "limit": False}
    walk(prepareQuery(f"{prologue}\nSELECT * WHERE {{ {body} }}").algebra, out)
    return out


def profile(fed, queries=None):
    queries = queries or ROOT / "queries"
    iri = "as-written" if fed == "largerdfbench" else "service-iri"  # LargeRDFBench: its queries as written are its iri
    base_dir, files = queries / fed / "base", {k: (queries / fed / d, ".rq") for k, d in
                                               (("jou", "gp-aware"), ("uoj", "result-aware"), ("pure", iri))}
    names = sorted(f.stem for f in files["uoj"][0].glob("*" + files["uoj"][1]))
    rows = []
    for q in names:
        b = base_profile((base_dir / f"{q}.sparql").read_text())
        jou, uoj, pure = ((files[k][0] / f"{q}{files[k][1]}").read_text() for k in ("jou", "uoj", "pure"))
        pro = "\n".join(m.group(0) for m in PROLOGUE.finditer(jou))
        bodies = [body_profile(x, pro) for x in service_bodies(jou, SERVICE_VAR)]
        endpoints = [len(IRI.findall(m.group(2))) for m in VALUES1.finditer(jou)]
        combos = 0
        for m in VALUESN.finditer(uoj):
            combos = max(combos, uoj[m.end():body_end(uoj, m.end()) - 1].count("("))
        rows.append(dict(
            q=q, tps=len(b["tps"]), shape=b["shape"],
            filter=b["filter"], optional=b["optional"], union=b["union"], subquery=b["subquery"],
            distinct=b["distinct"], orderby=b["orderby"], limit=b["limit"],
            services=len(bodies), endpoints=endpoints, combos=max(combos, 1),
            svc_tps=[len(x["tps"]) for x in bodies],
            svc_filter=any(x["filter"] for x in bodies), svc_optional=any(x["optional"] for x in bodies),
            svc_union=any(x["union"] for x in bodies), svc_subquery=any(x["subquery"] for x in bodies),
            pure_services=len(list(SERVICE_ANY.finditer(pure))),
            kb={"pure": len(pure.encode()) / 1024, "jou": len(jou.encode()) / 1024, "uoj": len(uoj.encode()) / 1024}))
    return rows


def med_max(values, fmt="{:,.0f}"):
    f = lambda v: fmt.format(v).replace(",", "{,}")  # noqa: E731
    return f"{f(statistics.median(values))} / {f(max(values))}"


def summary(label, rows):
    n = len(rows)
    count = lambda k: sum(r[k] for r in rows)  # noqa: E731
    shapes = {s: sum(r["shape"] == s for r in rows) for s in ("star", "path", "hybrid")}
    eps = [e for r in rows for e in r["endpoints"]]
    stps = [t for r in rows for t in r["svc_tps"]]
    return {
        "label": label, "n": n,
        "Triple patterns (median / max)": med_max([r["tps"] for r in rows]),
        "Shape: star / path / hybrid": f"{shapes['star']} / {shapes['path']} / {shapes['hybrid']}",
        "FILTER / OPTIONAL / UNION": f"{count('filter')} / {count('optional')} / {count('union')}",
        "DISTINCT / ORDER BY / LIMIT": f"{count('distinct')} / {count('orderby')} / {count('limit')}",
        "SERVICE clauses per query": med_max([r["services"] for r in rows]),
        "Triple patterns per SERVICE clause": med_max(stps),
        "Endpoints per SERVICE clause": med_max(eps),
        "Combinations (var-uoj)": med_max([r["combos"] for r in rows]),
        "SERVICE clauses, iri": med_max([r["pure_services"] for r in rows]),
        "FILTER / OPTIONAL in SERVICE": f"{count('svc_filter')} / {count('svc_optional')}",
        "UNION / sub-query in SERVICE": f"{count('svc_union')} / {count('svc_subquery')}",
        "Size (KB), iri": med_max([r["kb"]["pure"] for r in rows], "{:,.1f}"),
        "Size (KB), var-jou": med_max([r["kb"]["jou"] for r in rows], "{:,.1f}"),
        "Size (KB), var-uoj": med_max([r["kb"]["uoj"] for r in rows], "{:,.1f}"),
    }


def latex(cols):
    keys = [k for k in cols[0] if k not in ("label", "n")]
    head = " & ".join(f"\\shortstack[r]{{{c['label']}\\\\({c['n']})}}" for c in cols)  # two lines: the table fits
    kw = lambda s: re.sub(r"\b(SERVICE|FILTER|OPTIONAL|UNION|DISTINCT|ORDER BY|LIMIT)\b", r"\\kw{\1}", s)  # noqa: E731
    lines = [f"{kw(k)} & " + " & ".join(c[k] for c in cols) + " \\\\" for k in keys]
    return ("\\begin{table}[t]\n\\centering\n"
            "\\caption{Characteristics of the \\serval queries (in parentheses: number of queries; LRB~S, LRB~C, LRB~L: "
            "the simple (S1--S14), complex (C1--C10), and large-data (L1--L8) queries of LargeRDFBench). Base query: the "
            "query of the federated benchmark; shape of its triple patterns joined by shared subjects or objects: star "
            "(one term shared by all), path (a chain), hybrid (otherwise). \\kw{SERVICE} clauses: var-jou version, "
            "one per graph pattern. Median / maximum over the queries, or over the \\kw{SERVICE} clauses; "
            "counts are numbers of queries.}\n"
            "\\label{tab:characteristics}\n\\footnotesize\n\\setlength{\\tabcolsep}{3pt}\n"
            f"\\begin{{tabular}}{{@{{}}l{'r' * len(cols)}@{{}}}}\n\\toprule\n & {head} \\\\\n\\midrule\n"
            + f"\\multicolumn{{{len(cols) + 1}}}{{@{{}}l}}{{\\emph{{Base query}}}} \\\\\n" + "\n".join(lines[:4])
            + f"\n\\midrule\n\\multicolumn{{{len(cols) + 1}}}{{@{{}}l}}{{\\emph{{Source assignment and formulations}}}} \\\\\n"
            + "\n".join(lines[4:]) +
            "\n\\bottomrule\n\\end{tabular}\n\\end{table}\n")


def main():
    queries = Path(sys.argv[sys.argv.index("--queries") + 1]) if "--queries" in sys.argv else None
    lrb = profile("largerdfbench", queries)
    fs = profile("fedshop200", queries)
    cols = [summary("LRB S", [r for r in lrb if r["q"].startswith("S")]),
            summary("LRB C", [r for r in lrb if r["q"].startswith("C")]),
            summary("LRB L", [r for r in lrb if r["q"].startswith("L")]),
            summary("FedShop200", fs)]
    for k in cols[0]:
        print(f"{k:45}", " | ".join(str(c[k]) for c in cols))
    if "--latex" in sys.argv:
        out = Path(sys.argv[sys.argv.index("--latex") + 1])
        out.write_text(latex(cols))
        print("written", out)


if __name__ == "__main__":
    main()
