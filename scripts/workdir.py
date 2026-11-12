#!/usr/bin/env python3
"""Prepare a working directory of the runs: OUTPUT/<federation>/<name>/ with
  queries/<q>-<form>.rq        the queries of the federation's workloads (config/config.yaml), the form being svc (as
                               written), pure (SERVICE-IRI), jou (GP-aware) or uoj (result-aware);
  queries-paths/<q>-<form>.rq  the same with the members addressed by path, <proxy>/<name>/sparql (served by the proxy,
                               endpoint/serval_proxy.py --graphs), for Comunica, whose HTTP client drops the query string
                               of endpoint IRIs;
  reference                    a link to ../truth/reference, the reference answers (scripts/ground_truth.py), except in
                               the directory truth itself.
The repetitions are r1, r2, ...; the reference answers are computed once, in truth/.

Usage: python3 scripts/workdir.py FEDERATION NAME   (e.g. largerdfbench r1, or largerdfbench truth)
"""
import argparse
import os
import re
import shutil
import sys

from common import FORMS, ROOT, federation, path, step

sys.path.insert(0, str(ROOT / "endpoint"))
from serval_proxy import member_routes  # noqa: E402

MEMBER = re.compile(r"<(http://localhost:\d+/)\?default-graph-uri=([^>]+)>")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("federation")
    p.add_argument("name")
    a = p.parse_args()
    fed = federation(a.federation)
    work = path("output") / a.federation / a.name
    for d in ("queries", "queries-paths"):
        if (work / d).exists():
            shutil.rmtree(work / d)
        (work / d).mkdir(parents=True)
    graphs = (ROOT / "endpoint" / f"graphs-{a.federation}.txt").read_text().split()
    paths = {g: route for route, g in member_routes(graphs).items()}
    n = 0
    for workload in fed["workloads"]:
        for q in sorted((ROOT / "queries" / a.federation / workload).glob("*.rq")):
            text = q.read_text()
            name = f"{q.stem}-{FORMS[workload]}.rq"
            (work / "queries" / name).write_text(text)
            (work / "queries-paths" / name).write_text(
                MEMBER.sub(lambda m: f"<{m.group(1).rstrip('/')}{paths[m.group(2)]}>", text))
            n += 1
    if a.name != "truth":
        link = work / "reference"
        if not link.is_symlink():
            if link.exists():
                sys.exit(f"{link} exists and is not a link")
            os.symlink("../truth/reference", link)
    step(f"{work}: {n} queries ({', '.join(fed['workloads'])})")


if __name__ == "__main__":
    main()
