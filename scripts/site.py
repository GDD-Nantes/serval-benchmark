#!/usr/bin/env python3
"""The companion site of the results: static pages that need no server, built from this repository alone.

Pages (TO, default docs/site/):
  index.html       the benchmark: the federations (results/data-stats/), the queries and their formulations (queries/,
                   scripts/characterize.py), the engines (engines/README.md), and the setting (config/config.yaml)
  outcomes.html    per federation and formulation: the correct, wrong, error and timeout queries of each engine, the
                   virtual best engine, and the total time and fastest queries of each engine
  per-query.html   the index of the per-query tables, and the median runs as CSV files (data/)
  lrb-*.html, fedshop200-*.html
                   per query (FedShop200: per template, and per instance) and engine: execution time, HTTP calls,
                   and data received; a hover shows the outcomes of the runs and why the median run failed
  figures.html     queries answered correctly within a given execution time, number of calls, or amount of data (figures/)
  strategies.html  the strategies of the engines and what they cost the endpoint, on the trace sample (results/traces/,
                   scripts/infer_strategy.py, scripts/trace_metrics.py)
  s6.html          LargeRDFBench S6 as written and as Value/Service queries (results/largerdfbench/motivation-*)
  protocol.html    the endpoint, a run, and the measures (benchmark/README.md, sections 1, 4 and 5)
The interactive explorer is docs/index.html (scripts/explore.py); every page links to it.

An engine's result on a query is its median run (scripts/summarize.py, combine); the virtual best engine picks the
fastest correct engine of each query. The site shows the eight released engines: explore.UNOFFICIAL is left out. The
checks at the end compare the pages with results/summary/ (outcomes.md, cases.csv) and check every link and file.

Usage: python3 scripts/site.py [--results DIR] [--to DIR]   (defaults: results/ and docs/site/; exit code 1 if a check
       fails)
"""
import argparse
import contextlib
import csv
import html
import io
import re
import shutil
import statistics
import sys
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from common import CONFIG, ROOT, engine_key, public_key, reported_forms  # noqa: E402
import explore  # noqa: E402
import summarize  # noqa: E402

# the engines of the benchmark (config/config.yaml), released ones only
ENGINES = [(e, label, color, dash) for e, label, color, dash in explore.ENGINES
           if e not in explore.UNOFFICIAL and e in CONFIG["engines"]["list"]]
IDS = [e for e, _, _, _ in ENGINES]
LABEL = {e: label for e, label, _, _ in ENGINES}
SERVERS = {"qlever", "virtuoso"}  # SPARQL servers without data, used as clients of the endpoint
VS_ENGINES = [e for e in IDS if e not in SERVERS]  # the servers reject every Value/Service query
FEDS = {"largerdfbench": "LargeRDFBench", "fedshop200": "FedShop200"}
# groups of formulations per federation: (title, slug, forms)
# LargeRDFBench's iri queries are its queries as written (form svc; config/config.yaml)
GROUPS = {"largerdfbench": [("iri", "service-iri", ("svc",)), ("Value/Service", "value-service", ("jou", "uoj"))],
          "fedshop200": [("iri", "service-iri", ("pure",)), ("Value/Service", "value-service", ("jou", "uoj"))]}
# the iri form of each federation
SIRI = {fed: gs[0][2][0] for fed, gs in GROUPS.items()}
VERSIONS = [("jou", "J"), ("uoj", "U")]
VERSION_NAME = {"jou": "var-jou (join over union, JoU)", "uoj": "var-uoj (union over join, UoJ)"}
LETTER = {"correct": "\u2713", "wrong": "W", "error": "E", "timeout": "T"}
TIMEOUT = CONFIG["timeout"]
# what no file of the site may contain: an engine that is not released, a private IPv4 address, a local home path
FORBIDDEN = re.compile(r"patched|\b10\.\d+\.\d+\.\d+\b|\b172\.(1[6-9]|2\d|3[01])\.\d+\.\d+\b|\b192\.168\.\d+\.\d+\b|"
                       r"/(Users|home)/", re.I)
# GLiCID's web proxy, in front of the pages served from wan, answers 403 for an HTML page that names some Java classes in
# full, such as java.lang.IllegalArgumentException or org.xml.sax.SAXParseException (tested 2026-12-04; the class name
# alone passes): the pages write the dots between the package names of a qualified class name as character references,
# which a browser displays the same
JAVA_CLASS = re.compile(r"\b([a-z][a-z0-9_]*)\.(?=(?:[a-z][a-z0-9_]*\.)+[A-Z])")
CHECKS = []
WRITTEN = []


def check(description, passed, detail=""):
    CHECKS.append((description, bool(passed), detail))


def esc(s):
    return html.escape(str(s), quote=True)


def kw(text):
    """SPARQL keywords of a plain text in the keyword style."""
    return re.sub(r"\b(SERVICE|VALUES|UNION|FILTER|OPTIONAL|DISTINCT|ORDER BY|LIMIT|GRAPH|SELECT)\b",
                  r'<span class="kw">\1</span>', esc(text))


def order(q):
    return explore.order(q)


def template(q):
    return re.sub(r"[a-j]$", "", q) if q.startswith("q") else q


def cores(spec):
    a, b = spec.split("-")
    return int(b) - int(a) + 1


def attr(name, value):
    return f' {name}="{esc(value)}"' if value else ""


# ----------------------------------------------------------------------------------------------------------------------
# The median runs

def load_fed(results, fed):
    """{(query, form, engine): median run} of a federation, in the forms of its workloads (config/config.yaml)."""
    forms = reported_forms(fed)
    runs = median_runs([results / fed / f"r{k}" for k in range(1, CONFIG["federations"][fed]["repetitions"] + 1)])
    return {k: r for k, r in runs.items() if k[1] in forms}


def median_runs(reps):
    """{(query, form, engine): median run} of repetitions (summarize.combine), with requests and mb as numbers,
    outcomes as a list, and the failure message and detail of the repetition of the median run (failures.csv)."""
    fails = [explore.failures(w) for w in reps]
    out = {}
    for r in summarize.combine([summarize.load(w) for w in reps]):
        if r["engine"] in explore.UNOFFICIAL:
            continue
        msg, detail, code = fails[r["rep"] - 1].get((r["query"], r["form"], r["engine"]), ("", "", ""))
        out[(r["query"], r["form"], r["engine"])] = dict(
            r, requests=int(r["requests"] or 0), mb=float(r["mb"] or 0), outcomes=r["outcomes"].split(),
            message=msg, detail=detail, exit=code)
    return out


def group_data(data, forms):
    return {k: r for k, r in data.items() if k[1] in forms}


def stats(data):
    """Per engine: outcome counts, total time of the queries answered correctly, queries on which it is the fastest; the
    virtual best engine (queries, total time) and the queries on which several engines share the fastest time."""
    cases = sorted({(q, f) for q, f, _ in data})
    counts = {e: Counter(data[(q, f, e)]["outcome"] for q, f in cases if (q, f, e) in data) for e in IDS}
    best, who = {}, {}
    for q, f in cases:
        for e in IDS:  # ties credited to the first engine in the order of the tables
            r = data.get((q, f, e))
            if r and r["outcome"] == "correct" and ((q, f) not in best or r["time"] < best[(q, f)]):
                best[(q, f)], who[(q, f)] = r["time"], e
    ties = sum(1 for (q, f), t in best.items()
               if sum(1 for e in IDS if (q, f, e) in data and data[(q, f, e)]["outcome"] == "correct"
                      and data[(q, f, e)]["time"] == t) > 1)
    total = {e: sum(data[(q, f, e)]["time"] for q, f in cases
                    if (q, f, e) in data and data[(q, f, e)]["outcome"] == "correct") for e in IDS}
    return {"cases": len(cases), "counts": counts, "vbe": (len(best), sum(best.values())), "best": best,
            "fastest": Counter(who.values()), "ties": ties, "total": total}


# ----------------------------------------------------------------------------------------------------------------------
# Cells

def secs(s):
    return f"{s:.1f}" if s < 10 else f"{s:.0f}"


def calls(n):
    return str(round(n)) if n < 1000 else f"{n / 1000:.1f}k" if n < 10000 else f"{n / 1000:.0f}k"


def size(mb):
    """Bytes with an SI suffix: 950, 17k, 1.1M, 2.6G."""
    b = mb * 1e6
    for unit, scale in (("G", 1e9), ("M", 1e6), ("k", 1e3)):
        if b >= scale:
            return f"{b / scale:.1f}{unit}" if b < 10 * scale else f"{b / scale:.0f}{unit}"
    return f"{b:.0f}"


def why(r):
    text = (r.get("message") or r.get("detail") or "").strip()
    return text if len(text) <= 300 else text[:297] + "..."


def cell(runs):
    """(time or letter as HTML, time for ranking or None, calls, data, failed, hover text) of the median runs of a
    table cell: one run (a superscript counts the repetitions with another outcome), or the instances of a template
    (medians over its instances, the time over the correct ones; a superscript counts the failed instances)."""
    if not runs:
        return "--", None, "--", "--", False, ""
    if len(runs) == 1:
        r = runs[0]
        other = Counter(LETTER[o] for o in r["outcomes"] if o != r["outcome"])
        note = "".join(f"{n}{x}" for x, n in sorted(other.items()))
        sup = f"<sup>{note}</sup>" if note else ""
        title = f"{len(r['outcomes'])} runs: {', '.join(r['outcomes'])}; median run shown" if len(r["outcomes"]) > 1 else ""
        if r["outcome"] == "correct":
            return secs(r["time"]) + sup, r["time"], calls(r["requests"]), size(r["mb"]), False, title
        reason = why(r)
        return (LETTER[r["outcome"]] + sup, None, calls(r["requests"]), size(r["mb"]), True,
                title + (" \u2014 " if title and reason else "") + reason)
    c = Counter(r["outcome"] for r in runs)
    title = f"{len(runs)} instances: " + ", ".join(f"{c[o]} {o}" for o in ("correct", "wrong", "error", "timeout") if c[o])
    ok = [r for r in runs if r["outcome"] == "correct"]
    n_calls = statistics.median(r["requests"] for r in runs)
    n_mb = statistics.median(r["mb"] for r in runs)
    if not ok:
        return LETTER[c.most_common(1)[0][0]], None, calls(n_calls), size(n_mb), True, title
    t = statistics.median(r["time"] for r in ok)
    failed = Counter(LETTER[r["outcome"]] for r in runs if r["outcome"] != "correct")
    note = "".join(f"{n}{x}" for x, n in sorted(failed.items()))
    return secs(t) + (f"<sup>{note}</sup>" if note else ""), t, calls(n_calls), size(n_mb), False, title


def build_rows(data, engines, forms, group=lambda q: q, separate=None):
    """[{q, sep, lines: [{form, cells, best}]}] of a per-query table."""
    runs = defaultdict(list)
    for (q, f, e), r in data.items():
        if f in forms:
            runs[(group(q), f, e)].append(r)
    queries = sorted({q for q, _, _ in runs}, key=order)
    separate = separate or (lambda a, b: a[0] != b[0])
    out = []
    for i, q in enumerate(queries):
        lines = []
        for form in forms:
            cells = [cell(runs[(q, form, e)]) for e in engines]
            best = min((c[1] for c in cells if c[1] is not None), default=None)
            lines.append({"form": form, "cells": cells, "best": best})
        out.append({"q": q, "sep": bool(i) and separate(q, queries[i - 1]), "lines": lines})
    return out


def engine_head(e):
    return esc(LABEL[e]) + ("<sup>\u2021</sup>" if e in SERVERS else "")


