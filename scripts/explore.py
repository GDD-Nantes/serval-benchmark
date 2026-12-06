#!/usr/bin/env python3
"""Interactive explorer of the results (rule summary): a page that needs no server, with every query of every engine.

For each federation, formulation, query, and engine: the median run of the repetitions (as summarize.py), its outcome,
execution time, process time, HTTP calls, and data received, why a failed run failed (failures.csv, scripts/failures.py),
and the query the engines received (queries/). The page draws cactus plots for any federation, formulation, measure,
and set of engines, compares two engines query by query, and shows every query as a table or as bars (FedShop200 per
template, the median over its instances, or per instance); a click on a query shows every engine on it with its number
of answers, the number of reference answers, the failure messages, the query, the command that replays it
(scripts/rerun.py), and, on demand, the GRAPH query whose answers are the reference answers with its first
REFERENCE_ROWS answers. A view can be shared by its address (#fed=fs&form=jou&metric=calls).

Writes TO/index.html, explore-data.js (the data), explore.js (sparql-format.js, which pretty-prints the queries, and the
explorer), explore.css, queries/<federation>-<form>.js (loaded when a query is opened), and
reference/<federation>/<query>.js (loaded when its reference answers are opened; from OUTPUT/<federation>/truth/
reference.tar.xz, write_references()). The functions build(), write_assets(), and data_script() serve other pages too (the companion site of the
paper builds its explorer with them).

The patched HeFQUIN (hefquin-patched), a local test build and not a released engine, is left out unless --all.

Usage: python3 scripts/explore.py [--output DIR] [--to DIR] [--exclude ENGINE]... [--all] [--title TEXT] [--site HREF]
  --output   the results: DIR/<federation>/r<k>/{results,exec-times,failures}.csv (default: the output directory of
             config/config.yaml; results/ holds those of the paper)
  --to       where to write the page (default: OUTPUT/summary/explore)
  --exclude  an engine to leave out (repeatable), besides the unofficial ones
  --all      also show the unofficial engines (UNOFFICIAL: hefquin-patched)
  --site     the address of the companion site of the results (docs/: site/index.html, written by scripts/site.py):
             the page then shows the banner of the site, with its menu, and links to it
"""
import argparse
import csv
import html
import json
import re
import shutil
import sys
import tarfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from common import CONFIG, FORMS, ROOT, engine_key, path, public_key, reported_forms  # noqa: E402
from summarize import combine, load  # noqa: E402
from ground_truth import as_graph  # noqa: E402

FEDERATIONS = {"largerdfbench": "LargeRDFBench", "fedshop200": "FedShop200"}
# LargeRDFBench's queries as written (svc) are its iri queries (config/config.yaml)
FORM_LABELS = {"svc": "iri (as written)", "pure": "iri", "jou": "var-jou", "uoj": "var-uoj"}
QUERY_DIRS = {code: name for name, code in FORMS.items()}  # svc -> as-written, ...
# The engines in the order of the paper's tables, with their labels and the line styles of its figures: the
# categorical slots of a validated palette, one hue per engine; the two clients share a gray, told apart by the dash,
# and the patched HeFQUIN and HeFQUIN-serval (HeFQUIN at a commit of main, branch hefquin-serval) keep HeFQUIN's hue
# with a dash.
ENGINES = [("jena", "Jena 6.3.0", "#eda100", ""), ("rdf4j", "RDF4J 6.1.0", "#e87ba4", ""),
           ("fedx", "FedX 6.1.0", "#2a78d6", ""), ("hefquin", "HeFQUIN 0.0.14", "#1baf7a", ""),
           ("hefquin-serval", "HeFQUIN-serval (main eefe6c0)", "#1baf7a", "2 2"),
           ("comunica-dev", "Comunica (dev.)", "#008300", ""), ("comunica", "Comunica 5.5.1", "#008300", ""),
           ("fedx-modified", "FeDivers-exec", "#eb6834", ""),
           ("hefquin-patched", "HeFQUIN, patched", "#1baf7a", "5 3"), ("qlever", "QLever 0.6.0 (client)", "#52514e", ""),
           ("virtuoso", "Virtuoso 7.2.17 (client)", "#52514e", "7 3 2 3")]
# Engines run by the benchmark that are not released engines: a local test build (HeFQUIN with a few defects fixed),
# kept in the results but left out of the explorer by default (main(): --all shows them)
UNOFFICIAL = {"hefquin-patched"}


