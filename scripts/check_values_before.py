#!/usr/bin/env python3
"""Check of SERVAL's queries: is every service variable bound by a VALUES clause placed before its SERVICE clause?

For every SERVICE ?v clause of every query file, condition C holds if some VALUES clause V binding ?v
  - starts before the SERVICE clause,
  - its innermost enclosing group { ... } also encloses the SERVICE clause (same group or an enclosing one; this excludes
    a VALUES in a UNION branch, an OPTIONAL or a sub-query that does not contain the SERVICE clause),
  - no sub-query (SELECT ... { ... }) encloses the SERVICE clause without enclosing V,
  - no SERVICE clause encloses V without enclosing the SERVICE clause (V is not a remote VALUES),
  - every row of V binds ?v (no UNDEF in its column).
Under C, both readings of SERVICE with a variable (Buil-Aranda et al.: evaluate everywhere, bind, join; the operational
one: substitute each binding) give the answers of the query with each VALUES clause unfolded into a UNION over its rows.
Also lists the SERVICE clauses whose body projects the service variable in a sub-query (FeDivers' FedShop200 queries).
Read-only; no endpoint. Checked on 2026-12-04: 0 violations over the 722 SERVICE clauses with a variable.
Usage: python3 scripts/check_values_before.py [QUERIES_DIR]   (default: queries/ of this repository)
"""
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent / "queries"
VARIABLE_FORMS = {"gp-aware": "var-jou", "result-aware": "var-uoj", "motivation": "motivation"}
IRI_FORMS = {"as-written": "iri (LRB as written)", "service-iri": "iri (unfolded)"}


def blank(text):
    """Comments, strings and IRIs replaced by spaces of the same length, so that positions stay valid."""
    out = list(text)
    pattern = re.compile(r'"""[\s\S]*?"""|\'\'\'[\s\S]*?\'\'\'|"(?:[^"\\\n]|\\.)*"|\'(?:[^\'\\\n]|\\.)*\'|<[^<>\s{}]*>|#[^\n]*')
    for m in pattern.finditer(text):
        keep_iri = m.group(0).startswith("<")
        for i in range(m.start(), m.end()):
            if out[i] != "\n":
                out[i] = "I" if keep_iri else " "
    return "".join(out)


def groups(text):
    """Intervals (open, close) of matching braces."""
    stack, spans = [], []
    for i, ch in enumerate(text):
        if ch == "{":
            stack.append(i)
        elif ch == "}":
            spans.append((stack.pop(), i))
    assert not stack, "unbalanced braces"
    return spans


def innermost(spans, pos):
    inside = [(o, c) for o, c in spans if o < pos < c]
    return max(inside, key=lambda s: s[0]) if inside else (-1, 10 ** 9)


def encloses(span, pos):
    return span[0] < pos < span[1]


def block_after(text, spans, pos):
    """The group that opens at the first '{' at or after pos."""
    o = text.index("{", pos)
    return next(s for s in spans if s[0] == o)


def check(path):
    raw = path.read_text()
    t = blank(raw)
    spans = groups(t)
    services = []  # (start, var or None, body span)
    for m in re.finditer(r"\bSERVICE\s+(?:SILENT\s+)?(\?\w+|\$\w+|I+)\s*\{", t, re.I):
        var = m.group(1) if m.group(1)[0] in "?$" else None
        services.append((m.start(), var and "?" + var[1:], block_after(t, spans, m.end() - 1)))
    values = []  # (start, vars, block span, rows)
    for m in re.finditer(r"\bVALUES\s+(\?\w+|\$\w+|\(([^()]*)\))\s*\{", t, re.I):
        names = re.findall(r"[?$](\w+)", m.group(1))
        block = block_after(t, spans, m.end() - 1)
        body = raw[block[0] + 1:block[1]]
        if m.group(2) is not None:
            rows = re.findall(r"\(([^()]*)\)", body)
            cells = [re.findall(r"<[^<>]*>|\"[^\"]*\"\S*|'[^']*'\S*|[^\s()]+", r) for r in rows]
        else:
            cells = [[c] for c in re.findall(r"<[^<>]*>|\"[^\"]*\"\S*|'[^']*'\S*|[^\s]+", body)]
        values.append((m.start(), ["?" + n for n in names], block, cells))
    selects = [(m.start(), block_after(t, spans, m.end())) for m in re.finditer(r"\bSELECT\b", t, re.I)]
    selects = selects[1:]  # the first SELECT is the query itself
    problems, projected = [], []
    for s_pos, var, body in services:
        if var is None:
            continue
        ok = False
        for v_pos, names, block, cells in values:
            if var not in names or v_pos > s_pos:
                continue
            group = innermost(spans, v_pos)
            if not encloses(group, s_pos):
                continue
            if any(encloses(b, s_pos) and not encloses(b, v_pos) for _, b in selects):
                continue
            if any(encloses(b, v_pos) and not encloses(b, s_pos) for _, _, b in services):
                continue
            col = names.index(var)
            if any(len(r) <= col or r[col].upper() == "UNDEF" for r in cells):
                continue
            ok = True
            break
        if not ok:
            problems.append(f"SERVICE {var} at offset {s_pos}")
        inner = t[body[0]:body[1]]
        for sm in re.finditer(r"\bSELECT\b([^{]*)\{", inner, re.I):
            if re.search(r"[?$]" + re.escape(var[1:]) + r"\b", sm.group(1)):
                projected.append(var)
    n_var = sum(1 for _, v, _ in services if v)
    return n_var, len(services) - n_var, problems, projected


def main():
    summary = defaultdict(Counter)
    bad = []
    proj = defaultdict(set)
    for fed in ("largerdfbench", "fedshop200"):
        for d in sorted((ROOT / fed).iterdir()):
            if not d.is_dir() or d.name in ("base", "reference"):
                continue
            for f in sorted(d.glob("*.rq")):
                n_var, n_iri, problems, projected = check(f)
                key = (fed, d.name)
                summary[key]["queries"] += 1
                summary[key]["SERVICE ?var"] += n_var
                summary[key]["SERVICE <iri>"] += n_iri
                summary[key]["queries with a violation"] += bool(problems)
                if d.name in IRI_FORMS and n_var:
                    bad.append(f"{fed}/{d.name}/{f.name}: {n_var} SERVICE with a variable in an iri form")
                for p in problems:
                    bad.append(f"{fed}/{d.name}/{f.name}: {p}")
                if projected:
                    proj[key].add(f.stem)
    for (fed, form), c in sorted(summary.items()):
        print(f"{fed:14} {form:13} " + ", ".join(f"{k} {v}" for k, v in c.items()))
    print("violations:", len(bad))
    for b in bad[:40]:
        print("  ", b)
    for (fed, form), qs in sorted(proj.items()):
        print(f"sub-query projecting the service variable: {fed} {form}: {len(qs)} queries, e.g. {' '.join(sorted(qs)[:6])}")


main()