def outcome_class(text):
    return {"E": "o-e", "T": "o-t", "W": "o-w"}.get(text[:1], "")


def perquery_table(rows, engines, with_bytes, versions=False):
    unit = ["s", "calls", "bytes"] if with_bytes else ["s", "calls"]
    head1 = '<th rowspan="2" scope="col" class="l sticky">Query</th>'
    if versions:
        head1 += '<th rowspan="2" scope="col" class="l">Version</th>'
    head1 += "".join(f'<th colspan="{len(unit)}" scope="colgroup" class="c g">{engine_head(e)}</th>' for e in engines)
    head2 = "".join('<th scope="col" class="%s">%s</th>' % ("r g" if k == 0 else "r", u)
                    for _ in engines for k, u in enumerate(unit))
    body = []
    for row in rows:
        trs = []
        for k, line in enumerate(row["lines"]):
            tds = []
            if k == 0:
                span = attr("rowspan", len(row["lines"]) if len(row["lines"]) > 1 else "")
                tds.append(f'<th scope="rowgroup" class="l sticky"{span}>{esc(row["q"])}</th>')
            if versions:
                tds.append('<td class="l"><abbr title="%s">%s</abbr></td>'
                           % (VERSION_NAME[line["form"]], dict(VERSIONS)[line["form"]]))
            for text, t, n, d, failed, title in line["cells"]:
                klass = "r g" + (" " + outcome_class(text) if failed else "")
                if t is not None and t == line["best"]:
                    text = f"<strong>{text}</strong>"
                tds.append(f'<td class="{klass.strip()}"{attr("title", title)}>{text}</td>')
                muted = ' class="r muted"' if failed else ' class="r"'
                tds.append(f"<td{muted}>{esc(n)}</td>")
                if with_bytes:
                    tds.append(f"<td{muted}>{esc(d)}</td>")
            trs.append("<tr>%s</tr>" % "".join(tds))
        body.append(f'<tbody data-q="{esc(row["q"])}"{attr("class", "sep" if row["sep"] else "")}>{"".join(trs)}</tbody>')
    return ('<div class="table-wrap"><table id="results" class="results"><thead><tr>%s</tr><tr>%s</tr></thead>%s</table></div>'
            % (head1, head2, "".join(body)))


LEGEND = (f'<p class="legend"><span class="key o-e">E</span> error <span class="key o-t">T</span> timeout ({TIMEOUT}\u202fs) '
          '<span class="key o-w">W</span> wrong answers <span class="key"><strong>1.0</strong></span> fastest engine of the row '
          '<span class="key muted">12</span> calls or data of a failed run. Hover a cell for the outcomes of its runs or '
          'instances, and why a failed run failed.</p>')


# ----------------------------------------------------------------------------------------------------------------------
# Pages

NAV = explore.SITE_NAV  # the menu, shared with the banner of the explorer
CSS = """:root {
  color-scheme: light dark;
  --bg: #ffffff; --fg: #1b1b1b; --muted: #5c5c5c; --line: #d9d9d6; --strong: #8b8b86; --head: #f3f3f0;
  --link: #0b57b0; --code: #f5f5f2; --dim: #737373;
  --o-e: #fbe0d4; --o-t: #fbefc6; --o-w: #f4caca;
}
@media (prefers-color-scheme: dark) {
  :root {
    --bg: #151719; --fg: #e5e5e3; --muted: #a6a6a2; --line: #383b3f; --strong: #74777b; --head: #1f2225;
    --link: #8fb8ff; --code: #1d2023; --dim: #8e8e8a;
    --o-e: #4d2c21; --o-t: #463a17; --o-w: #522528;
  }
}
* { box-sizing: border-box; }
html { -webkit-text-size-adjust: 100%; text-size-adjust: 100%; }
body { margin: 0; background: var(--bg); color: var(--fg);
  font: 16px/1.55 system-ui, -apple-system, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif; }
.wrap { max-width: 80rem; margin: 0 auto; padding: 0 1rem; }
a { color: var(--link); text-underline-offset: .15em; }
.skip { position: absolute; left: -9999px; }
.skip:focus { left: 1rem; top: .5rem; background: var(--bg); padding: .25rem .5rem; z-index: 10; }
header.site { border-bottom: 1px solid var(--line); }
header.site .wrap { display: flex; flex-wrap: wrap; align-items: baseline; gap: .3rem 1.5rem; padding-top: .8rem; padding-bottom: .8rem; }
.brand { font-weight: 700; letter-spacing: .05em; color: var(--fg); text-decoration: none; }
nav { display: flex; flex-wrap: wrap; gap: .2rem 1rem; font-size: .95rem; }
nav a { color: var(--fg); text-decoration: none; }
nav a:hover, nav a:focus { text-decoration: underline; }
header.site .repo { margin-left: auto; font-size: .95rem; }
nav a[aria-current="page"] { font-weight: 600; text-decoration: underline; text-decoration-thickness: 2px; text-underline-offset: .35em; }
main { padding-top: 1.25rem; padding-bottom: 3rem; }
main p, main ul, main ol, main dl, main h2, main h3, main pre, .note { max-width: 50rem; }
h1 { font-size: 1.65rem; line-height: 1.25; margin: .4rem 0 1rem; }
h2 { font-size: 1.3rem; line-height: 1.3; margin: 2.2rem 0 .6rem; }
h3 { font-size: 1.05rem; margin: 1.6rem 0 .4rem; }
.lead { font-size: 1.08rem; }
dt { font-weight: 600; margin-top: .6rem; }
dd { margin: .1rem 0 0 1.25rem; }
code, pre, .kw { font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, "Liberation Mono", monospace; }
code { font-size: .88em; }
.kw { font-size: .86em; letter-spacing: .01em; }
pre { background: var(--code); border: 1px solid var(--line); padding: .7rem .9rem; overflow-x: auto; line-height: 1.45; font-size: .86rem; }
pre code { font-size: inherit; }
abbr[title] { text-decoration: none; cursor: help; }
.caption { font-size: .93rem; max-width: 62rem; }
.legend { font-size: .88rem; color: var(--muted); max-width: 62rem; }
.legend .key { display: inline-block; min-width: 1.6em; padding: 0 .3em; text-align: center; color: var(--fg); border: 1px solid var(--line); margin-left: .5em; }
.legend .key.muted { color: var(--muted); }
.note { border-left: 3px solid var(--strong); padding: .1rem 0 .1rem .9rem; }
.more { margin-top: 1.5rem; }
.table-wrap { overflow-x: auto; margin: .6rem 0 1.4rem; border: 1px solid var(--line); width: max-content; max-width: 100%; }
table { border-collapse: collapse; font-size: .84rem; font-variant-numeric: tabular-nums; }
th, td { padding: .24rem .5rem; border-bottom: 1px solid var(--line); white-space: nowrap; vertical-align: top; }
thead th { background: var(--head); font-weight: 600; vertical-align: bottom; }
th { font-weight: 600; }
tbody th { font-weight: 500; }
.l { text-align: left; } .r { text-align: right; } .c { text-align: center; }
.g { border-left: 1px solid var(--strong); }
.sticky { position: sticky; left: 0; background: var(--bg); z-index: 1; }
thead .sticky { background: var(--head); z-index: 2; }
tr.rule > *, tbody.sep > tr:first-child > * { border-top: 2px solid var(--strong); }
tr.section th { background: var(--head); font-style: italic; }
table.doc td, table.doc th { white-space: normal; min-width: 6rem; max-width: 42rem; }
table.doc tbody th { min-width: 9rem; }
.o-e { background: var(--o-e); } .o-t { background: var(--o-t); } .o-w { background: var(--o-w); }
.muted { color: var(--dim); }
sup { font-size: .72em; line-height: 0; }
.filter input { font: inherit; font-size: .95rem; padding: .3rem .5rem; margin-left: .4rem; border: 1px solid var(--strong);
  border-radius: 3px; background: var(--bg); color: var(--fg); width: 16rem; max-width: 100%; }
figure.plot { margin: 1rem 0; padding: .8rem; background: #ffffff; border: 1px solid var(--line); max-width: 66rem; }
figure.plot img { display: block; width: 100%; height: auto; }
footer.site { border-top: 1px solid var(--line); color: var(--muted); font-size: .88rem; }
footer.site p { margin: 1rem 0 2rem; }
@media print { header.site nav, .filter, .skip { display: none; } .table-wrap { overflow: visible; border: 0; } }
"""
JS = """// Filter the rows of a result table: each query is one <tbody data-q="...">.
document.querySelectorAll("input[data-filter]").forEach(function (input) {
  var table = document.getElementById(input.getAttribute("data-filter"));
  if (!table) { return; }
  input.addEventListener("input", function () {
    var words = input.value.trim().toLowerCase().split(/\\s+/).filter(Boolean);
    table.querySelectorAll("tbody").forEach(function (group) {
      var key = (group.getAttribute("data-q") || "").toLowerCase();
      group.hidden = words.length > 0 && !words.some(function (w) { return key.indexOf(w) !== -1; });
    });
  });
});
"""


class Site:
    def __init__(self, results, to):
        self.results, self.to = Path(results), Path(to)
        self.data = {}

    def page(self, name, title, body, section=None, script=False, description=""):
        current = section or name
        nav = "".join('<a href="%s"%s>%s</a>' % (h, ' aria-current="page"' if h == current else "", t) for h, t in NAV)
        plain = re.sub(r"<[^>]+>", "", title)
        text = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(plain)} · SERVAL</title>