def order(q):
    """LargeRDFBench S1..S14, C1..C10; FedShop200 q01a..q12j, qe14a..qe18j."""
    return (q[0] == "C", q.startswith("qe"), int(re.sub(r"\D", "", q) or 0), q)


def repetitions(output, fed):
    reps = [d for d in (output / fed).glob("r*") if re.fullmatch(r"r\d+", d.name) and (d / "results.csv").exists()]
    return sorted(reps, key=lambda d: int(d.name[1:]))


def failures(work):
    """{(query, form, engine): (message, detail, exit code)} of a repetition (failures.csv), or {}."""
    f = work / "failures.csv"
    if not f.exists():
        return {}
    with open(f, newline="", encoding="utf-8") as fh:
        return {(r["query"], r["form"], r["engine"]): (r["message"], r["detail"], r["exit"]) for r in csv.DictReader(fh)}


def build(output, exclude=()):
    """The data of the explorer: federations, their keys, the formulations, the engines (id, label, color, dash),
    texts (the failure messages and details, once each), and one row per case and engine: [federation, form, query,
    engine, outcome (c, w, e, t), execution time (s), process time (s), calls, bytes, outcomes of the repetitions,
    message, detail (indexes in texts, -1: none), exit code, number of answers (-1: none), the repetitions (with more
    than one: [[outcome, execution or process time, process time, calls, bytes] per repetition], else null)], and per
    federation the
    number of reference answers of each case, {"<query>-<form>": [rows, rows without LIMIT or -1]}
    (OUTPUT/<federation>/truth/ground-truth.log). The execution time (from the first request to the last
    answer) is that of a correct run; a failed run shows its process time. The message of a failed case is that of the
    repetition of its median run."""
    output = Path(output)
    feds = [fed for fed in CONFIG["federations"] if repetitions(output, fed)]
    cases = {}
    for fed in feds:
        reps = repetitions(output, fed)
        fails = [failures(w) for w in reps]
        loaded = [load(w) for w in reps]
        each = {}  # (query, form, engine) -> the runs of its repetitions
        for rows_ in loaded:
            for x in rows_:
                each.setdefault((x["query"], x["form"], x["engine"]), []).append(x)
        cases[fed] = [(r, fails[int(r["rep"]) - 1].get((r["query"], r["form"], r["engine"]), ("", "", "")),
                       each[(r["query"], r["form"], r["engine"])] if len(reps) > 1 else None)
                      for r in combine(loaded) if r["engine"] not in exclude and r["form"] in reported_forms(fed)]
    present = {r["engine"] for rows in cases.values() for r, _, _ in rows}
    engines = [e for e in ENGINES if e[0] in present] + [(e, e, "#737373", "2 2") for e in sorted(present - {x[0] for x in ENGINES})]
    index = {e[0]: i for i, e in enumerate(engines)}
    texts, ids, rows = [], {}, []

    def text_id(t):
        if not t:
            return -1
        if t not in ids:
            ids[t] = len(texts)
            texts.append(t)
        return ids[t]
    for fi, fed in enumerate(feds):
        for r, (msg, detail, code), runs in sorted(cases[fed], key=lambda x: (order(x[0]["query"]), x[0]["form"], index[x[0]["engine"]])):
            time = r["time"] if r["outcome"] == "correct" and r["time"] is not None else r["process"]
            rows.append([fi, r["form"], r["query"], index[r["engine"]], r["outcome"][0], round(time, 3),
                         round(r["process"], 3), int(r["requests"] or 0), round(float(r["mb"] or 0) * 1e6), r["outcomes"],
                         text_id(msg), text_id(detail), code,
                         int(r["answers"]) if str(r.get("answers") or "").isdigit() else -1,
                         [[x["outcome"][0], round(x["time"] if x["outcome"] == "correct" and x["time"] is not None
                                                  else float(x["seconds"]), 3),
                           round(float(x["seconds"]), 3), int(x["requests"] or 0), round(float(x["mb"] or 0) * 1e6)]
                          for x in runs] if runs else None])
    return {"federations": [FEDERATIONS.get(f, f) for f in feds], "keys": feds, "forms": FORM_LABELS,
            "engines": [{"id": public_key(e), "label": label, "color": color, "dash": dash} for e, label, color, dash in engines],
            "texts": texts, "rows": rows, "reference": [reference(output, fed) for fed in feds]}


