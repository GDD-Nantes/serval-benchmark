#!/usr/bin/env python3
"""Infer the execution strategy of each engine from the requests it sends to the SERVAL endpoint.

The engines are black boxes: their strategy is read off the requests the proxy received during each of their runs
(serval_proxy.py --trace, one JSON object per request, with its full query text). A request belongs to the run whose
time window (runs/runs.csv of a working directory) contains its arrival; runs start on an idle endpoint, so no other
request falls in the window. Each request is compared with the query of the run (queries/<query>-<form>.rq):

  - kind: a cardinality probe (a SELECT whose only projection is a COUNT, the query having no aggregate), an ASK
    probe without bindings (an ASK with bindings is a data request whose pattern the bindings made fully bound), a liveness probe (LIMIT 1, at most three variables, no constant of the query), a service-description fetch (no
    query), or a data request;
  - bindings: a constant of the request (IRI or literal, compared on its lexical form) that does not occur in the
    query was bound by an earlier result, i.e., the request carries bindings. Where they are tells the mechanism:
      values        in a VALUES clause; block size = rows;
      union         in copies of the pattern with renamed variables (?x_0, ?x_1, ...) joined by UNION (FedX's bound
                    join); block size = copies;
      filter        in a FILTER over the join variables only (e.g., ?x = <a> || ?x = <b>, or IN); block size = disjuncts;
      substitution  substituted into the pattern, one binding per request (nested loop);
      unbound       no binding: the pattern is fetched as it is;
  - pushdown, relative to the SERVICE clauses of the query: DISTINCT, LIMIT, ORDER BY, or FILTER expressions in the
    request that no SERVICE clause of the query contains (moved into the request from outside), and an explicit
    projection (SELECT ?a ?b ...) instead of SELECT *;
  - merging: several SERVICE clauses of the query sent in one request, as the branches of a UNION;
  - repetition: the same query sent to the same member more than once in a run;
  - parallelism: the largest number of requests of the run in progress at the same time.

Usage:
  infer_strategy.py features TRACE.jsonl[.gz] WORKDIR... -o features.csv   (one row per run)
  infer_strategy.py summary FEATURES.csv... [--latex FILE] [--markdown FILE]  (one row per engine and formulation)
"""
import argparse
import csv
import gzip
import hashlib
import json
import re
import statistics
import sys
from bisect import bisect_right
from collections import Counter, defaultdict
from pathlib import Path

PREFIX_DECL = re.compile(r"PREFIX\s+([\w.-]*):\s*<([^<>\s]*)>", re.I)
BASE_DECL = re.compile(r"BASE\s*<[^<>\s]*>", re.I)
IRI = re.compile(r"<([^<>\"\s{}|^`\\]*)>")
STRING = re.compile(r"(\"\"\"[\s\S]*?\"\"\"|'''[\s\S]*?'''|\"(?:[^\"\\\n]|\\.)*\"|'(?:[^'\\\n]|\\.)*')"
                    r"(@[A-Za-z][\w-]*|\^\^(?:<[^<>\s]*>|[\w.-]*:[\w.-]*))?")
