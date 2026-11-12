#!/usr/bin/env python3
"""Normalize the Value/Service queries of the Fedivers corpus for SERVAL.

Reads every .sparql file under queries/fedivers/ (kept verbatim) and writes the
normalized query to the same relative path under queries/serval/. Transformations:
  1. SERVICE SILENT -> SERVICE: failures of remote invocations must surface as
     errors instead of silently producing empty solutions (decision of 2026-10-26).
  (Endpoint IRI normalization is to be added here.)

Usage: python3 tools/normalize_queries.py
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "queries" / "fedivers"
DST = ROOT / "queries" / "serval"
SILENT = re.compile(r"\bSERVICE\s+SILENT\b", re.IGNORECASE)


def normalize(text):
    return SILENT.sub("SERVICE", text)


def main():
    files = changed = 0
    for src in sorted(SRC.rglob("*.sparql")):
        dst = DST / src.relative_to(SRC)
        dst.parent.mkdir(parents=True, exist_ok=True)
        text = src.read_text(encoding="utf-8")
        new = normalize(text)
        dst.write_text(new, encoding="utf-8")
        files += 1
        changed += new != text
    print(f"{files} queries written to {DST.relative_to(ROOT)}, {changed} modified")


if __name__ == "__main__":
    main()