def reference(output, fed):
    """{"<query>-<form>": [reference rows, rows without LIMIT or -1]} from OUTPUT/<federation>/truth/ground-truth.log:
    the GRAPH references ("<q>-<form> (SERVICE as GRAPH) N rows", scripts/ground_truth.py) where there are some, the
    flat versions ("<q>-<form> N rows") otherwise; "<a> answers of <b>" copies the answers of b."""
    log = Path(output) / fed / "truth" / "ground-truth.log"
    graph, flat, gsame, fsame = {}, {}, {}, {}
    if log.exists():
        for line in log.read_text(encoding="utf-8").splitlines():
            m = re.match(r"(\S+) (\(SERVICE as GRAPH\) )?(\d+) rows(?:; without LIMIT (\d+) rows)?", line)
            if m:
                (graph if m.group(2) else flat)[m.group(1)] = [int(m.group(3)), int(m.group(4)) if m.group(4) else -1]
            m = re.match(r"(\S+) answers of (\S+)$", line)  # e.g. q01a-jou: the answers of q01a-pure
            if m:
                (gsame if m.group(2) in graph else fsame)[m.group(1)] = m.group(2)
    graph.update({k: graph[v] for k, v in gsame.items()})
    flat.update({k: flat[v] for k, v in fsame.items() if v in flat})
    return {**flat, **graph}


# The reference answers shown per query (write_references()); the archive of the references has them all.
REFERENCE_ROWS = 1000
XSD = "http://www.w3.org/2001/XMLSchema#"


def sparql_term(t):
    """An RDF term of the SPARQL JSON results, written as in SPARQL (xsd: for the XML Schema datatypes); None: unbound."""
    if t is None:
        return None
    if t["type"] == "uri":
        return "<" + t["value"] + ">"
    if t["type"] == "bnode":
        return "_:" + t["value"]
    lexical = json.dumps(t["value"], ensure_ascii=False)
    if "xml:lang" in t:
        return lexical + "@" + t["xml:lang"]
    dt = t.get("datatype")
    if not dt or dt == XSD + "string":
        return lexical
    return lexical + "^^" + ("xsd:" + dt[len(XSD):] if dt.startswith(XSD) else "<" + dt + ">")


def first_answers(text, n):
    """(variables, first n bindings) of a SPARQL JSON result, without parsing the rest (some have 400,000 rows)."""
    dec = json.JSONDecoder()
    variables, _ = dec.raw_decode(text, text.index("[", text.index('"vars"')))
    i, rows = text.index("[", text.index('"bindings"')) + 1, []
    skip = re.compile(r"[\s,]*")
    while len(rows) < n:
        i = skip.match(text, i).end()
        if text[i] == "]":
            break
        b, i = dec.raw_decode(text, i)
        rows.append(b)
    return variables, rows


def graph_queries(output, fed, queries=ROOT / "queries"):
    """{query: (stem, GRAPH query, rewritten query file or None)} of the GRAPH references of a federation
    (OUTPUT/<federation>/truth/ground-truth.log, "<q>-<form> (SERVICE as GRAPH) N rows"): the iri query with every
    SERVICE as GRAPH (scripts/ground_truth.py, as_graph), or the rewritten query that the log names for it."""
    log = Path(output) / fed / "truth" / "ground-truth.log"
    out = {}
    if not log.exists():
        return out
    for line in log.read_text(encoding="utf-8").splitlines():
        m = re.match(r"(\S+)-(\w+) \(SERVICE as GRAPH\) (.*)$", line)
        if not m or m.group(2) not in QUERY_DIRS:
            continue
        q, form = m.group(1), m.group(2)
        own = re.search(r"\(rewritten query (\S+)\)", m.group(3).split("; without LIMIT")[0])
        if own and (ROOT / own.group(1)).exists():
            out[q] = (f"{q}-{form}", (ROOT / own.group(1)).read_text(encoding="utf-8"), own.group(1))
        elif (Path(queries) / fed / QUERY_DIRS[form] / f"{q}.rq").exists():
            out[q] = (f"{q}-{form}", as_graph((Path(queries) / fed / QUERY_DIRS[form] / f"{q}.rq").read_text(encoding="utf-8")), None)
    return out