PNAME = re.compile(r"(?<![\w?$:/#<.-])([A-Za-z][\w.-]*)?:([\w%-](?:[\w.%-]*[\w%-])?)?(?![\w:])")
NUMBER = re.compile(r"(?<![\w?$.:/#-])[-+]?(?:\d+\.\d*|\.\d+|\d+)(?:[eE][-+]?\d+)?(?![\w.:])")
VARIABLE = re.compile(r"[?$]([\w/]+)")
VALUES_BLOCK = re.compile(r"VALUES\s*(\([^)]*\)|[?$][\w/]+)\s*\{", re.I)
SERVICE = re.compile(r"SERVICE\s+(?:SILENT\s+)?(?:<[^<>]*>|[?$][\w/]+|[\w.-]*:[\w.-]*)\s*\{", re.I)  # IRIs blanked
FILTER = re.compile(r"\bFILTER\b", re.I)
COUNT_ONLY = re.compile(r"^\s*SELECT\s+(?:DISTINCT\s+)?\(\s*COUNT\s*\([^)]*\)\s+AS\s+[?$][\w/]+\s*\)\s*(?:WHERE\s*)?\{", re.I)
ASK = re.compile(r"^\s*ASK\b", re.I)
# a liveness probe: LIMIT 1, at most three variables, and no constant of the query (Virtuoso: select ?s where { ?s ?p ?o }
# limit 1, the same in a nonexistent graph, or in its quad map syntax)
PING = re.compile(r"\bLIMIT\s+1\s*$", re.I)
SELECT_STAR = re.compile(r"^\s*SELECT\s+(?:DISTINCT\s+|REDUCED\s+)?\*", re.I)
RENAMED = re.compile(r"[?$][A-Za-z][\w]*?_(\d+)\b")
RDF_TYPE = "http://www.w3.org/1999/02/22-rdf-syntax-ns#type"
XSD = "http://www.w3.org/2001/XMLSchema#"
KEYWORDS = ("DISTINCT", "LIMIT", "ORDER BY", "OFFSET", "GROUP BY", "OPTIONAL", "MINUS", "UNION")
MECHANISMS = ("values", "union", "filter", "substitution", "unbound")


def strip_prologue(text):
    """Prefix map and the query without its prologue."""
    prefixes = {p: ns for p, ns in PREFIX_DECL.findall(text)}
    body = PREFIX_DECL.sub(" ", BASE_DECL.sub(" ", text))
    return prefixes, body


def blank_strings(text):
    """The text with the contents of string literals and IRIs blanked (same length), so that braces, keywords, and
    variables are searched in the syntax only."""
    out = STRING.sub(lambda m: '"' + " " * (len(m.group(0)) - 2) + '"', text)
    return IRI.sub(lambda m: "<" + " " * (len(m.group(0)) - 2) + ">", out)


def matching_brace(blank, open_at):
    depth = 0
    for i in range(open_at, len(blank)):
        if blank[i] == "{":
            depth += 1
        elif blank[i] == "}":
            depth -= 1
            if depth == 0:
                return i
    return len(blank) - 1


def constants(text, prefixes):
    """Lexical forms of the IRIs and literals of a query (prefixed names expanded; rdf:type and datatypes left out),
    with the spans of the VALUES blocks in which they occur."""
    found = Counter()
    for m in STRING.finditer(text):
        found['"' + m.group(1)[1:-1].strip("\"'")] += 1
    blank = STRING.sub(lambda m: " " * len(m.group(0)), text)
    for m in IRI.finditer(blank):
        if m.group(1) != RDF_TYPE and not m.group(1).startswith(XSD):
            found[m.group(1)] += 1
    blank = IRI.sub(lambda m: " " * len(m.group(0)), blank)
    for m in PNAME.finditer(blank):
        ns = prefixes.get(m.group(1) or "")
        if ns is not None:
            iri = ns + (m.group(2) or "")
            if iri != RDF_TYPE and not iri.startswith(XSD):
                found[iri] += 1
    blank = PNAME.sub(" ", blank)
    for m in NUMBER.finditer(blank):
        found['"' + m.group(0).lstrip("+")] += 1
    return found


def lexical_set(text, prefixes):
    return set(constants(text, prefixes))


def values_blocks(body, blank):
    """(variables, rows, text) of each VALUES block."""
    blocks = []
    for m in VALUES_BLOCK.finditer(blank):
        close = matching_brace(blank, m.end() - 1)
        inner_blank = blank[m.end():close]
        nvars = len(VARIABLE.findall(m.group(1)))
        rows = inner_blank.count("(") if m.group(1).startswith("(") else len(
            [t for t in re.split(r"\s+", body[m.end():close].strip()) if t])
        blocks.append((nvars, rows, body[m.end():close], (m.start(), close)))
    return blocks


def normalize_variable(v):
    v = v.lstrip("/")
    return re.sub(r"^__hefquinScope\d+_", "", v)


