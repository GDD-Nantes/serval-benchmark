# SERVAL queries

Each federation has its queries in one directory per workload, one file per query, with the member endpoints written as
the SERVAL proxy serves them: `<http://localhost:7013/?default-graph-uri=G>` for LargeRDFBench and
`<http://localhost:7003/?default-graph-uri=G>` for FedShop200, G being the member's graph (`endpoint/graphs-*.txt`).
`scripts/workdir.py` copies them into the working directories of the runs, as `<query>-<form>.rq`, and writes the copy
with the members addressed by path (`<http://localhost:7013/<name>/sparql>`) that Comunica runs.

| Directory | Form | Label | LargeRDFBench | FedShop200 | Source assignment |
|---|---|---|---|---|---|
| `base/` | – | – | 32 (S1–S14, C1–C10, L1–L8) | 180 (18 templates × 10 instances) | none: the benchmark's query |
| `as-written/` | `svc` | iri (LargeRDFBench) | 32³ | – | the authors' `SERVICE` clauses |
| `service-iri/` | `pure` | iri (FedShop200) | 32²˒³ | 180 | exact¹, constant `SERVICE` IRIs joined by `UNION` |
| `gp-aware/` | `jou` | var-jou | 32² | 180 | exact¹, one set of members per graph pattern (join over union) |
| `result-aware/` | `uoj` | var-uoj | 32² | 180 | exact¹, the combinations of members (union over join) |

The labels (2026-12-04) name a formulation by the shape of its query: iri, constant endpoints; var-jou and var-uoj, a
variable endpoint bound by `VALUES`, as a join over unions or a union over joins (abbreviated iri, varj, varu). The
directories, workloads (`config/config.yaml`) and form codes keep their earlier names: `service-iri`, `gp-aware`
and `result-aware`, after the earlier names of these formulations (SERVICE-IRI, GP-aware, result-aware).

¹ FedShop200 q07: FeDivers' published queries since 2026-12-01; the campaign of 2026-11 used a separate generation whose offer part was not exact (below).
² LargeRDFBench since 2026-12-01: generated from the queries as written, with the authors' source assignment, which is
not exact (C4 loses answers); the campaign of 2026-11 used the 24 FeDivers queries with the exact assignment (below).
³ LargeRDFBench's iri workload is `as-written/` (2026-12-04): its `service-iri/` queries are the same queries up
to braces, dots and blanks, with the same `SERVICE` IRIs (the same outcome in all 256 pairs of query and engine of the
campaign of 2026-12), so they are no longer run (`config/config.yaml`, `results/SETUP.md`).

`largerdfbench/motivation/` holds the motivating example of the paper (Fig. 1), outside the workloads: S6 with the
source assignment of its authors as a var-jou (`S6-jou.rq`) and a var-uoj (`S6-uoj.rq`) Value/Service query,
written by hand from S6 as written (`as-written/S6.rq`), with the same four endpoints; `snakemake -c1 motivation` runs
them in `output/largerdfbench/motivation-*` (`scripts/workdir.py`).

`largerdfbench/reference/` holds rewritten reference queries, outside the workloads (since 2026-12-06): `L5.rq`,
`L6.rq` and `C5-nolimit.rq` (C5 without its `LIMIT`). These three queries join two graph patterns only through a
`FILTER` (a theta join), and QLever does not evaluate them with `SERVICE` as `GRAPH` within 1 h (L5: 46 min). The
rewritten `GRAPH` queries evaluate the small side first and, for L5 and C5, turn the filter into a join on a key
bound by `BIND(STR(…))`; QLever answers them in about 1 min, 40 s and 1 s. `scripts/ground_truth.py` uses them in place
of the query with `SERVICE` as `GRAPH`, after checking the condition on the data that each file states (L5, C5:
string literals). Each file says why it has the same answers, and which answers it was checked against.

## Provenance

- **Base, var-jou and var-uoj queries:** the FeDivers experiments, <https://github.com/GDD-Nantes/fedivers-experiments>,
  commit `c3084ef9d6fc11dcd17630ee6af7d62d6e7b24e8` (2026-11-22; `d3bca618…` of 2026-09-03 for the campaign of 2026-11,
  identical but for q07), directories `queries/<federation>/{base,jou_id,uoj_id}`:
  Value/Service queries with the exact source assignment of FeDivers' "id" strategy (the summary of each member is its
  data, so the assignment has no false positive). Two changes: `SERVICE SILENT` becomes `SERVICE`, so that failed calls
  surface as errors instead of empty solutions (`scripts/normalize_queries.py`), and the member IRIs of FeDivers
  (`<http://localhost:99x0/sparql?default-graph-uri=G>`, or the bare graph IRI `<G>`) become those of the SERVAL proxy.
- **FedShop200 q07, since 2026-12-01:** the var-jou queries that FeDivers published on 2026-11-22 (commit `c3084ef`,
  "added missing q07s", `jou_id` only), with the same two changes. Their decomposition puts the offer part, an `OPTIONAL`
  with its date `FILTER`, inside the `SERVICE` clause of the product part, whose members are the 8 rating sites and the
  vendor. The var-uoj queries are written by `scripts/generate_queries.py` (`result_aware_optional`), as FeDivers
  writes `OPTIONAL` parts; the iri queries are unfolded as for the others. Checked on the endpoint (2026-12-04):
  the offer `OPTIONAL` evaluated at each member gives the rows of the product without offer at the rating sites, which
  the flat version does not give when an offer passes the `FILTER`, on q07i only (7 answers more). The reference
  answers are those of the queries with `SERVICE` evaluated as `GRAPH` (`README.md`, Reference answers).