def write_references(data, to, output, queries=ROOT / "queries", n=REFERENCE_ROWS):
    """reference/<federation>/<query>.js in TO for every query of the explorer whose GRAPH reference is in
    OUTPUT/<federation>/truth/reference.tar.xz (reference/<q>-<form>.graph.json): its GRAPH query (graph_queries()),
    its variables, and its first n answers, each term as in SPARQL. Sets data["references"] (per federation, the
    queries that have one), data["reference_rows"], and data["repository"]. Returns {federation: (files, bytes)}."""
    to = Path(to)
    if (to / "reference").exists():
        shutil.rmtree(str(to / "reference"))
    data["references"], data["reference_rows"], data["repository"], written = [], n, REPOSITORY, {}
    for fi, key in enumerate(data["keys"]):
        archive = Path(output) / key / "truth" / "reference.tar.xz"
        shown = {r[2] for r in data["rows"] if r[0] == fi}
        wanted = {stem + ".graph.json": (q, stem, query, own)
                  for q, (stem, query, own) in graph_queries(output, key, queries).items() if q in shown}
        done = []
        if archive.exists() and wanted:
            (to / "reference" / key).mkdir(parents=True, exist_ok=True)
            try:
                where = archive.resolve().relative_to(ROOT).as_posix()
            except ValueError:
                where = None
            with tarfile.open(archive, "r:xz") as tar:
                for member in tar:
                    name = member.name.rsplit("/", 1)[-1]
                    if name not in wanted:
                        continue
                    q, stem, query, own = wanted[name]
                    variables, rows = first_answers(tar.extractfile(member).read().decode("utf-8"), n)
                    payload = {"query": query, "rewritten": own, "vars": variables, "archive": where,
                               "file": member.name, "rows": [[sparql_term(b.get(v)) for v in variables] for b in rows]}
                    text = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
                    (to / "reference" / key / f"{q}.js").write_text(
                        "window.SERVAL_REFERENCE = window.SERVAL_REFERENCE || {};\n"
                        f"window.SERVAL_REFERENCE[{json.dumps(key + '/' + q)}] = {text};\n", encoding="utf-8")
                    done.append(q)
        data["references"].append(sorted(done, key=order))
        size = sum(f.stat().st_size for f in (to / "reference" / key).glob("*.js")) if done else 0
        written[key] = (len(done), size)
    return written


def write_assets(data, to, queries=ROOT / "queries"):
    """explore.js, explore.css, explore-data.js (the data, data_script()), and queries/<federation>-<form>.js in TO;
    sets data["queries"] (False when the queries are not found). Returns {(federation, form): (cases, queries
    found)}."""
    to = Path(to)
    to.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(str(HERE / "explore.css"), str(to / "explore.css"))
    # one script: the SPARQL formatter (sparql-format.js), then the explorer
    (to / "explore.js").write_text((HERE / "sparql-format.js").read_text(encoding="utf-8") + "\n" +
                                   (HERE / "explore.js").read_text(encoding="utf-8"), encoding="utf-8")
    found = {}
    data["queries"] = Path(queries).exists()
    (to / "explore-data.js").write_text("window.SERVAL_DATA = %s;\n" % json.dumps(data, separators=(",", ":")),
                                        encoding="utf-8")
    if not data["queries"]:
        return found
    if (to / "queries").exists():
        shutil.rmtree(str(to / "queries"))
    (to / "queries").mkdir()
    for fi, key in enumerate(data["keys"]):
        for form in FORM_LABELS:
            qs = sorted({r[2] for r in data["rows"] if r[0] == fi and r[1] == form}, key=order)
            if not qs:
                continue
            src = Path(queries) / key / QUERY_DIRS[form]
            texts = {q: (src / f"{q}.rq").read_text(encoding="utf-8") for q in qs if (src / f"{q}.rq").exists()}
            found[(key, form)] = (len(qs), len(texts))
            payload = json.dumps(texts, separators=(",", ":")).replace("</", "<\\/")
            (to / "queries" / f"{key}-{form}.js").write_text(
                "window.SERVAL_QUERIES = window.SERVAL_QUERIES || {};\n"
                f"window.SERVAL_QUERIES[{json.dumps(key + '/' + form)}] = {payload};\n", encoding="utf-8")
    return found


def data_script(data):
    """The script element that loads the data of the page, explore-data.js (written by write_assets(); a script
    works from file:// too). Not inline JSON: some web application firewalls block an HTML page that contains the
    name of a Java exception, as the engines' messages do (the reverse proxy of GLiCID, 2026-11-17: 403 on the page,
    the same text passes as a script). `data` is kept for the callers."""
    return '<script src="explore-data.js"></script>'