class Query:
    """The query of a run: its constants, and what its SERVICE clauses contain."""

    def __init__(self, text):
        self.prefixes, body = strip_prologue(text)
        self.constants = lexical_set(body, self.prefixes)
        blank = blank_strings(body)
        self.services = []
        # endpoint IRIs: the targets of SERVICE clauses, and the values of service variables
        targets = re.findall(r"SERVICE\s+(?:SILENT\s+)?(?:<([^<>\s]*)>|[?$]([\w/]+))", body, re.I)
        self.endpoints = {i for i, _ in targets if i}
        service_vars = {v for _, v in targets if v}
        for m in VALUES_BLOCK.finditer(blank):
            if service_vars & {v for v in VARIABLE.findall(m.group(1))}:
                close = matching_brace(blank, m.end() - 1)
                self.endpoints |= set(IRI.findall(body[m.end():close]))
        for m in SERVICE.finditer(blank):
            close = matching_brace(blank, m.end() - 1)
            self.services.append(blank[m.end():close])
        upper = [s.upper() for s in self.services]
        self.in_service = {k: any(re.search(r"\b" + k.replace(" ", r"\s+") + r"\b", s) for s in upper) for k in KEYWORDS}
        self.filters_in_service = max((len(FILTER.findall(s)) for s in self.services), default=0)
        self.has_aggregate = bool(re.search(r"\b(COUNT|SUM|AVG|MIN|MAX|GROUP_CONCAT|SAMPLE)\s*\(", blank, re.I))
        self.renamed = {n for s in self.services for n in RENAMED.findall(s)}
        self.union_in_service = any(re.search(r"\bUNION\b", s) for s in upper)
        self.service_vars = [{normalize_variable(v) for v in VARIABLE.findall(s)} for s in self.services]


def classify(text, query):
    """Features of one request."""
    if text is None:
        return {"kind": "description"}
    prefixes, body = strip_prologue(text)
    prefixes = {**query.prefixes, **prefixes}
    blank = blank_strings(body)
    if ASK.match(blank) and not lexical_set(body, prefixes) - query.constants:
        return {"kind": "ask"}  # an ASK with bindings is a request per binding whose pattern became fully bound
    if (PING.search(blank) and len(set(VARIABLE.findall(blank))) <= 3
            and not lexical_set(body, prefixes) & query.constants):
        return {"kind": "ping"}  # no constant of the query: unrelated to its patterns
    if COUNT_ONLY.match(blank) and not query.has_aggregate:
        return {"kind": "count"}
    upper = blank.upper()
    blocks = values_blocks(body, blank)
    injected_all = lexical_set(body, prefixes) - query.constants
    in_values = set()
    rows = 0
    for _, n, inner, _ in blocks:
        c = lexical_set(inner, prefixes) - query.constants
        if c:
            in_values |= c
            rows = max(rows, n)
    copies = {n for n in RENAMED.findall(blank)} - query.renamed
    filters = []
    for m in FILTER.finditer(blank):
        start = blank.find("(", m.end())
        if start < 0:
            continue
        depth, end = 0, start
        for end in range(start, len(blank)):
            depth += blank[end] == "("
            depth -= blank[end] == ")"
            if depth == 0:
                break
        filters.append(body[start:end + 1])
    # filters on the service variable (e.g., !bound(?g) || ?g = <endpoint>, added by a rewriting of VALUES/SERVICE)
    filters = [f for f in filters if not any(e in f for e in query.endpoints)]
    join_filters = [f for f in filters if lexical_set(f, prefixes) - query.constants
                    and re.fullmatch(r"[\s()?$\w/<>:#.\-\"'=|,^@]*(\bIN\b[\s\S]*)?", f.replace("&&", ""))
                    and ("=" in f or re.search(r"\bIN\b", f, re.I) or "sameTerm" in f)]
    if injected_all and in_values >= injected_all - set().union(*(lexical_set(f, prefixes) for f in join_filters)) and rows:
        mechanism, block = "values", rows
    elif injected_all and len(copies) >= 2:
        mechanism, block = "union", len(copies)
    elif injected_all and join_filters:
        mechanism = "filter"
        block = max(f.count("||") + 1 + f.count(",") for f in join_filters)
    elif injected_all:
        mechanism, block = "substitution", 1
    else:
        mechanism, block = "unbound", 0
    kw = {k: bool(re.search(r"\b" + k.replace(" ", r"\s+") + r"\b", upper)) for k in KEYWORDS}
    # several SERVICE clauses sent as one request, as the branches of a UNION (e.g., the clauses of an iri query
    # that address the same member)
    branches = len(re.findall(r"\bUNION\b", upper)) + 1 if mechanism != "union" and not query.union_in_service else 1
    pushed_filters = len(filters) - len(join_filters) > query.filters_in_service * branches
    return {"kind": "data", "mechanism": mechanism, "block": block, "merged": branches if branches > 1 else 0,
            "distinct": kw["DISTINCT"] and not query.in_service["DISTINCT"],
            "limit": kw["LIMIT"] and not query.in_service["LIMIT"],
            "order": kw["ORDER BY"] and not query.in_service["ORDER BY"],
            "filter": pushed_filters,
            "star": bool(SELECT_STAR.match(blank))}


