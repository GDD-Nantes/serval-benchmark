#!/usr/bin/env python3
"""Compute the reference answers of the prepared queries (rule truth). A federation with reference: graph
(config.yaml; LargeRDFBench since 2026-12-01, FedShop200 since 2026-12-04) takes those of its iri query with SERVICE
evaluated as GRAPH (below). Otherwise (reference: flat, the campaign of 2026-11), or with --flat: its flat version, i.e.,
the query without source assignment (no SERVICE clause, no VALUES clause binding a service variable,
no GRAPH clause), evaluated centrally over the union of the graphs. Engines are compared with it
on sets of answers (evaluate.py): the union of the graphs counts a triple once even when several
members hold it, whereas a federated evaluation finds it at each of them (LargeRDFBench S7, C3,
C10), so multiplicities are not compared against it (against the GRAPH references below, they are). The base query, evaluated in the same way, checks the
source assignment (same answers).

QLever plans each nested group { … } separately and joins its whole result as one block (it has
no bind join), so the bare groups left by removing SERVICE are removed as well where this
preserves the semantics (flatten): QLever then orders the joins as for the base query, and still
applies each FILTER as soon as its variables are bound.

For every WORK/queries/<q>-<form>.rq, writes to WORK/reference/:
  <q>-<form>.flat.json          answers of the flat query;
  <q>-<form>.flat-nolimit.json  the same without LIMIT, for queries with LIMIT. If the endpoint
                                stops it (timeout: the JSON is incomplete), the answer is kept as
                                <q>-<form>.flat-nolimit.invalid and evaluate.py falls back on the
                                inclusion check of answers_of_base.
A query that the endpoint rejects or that does not answer in time is reported, and its error kept
as <file>.error. The ground truth is not part of the measurement, so it may be computed on a
separate QLever instance of the same index with more memory and a longer timeout.

A SERVICE-IRI query (form pure) is unfolded from the GP-aware query (form jou) of the same name:
its flat version repeats the flat GP-aware query once per member, as UNION branches, so it has the
same answers as sets. Its reference files are therefore copies of the GP-aware ones, as in the
experiments of the paper. Evaluated as such, the repeated branches can exhaust QLever's memory
(FedShop200 q05, qe15b, qe18a/b/h: "Tried to allocate …"), and with a LIMIT they fill the LIMIT
with duplicates. Where both were computed (2026-11-13), the answers without LIMIT are the same:
LargeRDFBench 27 of 27 files, FedShop200 every file without LIMIT.

A federation with reference: graph (config.yaml; LargeRDFBench since 2026-12-01, FedShop200 since 2026-12-04) takes as
reference answers those of the query itself: its iri form with every SERVICE evaluated as GRAPH on its member
(as_graph), as bags, written to reference/<q>-<form>.graph.json (and .graph-nolimit.json) and copied for the other
forms, which have the same answers. The iri form is the query as written (svc) where there is one (LargeRDFBench, whose
other forms are generated from it, scripts/check_lrb_formulations.py), otherwise the SERVICE-IRI query (pure). Each
endpoint of the proxy serves one graph, so SERVICE as GRAPH has the semantics of SERVICE unless two SERVICE clauses
join on a blank node, whose scope is the response of one endpoint: FedShop200 has no blank node, and in LargeRDFBench
only SWDFood has some, which no query joins with another clause on the same member (checked by
scripts/check_assignment.py --blank-nodes). The flat versions are then not
reference answers and are not computed (since 2026-12-06; from 2026-12-04 they were computed as well). With --flat,
only they are computed, without the GRAPH references, for scripts/check_assignment.py (rule check_assignment): the
comparison tells whether the federated query, with its source assignment and decomposition, has the answers of the
original query over the union of the members. It differs on LargeRDFBench C4, whose authors' assignment loses 4,117 of
its 74,936 answers without LIMIT, and on FedShop200 q07i, whose OPTIONAL inside SERVICE adds 7 distinct answers
(results/*/truth/assignment.md). The GRAPH queries go to the backend directly (not through the proxy, whose log is the campaign's),
with the time limit federations.<fed>.reference_timeout: QLever's timeout parameter, with its access token (L5 takes
46 min). A query without an iri form in the working directory (the motivation queries S6-jou and S6-uoj) takes
its query as written, queries/<fed>/as-written/<q>.rq (iri_query).

Rewritten reference queries (since 2026-12-06): queries/<fed>/reference/<q>.rq (for <q>-<form>.graph.json) and
<q>-nolimit.rq (for .graph-nolimit.json) replace the query with SERVICE as GRAPH when they exist. They are the GRAPH
query rewritten so that QLever evaluates it within minutes, where the query joins two graph patterns only through a
FILTER (a theta join): LargeRDFBench L5 and L6, which take 46 min and more than 1 h as written, and C5 without its
LIMIT, which takes more than 1 h. Each file states why it has the same answers, as bags; a rewriting that holds only
on some data carries its condition, a line "# condition (string literals): SELECT DISTINCT ?x WHERE { … }" whose
answers must all be string literals (no language tag, xsd:string), checked on the backend before the rewriting is
used (rewritten). If the condition fails or cannot be checked, the query with SERVICE as GRAPH is evaluated instead.
ground-truth.log names the rewritten query used, or why it was not.

Usage: [WORK=dir] [FED=federation] python3 ground_truth.py [endpoint base, default http://localhost:7003/] [--flat]
  --flat  the flat versions only (for scripts/check_assignment.py), not the GRAPH references
  FED  default: the name of WORK's parent directory (OUTPUT/<federation>/truth)
"""
import json
import os
import re
import shutil
import sys
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
WORK = Path(os.environ.get("WORK", HERE)).resolve()
ARGS = [a for a in sys.argv[1:] if not a.startswith("--")]
BASE = ARGS[0] if ARGS else "http://localhost:7003/"
FLAT = "--flat" in sys.argv[1:]  # the flat versions only (scripts/check_assignment.py)
FED = os.environ.get("FED") or WORK.parent.name
# the member endpoints of the SERVAL proxy, <http://localhost:PORT/?default-graph-uri=G>
MEMBER = re.compile(r"<http://localhost:\d+/\?default-graph-uri=([^<>\s]+)>")
# a final LIMIT, possibly inside the sub-query that Fedivers wraps around the query (… LIMIT 50 })
LIMIT = re.compile(r"\bLIMIT\s+\d+(?=(?:\s*\})*\s*$)", re.IGNORECASE)
# tokens: string literals with their language tag or datatype, IRIs, braces and parentheses,
# variables, two-character operators, other words; the query is rebuilt by joining them with spaces
TOKEN = re.compile(r'''(?:"""(?:[^"\\]|\\.|"(?!""))*"""|'(?:[^'\\]|\\.)*'|"(?:[^"\\]|\\.)*")'''
                   r"""(?:@[A-Za-z]+(?:-[A-Za-z0-9]+)*|\^\^<[^<>"{}|^`\\\s]*>)?"""
                   r"""|<=|<[^<>"{}|^`\\\s]*>|[{}()]|[?$]\w+|[^\s{}()"'<?$]+|\S""", re.S)


