"""Unfold the GP-aware Value/Service queries of SERVAL into pure-SERVICE queries.

In a GP-aware (join-over-union) query, every SERVICE clause with a variable endpoint is preceded by its own
single-variable VALUES clause, as Fedivers writes it:

    VALUES ?g { <e1> <e2> }  SERVICE ?g { P }

This script replaces each such pair by one copy of P per endpoint, inside a SERVICE clause with that endpoint as a
constant, combined with UNION:

    { SERVICE <e1> { P } } UNION { SERVICE <e2> { P } }

which is how federated benchmarks write source assignments (e.g., the SPARQL 1.1 queries of LargeRDFBench). The
service variable then disappears, and it is removed from the projections. The source assignment, and hence the
answers, are unchanged. A query in which a service variable occurs anywhere else is reported and skipped.

Usage: python3 tools/unfold_values.py IN-DIR OUT-DIR    (e.g., queries/serval/fedshop200/jou_id queries/serval/fedshop200/svc)
Prints one line per query (endpoints, SERVICE clauses before and after, size before and after).
"""
import re
import sys
from pathlib import Path

PAIR = re.compile(r"VALUES\s+(\?\w+)\s*\{([^{}]*)\}\s*SERVICE\s+(\?\w+)\s*\{")
IRI = re.compile(r"<[^<>\s]+>")


def body_end(text, start):
    """Index just after the brace that closes the group opened at text[start - 1] == '{'."""
    depth, i, quote = 1, start, None
    while depth:
        c = text[i]
        if quote:
            if c == "\\":
                i += 1
            elif c == quote:
                quote = None
        elif c in "\"'":
            quote = c
        elif c == "<":  # IRI: skip to '>' (a '<' operator is followed by a space)
            j = text.find(">", i)
            if j > i and not re.search(r"\s", text[i:j]):
                i = j
        elif c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
        i += 1
    return i


def unfold(text):
    variables = []
    while True:
        m = PAIR.search(text)
        if not m:
            break
        var, values, svar = m.group(1), m.group(2), m.group(3)
        if var != svar:
            raise ValueError(f"VALUES {var} followed by SERVICE {svar}")
        endpoints = IRI.findall(values)
        if not endpoints or IRI.sub("", values).strip():
            raise ValueError(f"VALUES {var} is not a list of IRIs")
        end = body_end(text, m.end())
        pattern = text[m.end():end - 1]
        copies = [f"SERVICE {e} {{{pattern}}}" for e in endpoints]
        replacement = copies[0] if len(copies) == 1 else " UNION ".join(f"{{ {c} }}" for c in copies)
        text = text[:m.start()] + replacement + text[end:]
        variables.append(var)
    for var in variables:
        # projections: SELECT [DISTINCT] ... ?var ... WHERE
        text = re.sub(rf"(SELECT[^{{]*?)\s{re.escape(var)}(?=[\s)])", r"\1", text)
        if re.search(rf"{re.escape(var)}(?!\w)", text):
            raise ValueError(f"service variable {var} occurs outside its VALUES and SERVICE clauses")
    return text, variables


def main():
    src, out = Path(sys.argv[1]), Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    total = skipped = 0
    for f in sorted(src.glob("*.sparql")):
        text = f.read_text()
        try:
            unfolded, variables = unfold(text)
        except ValueError as error:
            print(f"{f.stem}: skipped ({error})")
            skipped += 1
            continue
        (out / f.name).write_text(unfolded)
        total += 1
        endpoints = len(set(IRI.findall(" ".join(re.findall(r"SERVICE\s+(<[^>]+>)", unfolded)))))  # Python 3.8: no backslash in f-strings
        print(f"{f.stem}: {endpoints} endpoints, "
              f"{text.count('SERVICE')} -> {unfolded.count('SERVICE')} SERVICE clauses, "
              f"{len(text.encode())} -> {len(unfolded.encode())} bytes")
    print(f"{total} queries written to {out}, {skipped} skipped")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main()