def load_runs(workdirs):
    runs = []
    for w in workdirs:
        w = Path(w)
        for r in csv.DictReader(open(w / "runs" / "runs.csv")):
            runs.append({"work": str(w), "query": r["query"], "form": r["form"], "engine": r["engine"],
                         "exit": r["exit"], "start": float(r["start"]), "end": float(r["end"])})
    runs.sort(key=lambda r: r["start"])
    return runs


def query_file(run):
    """The query file a run executed: Comunica (comunica-dev) reads the copy with the members addressed by path
    (queries-paths/) when its working directory has one, as run_engines.py of the benchmark does."""
    name = f"{run['query']}-{run['form']}.rq"
    paths = Path(run["work"]) / "queries-paths" / name
    return paths if run["engine"] in ("comunica", "comunica-dev") and paths.exists() else Path(run["work"]) / "queries" / name


def open_trace(path):
    return gzip.open(path, "rt", encoding="utf-8") if str(path).endswith(".gz") else open(path, encoding="utf-8")


def features(trace, workdirs, out):
    runs = load_runs(workdirs)
    starts = [r["start"] for r in runs]
    queries = {}
    stats = [defaultdict(float) for _ in runs]
    blocks = [defaultdict(list) for _ in runs]
    seen = [Counter() for _ in runs]
    intervals = [[] for _ in runs]
    members = [set() for _ in runs]
    cache = {}
    broken = 0
    for line in open_trace(trace):
        try:
            rec = json.loads(line)
        except ValueError:  # a trace still being written ends with a partial line
            broken += 1
            continue
        i = bisect_right(starts, rec["start"]) - 1
        if i < 0 or rec["start"] > runs[i]["end"]:
            continue
        run = runs[i]
        key = query_file(run)
        if key not in queries:
            queries[key] = Query(key.read_text())
        q = rec.get("query")
        h = hashlib.blake2b(((rec.get("member") or "") + "\n" + (q or "")).encode(), digest_size=8).digest()
        ck = (key, hashlib.blake2b((q or "").encode(), digest_size=8).digest())
        f = cache.get(ck)
        if f is None:
            f = classify(q, queries[key])
            if len(cache) > 200000:
                cache.clear()
            cache[ck] = f
        s = stats[i]
        s[f["kind"]] += 1
        s["bytes"] += rec.get("bytes") or 0
        if rec.get("status") != 200:
            s["non200"] += 1
        if f["kind"] != "data":
            continue
        seen[i][h] += 1
        members[i].add(rec.get("member"))
        intervals[i].append((rec["start"], rec["end"]))
        s[f["mechanism"]] += 1
        if f["merged"]:
            s["merged"] += 1
        if f["block"] > 1 or f["mechanism"] in ("values", "union", "filter"):
            blocks[i][f["mechanism"]].append(f["block"])
        for k in ("distinct", "limit", "order", "filter", "star"):
            s["pushed_" + k if k != "star" else "star"] += f[k]
    fields = ["work", "query", "form", "engine", "exit", "seconds", "data", "count", "ask", "ping", "description", "non200",
              "bytes", "members", *MECHANISMS, "values_block", "union_block", "filter_block", "merged", "repeated",
              "max_parallel", "pushed_distinct", "pushed_limit", "pushed_order", "pushed_filter", "star"]
    with open(out, "w", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=fields)
        writer.writeheader()
        for i, run in enumerate(runs):
            s = stats[i]
            events = sorted([(a, 1) for a, _ in intervals[i]] + [(b, -1) for _, b in intervals[i]])
            level = peak = 0
            for _, d in events:
                level += d
                peak = max(peak, level)
            row = {k: run[k] for k in ("work", "query", "form", "engine", "exit")}
            row["seconds"] = round(run["end"] - run["start"], 2)
            for k in ("data", "count", "ask", "ping", "description", "non200", "bytes", *MECHANISMS,
                      "merged", "pushed_distinct", "pushed_limit", "pushed_order", "pushed_filter", "star"):
                row[k] = int(s[k])
            row["members"] = len(members[i])
            for m in ("values", "union", "filter"):
                row[m + "_block"] = statistics.median(blocks[i][m]) if blocks[i][m] else ""
            row["repeated"] = sum(n - 1 for n in seen[i].values())
            row["max_parallel"] = peak
            writer.writerow(row)
    print(f"{len(runs)} runs, {sum(s['data'] for s in stats):.0f} data requests, {broken} unreadable lines -> {out}",
          file=sys.stderr)


