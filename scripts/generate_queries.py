#!/usr/bin/env python3
"""Generate the workloads of queries/ from their sources, and check them (queries/README.md):

  base/, gp-aware/, result-aware/  (FedShop200) the FeDivers experiments at commit d3bca618 (queries/<federation>/{base,jou_id,
                                   uoj_id}): SERVICE SILENT -> SERVICE (scripts/normalize_queries.py), and the member
                                   IRIs of FeDivers (<http://localhost:99x0/sparql?default-graph-uri=G> or <G>) ->
                                   the SERVAL proxy's (<http://localhost:<proxy port>/?default-graph-uri=G>);
  service-iri/                     each GP-aware query unfolded (scripts/unfold_values.py), then the same IRIs;
  LargeRDFBench (since 2026-12-01, with --lrb-file and --lrb-queries): as-written/ is the authors' SPARQL 1.1 query
                                   file, extracted by scripts/extract_lrb_service.py, then the same IRIs; service-iri/,
                                   gp-aware/ and result-aware/ are generated from it (scripts/lrb_formulations.py): the
                                   authors' source assignment, 32 queries; base/ is queries.zip of the Interoperable
                                   Edition (B1-B8 named L1-L8). The FeDivers queries of LargeRDFBench are no longer used.
  FedShop200 q07                   FeDivers has no Value/Service query for this template. Its GP-aware queries come from
                                   a separate generation with ASK-based source selection (2026-05-19), kept in
                                   queries/sources/fedshop200-q07/: an OPTIONAL group with an empty VALUES clause is
                                   removed (drop_empty_optional), then normalized and rewritten as above, unfolded into
                                   SERVICE-IRI queries, and written in result-aware form by result_aware_optional; its
                                   base queries come from FeDivers.
The base queries are kept for the queries that have the other workloads.

Without --fedivers, the queries/ directory of the FeDivers experiments at that commit is fetched with git (sparse,
queries only) into DATA/sources/fedivers-experiments.

Usage: python3 scripts/generate_queries.py [--fedivers DIR] [--lrb-file FILE --lrb-queries ZIP] [--write]
  DIR       a directory with <federation>/{base,jou_id,uoj_id}/*.sparql
  --write   write queries/ instead of comparing with it
Exit code 0 iff every generated query equals its file in queries/ (always 0 with --write).
"""
import argparse
import re
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

from common import CONFIG, ROOT, path, step
from normalize_queries import normalize
from unfold_values import unfold

FEDIVERS = "https://github.com/GDD-Nantes/fedivers-experiments.git"
COMMIT = "d3bca618b0da0984059cbfe5b9de12fcdc0fcd51"
OLD_PREFIX = r"http://localhost:\d+/sparql\?default-graph-uri="
Q07 = ROOT / "queries" / "sources" / "fedshop200-q07"
VALUES1 = re.compile(r"VALUES (\?__g\d+) \{([^{}]*)\}")


EMPTY_VALUES = re.compile(r"VALUES\s*\(\s*\)\s*\{\s*\}")


def drop_empty_optional(jou):
    """Remove each OPTIONAL group whose VALUES clause is empty, VALUES ( ) { }: the ASK-based selection of the q07 sources
    writes it, followed by SERVICE with an unbound variable, when no member matches the pattern; the OPTIONAL then adds
    no answer, and SERVICE with an unbound variable is one of the cases where readings of SERVICE diverge."""
    while True:
        m = EMPTY_VALUES.search(jou)
        if not m:
            return jou
        start = jou.rfind("OPTIONAL", 0, m.start())
        depth, end = 0, None
        for j in range(jou.index("{", start), len(jou)):
            depth += (jou[j] == "{") - (jou[j] == "}")
            if depth == 0:
                end = j + 1
                break
        assert start >= 0 and end > m.end(), "an empty VALUES clause outside an OPTIONAL group"
        line = jou.rfind("\n", 0, start)
        jou = jou[:line] + jou[end:]


def result_aware_optional(jou):
    """The result-aware form of a GP-aware query whose required part is one VALUES/SERVICE pair and whose OPTIONAL parts
    each have their own VALUES/SERVICE pair (FedShop200 q07). As FeDivers writes the OPTIONAL parts of a result-aware
    query (LargeRDFBench C3), each OPTIONAL repeats the service variable of the required part in its VALUES clause, one
    row per combination of a required member and an optional member, so that each optional match stays consistent with
    the member chosen outside. The parts share no variable but constants, so every combination of contributing members
    contributes: the rows are the cross product of the GP-aware sets."""
    blocks = list(VALUES1.finditer(jou))
    first_optional = jou.find("OPTIONAL")
    assert blocks and first_optional > blocks[0].end() and all(b.start() > first_optional for b in blocks[1:]), \
        "expected one required VALUES clause before the OPTIONAL parts"
    outer, members = blocks[0].group(1), blocks[0].group(2).split()
    out, last = [], 0
    for b in blocks[1:]:
        indent = " " * (b.start() - jou.rfind("\n", 0, b.start()) - 1)
        rows = "".join(f"\n{indent}    ( {m} {o} )" for m in members for o in b.group(2).split())
        out.append(jou[last:b.start()] + f"VALUES ( {outer} {b.group(1)} ) {{{rows}\n{indent}  }}")
        last = b.end()
    return "".join(out) + jou[last:]