class Group:
    """A { … } block of the query: kind is where, graph (GRAPH or SERVICE body), optional, minus,
    exists, subquery ({ SELECT … }), values (data block) or plain (a nested group)."""

    def __init__(self, open_index, kind, parent):
        self.open, self.close, self.kind, self.parent = open_index, None, kind, parent
        self.children, self.union = [], False


def parse(tokens):
    root = Group(-1, "root", None)
    stack, values_pending = [root], False
    words = [t.upper() for t in tokens]
    for i, t in enumerate(tokens):
        if words[i] == "VALUES":
            values_pending = True
        elif t == "{":
            prev = words[i - 1] if i else ""
            prev2 = words[i - 2] if i > 1 else ""
            following = words[i + 1] if i + 1 < len(tokens) else ""
            if values_pending:
                kind, values_pending = "values", False
            elif prev == "WHERE" or stack[-1] is root:
                kind = "where"
            elif prev2 in ("GRAPH", "SERVICE"):
                kind = "graph"
            elif prev in ("OPTIONAL", "MINUS", "EXISTS"):
                kind = prev.lower()
            elif following == "SELECT":
                kind = "subquery"
            else:
                kind = "plain"
            group = Group(i, kind, stack[-1])
            group.union = prev == "UNION"
            stack[-1].children.append(group)
            stack.append(group)
        elif t == "}":
            group = stack.pop()
            group.close = i
            if i + 1 < len(tokens) and words[i + 1] == "UNION":
                group.union = True
    return root


