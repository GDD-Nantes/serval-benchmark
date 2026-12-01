#!/usr/bin/env python3
"""The three formulations of the LargeRDFBench queries, generated from the queries as written by the authors of
LargeRDFBench (their SPARQL 1.1 file, scripts/extract_lrb_service.py): the authors' decomposition into SERVICE clauses
and their source assignment, written in the three formulations of SERVAL.

In the authors' queries, the candidate members of a graph pattern are written as one copy of the pattern per member,
each in its own SERVICE clause, combined with UNION:

    { SERVICE <m1> { P } } UNION { SERVICE <m2> { P } }

Such a UNION, whose branches are single SERVICE clauses with the same pattern (up to white space), is a list of
alternative members. Any other UNION is a UNION of the query (S9, L1, L4, L8: different patterns), kept as it is.

  gp-aware      each list of alternatives becomes { VALUES ?__gN { <m1> <m2> } SERVICE ?__gN { P } }, and every
                other SERVICE <m> { P } becomes { VALUES ?__gN { <m> } SERVICE ?__gN { P } } (join over union);
  result-aware  one VALUES table of combinations at the top of the query, the cross product of the members of the
                service variables outside OPTIONAL, each SERVICE written SERVICE ?__gN { P }; as FeDivers writes
                OPTIONAL parts (and scripts/generate_queries.py for FedShop200 q07), each OPTIONAL starts with its own
                VALUES table, which repeats the outer service variables: one row per combination of the outer members
                and of its own (union over join). A service variable with several members inside a UNION of the query
                is refused (it would multiply the other branch);
  service-iri   the GP-aware query unfolded (scripts/unfold_values.py): the authors' query in the canonical form of
                SERVAL, constant SERVICE IRIs and UNION.
The rest of the authors' text is kept. The three formulations have the same source assignment, hence the same answers
(checked by scripts/check_lrb_formulations.py).

Usage: python3 scripts/lrb_formulations.py LRB-FILE OUT
  LRB-FILE  the authors' SPARQL 1.1 file (queries/README.md: its address and sha256)
  OUT       receives as-written/, service-iri/, gp-aware/, result-aware/ (<query>.rq), with the member IRIs of the
            SERVAL proxy, and formulations.csv (per query: SERVICE clauses, alternatives, combinations)
"""
import itertools
import re
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from generate_queries import rewriter  # noqa: E402
from unfold_values import body_end, unfold  # noqa: E402

SERVICE = re.compile(r"SERVICE\s+(<[^<>\s]+>)\s*\{", re.I)
OPTIONAL = re.compile(r"\bOPTIONAL\s*\{", re.I)
PROLOGUE = re.compile(r"^\s*(?:(?:PREFIX|BASE)\b[^\n]*\n\s*|#[^\n]*\n\s*)*", re.I)


def services(text):
    """[(start, body_start, end, iri)] of every SERVICE clause with a constant IRI; end is after its closing brace."""
    out = []
    for m in SERVICE.finditer(text):
        out.append((m.start(), m.end(), body_end(text, m.end()), m.group(1)))
    return out


def single_group(text, s, e):
    """(start, end) of the group { SERVICE ... } that holds only this SERVICE clause, or None."""
    i = s - 1
    while i >= 0 and text[i].isspace():
        i -= 1
    j = e
    while j < len(text) and text[j].isspace():
        j += 1
    if i >= 0 and text[i] == "{" and j < len(text) and text[j] == "}":
        return i, j + 1
    return None


def items(text):
    """The SERVICE clauses of the query, with the lists of alternatives folded: [(start, end, [iris], body)] in text
    order, where text[start:end] is replaced, and body the text of the pattern P (without its braces)."""
    clauses = services(text)
    groups = []  # (gstart, gend, clause)
    for c in clauses:
        g = single_group(text, c[0], c[2])
        if g:
            groups.append((g[0], g[1], c))
    folded, used = [], set()
    k = 0
    while k < len(groups):
        chain = [groups[k]]
        while k + 1 < len(groups) and re.fullmatch(r"\s*UNION\s*", text[chain[-1][1]:groups[k + 1][0]], re.I):
            chain.append(groups[k + 1])
            k += 1
        k += 1
        bodies = {re.sub(r"\s+", "", text[c[1]:c[2] - 1]) for _, _, c in chain}
        if len(chain) > 1 and len(bodies) == 1:
            first = chain[0][2]
            folded.append((chain[0][0], chain[-1][1], [c[3] for _, _, c in chain], text[first[1]:first[2] - 1]))
            used.update(c[0] for _, _, c in chain)
    singles = [(c[0], c[2], [c[3]], text[c[1]:c[2] - 1]) for c in clauses if c[0] not in used]
    return sorted(folded + singles)


def optional_spans(text):
    return [(m.end() - 1, body_end(text, m.end())) for m in OPTIONAL.finditer(text)]


def where_brace(text):
    """Index of the brace that opens the WHERE group (after the prologue and the SELECT clause)."""
    body = PROLOGUE.match(text).end()
    return text.index("{", body)


def values_table(variables, rows, indent):
    lines = "".join(f"\n{indent}    ( {' '.join(r)} )" for r in rows)
    return f"VALUES ( {' '.join(variables)} ) {{{lines}\n{indent}  }}"


