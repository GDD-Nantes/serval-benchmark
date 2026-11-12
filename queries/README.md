# SERVAL queries

Each federation has its queries in one directory per workload, one file per query, with the member endpoints written as
the SERVAL proxy serves them: `<http://localhost:7013/?default-graph-uri=G>` for LargeRDFBench and
`<http://localhost:7003/?default-graph-uri=G>` for FedShop200, G being the member's graph (`endpoint/graphs-*.txt`).
`scripts/workdir.py` copies them into the working directories of the runs, as `<query>-<form>.rq`, and writes the copy
with the members addressed by path (`<http://localhost:7013/<name>/sparql>`) that Comunica runs.

| Directory | Form | LargeRDFBench | FedShop200 | Source assignment |
|---|---|---|---|---|
| `base/` | – | 24 (S1–S14, C1–C10) | 170 (17 templates × 10 instances) | none: the benchmark's query |
| `as-written/` | `svc` | 24 | – | the authors' `SERVICE` clauses |
| `service-iri/` | `pure` | 24 | 170 | exact, constant `SERVICE` IRIs joined by `UNION` |
| `gp-aware/` | `jou` | 24 | 170 | exact, one set of members per graph pattern (join over union) |
| `result-aware/` | `uoj` | 24 | 170 | exact, the combinations of members (union over join) |

## Provenance

- **Base, GP-aware and result-aware queries:** the FeDivers experiments, <https://github.com/GDD-Nantes/fedivers-experiments>,
  commit `d3bca618b0da0984059cbfe5b9de12fcdc0fcd51` (2026-09-03), directories `queries/<federation>/{base,jou_id,uoj_id}`:
  Value/Service queries with the exact source assignment of FeDivers' "id" strategy (the summary of each member is its
  data, so the assignment has no false positive). Two changes: `SERVICE SILENT` becomes `SERVICE`, so that failed calls
  surface as errors instead of empty solutions (`scripts/normalize_queries.py`), and the member IRIs of FeDivers
  (`<http://localhost:99x0/sparql?default-graph-uri=G>`, or the bare graph IRI `<G>`) become those of the SERVAL proxy.
  FeDivers provides no Value/Service query for FedShop200 template q07, so its 10 instances are missing.
- **SERVICE-IRI queries:** each GP-aware query with every `VALUES ?g { … } SERVICE ?g { P }` unfolded into the `UNION`
  of `SERVICE <m> { P }` over its members `m` (`scripts/unfold_values.py`): the same assignment with constant endpoints,
  the only case that the SPARQL 1.1 Federated Query recommendation specifies normatively.
- **LargeRDFBench as written:** the `SERVICE` queries of the authors of LargeRDFBench, "BigRDFBench-SPARQL Endpoint
  Federation Queries-SPARQL1.1.txt", linked from the README of <https://github.com/dice-group/LargeRDFBench> (downloaded
  on 2026-11-07, sha256 `39a31b9a298615392bd627c2eca45f3e893fb2668b00ac384b2e3a547525063d`), extracted by
  `scripts/extract_lrb_service.py`: each endpoint `<http://<name>.system.ip.address:<port>/sparql>` becomes the member
  of the Interoperable Edition served on that port in the README's table, then the SERVAL proxy's member endpoint;
  nothing else is changed. LargeRDFBench is distributed under AGPL-3.0.