def direct(tokens, group):
    """Indices of the tokens of a group that are not inside one of its child groups."""
    inside = set()
    for child in group.children:
        inside.update(range(child.open, child.close + 1))
    return [i for i in range(group.open + 1, group.close) if i not in inside]


def filter_vars(tokens, group):
    """Variables of the FILTER expressions directly in a group; None if a FILTER uses EXISTS."""
    variables, idx = set(), direct(tokens, group)
    for n, i in enumerate(idx):
        if tokens[i].upper() != "FILTER":
            continue
        depth = 0
        for j in idx[n + 1:]:
            t = tokens[j]
            if t.upper() in ("EXISTS", "NOT"):
                return None
            depth += (t == "(") - (t == ")")
            if t.startswith(("?", "$")):
                variables.add(t[1:])
            if depth == 0 and t == ")":
                break
    return variables


def bound(tokens, group):
    """Variables certainly bound by every solution of a group: those of its triple patterns, of its
    VALUES clauses without UNDEF, recursively through nested groups that are not UNION branches;
    not those of OPTIONAL, MINUS, sub-queries, BIND or FILTER expressions (a conservative
    under-approximation)."""
    variables, skip = set(), False
    for i in direct(tokens, group):
        word = tokens[i].upper()
        if word in ("FILTER", "BIND"):
            skip, depth = True, 0
            continue
        if skip:
            depth += (tokens[i] == "(") - (tokens[i] == ")")
            skip = not (depth == 0 and tokens[i] == ")")
            continue
        if tokens[i].startswith(("?", "$")):
            variables.add(tokens[i][1:])
    for child in group.children:
        if child.kind == "values":
            if any(tokens[k].upper() == "UNDEF" for k in range(child.open, child.close)):
                head = tokens[group.open + 1:child.open]
                for k in range(len(head) - 1, -1, -1):
                    if head[k].upper() == "VALUES":
                        variables -= {x[1:] for x in head[k + 1:] if x.startswith(("?", "$"))}
                        break
        elif child.kind in ("graph", "plain") and not child.union:
            variables |= bound(tokens, child)
    return variables


def flatten_once(tokens):
    """Remove the braces of one nested group whose inlining preserves the semantics: a plain group
    that is not a UNION branch, without OPTIONAL, MINUS or BIND, and whose FILTERs only use
    variables certainly bound in it (a FILTER can then move to the enclosing group, even before an
    OPTIONAL: its value does not depend on the other bindings). Returns False if there is none."""
    def visit(group):
        for child in group.children:
            if visit(child):
                return True
        if group.kind != "plain" or group.union or group.parent.kind not in ("where", "graph", "optional", "plain", "minus"):
            return False
        if {tokens[i].upper() for i in direct(tokens, group)} & {"OPTIONAL", "MINUS", "BIND"}:
            return False
        used = filter_vars(tokens, group)
        if used is None or not used <= bound(tokens, group):
            return False
        # the braces may separate triple patterns (A { B } C): a "." keeps them apart; a "."
        # is also allowed after any other element of a group, and is omitted after "{" or "."
        before = next((tokens[k] for k in range(group.open - 1, -1, -1) if tokens[k]), "{")
        last = next((tokens[k] for k in range(group.close - 1, group.open, -1) if tokens[k]), "{")
        tokens[group.open] = "" if before in ("{", ".") else "."
        tokens[group.close] = "" if last in ("{", ".") else "."
        return True
    return visit(parse(tokens))


def flatten(text):
    tokens = TOKEN.findall(text)
    while flatten_once(tokens):
        tokens = [t for t in tokens if t]
    return " ".join(t for t in tokens if t)


def flat_query(text):
    """The query without source assignment: VALUES clauses binding service variables (?__g…) are
    removed, and each SERVICE clause is replaced by its group; bare groups are then removed where
    this preserves the semantics."""
    tokens, out, i = TOKEN.findall(text), [], 0
    while i < len(tokens):
        word = tokens[i].upper()
        if word == "VALUES":
            j = i + 1
            if tokens[j] == "(":
                k = tokens.index(")", j)
                names, j = tokens[j + 1:k], k + 1
            else:
                names, j = [tokens[j]], j + 1
            if names and all(n.startswith("?__g") for n in names) and tokens[j] == "{":
                depth = 0
                while True:
                    depth += (tokens[j] == "{") - (tokens[j] == "}")
                    j += 1
                    if depth == 0:
                        break
                if j < len(tokens) and tokens[j] == "." and (not out or out[-1] in ("{", ".")):
                    j += 1
                i = j
                continue
        if word == "SERVICE":
            i += 2 if tokens[i + 1].upper() != "SILENT" else 3  # keep the group of the clause
            continue
        out.append(tokens[i])
        i += 1
    return flatten(" ".join(out))