def indent_at(text, i):
    line = text.rfind("\n", 0, i) + 1
    return re.match(r"[ \t]*", text[line:]).group(0)


def gp_aware(text, its):
    out, last = [], 0
    for n, (s, e, iris, body) in enumerate(its, 1):
        out.append(text[last:s] + f"{{ VALUES ?__g{n} {{ {' '.join(iris)} }} SERVICE ?__g{n} {{{body}}} }}")
        last = e
    return "".join(out) + text[last:]


def result_aware(text, its):
    spans = optional_spans(text)

    def optional_of(i):
        inside = [sp for sp in spans if sp[0] < i < sp[1]]
        if len(inside) > 1:
            raise ValueError("SERVICE in nested OPTIONAL groups")
        return inside[0] if inside else None

    where = where_brace(text)
    outer = [(n, it) for n, it in enumerate(its, 1) if optional_of(it[0]) is None]
    by_optional = {}
    for n, it in enumerate(its, 1):
        sp = optional_of(it[0])
        if sp is not None:
            by_optional.setdefault(sp, []).append((n, it))
    # a service variable with several members inside a branch of a UNION of the query would multiply the other branch
    branches = union_branches(text, its)
    for n, (s, e, iris, _) in enumerate(its, 1):
        if len(iris) > 1 and any(o < s and e <= c for o, c in branches):
            raise ValueError(f"?__g{n}: several members inside a branch of a UNION of the query")
    edits = []  # (position, end, replacement)
    for n, (s, e, iris, body) in enumerate(its, 1):
        edits.append((s, e, f"SERVICE ?__g{n} {{{body}}}"))
    outer_vars = [f"?__g{n}" for n, _ in outer]
    outer_members = [it[2] for _, it in outer]
    if outer:
        rows = list(itertools.product(*outer_members))
        ind = indent_at(text, where) + "  "
        edits.append((where + 1, where + 1, f"\n{ind}{values_table(outer_vars, rows, ind)}"))
    for (o, _), inner in by_optional.items():
        variables = outer_vars + [f"?__g{n}" for n, _ in inner]
        rows = list(itertools.product(*(outer_members + [it[2] for _, it in inner])))
        ind = indent_at(text, o) + "  "
        edits.append((o + 1, o + 1, f"\n{ind}{values_table(variables, rows, ind)}"))
    out = text
    for pos, end, rep in sorted(edits, key=lambda x: (x[0], x[1]), reverse=True):
        out = out[:pos] + rep + out[end:]
    return out


def groups(text):
    """[(open, close)] of every group: the indices of its braces (strings and IRIs skipped, as body_end does)."""
    out, stack, i, quote = [], [], 0, None
    while i < len(text):
        c = text[i]
        if quote:
            if c == "\\":
                i += 1
            elif c == quote:
                quote = None
        elif c in "\"'":
            quote = c
        elif c == "<":
            j = text.find(">", i)
            if j > i and not re.search(r"\s", text[i:j]):
                i = j
        elif c == "{":
            stack.append(i)
        elif c == "}":
            out.append((stack.pop(), i))
        i += 1
    return out


def union_branches(text, its):
    """The groups that are branches of a UNION of the query (not of a folded list of alternatives)."""
    folded = [(s, e) for s, e, iris, _ in its if len(iris) > 1]
    unions = [m.start() for m in re.finditer(r"\bUNION\b", text, re.I) if not any(s <= m.start() < e for s, e in folded)]
    out = []
    for o, c in groups(text):
        before, after = text[:o].rstrip(), text[c + 1:].lstrip()
        if (re.search(r"\bUNION$", before, re.I) and len(before) - 5 in unions) or \
                (re.match(r"UNION\b", after, re.I) and len(text) - len(after) in unions):
            out.append((o, c))
    return out


def formulations(text):
    """The four forms of a query as written (member IRIs already those of the SERVAL proxy), and its row of
    formulations.csv (without the query name)."""
    its = items(text)
    forms = {"as-written": text, "gp-aware": gp_aware(text, its), "result-aware": result_aware(text, its)}
    forms["service-iri"] = unfold(forms["gp-aware"])[0]
    alternatives = sum(1 for it in its if len(it[2]) > 1)
    combos = 1
    for it in its:
        combos *= len(it[2])
    return forms, f"{len(services(text))},{alternatives},{sum(len(it[2]) for it in its)},{combos}"


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    lrb_file, out = Path(sys.argv[1]), Path(sys.argv[2])
    rewrite = rewriter("largerdfbench")
    rows = ["query,service_clauses,alternatives,gp_aware_members,result_aware_rows"]
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run([sys.executable, str(Path(__file__).resolve().parent / "extract_lrb_service.py"), str(lrb_file),
                        tmp], check=True, stdout=subprocess.DEVNULL)
        files = sorted(Path(tmp).glob("*.sparql"), key=lambda f: (f.stem[0], int(f.stem[1:])))
        for f in files:
            q = f.stem
            forms, row = formulations(rewrite(f.read_text()))
            for form, t in forms.items():
                (out / form).mkdir(parents=True, exist_ok=True)
                (out / form / f"{q}.rq").write_text(t)
            rows.append(f"{q},{row}")
    (out / "formulations.csv").write_text("\n".join(rows) + "\n")
    print(f"{len(files)} queries x 4 forms written to {out}")


if __name__ == "__main__":
    main()