GROUPS = {"svc": "iri", "pure": "iri", "jou": "Value/Service", "uoj": "Value/Service"}
GROUP_ORDER = ["iri", "Value/Service"]  # rows of an engine: iri first


NAMES = {"jena": "Jena", "rdf4j": "RDF4J", "fedx": "FedX", "fedx-nomembers": "FedX, no members",
         "fedx-modified": "FeDivers-exec", "hefquin": "HeFQUIN", "hefquin-serval": "HeFQUIN-serval",
         "hefquin-patched": "HeFQUIN, patched", "comunica-dev": "Comunica (dev.)", "comunica-paths": "Comunica (dev.)", "comunica": "Comunica",
         "qlever": "QLever (client)", "virtuoso": "Virtuoso (client)"}
ORDER = list(NAMES)


def dominant(run):
    """The binding mechanism of most of the bound requests of a run, or None if none is bound."""
    counts = {m: int(run[m]) for m in MECHANISMS if m != "unbound"}
    m = max(counts, key=counts.get)
    return m if counts[m] else None


def label(row):
    """A short description of the strategy of an engine on a formulation."""
    parts = []
    runs = row["runs_with_requests"]
    if not runs:
        return "no request"
    bound_runs = {m: row["runs_" + m] for m in MECHANISMS if m != "unbound"}
    if sum(bound_runs.values()) == 0:
        parts.append("unbound requests only")
    elif row["runs_unbound"]:
        parts.append(f"unbound ({row['runs_unbound']} runs)")
    for m in sorted(bound_runs, key=bound_runs.get, reverse=True):
        if bound_runs[m]:
            text = {"substitution": "one request per binding", "values": "VALUES blocks",
                    "union": "UNION blocks", "filter": "FILTER blocks"}[m]
            if m != "substitution" and row[m + "_block"] != "":
                text += f" of {row[m + '_block']:g}"
            parts.append(f"{text} ({bound_runs[m]} runs)")
    if row["runs_with_count"]:
        parts.append(f"COUNT probes ({row['runs_with_count']} runs)")
    if row["runs_with_ping"]:
        parts.append(f"liveness probes ({row['runs_with_ping']} runs)")
    if row["ask_probes"]:
        parts.append(f"ASK probes ({row['ask_probes']})")
    if row["merged_share"]:
        parts.append("merges clauses")
    if row["repeated_share"] >= 0.05:
        parts.append(f"{row['repeated_share']:.0%} repeated")
    return "; ".join(parts)