def as_graph(text):
    """The query with every SERVICE evaluated as GRAPH on its member: SERVICE <member endpoint of G> becomes GRAPH <G>,
    and SERVICE ?v becomes GRAPH ?v, the VALUES rows that name member endpoints naming their graphs."""
    return re.sub(r"\bSERVICE(\s+SILENT)?\s+", "GRAPH ", MEMBER.sub(r"<\1>", text), flags=re.I)


def graph_settings():
    """(URL, seconds) for the GRAPH references: the backend of the federation, queried directly, with the time limit of
    federations.<fed>.reference_timeout (QLever's timeout parameter and access token), or None in flat mode."""
    sys.path.insert(0, str(HERE))
    from common import CONFIG
    fed = CONFIG["federations"].get(FED, {})
    if fed.get("reference") != "graph":
        return None
    from endpoint import TOKEN, backend_url, running_backend
    seconds = int(fed.get("reference_timeout", 600))
    url = backend_url(FED)
    if running_backend(FED) == "qlever":
        url += f"?timeout={seconds}s&access-token={TOKEN}"
    return url, seconds


def sparql(query, url=None, seconds=None):
    req = urllib.request.Request(url or BASE, data=query.encode("utf-8"), method="POST", headers={
        "Content-Type": "application/sparql-query", "Accept": "application/sparql-results+json"})
    with urllib.request.urlopen(req, timeout=max(7200, (seconds or 0) + 600)) as resp:
        return resp.read()


def save(path, query, url=None, seconds=None):
    for stale in (path, path.with_suffix(".invalid"), path.with_suffix(".error")):
        stale.unlink(missing_ok=True)
    try:
        data = sparql(query, url, seconds)
    except urllib.error.HTTPError as error:
        path.with_suffix(".error").write_bytes(error.read())
        return f"HTTP {error.code} (kept as .error)"
    except OSError as error:
        path.with_suffix(".error").write_text(f"{error}\n")
        return f"failed: {error}"
    try:
        json.loads(data)
    except ValueError:
        path.with_suffix(".invalid").write_bytes(data)
        return "invalid (kept as .invalid)"
    path.write_bytes(data)
    return f"{len(json.loads(data)['results']['bindings'])} rows"


def copy_reference(source, target, kinds=("flat", "flat-nolimit")):
    """The reference files of query `source` copied as those of query `target` (stems)."""
    ref = WORK / "reference"
    for kind in kinds:
        for suffix in (".json", ".invalid", ".error"):
            (ref / f"{target}.{kind}{suffix}").unlink(missing_ok=True)
        for suffix in (".json", ".invalid", ".error"):
            if (ref / f"{source}.{kind}{suffix}").exists():
                shutil.copyfile(ref / f"{source}.{kind}{suffix}", ref / f"{target}.{kind}{suffix}")


def iri_query(work, q):
    """The iri query of q, whose answers with SERVICE as GRAPH are the reference answers of all its forms: the query as
    written (svc) where the working directory has one, otherwise the SERVICE-IRI query (pure), otherwise
    queries/<fed>/as-written/<q>.rq (the motivation queries); None if there is none. Also used by evaluate.py
    (answers_of_graph)."""
    for form in ("svc", "pure"):
        if (Path(work) / "queries" / f"{q}-{form}.rq").exists():
            return Path(work) / "queries" / f"{q}-{form}.rq"
    written = HERE.parent / "queries" / FED / "as-written" / f"{q}.rq"
    return written if written.exists() else None


XSD_STRING = "http://www.w3.org/2001/XMLSchema#string"
CONDITION = re.compile(r"^# condition \(string literals\): (.+)$")


