#!/usr/bin/env python3
"""Duplicate triples in the dump of a federation: lines repeated inside a member, and triples present in several
members, with the predicates of the latter.

Each member is streamed through riot (Apache Jena), which writes canonical N-Triples or N-Quads, so that two members
writing the same RDF terms differently still agree; each triple (graph left out) is reduced to a 64-bit hash
(BLAKE2b). A triple with a blank node is salted with its member: blank nodes are local to a member, so such a triple
is never counted as shared. A second pass streams, for each combination of members that share triples, its smallest
member, to name the predicates of the shared triples.

Members: LargeRDFBench, the 13 files of rdf_datasets.zip (N-Triples or Turtle); FedShop200, the 200 N-Quads files of
fedshop_dataset.zip, one graph each.

Usage: python3 scripts/data_duplicates.py fedshop200|largerdfbench [SOURCE] [--jobs N] [--work DIR]
  SOURCE  the archive (default: DATA/download/<archive>, scripts/index.py download) or a directory of its files
  --jobs  members processed in parallel (default 3; each takes about 2.5 cores)
  --work  where the hashes go (default DATA/work/duplicates-<federation>; 8 bytes per triple, removed at the end)
Writes results/data-stats/<federation>-duplicates.csv (per member: triples in the dump, distinct, repeated, shared
with another member) and <federation>-duplicates-shared.csv (per combination of members and predicate: shared
triples). Requires unzip (for an archive), riot on the PATH, and numpy.
"""
import argparse
import csv
import hashlib
import shutil
import subprocess
import sys
import zipfile
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

from common import ROOT, path, step

BUCKETS = 16


def members(source):
    """[(member, entry or file, riot syntax)]"""
    syntax = {"nt": "ntriples", "ttl": "turtle", "nq": "nquads"}
    if source.is_dir():
        names = sorted(str(p) for p in source.rglob("*") if p.suffix[1:] in syntax)
    else:
        names = sorted(n for n in zipfile.ZipFile(source).namelist() if n.rsplit(".", 1)[-1] in syntax)
    return [(Path(n).stem, n, syntax[n.rsplit(".", 1)[-1]]) for n in names]


def stream(source, name, syn):
    """canonical lines of one member, as (process list, stdout)"""
    procs = []
    if source.is_dir():
        src = open(name, "rb")
    else:
        procs.append(subprocess.Popen(["unzip", "-p", str(source), name], stdout=subprocess.PIPE))
        src = procs[-1].stdout
    out = "nquads" if syn == "nquads" else "ntriples"
    procs.append(subprocess.Popen(["riot", f"--syntax={syn}", f"--output={out}", "--nocheck", "--base=http://example.org/"],
                                  stdin=src, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                  env={**__import__("os").environ, "JVM_ARGS": "-Xmx2g"}))
    return procs, procs[-1].stdout


def key(line, member, quads):
    """the triple of a canonical line (graph and final dot left out), salted if it has a blank node"""
    t = line.rsplit(b" ", 2)[0] if quads else line[:-2]
    return member.encode() + b"\0" + t if t.startswith(b"_:") or b" _:" in t else t


def h64(b):
    return int.from_bytes(hashlib.blake2b(b, digest_size=8).digest(), "little")


def hash_member(args):
    source, member, name, syn, work = args
    procs, out = stream(source, name, syn)
    bufs = [[] for _ in range(BUCKETS)]
    files = [open(work / f"{member}.{b:02d}.u64", "wb") for b in range(BUCKETS)]
    n = 0
    for line in out:
        line = line.rstrip()
        if not line or line[0] == 35:
            continue
        h = h64(key(line, member, syn == "nquads"))
        b = bufs[h >> 60]
        b.append(h)
        if len(b) >= 1 << 20:
            np.array(b, dtype=np.uint64).tofile(files[h >> 60])
            b.clear()
        n += 1
    for b, f in zip(bufs, files):
        np.array(b, dtype=np.uint64).tofile(f)
        f.close()
    codes = [p.wait() for p in procs]
    if any(codes):
        raise RuntimeError(f"{member}: exit codes {codes}")
    return member, n