<meta name="description" content="{esc(description or "SERVAL: " + plain)}">
<link rel="stylesheet" href="style.css">
</head>
<body>
<a class="skip" href="#main">Skip to the content</a>
<header class="site"><div class="wrap"><a class="brand" href="index.html">SERVAL</a>
<nav aria-label="Site">{nav}</nav>{explore.repo_link()}</div></header>
<main id="main" class="wrap">
<h1>{title}</h1>
{body}
</main>
<footer class="site"><div class="wrap">
<p>SERVAL, generated by <code>scripts/site.py</code> from <code>results/</code> of the <a href="{explore.REPOSITORY}">benchmark repository</a>.</p>
</div></footer>
{'<script src="site.js"></script>' + chr(10) if script else ""}</body>
</html>
"""
        (self.to / name).write_text(JAVA_CLASS.sub(r"\1&#46;", text), encoding="utf-8")
        WRITTEN.append(name)


def caption(text):
    return f'<p class="caption">{text}</p>'


def filter_box(what, example="e.g. q05 or qe15b"):
    return (f'<p class="filter"><label for="f-results">Filter by {what}</label> '
            f'<input id="f-results" type="search" data-filter="results" placeholder="{example}" autocomplete="off"></p>')


def back_links():
    return '<p class="more"><a href="per-query.html">All per-query tables</a> · <a href="outcomes.html">Outcomes</a></p>'


SERVER_NOTE = "<sup>\u2021</sup>: SPARQL server without data, used as the client of the endpoint."
COMUNICA_NOTE = "Comunica: member endpoints addressed by path, since its HTTP client drops the query string of endpoint IRIs."


def runs_label(fed):
    n = CONFIG["federations"][fed]["repetitions"]
    return "median run of %s" % {2: "two", 3: "three"}.get(n, n) if n > 1 else "one run"


def perquery_pages(site, data):
    """The per-query pages; returns {page: (queries, rows, engines)} for the checks."""
    written = {}
    lrb, fs = data["largerdfbench"], data["fedshop200"]
    see = '<a href="index.html#setting">see the setting</a>'
    by_template = lambda a, b: template(a) != template(b)  # noqa: E731

    def cap(fed, what, per, with_bytes, versions, single):
        note = ("A superscript counts the runs with another outcome." if single else
                "Per template: medians over its 10 instances, the time over the correct ones; a superscript counts the "
                "failed instances.")
        return caption(
            f"{FEDS[fed]} as {what}, {per}{' and version (J: var-jou, U: var-uoj)' if versions else ''}: execution "
            f"time (s; {see}), HTTP calls to the endpoints{', and data received (bytes)' if with_bytes else ''} for every "
            f"engine; {runs_label(fed)} per query, a failed run counting as infinitely slow. E: error, T: timeout "
            f"({TIMEOUT}\u202fs), W: wrong answers; the calls{' and data' if with_bytes else ''} of failed runs are in gray. "
            f"{note} {COMUNICA_NOTE} {'' if versions else SERVER_NOTE + ' '}The fastest engine of each row is in bold.")

    reject = "<p>QLever (client) and Virtuoso (client) reject every Value/Service query (see the <a href=\"outcomes.html\">outcomes</a>).</p>"
    pages = [
        ("lrb-service-iri.html", 'LargeRDFBench as iri queries, per query',
         "<p>The iri queries of LargeRDFBench are its queries as written by its "
         "authors, with their source assignment (<a href=\"index.html\">overview</a>).</p>"
         + cap("largerdfbench", 'iri queries', "per query", False, False, True),
         build_rows(lrb, IDS, [SIRI["largerdfbench"]]), IDS, False, False, False),
        ("lrb-value-service.html", "LargeRDFBench as Value/Service queries, per query and version",
         reject + cap("largerdfbench", "Value/Service queries", "per query", True, True, True),
         build_rows(lrb, VS_ENGINES, ["jou", "uoj"]), VS_ENGINES, True, True, False),
        ("fedshop200-service-iri.html", 'FedShop200 as iri queries, per template',
         '<p>Per instance: <a href="fedshop200-service-iri-instances.html">every instance of every template</a>.</p>'
         + cap("fedshop200", 'iri queries', "per template", False, False, False),
         build_rows(fs, IDS, ["pure"], template), IDS, False, False, False),
        ("fedshop200-value-service.html", "FedShop200 as Value/Service queries, per template and version",
         '<p>Per instance: <a href="fedshop200-value-service-instances.html">every instance of every template</a>.</p>'
         + reject + cap("fedshop200", "Value/Service queries", "per template", True, True, False),
         build_rows(fs, VS_ENGINES, ["jou", "uoj"], template), VS_ENGINES, True, True, False),
        ("fedshop200-service-iri-instances.html", 'FedShop200 as iri queries, per instance',
         '<p>Per template: <a href="fedshop200-service-iri.html">medians over the 10 instances</a>.</p>'
         + cap("fedshop200", 'iri queries', "per instance", False, False, True),
         build_rows(fs, IDS, ["pure"], separate=by_template), IDS, False, False, True),
        ("fedshop200-value-service-instances.html", "FedShop200 as Value/Service queries, per instance and version",
         '<p>Per template: <a href="fedshop200-value-service.html">medians over the 10 instances</a>.</p>'
         + reject + cap("fedshop200", "Value/Service queries", "per instance", True, True, True),
         build_rows(fs, VS_ENGINES, ["jou", "uoj"], separate=by_template), VS_ENGINES, True, True, True),
    ]
    for name, title, intro, rows, engines, with_bytes, versions, filt in pages:
        body = (intro + LEGEND + (filter_box("instance") if filt else "")
                + perquery_table(rows, engines, with_bytes, versions) + back_links())
        site.page(name, title, body, section="per-query.html", script=filt, description=re.sub(r"<[^>]+>", "", title))
        written[name] = (len(rows), sum(len(r["lines"]) for r in rows), len(engines))
    return written


def data_files():
    return [f"{fed}-{slug}.csv" for fed, gs in GROUPS.items() for _, slug, _ in gs]


def write_data(site, data):
    (site.to / "data").mkdir()
    rank = {e: k for k, e in enumerate(IDS)}
    counts = {}
    for fed, gs in GROUPS.items():
        for title, slug, forms in gs:
            name = f"{fed}-{slug}.csv"
            lines = ["federation,formulation,query,form,engine_id,engine,outcome,execution_time_s,calls,data_received_mb,runs"]
            for (q, f, e), r in sorted(group_data(data[fed], forms).items(),
                                       key=lambda kv: (order(kv[0][0]), kv[0][1], rank[kv[0][2]])):
                time = "%.3f" % r["time"] if r["outcome"] == "correct" else ""
                lines.append(",".join([FEDS[fed], title, q, f, public_key(e), '"%s"' % LABEL[e], r["outcome"], time,
                                       str(r["requests"]), "%.6f" % r["mb"], " ".join(r["outcomes"])]))
            (site.to / "data" / name).write_text("\n".join(lines) + "\n", encoding="utf-8")
            counts[name] = len(lines) - 1
    return counts


def perquery_index(site):
    files = "".join(f'<li><a href="data/{f}">{esc(f)}</a></li>' for f in data_files())
    n = {fed: len({q for q, f, _ in site.data[fed] if f == SIRI[fed]}) for fed in FEDS}
    body = f"""<p>One table per federation and formulation, for every engine: execution time (s), HTTP calls to the member
endpoints and, for Value/Service queries, data received. Each formulation of a query counts as one query; on FedShop200, a query is
an instance of a template.</p>
<h2>LargeRDFBench ({runs_label("largerdfbench")})</h2>
<ul>
<li><a href="lrb-service-iri.html">iri</a>: the queries as written by the authors of LargeRDFBench, with their source assignment ({n["largerdfbench"]} queries).</li>
<li><a href="lrb-value-service.html">Value/Service</a>: var-jou and var-uoj versions ({2 * n["largerdfbench"]} queries: the {n["largerdfbench"]} queries in two formulations).</li>
</ul>
<h2>FedShop200 ({runs_label("fedshop200")})</h2>
<ul>
<li>iri: <a href="fedshop200-service-iri.html">per template</a> (medians over the 10 instances) and <a href="fedshop200-service-iri-instances.html">per instance</a> ({n["fedshop200"]} queries).</li>
<li>Value/Service: <a href="fedshop200-value-service.html">per template</a> and <a href="fedshop200-value-service-instances.html">per instance</a> ({2 * n["fedshop200"]} queries: the {n["fedshop200"]} queries in two formulations).</li>
</ul>
<h2 id="data">Data</h2>
<p>The median run of every query and engine, as CSV files (one row per query, formulation and engine; execution time in
seconds for correct runs only; data received in MB; <code>runs</code>: the outcomes of all runs of the query). The runs
themselves are in <code>results/</code> of the repository.</p>
<ul>{files}</ul>
"""
    site.page("per-query.html", "Per-query results", body, description="SERVAL: index of the per-query result tables")


def outcomes_page(site, data):
    """Returns {(federation, group title): stats} for the checks."""
    out = {}
    parts = [f"""<p>Outcomes of every engine, per federation and formulation. Each formulation of a query counts as one query (on
FedShop200, a query is an instance of a template); a run is <em>correct</em> when it returns the reference answers, and otherwise
returns <em>wrong answers</em>, ends with an <em>error</em>, or reaches the <em>timeout</em> of {TIMEOUT}\u202fs. An engine's
result on a query is its median run. The <em>virtual best engine</em> picks the fastest correct engine of each query.
Details: <a href="per-query.html">per-query tables</a>; data: <a href="per-query.html#data">CSV files</a>.
The three formulations taken together: <a href="best-formulation.html">the virtual best engine over the three formulations</a>.</p>"""]
    for fed, gs in GROUPS.items():
        st = [(title, stats(group_data(data[fed], forms))) for title, _, forms in gs]
        for title, s in st:
            out[(fed, title)] = s
        head1 = '<th rowspan="2" scope="col" class="l sticky">Engine</th>' + "".join(
            f'<th colspan="4" scope="colgroup" class="c g">{kw(title)} ({s["cases"]})</th>' for title, s in st)
        head2 = "".join('<th scope="col" class="r g"><abbr title="correct">\u2713</abbr></th><th scope="col" class="r">'
                        '<abbr title="wrong answers">W</abbr></th><th scope="col" class="r"><abbr title="error">E</abbr></th>'
                        '<th scope="col" class="r"><abbr title="timeout">T</abbr></th>' for _ in st)
        body = []
        for e in IDS:
            cells = []
            for _, s in st:
                c = s["counts"][e]
                cells += [str(c[o]) if sum(c.values()) else "--" for o in ("correct", "wrong", "error", "timeout")]
            tds = "".join('<td class="r%s">%s</td>' % (" g" if k % 4 == 0 else "", c) for k, c in enumerate(cells))
            body.append(f'<tr><th scope="row" class="l sticky">{engine_head(e)}</th>{tds}</tr>')
        body.append('<tr class="rule"><th scope="row" class="l sticky">Virtual best engine</th>%s</tr>'
                    % "".join('<td colspan="4" class="l g">%d in %.0f\u202fs</td>' % s["vbe"] for _, s in st))
        parts.append(f'<h2 id="{fed}">{FEDS[fed]}</h2>')
        parts.append(caption(f"{FEDS[fed]} ({runs_label(fed)}): queries answered correctly (\u2713), wrong answers (W), errors (E) and "
                             f"timeouts (T) of each engine, per formulation (number of queries under its name), and the "
                             f"queries that the virtual best engine answers correctly, with their total execution time. "
                             f"{COMUNICA_NOTE} {SERVER_NOTE}"))
        parts.append('<div class="table-wrap"><table class="results"><thead><tr>%s</tr><tr>%s</tr></thead><tbody>%s</tbody></table></div>'
                     % (head1, head2, "".join(body)))
        head1 = '<th rowspan="2" scope="col" class="l sticky">Engine</th>' + "".join(
            f'<th colspan="3" scope="colgroup" class="c g">{kw(title)} ({s["cases"]})</th>' for title, s in st)
        head2 = "".join('<th scope="col" class="r g">correct</th><th scope="col" class="r">time (s)</th>'
                        '<th scope="col" class="r">fastest</th>' for _ in st)
        body = []
        for e in IDS:
            tds = []
            for _, s in st:
                k = s["counts"][e]["correct"]
                tds += [f'<td class="r g">{k}</td>', '<td class="r">%s</td>' % ("%.0f" % s["total"][e] if k else "–"),
                        '<td class="r">%s</td>' % (s["fastest"][e] or "–")]
            body.append(f'<tr><th scope="row" class="l sticky">{engine_head(e)}</th>{"".join(tds)}</tr>')
        body.append('<tr class="rule"><th scope="row" class="l sticky">Virtual best engine</th>%s</tr>'
                    % "".join('<td class="r g">%d</td><td class="r">%.0f</td><td class="r">–</td>' % s["vbe"] for _, s in st))
        ties = ", ".join(f"{title}: {s['ties']}" for title, s in st if s["ties"])
        parts.append("<h3>Queries answered correctly, their total execution time, and the queries on which each engine is the fastest</h3>")
        parts.append(caption(
            f"{FEDS[fed]}: number of queries answered correctly per engine, their total execution time (s; from the engine's first "
            "request to its last answer, without start-up and exit; <a href=\"index.html#setting\">see the setting</a>), "
            "and the number of queries on which the engine is the fastest correct engine, i.e., the queries that it "
            "contributes to the virtual best engine."
            + (f" Queries on which several engines share the fastest time ({ties}) are credited to the first of them in the "
               "order of the table." if ties else "")))
        parts.append('<div class="table-wrap"><table class="results"><thead><tr>%s</tr><tr>%s</tr></thead><tbody>%s</tbody></table></div>'
                     % (head1, head2, "".join(body)))
    site.page("outcomes.html", "Outcomes per engine and formulation", "\n".join(parts),
              description="SERVAL: outcomes of every engine on LargeRDFBench and FedShop200")
    return out


# ---- The virtual best engine over the three formulations

FORM_NAME = {"iri": "iri", "jou": "var-jou", "uoj": "var-uoj"}
FED_KEY = {"largerdfbench": "lrb", "fedshop200": "fs"}  # the federations in the addresses of the explorer (explore.js)


def formulation(fed, form):
    """iri, jou or uoj: the formulation of a form of a federation (the iri form is svc or pure)."""
    return "iri" if form == SIRI[fed] else form


def best_formulation(data):
    """{(federation, query): (time, {(engine, formulation)}, {formulation: (time, engine)})} for every query: its
    fastest correct median run over all engines and the three formulations, with every engine and formulation at that
    time, and the fastest correct run of each formulation; time None and an empty set if no run is correct."""
    out = {}
    for fed in FEDS:
        for q in sorted({q for q, _, _ in data[fed]}, key=order):
            best, who, per = None, set(), {}
            for (q2, f, e), r in data[fed].items():
                if q2 != q or r["outcome"] != "correct":
                    continue
                form, t = formulation(fed, f), r["time"]
                if form not in per or (t, IDS.index(e)) < (per[form][0], IDS.index(per[form][1])):
                    per[form] = (t, e)
                if best is None or t < best:
                    best, who = t, {(e, form)}
                elif t == best:
                    who.add((e, form))
            out[(fed, q)] = (best, who, per)
    return out


def best_counts(best):
    """({(engine, formulation): queries}, {engine: queries}, {formulation: queries}): a tie counts for each."""
    cell, engine, form = Counter(), Counter(), Counter()
    for _, who, _ in best.values():
        cell.update(who)
        engine.update({e for e, _ in who})
        form.update({f for _, f in who})
    return cell, engine, form


def explorer_link(fed, q, form, text):
    """A link that opens a query in a formulation in the explorer."""
    return f'<a href="../index.html#fed={FED_KEY[fed]}&amp;form={form}&amp;q={esc(q)}">{text}</a>'


def small(t):
    return f"{t:.2f}" if t < 10 else f"{t:.0f}"


def best_formulation_page(site, data):
    """Returns (best, counts) for the checks."""
    best = best_formulation(data)
    cell, engine, form = best_counts(best)
    answered = sum(1 for t, _, _ in best.values() if t is not None)
    total = sum(t for t, _, _ in best.values() if t is not None)
    ties = sum(1 for _, who, _ in best.values() if len(who) > 1)
    engines = sorted(IDS, key=lambda e: (-engine[e], IDS.index(e)))
    forms = list(FORM_NAME)

    def count(e, f):
        n = cell[(e, f)]
        return f'<a href="#{e}-{f}">{n}</a>' if n else "0"

    body = ["".join([f'<tr><th scope="row" class="l sticky">{engine_head(e)}</th>']
                    + [f'<td class="r{" g" if f == "iri" else ""}">{count(e, f)}</td>' for f in forms]
                    + [f'<td class="r g">{engine[e]}</td></tr>']) for e in engines]
    body.append('<tr class="rule"><th scope="row" class="l sticky">Virtual best engine</th>%s<td class="r g">%d</td></tr>'
                % ("".join(f'<td class="r{" g" if f == "iri" else ""}">{form[f]}</td>' for f in forms), answered))
    parts = [f"""<p>Every query of SERVAL has three formulations: <em>iri</em>, <em>var-jou</em> and <em>var-uoj</em>