def fetch():
    """The queries/ directory of the FeDivers experiments at COMMIT (sparse, blobs of queries/ only)."""
    d = path("data") / "sources" / "fedivers-experiments"
    if not (d / "queries").exists():
        step(f"fetch {FEDIVERS} at {COMMIT[:8]} (queries/ only)")
        d.mkdir(parents=True, exist_ok=True)
        for args in (["init", "-q"], ["remote", "add", "origin", FEDIVERS], ["sparse-checkout", "init"],
                     ["sparse-checkout", "set", "queries"], ["fetch", "-q", "--depth", "1", "--filter=blob:none", "origin",
                                                             COMMIT], ["checkout", "-q", "FETCH_HEAD"]):
            subprocess.run(["git", "-C", str(d), *args], check=True)
    return d / "queries"


def rewriter(fed):
    graphs = (ROOT / "endpoint" / f"graphs-{fed}.txt").read_text().split()
    new = f"http://localhost:{CONFIG['federations'][fed]['proxy_port']}/?default-graph-uri="
    members = re.compile(f"<(?:{OLD_PREFIX})?({'|'.join(map(re.escape, graphs))})>")
    return lambda text: members.sub(lambda m: f"<{new}{m.group(1)}>", text)


def largerdfbench(lrb_file, lrb_queries):
    """The LargeRDFBench workloads (since 2026-12-01): the four forms of the 32 queries as written by the authors
    (scripts/lrb_formulations.py), and as base queries the 32 queries of the Interoperable Edition (queries.zip of Zenodo
    record 22140177, B1-B8 named L1-L8, as the authors' file names them)."""
    import lrb_formulations
    rewrite, out = rewriter("largerdfbench"), {}
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run([sys.executable, str(ROOT / "scripts" / "extract_lrb_service.py"), str(lrb_file), tmp],
                       check=True, stdout=subprocess.DEVNULL)
        for f in sorted(Path(tmp).glob("*.sparql")):
            forms, _ = lrb_formulations.formulations(rewrite(f.read_text()))
            for form, text in forms.items():
                out[f"largerdfbench/{form}/{f.stem}.rq"] = text
    with zipfile.ZipFile(lrb_queries) as z:
        for name in z.namelist():
            q = Path(name).stem
            if name.endswith(".sparql"):
                out[f"largerdfbench/base/{q.replace('B', 'L', 1) if q.startswith('B') else q}.sparql"] = \
                    normalize(z.read(name).decode("utf-8"))
    return out


def generate(src, lrb_file, lrb_queries):
    """{path relative to queries/: text}"""
    out = {}
    for fed in CONFIG["federations"]:
        if fed == "largerdfbench":
            if lrb_file and lrb_queries:
                out.update(largerdfbench(lrb_file, lrb_queries))
            continue
        rewrite = rewriter(fed)
        names = sorted(p.stem for p in (src / fed / "jou_id").glob("*.sparql"))
        for q in names:
            jou = normalize((src / fed / "jou_id" / f"{q}.sparql").read_text())
            out[f"{fed}/gp-aware/{q}.rq"] = rewrite(jou)
            out[f"{fed}/result-aware/{q}.rq"] = rewrite(normalize((src / fed / "uoj_id" / f"{q}.sparql").read_text()))
            out[f"{fed}/service-iri/{q}.rq"] = rewrite(unfold(jou)[0])
            out[f"{fed}/base/{q}.sparql"] = normalize((src / fed / "base" / f"{q}.sparql").read_text())
        if fed == "fedshop200":
            for f in sorted(Q07.glob("q07?.sparql")):
                q, jou = f.stem, drop_empty_optional(normalize(f.read_text()))
                out[f"{fed}/gp-aware/{q}.rq"] = rewrite(jou)
                out[f"{fed}/result-aware/{q}.rq"] = rewrite(result_aware_optional(jou))
                out[f"{fed}/service-iri/{q}.rq"] = rewrite(unfold(jou)[0])
                out[f"{fed}/base/{q}.sparql"] = normalize((src / fed / "base" / f"{q}.sparql").read_text())
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--fedivers", type=Path)
    p.add_argument("--lrb-file", type=Path)
    p.add_argument("--lrb-queries", type=Path)
    p.add_argument("--write", action="store_true")
    a = p.parse_args()
    if bool(a.lrb_file) != bool(a.lrb_queries):
        sys.exit("--lrb-file and --lrb-queries go together")
    queries = generate(a.fedivers or fetch(), a.lrb_file, a.lrb_queries)
    if a.write:
        for rel, text in queries.items():
            (ROOT / "queries" / rel).parent.mkdir(parents=True, exist_ok=True)
            (ROOT / "queries" / rel).write_text(text)
        step(f"{len(queries)} queries written to queries/")
        return
    differ = [rel for rel, text in queries.items() if not (ROOT / "queries" / rel).exists()
              or (ROOT / "queries" / rel).read_text() != text]
    kinds = {"as-written", "base", "gp-aware", "result-aware", "service-iri"}
    generated = {d for rel in queries for d in [rel.split("/")[1]]}
    missing = [str(f.relative_to(ROOT / "queries")) for f in sorted((ROOT / "queries").glob("*/*/*"))
               if f.parent.name in kinds & generated and str(f.relative_to(ROOT / "queries")) not in queries]
    step(f"{len(queries)} queries generated: {len(queries) - len(differ)} identical to queries/, {len(differ)} different "
         f"or new, {len(missing)} in queries/ but not generated"
         + ("" if a.lrb_file else " (LargeRDFBench not checked: no --lrb-file and --lrb-queries)"))
    for rel in (differ + missing)[:20]:
        print("  ", rel)
    sys.exit(1 if differ or missing else 0)


if __name__ == "__main__":
    main()
