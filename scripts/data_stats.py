"""Statistics of the members of a federation, from its N-Quads or N-Triples dump, in the style of the dataset table of
LargeRDFBench (Saleem et al., JWS 2018): per member, distinct triples (dumps may repeat lines), distinct subjects, predicates, objects, and classes
(distinct objects of rdf:type), and owl:sameAs triples.

Each input file is one member when it is N-Triples (the member is the file name without extension); in N-Quads, the
member is the graph of each quad. Files are read one at a time, so memory grows with the largest member.

Usage: python3 scripts/data_stats.py OUT.csv FILE...   (e.g., the 200 .nq files of the FedShop200 dump)
"""
import csv
import re
import sys
from collections import defaultdict
from pathlib import Path

LINE = re.compile(r"^(\S+)\s+(\S+)\s+(.+?)(?:\s+(<[^>]*>|_:\S+))?\s*\.\s*$")
RDF_TYPE = "<http://www.w3.org/1999/02/22-rdf-syntax-ns#type>"
SAME_AS = "<http://www.w3.org/2002/07/owl#sameAs>"


def stats(path):
    members = defaultdict(lambda: {"t": set(), "s": set(), "p": set(), "o": set(), "c": set(), "sameas": set()})
    default = Path(path).stem
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            if not line.strip() or line.startswith("#"):
                continue
            m = LINE.match(line)
            if not m:
                raise ValueError(f"{path}: cannot parse {line[:120]!r}")
            s, p, o, g = m.groups()
            d = members[g.strip("<>") if g else default]
            d["t"].add(hash((s, p, o)))
            d["s"].add(hash(s))
            d["p"].add(p)
            d["o"].add(hash(o))
            if p == RDF_TYPE:
                d["c"].add(o)
            elif p == SAME_AS:
                d["sameas"].add(hash((s, o)))
    return members


def main():
    out, files = Path(sys.argv[1]), sys.argv[2:]
    rows, predicates, classes = [], set(), set()
    for path in files:
        for member, d in stats(path).items():
            rows.append(dict(member=member, triples=len(d["t"]), subjects=len(d["s"]), predicates=len(d["p"]),
                             objects=len(d["o"]), classes=len(d["c"]), sameas=len(d["sameas"])))
            predicates |= d["p"]
            classes |= d["c"]
        print(f"{path}: {rows[-1]}", file=sys.stderr)
    rows.sort(key=lambda r: r["member"])
    with open(out, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(f"{len(rows)} members, {sum(r['triples'] for r in rows):,} triples, {len(predicates)} distinct predicates "
          f"and {len(classes)} distinct classes over the federation; written {out}")


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    main()
