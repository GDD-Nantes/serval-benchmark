#!/usr/bin/env python3
"""Merge result directories that hold different engines on the same queries into one, for the explorer and the summary.

Each DIR has the layout of results/: DIR/<federation>/r<k>/{results,exec-times,failures,trace-runs}.csv. The CSV
files of the same federation, repetition, and name are concatenated (the header once; the headers must be equal; a pair
of query, form, and engine in two directories is an error). The reference answers' counts (truth/ground-truth.log) are
taken from the first DIR that has them, and TO/<federation>/truth/reference.tar.xz is a symbolic link to the first one
found, for the explorer's reference answers. Nothing is written to the DIRs.

Branch hefquin-serval: the campaign of 2026-12 (results/) and the runs of HeFQUIN-serval (results-hefquin-serval/), then
the explorer with the nine engines:
  python3 scripts/merge_results.py output-hefquin-serval/merged results results-hefquin-serval
  python3 scripts/explore.py --output output-hefquin-serval/merged --to output-hefquin-serval/merged/explore

Usage: python3 scripts/merge_results.py TO DIR DIR...
"""
import csv
import re
import shutil
import sys
from pathlib import Path

NAMES = ("results.csv", "exec-times.csv", "failures.csv", "trace-runs.csv")


def main():
    if len(sys.argv) < 4:
        sys.exit(__doc__.strip().splitlines()[-1])
    to, dirs = Path(sys.argv[1]), [Path(d) for d in sys.argv[2:]]
    feds = sorted({f.name for d in dirs for f in d.iterdir() if f.is_dir() and any(f.glob("r*/results.csv"))})
    for fed in feds:
        reps = sorted({r.name for d in dirs for r in (d / fed).glob("r*")
                       if re.fullmatch(r"r\d+", r.name) and (r / "results.csv").exists()})
        for rep in reps:
            for name in NAMES:
                parts = [d / fed / rep / name for d in dirs if (d / fed / rep / name).exists()]
                if not parts:
                    continue
                header, rows, seen = None, [], {}
                for p in parts:
                    with open(p, newline="", encoding="utf-8") as fh:
                        r = csv.reader(fh)
                        h = next(r)
                        if header is None:
                            header = h
                        elif h != header:
                            sys.exit(f"{p}: header {h} differs from {header}")
                        for row in r:
                            if {"query", "form", "engine"} <= set(h):
                                key = tuple(row[h.index(k)] for k in ("query", "form", "engine"))
                                if key in seen and seen[key] != p:
                                    sys.exit(f"{'-'.join(key)} is in {seen[key]} and in {p}")
                                seen[key] = p
                            rows.append(row)
                out = to / fed / rep / name
                out.parent.mkdir(parents=True, exist_ok=True)
                with open(out, "w", newline="", encoding="utf-8") as fh:
                    w = csv.writer(fh, lineterminator="\n")
                    w.writerow(header)
                    w.writerows(rows)
        truth = next((d / fed / "truth" / "ground-truth.log" for d in dirs
                      if (d / fed / "truth" / "ground-truth.log").exists()), None)
        if truth:
            (to / fed / "truth").mkdir(parents=True, exist_ok=True)
            shutil.copy(truth, to / fed / "truth" / "ground-truth.log")
        archive = next((d / fed / "truth" / "reference.tar.xz" for d in dirs
                        if (d / fed / "truth" / "reference.tar.xz").exists()), None)
        if archive:
            link = to / fed / "truth" / "reference.tar.xz"
            link.parent.mkdir(parents=True, exist_ok=True)
            if link.is_symlink() or link.exists():
                link.unlink()
            link.symlink_to(archive.resolve())
        print(f"{to / fed}: {', '.join(reps)} from {', '.join(str(d) for d in dirs)}")


if __name__ == "__main__":
    main()