def count(work, names):
    """per member (lines, distinct), and {shared hash: tuple of the indexes of its members}"""
    lines, distinct, shared = Counter(), Counter(), {}
    for b in range(BUCKETS):
        hs, ms = [], []
        for i, m in enumerate(names):
            a = np.fromfile(work / f"{m}.{b:02d}.u64", dtype=np.uint64)
            lines[m] += len(a)
            u = np.unique(a)
            distinct[m] += len(u)
            hs.append(u)
            ms.append(np.full(len(u), i, dtype=np.uint64))
        h, m = np.concatenate(hs), np.concatenate(ms)
        order = np.argsort(h, kind="stable")
        h, m = h[order], m[order]
        uniq, start, counts = np.unique(h, return_index=True, return_counts=True)
        multi = counts > 1
        for s, c, v in zip(start[multi].tolist(), counts[multi].tolist(), uniq[multi].tolist()):
            shared[v] = tuple(sorted(m[s:s + c].tolist()))
    return lines, distinct, shared


def predicates(source, mems, names, distinct, shared):
    """{combination: Counter(predicate: shared triples)}: each combination read from its smallest member"""
    by_combo = defaultdict(set)
    for h, combo in shared.items():
        by_combo[combo].add(h)
    todo = defaultdict(list)  # member -> combinations it covers
    for combo in by_combo:
        todo[min((names[i] for i in combo), key=lambda m: distinct[m])].append(combo)
    out = defaultdict(Counter)
    for member, masks in todo.items():
        name, syn = next((n, s) for m, n, s in mems if m == member)
        want = {h: combo for combo in masks for h in by_combo[combo]}
        seen = set()
        procs, lines = stream(source, name, syn)
        for line in lines:
            line = line.rstrip()
            if not line or line[0] == 35:
                continue
            h = h64(key(line, member, syn == "nquads"))
            if h in want and h not in seen:
                seen.add(h)
                out[want[h]][line.split(b" ", 2)[1].decode()] += 1
        for p in procs:
            p.wait()
    return out


def main():
    from index import DATASETS
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("federation", choices=sorted(DATASETS))
    p.add_argument("source", nargs="?", type=Path)
    p.add_argument("--jobs", type=int, default=3)
    p.add_argument("--work", type=Path)
    a = p.parse_args()
    if not shutil.which("riot"):
        sys.exit("riot (Apache Jena) is not on the PATH")
    source = (a.source or path("data") / "download" / DATASETS[a.federation][1]).resolve()
    work = a.work or path("data") / "work" / f"duplicates-{a.federation}"
    work.mkdir(parents=True, exist_ok=True)
    mems = members(source)
    names = [m for m, _, _ in mems]
    step(f"{a.federation}: {len(mems)} members from {source}, {a.jobs} at a time")
    size = (lambda n: Path(n).stat().st_size) if source.is_dir() else zipfile.ZipFile(source).getinfo
    biggest_first = sorted(mems, key=lambda m: -(size(m[1]) if source.is_dir() else size(m[1]).file_size))
    with ProcessPoolExecutor(a.jobs) as pool:
        for member, n in pool.map(hash_member, [(source, m, n, s, work) for m, n, s in biggest_first]):
            print(f"  {member}: {n:,} triples")
    lines, distinct, shared = count(work, names)
    preds = predicates(source, mems, names, distinct, shared) if shared else {}
    shutil.rmtree(work)
    per_member = Counter(names[i] for combo in shared.values() for i in combo)
    out = ROOT / "results" / "data-stats"
    with open(out / f"{a.federation}-duplicates.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["member", "triples_in_dump", "distinct", "repeated", "shared_with_another_member"])
        for m in names:
            w.writerow([m, lines[m], distinct[m], lines[m] - distinct[m], per_member[m]])
    combos = Counter(shared.values())
    with open(out / f"{a.federation}-duplicates-shared.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["members", "shared_triples", "predicate", "triples"])
        for combo, n in combos.most_common():
            label = "+".join(names[i] for i in combo)
            for pred, k in preds.get(combo, Counter()).most_common():
                w.writerow([label, n, pred, k])
    total = sum(lines.values())
    step(f"{total:,} triples in the dump, {sum(distinct.values()):,} distinct per member "
         f"({total - sum(distinct.values()):,} repeated lines); {len(shared):,} distinct triples in 2+ members")
    for combo, n in combos.most_common():
        print(f"  {n:,}  {' + '.join(names[i] for i in combo)}")


if __name__ == "__main__":
    main()
