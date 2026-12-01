#!/usr/bin/env python3
"""Compare the reference answers of the LargeRDFBench queries computed on the two backends (QLever and Virtuoso, by
scripts/check_lrb_formulations.py), and with the expected results of the Interoperable Edition (results.zip of Zenodo
record 22140177), query by query, as bags and as sets.

The terms are compared by value: an IRI by its text; a numeric literal, or a plain literal that reads as a number (the
edition gives some TCGA values untyped), by its value to 6 significant digits (the precision of some expected results of
the edition), whatever its datatype and lexical form, since QLever stores numeric literals by value; a boolean by value;
any other literal by its lexical form and language tag, without its datatype (QLever writes dates without theirs in
TSV). The service variables ?__gN are left out.

Usage: python3 scripts/compare_lrb_references.py DIR [EDITION-RESULTS-ZIP]
  DIR  the output of scripts/lrb_formulations.py, with reference-qlever/ and reference-virtuoso/; writes
       compare-references.md
"""
import json
import re
import sys
import zipfile
from collections import Counter
from decimal import Decimal, InvalidOperation
from pathlib import Path

NUMERIC = {"integer", "decimal", "double", "float", "int", "long", "short", "byte", "nonNegativeInteger",
           "positiveInteger", "negativeInteger", "nonPositiveInteger", "unsignedLong", "unsignedInt",
           "unsignedShort", "unsignedByte"}
XSD = "http://www.w3.org/2001/XMLSchema#"
LITERAL = re.compile(r'^"(.*)"(?:@([A-Za-z0-9-]+)|\^\^<([^>]*)>)?$', re.S)
NUMBER = re.compile(r"^[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?$")
ESCAPES = {"t": "\t", "n": "\n", "r": "\r", '"': '"', "\\": "\\", "'": "'", "b": "\b", "f": "\f"}


def number(text):
    """A number by value, to 6 significant digits: the precision of some expected results of the edition (C10:
    32.0465 for 32.04647915902)."""
    try:
        d = Decimal(text.strip())
    except InvalidOperation:
        return None
    return format(float(d), ".6g")


def unescape(s):
    s = re.sub(r"\\u([0-9A-Fa-f]{4})|\\U([0-9A-Fa-f]{8})", lambda m: chr(int(m.group(1) or m.group(2), 16)), s)
    return re.sub(r"\\(.)", lambda m: ESCAPES.get(m.group(1), m.group(1)), s)


def literal(value, datatype=None, lang=None):
    numeric = datatype and datatype.startswith(XSD) and datatype[len(XSD):] in NUMERIC
    if numeric or (not lang and datatype in (None, XSD + "string") and NUMBER.match(value.strip())):
        n = number(value)
        if n is not None:
            return ("num", n)
    if datatype == XSD + "boolean":
        return ("bool", value.strip().lower() in ("true", "1"))
    return ("lit", value, (lang or "").lower())  # other datatypes: QLever writes dates without theirs


def tsv_term(cell):
    """A term of SPARQL TSV results (Turtle syntax; numbers and booleans may be bare)."""
    if cell == "":
        return None
    if cell.startswith("<") and cell.endswith(">"):
        return ("iri", cell[1:-1])
    if cell.startswith("_:"):
        return ("bnode",)
    m = LITERAL.match(cell)
    if m:
        return literal(unescape(m.group(1)), m.group(3), m.group(2))
    if NUMBER.match(cell):
        return ("num", number(cell))
    if cell in ("true", "false"):
        return ("bool", cell == "true")
    return ("lit", cell, "")


def json_term(b):
    if b is None:
        return None
    if b["type"] == "uri":
        return ("iri", b["value"])
    if b["type"] == "bnode":
        return ("bnode",)
    return literal(b["value"], b.get("datatype"), b.get("xml:lang"))


def from_tsv(path):
    lines = path.read_text(encoding="utf-8").split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    header = [h.lstrip("?$") for h in lines[0].split("\t")]
    keep = sorted((h, i) for i, h in enumerate(header) if not h.startswith("__g"))
    rows = Counter()
    for line in lines[1:]:
        cells = line.split("\t")
        rows[tuple(tsv_term(cells[i]) if i < len(cells) else None for _, i in keep)] += 1
    return [h for h, _ in keep], rows


def from_srj(data):
    d = json.loads(data)
    names = sorted(v for v in d["head"]["vars"] if not v.startswith("__g"))
    rows = Counter(tuple(json_term(b.get(v)) for v in names) for b in d["results"]["bindings"])
    return names, rows


RANK = {"equal": 3, "equal as sets": 2, "differ": 1}


def describe(rows):
    return f"{sum(rows.values()):,} ({len(rows):,} distinct)" if rows is not None else "–"


def relation(a, b):
    if a is None or b is None:
        return "–"
    if a == b:
        return "equal"
    if set(a) == set(b):
        return "equal as sets"
    return f"differ: {len(set(a) - set(b)):,} / {len(set(b) - set(a)):,} distinct answers only on one side"


def main():
    d = Path(sys.argv[1])
    edition = zipfile.ZipFile(sys.argv[2]) if len(sys.argv) > 2 else None
    queries = sorted((f.stem for f in (d / "as-written").glob("*.rq")), key=lambda q: (q[0], int(q[1:])))
    lines = ["# LargeRDFBench reference answers: QLever, Virtuoso and the expected results of the Interoperable Edition", "",
             "Answers compared by value (numeric literals by value, xsd:string as plain), as bags; "
             "\"equal as sets\" when only the multiplicities differ.", "",
             "| query | QLever | Virtuoso | QLever vs Virtuoso | edition | QLever vs edition | Virtuoso vs edition |",
             "|---|---|---|---|---|---|---|"]
    for q in queries:
        got = {}
        for backend in ("qlever", "virtuoso"):
            f = d / f"reference-{backend}" / f"{q}.tsv"
            got[backend] = from_tsv(f)[1] if f.exists() else None
        ed, label = None, ""
        if edition is not None:
            # the edition names the large data queries B1-B8; S7 and C8 also come as _complete versions: the one
            # closest to the references is shown
            base = q.replace("L", "B")
            files = [n for n in (f"{base}.srj", f"{base}_complete.srj") if n in edition.namelist()]
            best = None
            for n in files:
                rows = from_srj(edition.read(n))[1]
                rank = max(RANK.get(relation(got[b], rows).split(":")[0], 0) for b in got)
                if best is None or rank > best[0]:
                    best = (rank, rows, n)
            if best:
                ed, label = best[1], f" `{best[2]}`" if len(files) > 1 else ""
        lines.append(f"| {q} | {describe(got['qlever'])} | {describe(got['virtuoso'])} | "
                     f"{relation(got['qlever'], got['virtuoso'])} | {describe(ed)}{label} | {relation(got['qlever'], ed)} | "
                     f"{relation(got['virtuoso'], ed)} |")
        print(lines[-1], flush=True)
    (d / "compare-references.md").write_text("\n".join(lines) + "\n")
    print(f"written: {d / 'compare-references.md'}")


if __name__ == "__main__":
    main()