def summary(paths, latex, markdown, exclude=()):
    rows = [r for p in paths for r in csv.DictReader(open(p)) if r["engine"] not in exclude]
    by = defaultdict(list)
    for r in rows:
        by[(r["engine"], GROUPS.get(r["form"], r["form"]))].append(r)
    out = []
    for (engine, group), rs in sorted(by.items(), key=lambda kv: (ORDER.index(kv[0][0]) if kv[0][0] in ORDER else 99,
                                                         GROUP_ORDER.index(kv[0][1]) if kv[0][1] in GROUP_ORDER else 9, kv[0][1])):
        active = [r for r in rs if int(r["data"]) > 0]
        n = lambda k: sum(int(r[k]) for r in rs)  # noqa: E731
        data = n("data")
        mech = {m: n(m) for m in MECHANISMS}
        blocks = {m: [float(r[m + "_block"]) for r in rs if r[m + "_block"]] for m in ("values", "union", "filter")}
        doms = Counter(dominant(r) for r in active)
        row = {
            "engine": engine, "group": group, "runs": len(rs), "runs_with_requests": len(active),
            "requests": data, "median_requests": statistics.median([int(r["data"]) for r in active]) if active else 0,
            "count_probes": n("count"), "runs_with_count": sum(int(r["count"]) > 0 for r in rs),
            "ask_probes": n("ask"), "ping_probes": n("ping"), "runs_with_ping": sum(int(r.get("ping") or 0) > 0 for r in rs),
            "descriptions": n("description"),
            **{"share_" + m: round(mech[m] / data, 3) if data else 0 for m in MECHANISMS},
            **{"runs_" + m: doms.get(m, 0) for m in MECHANISMS if m != "unbound"},
            "runs_unbound": doms.get(None, 0),
            "values_block": statistics.median(blocks["values"]) if blocks["values"] else "",
            "union_block": statistics.median(blocks["union"]) if blocks["union"] else "",
            "filter_block": statistics.median(blocks["filter"]) if blocks["filter"] else "",
            "repeated_share": round(n("repeated") / data, 3) if data else 0,
            "merged_share": round(n("merged") / data, 3) if data else 0,
            "runs_merged": sum(int(r["merged"]) > 0 for r in active),
            "median_max_parallel": statistics.median([int(r["max_parallel"]) for r in active]) if active else 0,
            "max_parallel": max([int(r["max_parallel"]) for r in active], default=0),
            **{"runs_" + k: sum(int(r[k]) > 0 for r in active) for k in
               ("pushed_distinct", "pushed_limit", "pushed_order", "pushed_filter")},
            "star_share": round(n("star") / data, 3) if data else 0,
        }
        row["label"] = label(row)
        out.append(row)
    w = csv.DictWriter(sys.stdout, fieldnames=list(out[0]))
    w.writeheader()
    w.writerows(out)
    if markdown:
        with open(markdown, "w") as file:
            keys = list(out[0])
            file.write("| " + " | ".join(keys) + " |\n|" + "---|" * len(keys) + "\n")
            for r in out:
                file.write("| " + " | ".join(str(r[k]) for k in keys) + " |\n")
    if latex:
        write_latex(out, latex)
    return out


def num(x):
    return f"{x:,}".replace(",", "{,}")


