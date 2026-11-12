"""Extract the SERVICE versions of the LargeRDFBench queries from the authors' SPARQL 1.1 query file.

LargeRDFBench (https://github.com/dice-group/LargeRDFBench, README, "Benchmark Queries") distributes its 40 queries
in a SPARQL 1.0 and a SPARQL 1.1 version; the SPARQL 1.1 version writes each query with SERVICE clauses whose
endpoints are constant IRIs, one copy of a graph pattern per candidate endpoint, combined with UNION. The file is
"BigRDFBench-SPARQL Endpoint Federation Queries-SPARQL1.1.txt", linked from the README (http://goo.gl/hnJ8D3, i.e.,
Google Drive file 0BzemFAUFXpqON0tvZUoyVXNPdGM).

Each query is written to OUT/<q>.sparql with its endpoints replaced by the graph IRI of the corresponding member of
the Interoperable Edition (http://example.org/<Member>), as in the Value/Service queries of SERVAL, so that
experiments/fedshop200-sample/prepare.py addresses the members of the SERVAL endpoint. The endpoints are identified
by their port, as in the README's table of datasets (your.system.ip.address:<port>/sparql). The queries are
otherwise kept as written, except that Windows line ends are removed.

Usage: python3 tools/extract_lrb_service.py SPARQL11-FILE [OUT, default queries/largerdfbench-service/svc]
"""
import hashlib
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PORTS = {8887: "LinkedTCGA-M", 8888: "LinkedTCGA-E", 8889: "LinkedTCGA-A", 8890: "ChEBI", 8891: "DBPedia-Subset",
         8892: "DrugBank", 8893: "GeoNames", 8894: "Jamendo", 8895: "KEGG", 8896: "LMDB", 8897: "NYT", 8898: "SWDFood",
         8899: "Affymetrix"}
ENDPOINT = re.compile(r"<http://[A-Za-z0-9_.-]*system\.ip\.address:(\d+)/sparql/?>")
HEADER = re.compile(r"^-+\s*(\w+)\s+SPARQL 1\.1\s*-+\s*$", re.M)
BLOCK = re.compile(r"^#{10,}", re.M)


def main():
    source = Path(sys.argv[1])
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / "queries" / "largerdfbench-service" / "svc"
    raw = source.read_bytes()
    text = raw.decode("utf-8").replace("\r", "")
    out.mkdir(parents=True, exist_ok=True)
    headers = list(HEADER.finditer(text))
    for i, h in enumerate(headers):
        name = h.group(1)
        end = headers[i + 1].start() if i + 1 < len(headers) else len(text)
        body = text[h.end():end]
        cut = BLOCK.search(body)  # the next query's banner
        query = (body[:cut.start()] if cut else body).strip() + "\n"
        unknown = {m.group(1) for m in ENDPOINT.finditer(query)} - {str(p) for p in PORTS}
        if unknown:
            sys.exit(f"{name}: unknown endpoint port(s) {sorted(unknown)}")
        query = ENDPOINT.sub(lambda m: f"<http://example.org/{PORTS[int(m.group(1))]}>", query)
        if "system.ip.address" in query:
            sys.exit(f"{name}: an endpoint IRI was not recognized")
        (out / f"{name}.sparql").write_text(query)
    print(f"{len(headers)} queries written to {out}; source {source.name}, "
          f"sha256 {hashlib.sha256(raw).hexdigest()}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    main()
