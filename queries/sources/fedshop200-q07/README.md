# FedShop200 q07: the source of its Value/Service queries

**Not used since 2026-12-01:** FeDivers published its q07 queries on 2026-11-22 (commit `c3084ef`), which SERVAL now
uses (`queries/README.md`). These files are the source of q07 in the campaign of 2026-11.

**Why this directory exists.** Every other Value/Service query of SERVAL is regenerated from the published queries of
the FeDivers experiments (github.com/GDD-Nantes/fedivers-experiments, commit `d3bca618`; `queries/README.md`). Those
have no Value/Service query for FedShop200 template q07, only its base queries. The ten files `q07a.sparql` to
`q07j.sparql` are the Value/Service queries of q07 from a separate run of the FeDivers generator, made by the authors
of FeDivers on 2026-05-19 and not published elsewhere. They are kept here exactly as received, since no other copy is
public, and `scripts/generate_queries.py` regenerates the q07 queries of `queries/fedshop200/` from them.

**What the files are.**
- `q07?.sparql`: the raw output of the generator. Its source selection asks, for each basic graph pattern of the
  query, an `ASK` query of that pattern to every member, and keeps the members that answer yes. Its format is the
  generator's: `SERVICE SILENT`, generated variable names (`?__g1562431130`), and the member IRIs of the FeDivers
  endpoint (`http://localhost:9982/sparql?default-graph-uri=G`).
- `q07?.meta.json`: the generator's record of the run: its time in seconds, its exit code, and the size of the query
  in bytes.

Each query has one `VALUES`/`SERVICE` pair per part: the product (q07a: 8 rating sites and `vendor58`); the offers of
the product, in an `OPTIONAL` group with its date `FILTER` (q07a: `vendor58`); and the reviews, in another `OPTIONAL`
group, which holds the two `OPTIONAL` ratings. q07 is the only FedShop200 template with nested `OPTIONAL` clauses.

**What `scripts/generate_queries.py` does with them**, for each instance:
1. `SERVICE SILENT` becomes `SERVICE` (`normalize`), as for every FeDivers query.
2. An `OPTIONAL` group whose `VALUES` clause is empty, `VALUES ( ) { }` followed by `SERVICE` with an unbound
   variable, is removed (`drop_empty_optional`): in q07b, q07e and q07h no member matches the offer part.
3. The member IRIs become those of the SERVAL proxy (`rewrite`). The result is the GP-aware query.
4. The GP-aware query is unfolded into the SERVICE-IRI query (`unfold`), and written in result-aware form
   (`result_aware_optional`): as FeDivers writes the `OPTIONAL` parts of a result-aware query (LargeRDFBench C3), each
   `OPTIONAL` repeats the service variable of the required part in its `VALUES` clause, one row per pair of a
   required member and an optional member.

**Limitation: complete, but not exact.** An `ASK` query on a basic graph pattern ignores the `FILTER` of its group, so
the offer part lists the vendors whose offers match the pattern even when no offer passes the date `FILTER`. Every
member that contributes to the answers is listed, but not every listed member contributes: in q07a, c, d, f, g and j
no listed vendor contributes, and in q07i one of two. Checked on the endpoint on 2026-11-14: for every instance, the
base query, its flat version, and the three formulations with `SERVICE` read as `GRAPH` have the same answers, as bags
(q07d: the SERVICE-IRI query only; its Value/Service queries read as `GRAPH` exceed the memory of QLever). Over the
ten result-aware queries, 134 of the 640 combinations of members produce no answer (`scripts/prune_combinations.py`,
2026-11-22); q07 is the only FedShop200 template with such combinations. The queries of the benchmark are not pruned.