- **FedShop200 q07 of the campaign of 2026-11, var-jou queries:** a separate, unpublished run of the FeDivers generator by the authors of
  FeDivers (2026-05-19) for the 10 instances of q07, with ASK-based source selection (`sources/fedshop200-q07/README.md`): each `SERVICE` clause lists the members where an `ASK` query on its basic graph pattern succeeds,
  without the `FILTER` of its group. Kept as received in `sources/fedshop200-q07/` (with the metadata of the
  generation), and processed by `scripts/generate_queries.py`: an `OPTIONAL` group whose `VALUES` clause is empty
  (`VALUES ( ) { }`, written when no member matches, followed by `SERVICE` with an unbound variable) is removed
  (q07b, q07e, q07h: the offer part, which no member answers); then the same two changes as above. The var-uoj
  queries are written by the same script, as FeDivers writes `OPTIONAL` parts (LargeRDFBench C3): each `OPTIONAL`
  repeats the service variable of the required part in its `VALUES` clause, one row per pair of a required member and
  an optional member. Checked on the endpoint (2026-11-14), for every instance: the base query, the flat version and
  the three formulations with `SERVICE` as `GRAPH` have the same answers, as bags (q07d: the iri query; its
  Value/Service queries as `GRAPH` exceed QLever's memory); every member of the product and review parts contributes
  answers. The offer part is not exact: it lists the vendors whose offers match the pattern but not its date `FILTER`
  (q07a, c, d, f, g, j: no vendor contributes; q07i: 1 of 2).
- **iri queries:** each var-jou query with every `VALUES ?g { … } SERVICE ?g { P }` unfolded into the `UNION`
  of `SERVICE <m> { P }` over its members `m` (`scripts/unfold_values.py`): the same assignment with constant endpoints,
  the only case that the SPARQL 1.1 Federated Query recommendation specifies normatively.
- **LargeRDFBench, since 2026-12-01** (Gabriela Montoya's proposal; `scripts/generate_queries.py --lrb-file FILE
  --lrb-queries ZIP`): the four workloads of the 32 queries are generated from the queries as written (below) by
  `scripts/lrb_formulations.py`: the authors' decomposition and source assignment, written in the three formulations. A
  list of alternatives, `{ SERVICE <m1> { P } } UNION { SERVICE <m2> { P } }`, becomes `VALUES ?__gN { <m1> <m2> }`
  (var-jou); the var-uoj query takes the cross product of the members; the iri query is the var-jou one
  unfolded. The base queries are the 32 queries of the Interoperable Edition, `queries.zip` of Zenodo record 22140177
  (MD5 `10a2e5fb7a69ff9da66d9d5bf977a77e`; B1–B8 named L1–L8, as in the authors' file); their projection differs from the
  queries as written on C10 (two more variables as written) and S6 (`?news`, unbound, in the edition), and C7 as written
  binds `?longititude` where the edition binds `?longitude`. The reference answers are those of the queries as written
  with `SERVICE` evaluated as `GRAPH` (main `README.md`). The FeDivers queries of LargeRDFBench (below) are those of the
  campaign of 2026-11.
- **LargeRDFBench as written:** the `SERVICE` queries of the authors of LargeRDFBench, "BigRDFBench-SPARQL Endpoint
  Federation Queries-SPARQL1.1.txt", linked from the README of <https://github.com/dice-group/LargeRDFBench> (downloaded
  on 2026-11-07, sha256 `39a31b9a298615392bd627c2eca45f3e893fb2668b00ac384b2e3a547525063d`), extracted by
  `scripts/extract_lrb_service.py`: each endpoint `<http://<name>.system.ip.address:<port>/sparql>` becomes the member
  of the Interoperable Edition served on that port in the README's table, then the SERVAL proxy's member endpoint;
  nothing else is changed, except in L4 (below). LargeRDFBench is distributed under AGPL-3.0.
- **LargeRDFBench L4, corrected since 2026-12-06** (`scripts/generate_queries.py`, `LRB_CORRECTIONS`): its two
  `FILTER REGEX(?country, "Brazil|Argentina", "i")` become `FILTER REGEX(STR(?country), "Brazil|Argentina", "i")`, in
  the query as written, hence in its generated forms, and in its base query. `?country` is the object of
  `dbpedia:country`, whose 15 values in LinkedTCGA-A are IRIs (`<http://dbpedia.org/resource/Brazil>`, …): `REGEX` on
  an IRI is a type error in SPARQL 1.1, so the query as written has no answer. Virtuoso casts the IRI to a string,
  which gives the expected result of the Interoperable Edition (B4, 397,204 rows); `STR` writes that cast, and the
  corrected query has these answers on any SPARQL 1.1 endpoint (checked on QLever: equal to B4 as bags). The campaign
  of 2026-12 ran L4 again with it (`results/SETUP.md`).