(<a href="index.html">overview</a>). The <a href="outcomes.html">outcomes</a> compare the engines per formulation. This page
takes the three formulations together: for each of the {len(best)} queries, the <em>virtual best engine over the three
formulations</em> picks the fastest correct run of all engines and formulations (median runs).</p>""",
             caption(f"The virtual best engine over the three formulations of the {len(best)} queries "
                     f"({', '.join(FEDS.values())}): the number of queries on which an engine, with a formulation, is the "
                     f"fastest correct one of all engines and formulations. The virtual best engine answers {answered} "
                     f"queries in {total:.0f} s. On {ties} queries, several engines or formulations share the fastest "
                     f"time: the query counts for each of them, and once in the column Any. {SERVER_NOTE} "
                     "A number leads to its queries."),
             '<div class="table-wrap"><table class="results"><thead><tr><th scope="col" class="l sticky">Engine</th>'
             + "".join(f'<th scope="col" class="r{" g" if f == "iri" else ""}">{FORM_NAME[f]}</th>' for f in forms)
             + '<th scope="col" class="r g">Any</th></tr></thead><tbody>%s</tbody></table></div>' % "".join(body)]

    # the per-query table
    parts.append('<h2 id="queries">Per query</h2>')
    parts.append(caption(
        "For every query: the engine and the formulation of its fastest correct run, and the fastest correct run of each "
        "formulation, with its execution time (s; <a href=\"index.html#setting\">see the setting</a>) and its engine. The "
        "fastest of the three is in bold; --: no engine answers the query correctly in that formulation. A query or a "
        "time opens the query in the explorer, in that formulation, with the runs of every engine; there, the "
        "query can be switched to its other formulations. "
        "Per-engine results: <a href=\"per-query.html\">per-query tables</a> and the <a href=\"../index.html\">explorer</a>."))
    parts.append(filter_box("query, engine or formulation", "e.g. q05, fedivers or var-jou"))
    rows = ['<div class="table-wrap"><table class="results" id="results"><thead><tr>'
            '<th scope="col" class="l sticky">Query</th><th scope="col" class="l g">Fastest engine</th>'
            '<th scope="col" class="l">Formulation</th>'
            + "".join(f'<th scope="col" class="r g">{FORM_NAME[f]} (s)</th><th scope="col" class="l">engine</th>' for f in forms)
            + "</tr></thead>"]
    for fed in FEDS:
        rows.append(f'<tbody data-q="{esc(FEDS[fed])}"><tr class="section"><th colspan="{3 + 2 * len(forms)}" scope="colgroup" '
                    f'class="l sticky" id="q-{fed}">{FEDS[fed]}</th></tr></tbody>')
        for (fd, q), (t, who, per) in best.items():
            if fd != fed:
                continue
            es = [e for e in IDS if any(w[0] == e for w in who)]
            fs = [f for f in forms if any(w[1] == f for w in who)]
            key = " ".join([q, FEDS[fed]] + [LABEL[e] for e in es] + [FORM_NAME[f] for f in fs])
            tds = []
            for f in forms:
                if f in per:
                    v = explorer_link(fed, q, f, small(per[f][0]))
                    tds.append('<td class="r g">%s</td><td class="l">%s</td>'
                               % (f"<strong>{v}</strong>" if per[f][0] == t else v, engine_head(per[f][1])))
                else:
                    tds.append('<td class="r g">--</td><td class="l muted">--</td>')
            rows.append(f'<tbody data-q="{esc(key)}"><tr><th scope="row" class="l sticky">'
                        f'{explorer_link(fed, q, fs[0] if fs else "iri", esc(q))}</th><td class="l g">{", ".join(engine_head(e) for e in es) or "--"}</td>'
                        f'<td class="l">{", ".join(FORM_NAME[f] for f in fs) or "--"}</td>{"".join(tds)}</tr></tbody>')
    rows.append("</table></div>")
    parts.append("".join(rows))

    # the queries of each cell
    parts.append('<h2 id="cells">Queries per engine and formulation</h2>')
    parts.append("<p>The queries counted in each cell of the first table. A query with a tie is in several lists.</p>")
    for e in engines:
        for f in forms:
            qs = [(fd, q) for (fd, q), (_, who, _) in best.items() if (e, f) in who]
            if not qs:
                continue
            lists = "; ".join(f"{FEDS[fed]}: " + ", ".join(explorer_link(fd, q, f, esc(q)) for fd, q in qs if fd == fed)
                              for fed in FEDS if any(fd == fed for fd, _ in qs))
            parts.append(f'<h3 id="{e}-{f}">{engine_head(e)}, {FORM_NAME[f]} ({len(qs)})</h3><p>{lists}</p>')
    none = [f"{q} ({FEDS[fd]})" for (fd, q), (t, _, _) in best.items() if t is None]
    if none:
        parts.append(f'<h3 id="unanswered">No engine, no formulation ({len(none)})</h3><p>{esc(", ".join(none))}</p>')
    parts.append('<p class="more"><a href="outcomes.html">Outcomes</a> · <a href="per-query.html">All per-query tables</a></p>')
    site.page("best-formulation.html", "The virtual best engine over the three formulations", "\n".join(parts),
              section="outcomes.html", script=True,
              description="SERVAL: for every query, the engine and the formulation of its fastest correct run")
    return best, (cell, engine, form, answered, total)


def check_best_formulation(results, best, counts):
    """The page equals a recomputation from results/summary/cases.csv."""
    cell, engine, form, answered, total = counts
    with open(results / "summary" / "cases.csv", encoding="utf-8") as f:
        cases = [r for r in csv.DictReader(f) if r["engine"] in IDS and r["outcome"] == "correct"
                 and r["federation"] in FEDS and r["form"] in {x for _, _, fs in GROUPS[r["federation"]] for x in fs}]
    t = {}
    for r in cases:
        k = (r["federation"], r["query"])
        t[k] = min(t.get(k, float("inf")), float(r["time"]))
    mine = Counter()
    for r in cases:
        if float(r["time"]) == t[(r["federation"], r["query"])]:
            mine[(r["engine"], formulation(r["federation"], r["form"]))] += 1
    check("best formulation: the virtual best engine equals a recomputation from results/summary/cases.csv",
          (len(t), round(sum(t.values()), 3)) == (answered, round(total, 3)), f"site {(answered, total)}, cases.csv {(len(t), sum(t.values()))}")
    check("best formulation: the count of every engine and formulation equals a recomputation from results/summary/cases.csv",
          +mine == +cell, f"site {dict(cell)}, cases.csv {dict(mine)}")
    check("best formulation: every answered query is in the column Any of at least one engine, and once per formulation it wins with",
          all(who for tt, who, _ in best.values() if tt is not None)
          and sum(form.values()) >= answered and all(engine[e] <= sum(cell[(e, f)] for f in FORM_NAME) for e in IDS))


# ---- Markdown (the documentation of the repository)

def md_inline(s):
    """Inline Markdown: code, bold, links. Relative links to files of the repository become plain text, since the site
    shows no file outside docs/."""
    out, pos = [], 0
    for m in re.finditer(r"`([^`]+)`|\*\*([^*]+)\*\*|\[([^\]]+)\]\(([^)]+)\)", s):
        out.append(esc(s[pos:m.start()]))
        if m.group(1) is not None:
            out.append(f"<code>{esc(m.group(1))}</code>")
        elif m.group(2) is not None:
            out.append(f"<strong>{md_inline(m.group(2))}</strong>")
        elif re.match(r"https?://", m.group(4)):
            out.append(f'<a href="{esc(m.group(4))}">{md_inline(m.group(3))}</a>')
        else:
            out.append(md_inline(m.group(3)))
        pos = m.end()
    out.append(esc(s[pos:]))
    return "".join(out)


def md_cells(line):
    return [c.strip() for c in line.strip().strip("|").split("|")]


def md_table(lines, keep=lambda cells: True):
    rows = [md_cells(line) for line in lines]
    head, body = rows[0], [r for r in rows[2:] if keep(r)]
    th = "".join(f'<th scope="col" class="l">{md_inline(c)}</th>' for c in head)
    trs = "".join("<tr>" + "".join((f'<th scope="row" class="l">{md_inline(c)}</th>' if k == 0 else
                                    f'<td class="l">{md_inline(c)}</td>') for k, c in enumerate(r)) + "</tr>" for r in body)
    return f'<div class="table-wrap"><table class="doc"><thead><tr>{th}</tr></thead><tbody>{trs}</tbody></table></div>'


ITEM = re.compile(r"^(\s*)([-*]|\d+\.) +(.*)$")


def md_blocks(lines):
    """Markdown blocks: headings (### becomes h3), paragraphs, lists (with continuation lines), tables, code."""
    out, i = [], 0
    while i < len(lines):
        line = lines[i]
        if not line.strip():
            i += 1
            continue
        m = re.match(r"^(#+) +(.*)$", line)
        if m:
            level = max(3, min(6, len(m.group(1))))
            out.append(f"<h{level}>{md_inline(m.group(2))}</h{level}>")
            i += 1
            continue
        if line.startswith("```"):
            j = i + 1
            while j < len(lines) and not lines[j].startswith("```"):
                j += 1
            out.append("<pre><code>%s</code></pre>" % esc("\n".join(lines[i + 1:j])))
            i = j + 1
            continue
        if line.lstrip().startswith("|"):
            j = i
            while j < len(lines) and lines[j].lstrip().startswith("|"):
                j += 1
            out.append(md_table(lines[i:j]))
            i = j
            continue
        m = ITEM.match(line)
        if m:
            tag = "ol" if m.group(2)[0].isdigit() else "ul"
            items, j = [], i
            while j < len(lines):
                mm = ITEM.match(lines[j])
                if mm and len(mm.group(1)) == len(m.group(1)):
                    items.append(mm.group(3))
                elif lines[j].strip() and lines[j][:1] in (" ", "\t") and items:
                    items[-1] += " " + lines[j].strip()
                else:
                    break
                j += 1
            out.append(f"<{tag}>" + "".join(f"<li>{md_inline(x)}</li>" for x in items) + f"</{tag}>")
            i = j
            continue
        para, j = [], i
        while j < len(lines) and lines[j].strip() and not re.match(r"^(#+ |```|\s*\||\s*([-*]|\d+\.) )", lines[j]):
            para.append(lines[j].strip())
            j += 1
        out.append(f"<p>{md_inline(' '.join(para))}</p>")
        i = j
    return "\n".join(out)


def md_section(path, title):
    """The lines of a level-2 section of a Markdown file, without its heading."""
    lines = Path(path).read_text(encoding="utf-8").splitlines()
    start = next(k for k, line in enumerate(lines) if line.strip() == "## " + title)
    end = next((k for k in range(start + 1, len(lines)) if lines[k].startswith("## ")), len(lines))
    return lines[start + 1:end]


# ---- index

def human(v):
    if v >= 10_000_000:
        return f"{v / 1e6:,.0f}\u202fM"
    if v >= 1_000_000:
        return f"{v / 1e6:.1f}\u202fM"
    if v >= 10_000:
        return f"{v / 1e3:,.0f}\u202fk"
    return f"{v:,.0f}"


def overlap_note(results):
    """The triples that several members of LargeRDFBench share (results/data-stats/largerdfbench-duplicates*.csv,
    scripts/data_duplicates.py)."""
    d = results / "data-stats"
    if not (d / "largerdfbench-duplicates.csv").exists() or not (d / "largerdfbench-duplicates-shared.csv").exists():
        return ""
    with open(d / "largerdfbench-duplicates.csv", encoding="utf-8") as f:
        members = list(csv.DictReader(f))
    combos = {}
    with open(d / "largerdfbench-duplicates-shared.csv", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            combos.setdefault(r["members"], [int(r["shared_triples"]), []])[1].append((r["predicate"], int(r["triples"])))
    local = lambda p: p.strip("<>").replace("#", "/").rsplit("/", 1)[-1]
    parts = []
    for label, (n, preds) in sorted(combos.items(), key=lambda x: -x[1][0]):
        names = label.split("+")
        where = " and ".join(names) if len(names) == 2 else ", ".join(names[:-1]) + " and " + names[-1]
        top = ", ".join(f"<code>{esc(local(p))}</code>" for p, _ in sorted(preds, key=lambda x: -x[1])[:2])
        parts.append(f"{n:,} in {where} ({top}{', …' if len(preds) > 2 else ''})")
    total = sum(n for n, _ in combos.values())
    repeated = sum(int(r["repeated"]) for r in members)
    return ('<p class="note">The members of LargeRDFBench overlap: ' + f"{total:,} distinct triples are in two or three "
            "members: " + "; ".join(parts) + ". Under <code>SERVICE</code>, each member answers with its own copy; over "
            "the union of the members (the flat query on the endpoint), such a triple counts once per member, so a query "
            "without <code>DISTINCT</code> that matches it can return more rows (L1 and L8 join on "
            "<code>bcr_patient_barcode</code>). The 200 members of FedShop200 share no triple. The dumps also repeat "
            f"lines inside a member ({repeated:,} in LargeRDFBench, 19,920,504 in FedShop200), which loading "
            "removes (<code>results/data-stats/README.md</code>).</p>")


def federations_table(results):
    cols = []
    for fed in ("fedshop200", "largerdfbench"):
        with open(results / "data-stats" / f"{fed}.csv", encoding="utf-8") as f:
            cols.append((FEDS[fed], list(csv.DictReader(f))))
    keys = [("triples", "Triples per member"), ("subjects", "Distinct subjects per member"),
            ("predicates", "Distinct predicates per member"), ("objects", "Distinct objects per member"),
            ("classes", "Classes per member")]
    trs = ['<tr><th scope="row" class="l">Members</th>' + "".join(f'<td class="r">{len(rows)}</td>' for _, rows in cols) + "</tr>",
           '<tr><th scope="row" class="l">Triples</th>' + "".join(
               f'<td class="r">{sum(int(r["triples"]) for r in rows):,}</td>' for _, rows in cols) + "</tr>"]
    for k, label in keys:
        tds = []
        for _, rows in cols:
            v = sorted(int(r[k]) for r in rows)
            tds.append(f'<td class="r">{human(v[0])} / {human(statistics.median(v))} / {human(v[-1])}</td>')
        trs.append(f'<tr><th scope="row" class="l">{label}</th>{"".join(tds)}</tr>')
    head = '<th scope="col" class="l"></th>' + "".join(f'<th scope="col" class="r">{name}</th>' for name, _ in cols)
    note = ('<p class="note">The LargeRDFBench counts are those of the QLever endpoint, which stores numeric literals by value: '
            'two distinct literals of the same numeric value (e.g., <code>xsd:float</code> and <code>xsd:double</code>) are one term. '
            'It merges 222,908 triples of DBPedia-Subset (0.02&nbsp;% of the federation): 42,626,701 triples in the index, against '
            '42,849,609 in the data, as Virtuoso loads it and as the LargeRDFBench authors count it. The other members and FedShop200 '
            'are not affected. The engines and the reference answers read the same endpoint, so the judgement of a run is not '
            'affected, but an answer of the endpoint can differ from the RDF data: query C7 has 92 reference answers, against 112 '
            'in the expected results of the Interoperable Edition (<a href="setup.html">setup</a>).</p>')
    return (caption("The federations: per member, minimum / median / maximum (<code>results/data-stats/</code>, computed on the data of "
                    "the endpoint).")
            + f'<div class="table-wrap"><table class="results"><thead><tr>{head}</tr></thead><tbody>{"".join(trs)}</tbody></table></div>'
            + note + overlap_note(results))


def characteristics_table():
    import characterize
    with contextlib.redirect_stdout(io.StringIO()):
        lrb, fs = characterize.profile("largerdfbench"), characterize.profile("fedshop200")
    cols = [characterize.summary("LRB S", [r for r in lrb if r["q"].startswith("S")]),
            characterize.summary("LRB C", [r for r in lrb if r["q"].startswith("C")]),
            characterize.summary("LRB L", [r for r in lrb if r["q"].startswith("L")]),
            characterize.summary("FedShop200", fs)]
    keys = [k for k in cols[0] if k not in ("label", "n")]
    head = '<th scope="col" class="l"></th>' + "".join(f'<th scope="col" class="r">{esc(c["label"])} ({c["n"]})</th>' for c in cols)
    span = len(cols) + 1
    trs = [f'<tr class="section"><th colspan="{span}" class="l">Base query</th></tr>']
    for k, key in enumerate(keys):
        if k == 4:
            trs.append(f'<tr class="section"><th colspan="{span}" class="l">Source assignment and formulations</th></tr>')
        trs.append(f'<tr><th scope="row" class="l">{kw(key)}</th>' + "".join(f'<td class="r">{esc(c[key])}</td>' for c in cols) + "</tr>")
    return (caption("What an engine receives (<code>scripts/characterize.py</code>; in parentheses: number of queries; LRB S, "
                    "LRB C, LRB L: the simple (S1&ndash;S14), complex (C1&ndash;C10), and large-data (L1&ndash;L8) queries "
                    "of LargeRDFBench). Base query: the query of the federated "
                    "benchmark; shape of its triple patterns joined by shared subjects or objects: star (one term shared by "
                    "all), path (a chain), hybrid (otherwise). <span class=\"kw\">SERVICE</span> clauses: var-jou version, "
                    "one per graph pattern. Median / maximum over the queries, or over the <span class=\"kw\">SERVICE</span> "
                    "clauses; counts are numbers of queries.")
            + f'<div class="table-wrap"><table class="results"><thead><tr>{head}</tr></thead><tbody>{"".join(trs)}</tbody></table></div>')


def engines_section():
    """The introduction and the table of engines/README.md, without the engines that are not released; returns the
    HTML and the engine ids of the table."""
    lines = (ROOT / "engines" / "README.md").read_text(encoding="utf-8").splitlines()
    k = next(i for i, line in enumerate(lines) if line.startswith("# ")) + 1
    intro = []
    while k < len(lines) and not lines[k].lstrip().startswith("|"):
        intro.append(lines[k])
        k += 1
    j = k
    while j < len(lines) and lines[j].lstrip().startswith("|"):
        j += 1
    keep = lambda cells: engine_key(cells[0].strip("`")) not in explore.UNOFFICIAL  # noqa: E731
    shown = [engine_key(md_cells(line)[0].strip("`")) for line in lines[k + 2:j] if keep(md_cells(line))]
    return md_blocks(intro) + md_table(lines[k:j], keep), shown


def index_page(site, data):
    count = lambda fed, f: len({q for q, ff, _ in data[fed] if ff == f})  # noqa: E731
    workloads = ('<div class="table-wrap"><table class="results"><thead><tr><th scope="col" class="l">Federation</th>'
                 '<th scope="col" class="r">iri</th>'
                 '<th scope="col" class="r">var-jou (JoU)</th><th scope="col" class="r">var-uoj (UoJ)</th></tr></thead><tbody>'
                 + "".join(f'<tr><th scope="row" class="l">{FEDS[fed]}</th>'
                           + "".join(f'<td class="r">{count(fed, f) or "–"}</td>' for f in (SIRI[fed], "jou", "uoj"))
                           + "</tr>" for fed in ("largerdfbench", "fedshop200"))
                 + "</tbody></table></div>")
    templates = {template(q) for q, _, _ in data["fedshop200"]}
    engines_html, shown = engines_section()
    e_cpus, x_cpus = CONFIG["endpoint"]["cpus"], CONFIG["engines"]["cpus"]
    # the container of the runs in results/ (results/SETUP.md; 24 GB for the campaign of 2026-11)
    memory = "16\u202fGB"
    reps = sorted({CONFIG["federations"][f]["repetitions"] for f in FEDS})
    rep_text = {1: "once", 2: "twice", 3: "three times"}.get(reps[0], f"{reps[0]} times") if len(reps) == 1 else \
        " or ".join(map(str, reps)) + " times"
    body = f"""<p class="lead">SERVAL (<strong>SERV</strong>ice/<strong>VAL</strong>ues) is a benchmark for the execution of
SPARQL <span class="kw">SERVICE</span> queries. It takes the queries of two federated benchmarks: those of FedShop with
their exact source assignment, i.e., for each query, the members of the federation that contribute to its answers, and
those of LargeRDFBench as written by its authors, with their own source assignment. It writes each query in several formulations that must return the same answers, runs existing
engines, as they are, on all of them against frozen federations, and checks every answer against reference answers.</p>
<p>These pages give the results in <code>results/</code> of the benchmark repository, for the {len(IDS)} engines below. The
<a href="../index.html">explorer</a> shows the same results interactively.</p>
<h2>Contents</h2>
<ul>
<li><a href="outcomes.html">Outcomes</a>: correct, wrong, error and timeout counts per engine, federation and formulation, and the virtual best engine.</li>
<li><a href="per-query.html">Per-query results</a>: execution time, HTTP calls and data received for every query, instance and engine, and the data as CSV files.</li>
<li><a href="figures.html">Figures</a>: queries answered correctly within a given execution time, number of calls, or amount of data.</li>
<li><a href="strategies.html">Strategies</a>: the strategies of the engines, inferred from the requests they send, and what they cost the endpoint.</li>
<li><a href="s6.html">Query S6</a>: LargeRDFBench S6 as written and as Value/Service queries.</li>
<li><a href="setup.html">Setup</a>: the exact setup of the experiment behind these results: the machine, the data, the images and the version of every engine, the command of every component, and the commit of each step.</li>
<li><a href="protocol.html">Protocol</a>: the endpoint, a run, and the measures.</li>
<li><a href="../index.html">Explorer</a>: every query of every engine, interactively, with the failure messages, the queries, and the reference answers.</li>
</ul>
<h2>Federations</h2>
{federations_table(site.results)}
<h2>Queries and formulations</h2>
<p>LargeRDFBench provides its simple (S1–S14), complex (C1–C10) and large (L1–L8) queries; FedShop200 provides {len(templates)} query
templates with 10 instances each. The same source assignment is written in several formulations, which must return the
same answers but are executed differently:</p>
<dl>
<dt>iri</dt>
<dd>Each graph pattern is copied once per member that contributes to it, inside a <span class="kw">SERVICE</span> clause
with that member as constant endpoint, and the copies are combined with <span class="kw">UNION</span>. For FedShop200,
these queries are unfolded from the var-jou queries (<code>scripts/unfold_values.py</code>). For LargeRDFBench, they
are the queries as written by its authors, with their own source assignment, which is not exact: C4 loses answers with
it, and S6, for instance, also addresses SWDFood and NYT, which contribute no answer (<a href="s6.html">query S6</a>);
its var-jou and var-uoj queries are generated from them (<code>scripts/lrb_formulations.py</code>).</dd>
<dt>var-jou (join over union, JoU; J in the tables)</dt>
<dd>Each <span class="kw">SERVICE</span> clause has a variable as endpoint, bound by its own single-variable
<span class="kw">VALUES</span> clause that lists the members of its graph pattern.</dd>
<dt>var-uoj (union over join, UoJ; U in the tables)</dt>
<dd>A multi-variable <span class="kw">VALUES</span> clause enumerates the combinations of members that contribute to the
answers, one row per combination.</dd>
</dl>
<p>Number of queries per formulation:</p>
{workloads}
{characteristics_table()}
<h2>Engines</h2>
{engines_html}
<p>QLever and Virtuoso run as clients of the endpoint: SPARQL servers without data, which execute the
<span class="kw">SERVICE</span> clauses of the queries they receive. FeDivers-exec, the modified FedX of the FeDivers experiments, is an
adapted engine, reported next to the original.</p>
<h2 id="setting">Setting</h2>
<ul>
<li><strong>Runs.</strong> Every engine runs every query in every formulation, in its default configuration, one engine
at a time, with a timeout of {TIMEOUT}\u202fs per run. The endpoint runs on {cores(e_cpus)} cores, each engine in a
container on {cores(x_cpus)} other cores with {memory} of memory.</li>
<li><strong>Execution time.</strong> The reported time of a run is its execution time: from the arrival of the engine's
first request at the endpoint proxy to the last write of its answers. It leaves out the start-up of the engine's runtime
and the exit of its process; the timeout applies to the whole process.</li>
<li><strong>Repetitions.</strong> Every engine runs every query {rep_text}, and each pair is represented by its median run, a failed run
counting as infinitely slow.</li>
<li><strong>Endpoint.</strong> Each federation is emulated by one QLever server in which each member is a named graph,
behind a proxy that exposes one endpoint per member and logs every request. The server executes at most
{CONFIG["endpoint"]["cap"]} queries at once, the proxy queues the others, and the result cache is disabled. Before each
run, the harness waits until the endpoint is idle (<a href="protocol.html">protocol</a>).</li>
<li><strong>Correctness.</strong> The reference answers of a query are those of its iri query with every
<span class="kw">SERVICE</span> clause evaluated as <span class="kw">GRAPH</span> on its member (neither federation has
blank nodes that two <span class="kw">SERVICE</span> clauses could join on). Answers are compared as multisets: each
solution must occur as often as in the reference; numbers are compared by value; for a query with
<span class="kw">LIMIT</span>, any answer of the right size included in the answers without
<span class="kw">LIMIT</span> is accepted.</li>
<li><strong>Calls and data.</strong> HTTP calls to the member endpoints and bytes received by the engine, from the log
of the proxy.</li>
</ul>"""
    site.page("index.html", 'SERVAL: Benchmarking the Execution of SPARQL <span class="kw">SERVICE</span> Queries', body,
              description="SERVAL, a benchmark for the execution of SPARQL SERVICE queries: results")
    return shown


# ---- figures

def figures_page(site, data):
    import matplotlib
    matplotlib.use("Agg")
    matplotlib.rcParams["svg.fonttype"] = "none"
    matplotlib.rcParams["svg.hashsalt"] = "serval"  # the same ids on every run
    import matplotlib.pyplot as plt
    (site.to / "figures").mkdir()
    measures = [("cactus", "Execution time", "execution time (s)", "time", 0.01, "virtual best engine"),
                ("cactus-calls", "HTTP calls", "HTTP calls", "requests", 1, "fewest calls"),
                ("cactus-data", "Data received", "data received (bytes)", "bytes", 100, "least data")]
    forms = [(None, "iri"), ("jou", "var-jou"), ("uoj", "var-uoj")]  # None: the iri form (SIRI)
    values = {"time": lambda r: r["time"], "requests": lambda r: r["requests"], "bytes": lambda r: r["mb"] * 1e6}
    styles = {e: (color, dash) for e, _, color, dash in ENGINES}
    body = ["""<p>Each curve shows, for one engine, the values of the queries it answers correctly, in increasing order, per
federation (rows) and formulation (columns): the further right and the lower a curve, the more queries the engine
answers correctly and the less it spends. The dotted curve takes, for each query, the best value among the correct
engines. Each value is that of the median run of the repetitions; times below 0.01\u202fs are drawn at 0.01\u202fs, calls from 1, data from 100 bytes.
The iri queries of LargeRDFBench are its queries as written.</p>"""]
    drawn = {}
    for name, title, axis, key, floor, dotted in measures:
        value = values[key]
        fig, axes = plt.subplots(2, 3, figsize=(10.5, 6.2), sharey="row", squeeze=False)
        for i, fed in enumerate(("largerdfbench", "fedshop200")):
            for j, (form, ftitle) in enumerate(forms):
                form = form or SIRI[fed]
                ax = axes[i][j]
                rows = {k: r for k, r in data[fed].items() if k[1] == form and r["outcome"] == "correct"}
                best = {}
                for (q, f, e), r in rows.items():
                    best[q] = min(best.get(q, float("inf")), value(r))
                if best:
                    v = sorted(max(x, floor) for x in best.values())
                    ax.step(range(1, len(v) + 1), v, where="post", color="#1b1b1b", linewidth=1.0, linestyle=":", label=dotted)
                for e in IDS:
                    v = sorted(max(value(r), floor) for (q, f, ee), r in rows.items() if ee == e)
                    drawn[(name, fed, form, e)] = len(v)
                    if not v:
                        continue
                    color, dash = styles[e]
                    ls = (0, tuple(float(x) for x in dash.split())) if dash else "-"
                    ax.step(range(1, len(v) + 1), v, where="post", color=color, linewidth=1.3, linestyle=ls, label=LABEL[e])
                ax.set_yscale("log")
                ax.grid(True, which="major", color="#d9d9d6", linewidth=0.5)
                ax.set_title(f"{FEDS[fed]}, {ftitle}", fontsize=9)
                if i == 1:
                    ax.set_xlabel("queries answered correctly", fontsize=8)
                if j == 0:
                    ax.set_ylabel(axis, fontsize=8)
                ax.tick_params(labelsize=7)
                if key == "time":
                    ax.axhline(TIMEOUT, color="#8b8b86", linewidth=0.6, linestyle="--")
        handles, labels = [], []
        for ax in axes.flat:
            for h, label in zip(*ax.get_legend_handles_labels()):
                if label not in labels:
                    handles.append(h)
                    labels.append(label)
        fig.legend(handles, labels, loc="lower center", ncol=5, fontsize=7, frameon=False)
        fig.tight_layout(rect=(0, 0.08, 1, 1))
        fig.savefig(site.to / "figures" / f"{name}.svg", metadata={"Date": None})
        fig.savefig(site.to / "figures" / f"{name}.pdf", metadata={"CreationDate": None})
        plt.close(fig)
        body.append(f'<h2 id="{name}">{title}</h2><figure class="plot"><img src="figures/{name}.svg" alt="Cactus plots: queries '
                    f'answered correctly within a given {axis.split(" (")[0]}, per federation (LargeRDFBench, FedShop200) and '
                    f'formulation (iri, var-jou, var-uoj), one curve per engine, and the {dotted}." '
                    f'width="1000"></figure><p><a href="figures/{name}.pdf">The figure as PDF</a>.</p>')
    body.append('<p>The numbers behind each curve are in the <a href="per-query.html">per-query tables</a> and their '
                '<a href="per-query.html#data">CSV files</a>.</p>')
    site.page("figures.html", "Queries answered correctly within a given time, number of calls, or amount of data", "".join(body),
              description="SERVAL: cactus plots of every engine per federation and formulation")
    return drawn


# ---- strategies

def trace_sample(results):
    """The trace sample: its strategies (results/traces/*-features.csv) and its per-run metrics (LargeRDFBench r1, and
    instance a of FedShop200 r1, written to a temporary file)."""
    features = [results / "traces" / "lrb-features.csv", results / "traces" / "fs-features.csv"]
    tmp = Path(tempfile.mkdtemp(prefix="serval-site-"))
    with open(results / "fedshop200" / "r1" / "trace-runs.csv", encoding="utf-8") as f:
        fs_rows = [r for r in csv.DictReader(f) if r["query"].endswith("a")]
    with open(tmp / "fs-runs.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(fs_rows[0]))
        w.writeheader()
        w.writerows(fs_rows)
    # LargeRDFBench: the runs of its workloads only (trace_metrics.py reads PATH=FORMS)
    lrb = "%s=%s" % (results / "largerdfbench" / "r1" / "trace-runs.csv", ",".join(sorted(reported_forms("largerdfbench"))))
    return features, [lrb, tmp / "fs-runs.csv"], tmp


def strategies_page(site):
    import infer_strategy
    import trace_metrics
    features, runs, tmp = trace_sample(site.results)
    exclude = set(explore.UNOFFICIAL)
    with contextlib.redirect_stdout(io.StringIO()):
        rows = infer_strategy.summary([str(p) for p in features], None, None, exclude)
        trace_metrics.latex([str(p) for p in runs], str(tmp / "work.tex"), exclude)
    work = [[c.strip().replace("{,}", ",").replace("\\%", "%") for c in line.rstrip().rstrip("\\").split(" & ")]
            for line in (tmp / "work.tex").read_text().splitlines() if line.strip()]
    shutil.rmtree(tmp)
    per_engine = Counter()
    for f in features:
        with open(f, encoding="utf-8") as fh:
            per_engine.update(r["engine"] for r in csv.DictReader(fh) if r["engine"] not in exclude)
    shown = [r for r in rows if r["runs_with_requests"]]
    blocks = [m for m in ("values", "union", "filter") if any(r["runs_" + m] for r in shown)]
    heads = {"values": '<span class="kw">VALUES</span>', "union": '<span class="kw">UNION</span>',
             "filter": '<span class="kw">FILTER</span>'}
    trs, previous = [], None
    for r in shown:
        def blk(m):
            k = r["runs_" + m]
            if not k:
                return "–"
            b = r.get(m + "_block", "")
            return f"{k}" + (f" ({b:g})" if b != "" and m != "substitution" else "")
        pushed = [x for x, key in (("F", "pushed_filter"), ("D", "pushed_distinct"), ("L", "pushed_limit"),
                                   ("O", "pushed_order")) if r["runs_" + key]]
        cells = [str(r["runs_with_requests"]), f"{round(r['median_requests']):,}",
                 str(r["runs_unbound"]) if r["runs_unbound"] else "–", blk("substitution"), *[blk(m) for m in blocks],
                 ", ".join(f"{k} {x}" for k, x in ((r["runs_with_count"], "C"), (r["runs_with_ping"], "L")) if k) or "–",
                 f"{r['repeated_share']:.0%}" if r["repeated_share"] else "–",
                 str(r["runs_merged"]) if r["runs_merged"] else "–",
                 f"{r['median_max_parallel']:g}/{r['max_parallel']}", ", ".join(pushed) or "–",
                 f"{r['star_share']:.0%}" if r["star_share"] else "–"]
        name = esc(LABEL.get(r["engine"], r["engine"])) if r["engine"] != previous else ""
        trs.append(f'<tr{attr("class", "rule" if previous and r["engine"] != previous else "")}>'
                   f'<th scope="row" class="l">{name}</th><td class="l">{kw(r["group"])}</td>'
                   + "".join(f'<td class="r">{c}</td>' for c in cells) + "</tr>")
        previous = r["engine"]
    head = ('<tr><th rowspan="2" scope="col" class="l">Engine</th><th rowspan="2" scope="col" class="l">Formulation</th>'
            '<th rowspan="2" scope="col" class="r">Runs</th><th rowspan="2" scope="col" class="r">Requests</th>'
            f'<th colspan="{2 + len(blocks)}" scope="colgroup" class="c g">Runs by binding mechanism</th>'
            '<th rowspan="2" scope="col" class="r g">Probes</th><th rowspan="2" scope="col" class="r">Repeated</th>'
            '<th rowspan="2" scope="col" class="r">Merged</th><th rowspan="2" scope="col" class="r">Parallel</th>'
            '<th rowspan="2" scope="col" class="r">Pushed</th><th rowspan="2" scope="col" class="r"><code>*</code></th></tr>'
            '<tr><th scope="col" class="r g">none</th><th scope="col" class="r">subst.</th>'
            + "".join(f'<th scope="col" class="r">{heads[m]}</th>' for m in blocks) + "</tr>")
    n_runs = "/".join(map(str, sorted(set(per_engine.values()))))
    strategies = (caption(
        f"Strategies of the engines, inferred from the requests they send to the endpoint ({n_runs} runs per engine; "
        "iri includes LargeRDFBench as written). Runs: runs with at least one data "
        "request; requests: median number of data requests per run. A request is bound if it contains a constant that the "
        "query does not contain; each run is counted under the mechanism of most of its bound requests: none (no bound "
        "request: each <span class=\"kw\">SERVICE</span> clause is fetched as it is), substitution (one binding per "
        "request), or a block of bindings (in parentheses: median block size). Probes: runs with cardinality probes (C: "
        "<span class=\"kw\">COUNT</span>) or liveness probes (L: <span class=\"kw\">LIMIT</span> 1 on a pattern unrelated "
        "to the query). Repeated: share of the requests identical to an earlier request of the run. Merged: runs with "
        "requests that combine several <span class=\"kw\">SERVICE</span> clauses of the query. Parallel: median and maximum "
        "number of requests in progress at once. Pushed: runs whose requests contain a <span class=\"kw\">FILTER</span> "
        "(F), <span class=\"kw\">DISTINCT</span> (D), <span class=\"kw\">LIMIT</span> (L), or "
        "<span class=\"kw\">ORDER BY</span> (O) that no <span class=\"kw\">SERVICE</span> clause of the query contains. "
        "<code>*</code>: share of the requests that project all variables.")
        + f'<div class="table-wrap"><table class="results"><thead>{head}</thead><tbody>{"".join(trs)}</tbody></table></div>')
    whead = ('<tr><th rowspan="2" scope="col" class="l">Engine</th><th rowspan="2" scope="col" class="r">Data requests</th>'
             '<th colspan="2" scope="colgroup" class="c g">Repeated</th><th rowspan="2" scope="col" class="r g">Probes work</th>'
             '<th rowspan="2" scope="col" class="r">Queue / work</th><th rowspan="2" scope="col" class="r">Busy</th>'
             '<th rowspan="2" scope="col" class="r">Work (s)</th><th rowspan="2" scope="col" class="r">kB / answer</th></tr>'
             '<tr><th scope="col" class="r g">requests</th><th scope="col" class="r">work</th></tr>')
    wtrs = "".join(f'<tr><th scope="row" class="l">{esc(c[0])}</th>' + "".join(
        f'<td class="r{" g" if k in (1, 3) else ""}">{esc(x)}</td>' for k, x in enumerate(c[1:])) + "</tr>" for c in work)
    cost = (caption(
        "What the engines cost the endpoint (the same runs, from the trace of the proxy; <code>scripts/trace_metrics.py</code>). "
        "Repeated: data requests identical to an earlier request of the same run to the same member, as a share of the data "
        "requests and of the endpoint's work, i.e., the sum of the service times of the requests. Probes work: the share of "
        "the work spent on probes. Queue / work: the time the requests waited in the proxy's queue per second of work. "
        "Busy: median share of the execution time of a correct run during which a request of the run is at the endpoint. "
        "kB / answer: median over correct runs.")
        + f'<div class="table-wrap"><table class="results"><thead>{whead}</thead><tbody>{wtrs}</tbody></table></div>')
    body = ("""<p>What each engine does, as the endpoint sees it. The proxy writes the full text of every request
(<a href="protocol.html">protocol</a>); <code>scripts/infer_strategy.py</code> classifies the requests of each run against
its query. The runs are the trace sample: the first run of every LargeRDFBench query and the run of instance a of every
FedShop200 template (<code>results/traces/</code>).</p>"""
            + f'<h2>Strategies</h2>{strategies}<h2 id="work">Cost for the endpoint</h2>{cost}')
    site.page("strategies.html", "Strategies of the engines", body,
              description="SERVAL: strategies of the engines, inferred from their requests")
    return {r["engine"] for r in rows}, [c[0] for c in work], per_engine


# ---- S6

def s6_page(site, data):
    lrb = data["largerdfbench"]
    reps = sorted((site.results / "largerdfbench").glob("motivation-r*"), key=lambda d: int(d.name.split("-r")[1]))
    motivation = median_runs(reps)
    cols = [("svc", "as written (iri)", lrb), ("jou", "var-jou", motivation),
            ("uoj", "var-uoj", motivation)]
    best = {}
    for f, _, src in cols:
        t = [src[("S6", f, e)]["time"] for e in IDS if ("S6", f, e) in src and src[("S6", f, e)]["outcome"] == "correct"]
        best[f] = min(t) if t else None
    trs, present = [], set()
    for e in IDS:
        tds = []
        for f, _, src in cols:
            r = src.get(("S6", f, e))
            if r is None:
                tds.append('<td class="r g">--</td><td class="r">--</td><td class="r">--</td>')
                continue
            present.add((e, f))
            text, t, _, _, failed, title = cell([r])
            klass = "r g" + (" " + outcome_class(text) if failed else "")
            if t is not None and t == best[f]:
                text = f"<strong>{text}</strong>"
            muted = ' class="r muted"' if failed else ' class="r"'
            mb = "0" if not r["mb"] else f"{r['mb']:.2f}" if r["mb"] < 1 else f"{r['mb']:.1f}" if r["mb"] < 10 else f"{r['mb']:.0f}"
            tds.append(f'<td class="{klass}"{attr("title", title)}>{text}</td><td{muted}>{r["requests"]:,}</td><td{muted}>{mb}</td>')
        trs.append(f'<tr><th scope="row" class="l">{engine_head(e)}</th>{"".join(tds)}</tr>')
    table = ('<div class="table-wrap"><table class="results"><thead><tr><th rowspan="2" scope="col" class="l">Engine</th>'
             + "".join(f'<th colspan="3" scope="colgroup" class="c g">{t}</th>' for _, t, _ in cols) + "</tr><tr>"
             + '<th scope="col" class="r g">s</th><th scope="col" class="r">calls</th><th scope="col" class="r">MB</th>' * 3
             + f'</tr></thead><tbody>{"".join(trs)}</tbody></table></div>')
    truth = site.results / "largerdfbench" / "motivation-truth" / "ground-truth.log"
    ref = set(re.findall(r"S6-\w+ (\d+) rows", truth.read_text())) if truth.exists() else set()
    queries = []
    for f, title in (("svc", 'As written, with <span class="kw">SERVICE</span> and <span class="kw">UNION</span>'),
                     ("jou", "As a var-jou query"), ("uoj", "As a var-uoj query")):
        p = (ROOT / "queries" / "largerdfbench" / "as-written" / "S6.rq" if f == "svc" else
             ROOT / "queries" / "largerdfbench" / "motivation" / f"S6-{f}.rq")
        if p.exists():
            queries.append(f"<h3>{title}</h3><pre><code>{esc(p.read_text(encoding='utf-8').strip())}</code></pre>")
    answers = f" ({ref.pop()} reference answers)" if len(ref) == 1 else ""
    body = (f"""<p>Query S6 of LargeRDFBench finds the artists based in Germany across four endpoints: Jamendo and SWDFood
for artists and their locations, GeoNames and NYT for places in Germany. On the data, only Jamendo and GeoNames contribute
to the answers{answers}. The table shows how the engines execute it as written by the authors of LargeRDFBench, and as
var-jou and var-uoj queries that keep the same four endpoints.</p>"""
            + caption(f"LargeRDFBench S6 with the source assignment of its authors, in three formulations "
                      f"({runs_label('largerdfbench')}; timeout {TIMEOUT}\u202fs): execution time (s; "
                      "<a href=\"index.html#setting\">see the setting</a>), HTTP calls to the endpoints, and data received "
                      "(MB). E: error, T: timeout, W: wrong answers; the calls and data of failed runs are in gray; a "
                      "superscript counts the runs with another outcome. The fastest engine of each formulation is in bold. "
                      f"{COMUNICA_NOTE} {SERVER_NOTE}")
            + LEGEND + table
            + "<h2>The queries</h2><p>The query files as run: <code>queries/largerdfbench/as-written/S6.rq</code> and "
              "the Value/Service versions in <code>queries/largerdfbench/motivation/</code>.</p>" + "".join(queries))
    site.page("s6.html", "LargeRDFBench query S6", body,
              description="SERVAL: LargeRDFBench S6 as written and as Value/Service queries")
    return present


# ---- protocol

def protocol_page(site):
    readme = ROOT / "benchmark" / "README.md"
    parts = [("1. Federations and endpoint", "endpoint", "Federations and endpoint"), ("4. A run", "run", "A run"),
             ("5. Measures", "measures", "Measures")]
    body = ['<p class="note">From <code>benchmark/README.md</code> of the repository, which also lists the queries and '
            "the containers with their exact commands. Paths are those of the repository.</p>"]
    for section, anchor, title in parts:
        body.append(f'<h2 id="{anchor}">{title}</h2>')
        body.append(md_blocks(md_section(readme, section)))
    site.page("protocol.html", "The SERVAL protocol: endpoint, runs, and measures", "\n".join(body),
              description="SERVAL: the endpoint, a run, and the measures")


def setup_page(site):
    """results/SETUP.md as a page: the exact setup of the experiment behind the results."""
    path = site.results / "SETUP.md"
    lines = path.read_text(encoding="utf-8").splitlines()
    first = next(k for k, line in enumerate(lines) if line.startswith("## "))
    body = ['<p class="note">From <code>results/SETUP.md</code> of the repository. Paths are those of the '
            "repository.</p>", md_blocks([line for line in lines[:first] if not line.startswith("# ")])]
    for line in lines[first:]:
        if line.startswith("## "):
            title = line[3:].strip()
            anchor = re.sub(r"[^a-z0-9]+", "-", re.sub(r"\(.*?\)", "", title.lower())).strip("-")
            body.append(f'<h2 id="{anchor}">{md_inline(title)}</h2>')
            body.append(md_blocks(md_section(path, title)))
    site.page("setup.html", "The experiment behind the results: exact setup", "\n".join(body),
              description="SERVAL: the exact setup of the experiment behind the results")


def check_setup(results, out_dir):
    """Every table row, command line and code span of results/SETUP.md is on the setup page."""
    md = (results / "SETUP.md").read_text(encoding="utf-8")
    page = html.unescape(re.sub(r"<[^>]+>", "", (out_dir / "setup.html").read_text(encoding="utf-8")))
    page = re.sub(r"\s+", " ", page)
    rows = [line for line in md.splitlines() if line.startswith("|") and not re.match(r"^\|[-| ]+\|$", line)]
    missing = [r for r in rows if not all(re.sub(r"`|\*\*", "", c).strip() in page for c in r.strip("|").split("|"))]
    code, fenced = [], False
    for line in md.splitlines():
        if line.startswith("```"):
            fenced = not fenced
        elif fenced:
            code.append(line.strip())
    missing += [c for c in code if c not in page]
    spans = re.findall(r"`([^`]+)`", re.sub(r"```.*?```", "", md, flags=re.S))
    missing += [s for s in spans if re.sub(r"\s+", " ", s) not in page]
    check("the setup page shows every table row, command and code span of results/SETUP.md", not missing,
          f"missing: {missing[:3]}")


# ----------------------------------------------------------------------------------------------------------------------
# Checks

def check_outcomes(results, out):
    """The counts of every engine equal results/summary/outcomes.md; the virtual best engine over the engines of the
    site equals a recomputation from results/summary/cases.csv."""
    md = (results / "summary" / "outcomes.md").read_text(encoding="utf-8")
    by_label = {label: e for e, label in summarize.NAMES.items()}
    counts = defaultdict(Counter)
    for sec in re.split(r"^## ", md, flags=re.M)[1:]:
        m = re.match(r"(\w+), ([\w-]+) \(", sec)
        if not m:
            continue
        for line in sec.splitlines():
            cells = md_cells(line)
            if len(cells) == 7 and cells[0] in by_label:
                counts[(m.group(1), m.group(2), by_label[cells[0]])] = Counter(
                    correct=int(cells[1]), wrong=int(cells[2]), error=int(cells[3]), timeout=int(cells[4]))
    workloads = {"svc": "as-written", "pure": "service-iri", "jou": "gp-aware", "uoj": "result-aware"}
    with open(results / "summary" / "cases.csv", encoding="utf-8") as f:
        cases = [r for r in csv.DictReader(f) if r["engine"] in IDS]
    for fed, gs in GROUPS.items():
        for title, _, forms in gs:
            s = out[(fed, title)]
            for e in IDS:
                want = sum((counts[(fed, workloads[f], e)] for f in forms), Counter())
                mine = +s["counts"][e]
                check(f"outcomes {FEDS[fed]} {title} {LABEL[e]}: counts equal results/summary/outcomes.md",
                      mine == +want, f"site {dict(mine)}, outcomes.md {dict(want)}")
            best = {}
            for r in cases:
                if r["federation"] == fed and r["form"] in forms and r["outcome"] == "correct":
                    k = (r["query"], r["form"])
                    best[k] = min(best.get(k, float("inf")), float(r["time"]))
            check(f"outcomes {FEDS[fed]} {title}: virtual best engine equals a recomputation from results/summary/cases.csv",
                  (len(best), round(sum(best.values()), 3)) == (s["vbe"][0], round(s["vbe"][1], 3)),
                  f"site {s['vbe']}, cases.csv {(len(best), sum(best.values()))}")


def check_links(to):
    pages = {p.resolve(): p.read_text(encoding="utf-8") for p in to.rglob("*.html")}
    ids = {p: set(re.findall(r'\bid="([^"]+)"', t)) for p, t in pages.items()}
    bad = []
    for p, text in pages.items():
        for target in re.findall(r'\b(?:href|src)="([^"]+)"', text):
            if re.match(r"(https?:|mailto:)", target):
                continue
            path, _, anchor = target.partition("#")
            dest = (p.parent / path).resolve() if path else p
            if not dest.exists():
                bad.append(f"{p.name} -> {target}")
            elif anchor and dest.suffix == ".html" and "=" not in anchor:  # with "=": a view of the explorer
                known = ids.get(dest) or set(re.findall(r'\bid="([^"]+)"', dest.read_text(encoding="utf-8")))
                if anchor not in known:
                    bad.append(f"{p.name} -> {target} (no anchor)")
    check("every internal link and image resolves, anchors included", not bad, "; ".join(bad[:10]))
    explorer = to.parent / "index.html"
    check("the explorer (docs/index.html) links to the site",
          explorer.exists() and 'href="site/index.html"' in explorer.read_text(encoding="utf-8"))
    text = explorer.read_text(encoding="utf-8") if explorer.exists() else ""
    menu = re.search(r'<header class="site">.*?</header>', text, re.S)
    want = ["index.html" if h == "../index.html" else "site/" + h for h, _ in NAV]
    pages = sorted(to.glob("*.html"))
    check("every page of the site and the explorer link to the repository in their banner",
          all(f'<a class="repo" href="{explore.REPOSITORY}">' in p.read_text(encoding="utf-8") for p in pages + [explorer]),
          ", ".join(p.name for p in pages + [explorer] if explore.REPOSITORY not in p.read_text(encoding="utf-8")))
    check("the explorer shows the banner of the site, with every entry of its menu",
          bool(menu) and re.findall(r'href="([^"]+)"', "".join(re.findall(r'<nav[^>]*>.*?</nav>', menu.group(0), re.S)))
          == want)


def check_files(to):
    hits = []
    for p in to.rglob("*"):
        if p.is_file() and p.suffix in (".html", ".csv", ".css", ".js", ".svg"):
            text = p.read_text(encoding="utf-8", errors="replace")
            hits += [f"{p.relative_to(to)}: {m.group(0)}" for m in FORBIDDEN.finditer(text)]
            hits += [f"{p.relative_to(to)}: {e}" for e in explore.UNOFFICIAL if e in text]
    check("no file of the site names an engine that is not released, a private address, or a local path", not hits,
          "; ".join(hits[:10]))
    java = sorted(p.name for p in to.rglob("*.html") if JAVA_CLASS.search(p.read_text(encoding="utf-8")))
    check("no page names a qualified Java class in full (GLiCID's web proxy rejects such a page)", not java,
          ", ".join(java))


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--results", default=str(ROOT / "results"))
    p.add_argument("--to", default=str(ROOT / "docs" / "site"))
    a = p.parse_args()
    site = Site(a.results, a.to)
    if site.to.exists():
        shutil.rmtree(site.to)
    site.to.mkdir(parents=True)
    (site.to / "style.css").write_text(CSS, encoding="utf-8")
    (site.to / "site.js").write_text(JS, encoding="utf-8")
    data = {fed: load_fed(site.results, fed) for fed in FEDS}
    site.data = data
    for fed in FEDS:
        engines = {e for _, _, e in data[fed]}
        check(f"{FEDS[fed]}: the median runs have exactly the {len(IDS)} engines of the site", engines == set(IDS),
              f"{sorted(engines)}")
        n = len({(q, f) for q, f, _ in data[fed]})
        check(f"{FEDS[fed]}: every query ({n}) has every engine", len(data[fed]) == n * len(IDS), f"{len(data[fed])} rows")
    shown = index_page(site, data)
    check("index: the engines table lists the engines of the site", sorted(shown) == sorted(IDS), f"{shown}")
    out = outcomes_page(site, data)
    best, best_n = best_formulation_page(site, data)
    for name, (queries, lines, engines) in perquery_pages(site, data).items():
        check(f"{name}: {queries} queries, {lines} rows, {engines} engines", queries > 0 and lines >= queries)
    perquery_index(site)
    counts = write_data(site, data)
    for fed, gs in GROUPS.items():
        for title, slug, forms in gs:
            n = len(group_data(data[fed], forms))
            check(f"data/{fed}-{slug}.csv: one row per query and engine ({n})", counts[f"{fed}-{slug}.csv"] == n)
    drawn = figures_page(site, data)
    wrong = [k for k, n in drawn.items() if k[0] == "cactus" and n != sum(
        1 for (q, f, e), r in data[k[1]].items() if f == k[2] and e == k[3] and r["outcome"] == "correct")]
    check("figures: every curve has one point per query answered correctly", not wrong, f"{wrong[:5]}")
    engines, work_rows, per_engine = strategies_page(site)
    check("strategies: the engines of the site only", engines == set(IDS) and set(work_rows) <= set(LABEL.values()) | {
        n for n in (__import__("infer_strategy").NAMES.get(e) for e in IDS) if n}, f"{sorted(engines)}, {work_rows}")
    check("strategies: the same number of runs per engine", len(set(per_engine.values())) == 1, f"{dict(per_engine)}")
    present = s6_page(site, data)
    check("S6: every engine in the three formulations", len(present) == 3 * len(IDS), f"{len(present)}")
    protocol_page(site)
    setup_page(site)
    check_outcomes(site.results, out)
    check_best_formulation(site.results, best, best_n)
    check_setup(site.results, site.to)
    check_links(site.to)
    check_files(site.to)
    print(f"written {len(WRITTEN)} pages to {site.to}")
    failed = 0
    for description, passed, detail in CHECKS:
        print(("ok    " if passed else "FAIL  ") + description)
        if not passed:
            failed += 1
            if detail:
                print("      " + detail)
    if failed:
        print(f"{failed} check(s) failed")
        sys.exit(1)


if __name__ == "__main__":
    main()