def rewritten(q, kind, url, seconds):
    """The rewritten reference query of q for `kind` (graph: queries/<fed>/reference/<q>.rq; graph-nolimit:
    <q>-nolimit.rq), without its comments, once its conditions hold on the backend; and a note for ground-truth.log.
    (None, "") if there is none; (None, note) if a condition fails or cannot be checked."""
    path = HERE.parent / "queries" / FED / "reference" / (f"{q}.rq" if kind == "graph" else f"{q}-nolimit.rq")
    if not path.exists():
        return None, ""
    name = path.relative_to(HERE.parent)
    lines = path.read_text().splitlines()
    for line in lines:
        m = CONDITION.match(line)
        if not m:
            continue
        try:
            result = json.loads(sparql(m.group(1), url, seconds))
            values = [t for b in result["results"]["bindings"] for t in b.values()]
        except (OSError, ValueError, KeyError) as error:
            return None, f" ({name} not used: its condition could not be checked: {error})"
        bad = [t for t in values if t.get("type") not in ("literal", "typed-literal") or "xml:lang" in t
               or t.get("datatype", XSD_STRING) != XSD_STRING]
        if bad:
            return None, f" ({name} not used: {len(bad)} of {len(values)} values are not string literals, e.g. {bad[0]})"
    return "\n".join(line for line in lines if not line.startswith("#")) + "\n", f" (rewritten query {name})"


def graph_references(files, url, seconds):
    """The GRAPH references: of each query's iri form (iri_query), copied for its other forms; returns the files they
    cover. A query as written that is not in the working directory is named <q>-svc there (its reference files)."""
    done = []
    sources = []
    for q in sorted({qf.stem.rsplit("-", 1)[0] for qf in files}):
        path = iri_query(WORK, q)
        if path is not None:
            sources.append((path.stem if path.parent == WORK / "queries" else f"{q}-svc", path))
    for stem, path in sources:
        src = WORK / "queries" / f"{stem}.rq"  # its name in the working directory, for the copies
        q, form = stem.rsplit("-", 1)
        query = as_graph(path.read_text())
        own, why = rewritten(q, "graph", url, seconds)
        out = [save(WORK / "reference" / f"{q}-{form}.graph.json", own or query, url, seconds) + why]
        if LIMIT.search(query.strip()):
            own, why = rewritten(q, "graph-nolimit", url, seconds)
            out.append("without LIMIT " + save(WORK / "reference" / f"{q}-{form}.graph-nolimit.json",
                                                own or LIMIT.sub("", query.strip()), url, seconds) + why)
        note = "" if path.parent == src.parent else f" (the query as written, {path.relative_to(HERE.parent)})"
        print(stem, "(SERVICE as GRAPH)", "; ".join(out) + note, flush=True)
        if src.exists():
            done.append(src)
        for f in ("svc", "pure", "jou", "uoj"):
            other = src.with_name(f"{q}-{f}.rq")
            if f != form and other.exists():
                copy_reference(src.stem, other.stem, ("graph", "graph-nolimit"))
                print(other.stem, "answers of", src.stem, flush=True)
                done.append(other)
    return done


def main():
    (WORK / "reference").mkdir(parents=True, exist_ok=True)
    files = sorted((WORK / "queries").glob("*.rq"))
    graph = graph_settings()
    if graph and not FLAT:  # the GRAPH references; the flat versions only with --flat (scripts/check_assignment.py)
        graph_references(files, *graph)
        return
    if FLAT:  # the forms that scripts/check_assignment.py reads: svc and pure (whose flat version is that of jou)
        files = [qf for qf in files if qf.stem.rsplit("-", 1)[1] in ("svc", "pure")
                 or (qf.stem.endswith("-jou") and qf.with_name(qf.stem[:-4] + "-pure.rq").exists())]
    unfolded = [qf for qf in files if qf.stem.endswith("-pure") and qf.with_name(qf.stem[:-5] + "-jou.rq").exists()]
    for qf in files:
        if qf in unfolded:
            continue
        query = flat_query(qf.read_text())
        out = [save(WORK / "reference" / f"{qf.stem}.flat.json", query)]
        if LIMIT.search(query.strip()):
            out.append("without LIMIT " + save(WORK / "reference" / f"{qf.stem}.flat-nolimit.json",
                                                LIMIT.sub("", query.strip())))
        print(qf.stem, "; ".join(out), flush=True)
    for qf in unfolded:
        copy_reference(qf.stem[:-5] + "-jou", qf.stem)
        print(qf.stem, "answers of", qf.stem[:-5] + "-jou", flush=True)


if __name__ == "__main__":
    main()