INTRO = """<p class="lead">Every query of the benchmark, with every engine: choose the federation and the formulation
(or All, for every query at once; each formulation of a query counts as one query), the measure, and the engines. An engine's result on a query is the median run of its repetitions. Click a query (a point or a row) for the
outcome of every engine, why the failed runs failed (the message of the engine, or how wrong answers differ from the
reference answers), the query, and its reference answers: the GRAPH query that computes them and its first 1,000
answers.</p>"""


# The repository of the benchmark, linked from the banner and the footer of the explorer and of the companion site.
REPOSITORY = "https://github.com/GDD-Nantes/serval-benchmark"

# The menu of the companion site (scripts/site.py takes it from here): its pages, relative to the directory of the site.
# The last one is the explorer, ../index.html from the site; in the explorer, the page itself.
SITE_NAV = [("index.html", "Overview"), ("outcomes.html", "Outcomes"), ("per-query.html", "Per query"),
            ("figures.html", "Figures"), ("strategies.html", "Strategies"), ("s6.html", "Query S6"),
            ("setup.html", "Setup"), ("protocol.html", "Protocol"), ("../index.html", "Explorer")]


def site_header(site):
    """The banner of the companion site at the top of the explorer; SITE is the address of the site's index page."""
    if not site:
        return ""
    base = site.rsplit("/", 1)[0] + "/" if "/" in site else ""
    links = "".join('<a href="index.html" aria-current="page">%s</a>' % t if h == "../index.html" else
                    '<a href="%s">%s</a>' % (html.escape(base + h), t) for h, t in SITE_NAV)
    return ('<a class="skip" href="#main">Skip to the content</a>\n'
            f'<header class="site"><div class="wrap"><a class="brand" href="{html.escape(site)}">SERVAL</a>\n'
            f'<nav aria-label="Site">{links}</nav>{repo_link()}</div></header>\n')


def repo_link():
    """The link to the repository at the right of the banner."""
    return f'<a class="repo" href="{REPOSITORY}">GitHub</a>'


def site_link(site):
    return f' The <a href="{html.escape(site)}">companion site</a> gives the outcome tables, the per-query results, the ' \
           'figures, and the strategies of the engines.' if site else ""


def page(data, title, site=None):
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(title)}</title>
<meta name="description" content="SERVAL: cactus plots, comparisons, failures, and queries of every engine on every query">
<link rel="stylesheet" href="explore.css">
</head>
<body class="serval-explore">
{site_header(site)}<main id="main">
<h1>{html.escape(title)}</h1>
{INTRO}
<div id="explore" class="explore"><noscript><p>This page needs JavaScript.</p></noscript></div>
{data_script(data)}
<script src="explore.js"></script>
<footer><p>Generated by <code>scripts/explore.py</code> of the <a href="{REPOSITORY}">SERVAL benchmark</a>.{site_link(site)}</p></footer>
</main>
</body>
</html>
"""


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--output", default=None)
    p.add_argument("--to", default=None)
    p.add_argument("--exclude", action="append", default=[])
    p.add_argument("--all", action="store_true", help="also show the unofficial engines (%s)" % ", ".join(sorted(UNOFFICIAL)))
    p.add_argument("--title", default="SERVAL: explore the results")
    p.add_argument("--site", default=None)
    a = p.parse_args()
    output = Path(a.output) if a.output else path("output")
    to = Path(a.to) if a.to else output / "summary" / "explore"
    data = build(output, {engine_key(e) for e in a.exclude} | (set() if a.all else UNOFFICIAL))
    if not data["rows"]:
        sys.exit(f"no results in {output}/<federation>/r<k>/")
    to.mkdir(parents=True, exist_ok=True)
    refs = write_references(data, to, output)
    found = write_assets(data, to)
    missing = [f"{k}/{f}: {n - m}" for (k, f), (n, m) in found.items() if m < n]
    (to / "index.html").write_text(page(data, a.title, a.site), encoding="utf-8")
    print(f"{to}/index.html: {len(data['rows'])} query-engine pairs, {len(data['engines'])} engines, "
          f"{sum(1 for r in data['rows'] if r[4] != 'c')} failed ({sum(1 for r in data['rows'] if r[10] >= 0)} with a message)"
          + (f"; queries missing: {', '.join(missing)}" if missing else "") + ("" if data["queries"] else "; no queries")
          + "; reference answers: " + ", ".join(f"{k} {n} queries ({b / 1e6:.1f} MB)" for k, (n, b) in refs.items()))


if __name__ == "__main__":
    main()