def write_latex(out, path):
    """One row per engine and group of formulations: runs with requests, median requests per run, how the bound
    requests carry their bindings (runs per dominant mechanism, with the median block size; mechanisms that no engine
    uses are left out), probes, repeated requests, merged clauses, parallelism, and pushdown."""
    shown = [r for r in out if r["runs_with_requests"]]
    blocks = [m for m in ("values", "union", "filter") if any(r["runs_" + m] for r in shown)]
    heads = {"values": "\\kw{VALUES}", "union": "\\kw{UNION}", "filter": "\\kw{FILTER}"}
    lines = []
    previous = None
    for r in shown:
        name = NAMES.get(r["engine"], r["engine"]) if r["engine"] != previous else ""
        if previous is not None and r["engine"] != previous:
            lines.append("\\addlinespace[2pt]")
        previous = r["engine"]

        def blk(m):
            k = r["runs_" + m]
            if not k:
                return "--"
            size = r.get(m + "_block", "")
            return f"{k}" + (f" ({size:g})" if size != "" and m != "substitution" else "")
        pushed = [k for k, key in (("F", "pushed_filter"), ("D", "pushed_distinct"), ("L", "pushed_limit"), ("O", "pushed_order"))
                  if r["runs_" + key]]
        lines.append(" & ".join([
            name, r["group"].replace("SERVICE", "\\kw{SERVICE}"), str(r["runs_with_requests"]), num(round(r["median_requests"])),
            str(r["runs_unbound"]) if r["runs_unbound"] else "--", blk("substitution"), *[blk(m) for m in blocks],
            ", ".join(f"{k} {x}" for k, x in ((r["runs_with_count"], "C"), (r["runs_with_ping"], "L")) if k) or "--",
            f"{r['repeated_share']:.0%}".replace("%", "\\%") if r["repeated_share"] else "--",
            str(r["runs_merged"]) if r["runs_merged"] else "--",
            f"{r['median_max_parallel']:g}/{r['max_parallel']}",
            ", ".join(pushed) if pushed else "--",
            f"{r['star_share']:.0%}".replace("%", "\\%") if r["star_share"] else "--"]) + " \\\\")
    absent = [heads[m] for m in ("union", "filter") if m not in blocks]
    absent_text = (" No engine ships bindings in " + " or ".join(
        {"\\kw{UNION}": "copies of the pattern joined by \\kw{UNION}", "\\kw{FILTER}": "a \\kw{FILTER}"}[h] for h in absent) + ".") if absent else ""
    nmech = 2 + len(blocks)
    with open(path, "w") as file:
        file.write("""\\begin{table}[tp]
\\centering
\\caption{Strategies of the engines, inferred from the requests they send to the endpoint (the runs given: e.g., the instance a of each FedShop200 template and the first run of each LargeRDFBench query; iri includes LargeRDFBench as written). Runs: runs with at least one data request; requests: median number of data requests per run. A request is bound if it contains a constant that the query does not contain; each run is counted under the mechanism of most of its bound requests: none (no bound request: each \\kw{SERVICE} clause is fetched as it is), substitution (one binding per request), or a block of bindings in a \\kw{VALUES} clause (in parentheses: median block size).""" + absent_text + """ Probes: runs with cardinality probes (C: \\kw{COUNT}) or liveness probes (L: \\kw{LIMIT}~1 on a pattern unrelated to the query). Repeated: share of the requests identical to an earlier request of the run. Merged: runs with requests that combine several \\kw{SERVICE} clauses of the query. Parallel: median and maximum number of requests in progress at once. Pushed: runs whose requests contain a \\kw{FILTER} (F), \\kw{DISTINCT} (D), \\kw{LIMIT} (L), or \\kw{ORDER BY} (O) that no \\kw{SERVICE} clause of the query contains. \\texttt{*}: share of the requests that project all variables.}
\\label{tab:strategies}
\\scriptsize
\\setlength{\\tabcolsep}{2.5pt}
\\resizebox{\\textwidth}{!}{%
\\begin{tabular}{@{}llrr """ + "r" * nmech + """ rrr r l r@{}}
\\toprule
 & & & & \\multicolumn{""" + str(nmech) + """}{c}{Runs by binding mechanism} & & & & & & \\\\
\\cmidrule(lr){5-""" + str(4 + nmech) + """}
Engine & Formulation & Runs & Requests & none & subst. & """ + " & ".join(heads[m] for m in blocks) + """ & Probes & Repeated & Merged & Parallel & Pushed & \\texttt{*} \\\\
\\midrule
""" + "\n".join(lines) + """
\\bottomrule
\\end{tabular}}
\\end{table}
""")


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("features")
    f.add_argument("trace")
    f.add_argument("workdirs", nargs="+")
    f.add_argument("-o", "--out", required=True)
    s = sub.add_parser("summary")
    s.add_argument("features", nargs="+")
    s.add_argument("--latex")
    s.add_argument("--markdown")
    s.add_argument("--exclude", action="append", default=[], help="leave out this engine (repeatable)")
    args = parser.parse_args()
    if args.cmd == "features":
        features(args.trace, args.workdirs, args.out)
    else:
        summary(args.features, args.latex, args.markdown, set(args.exclude))


if __name__ == "__main__":
    main()
