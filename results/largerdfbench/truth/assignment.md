# Source assignment of largerdfbench: the queries as written against their flat version

This checks whether each federated query has the answers of the original query over the union of the members, given
its source assignment and its decomposition into `SERVICE` clauses. Each query as written, with the authors' assignment
(`queries/largerdfbench/as-written/`), is evaluated with every `SERVICE` replaced by `GRAPH` on the same member. Its
answers are compared, as sets and without `LIMIT`, with those of its flat version: the query without `SERVICE`,
evaluated over the union of the members. This check does not judge the engines: their reference answers are those of
the query with `SERVICE` evaluated as `GRAPH` (`README.md`, Reference answers).

Source: the check of the 32 queries on 2026-11-30, on QLever (the backend of the campaign) and on Virtuoso 7.2.7 with
the same data (`scripts/check_lrb_formulations.py`). Its reports are `formulations-qlever.md` and
`formulations-virtuoso.md`; they also compare the four forms of each query. The query files are those of the campaign
of 2026-12. L4, corrected on 2026-12-06 (`queries/README.md`), was checked again on QLever.

| Query | Result |
|---|---|
| S1–S14, C1–C3, C6–C10, L1–L4, L7, L8 | same answers on QLever (28 queries); L4 corrected as well (397,204 answers, 86,018 distinct by value) |
| C4 | **different** on both backends: 4,117 missing, 0 extra (70,819 distinct answers as `GRAPH`, 74,936 in the flat version) |
| C5, L6 | same answers on Virtuoso; not compared on QLever (the `GRAPH` query failed: truncated response, HTTP 429) |
| L5 | not compared (neither backend answered the `GRAPH` query at the time) |

- **C4.** The authors send the star pattern of six triple patterns on `?NYTplace` as a whole to NYT or to GeoNames, so
  that each answer takes its six triples from one member. The flat version, over the union of the members, can also
  combine triples of both members. The assignment of the authors thus loses answers on this data. Its `LIMIT 50` makes
  the loss harmless for the judgement: any 50 answers of the query as written are accepted.
- **L8.** On Virtuoso, the flat version lacks 131,707 of the 306,419 distinct answers that both backends give as
  `GRAPH`. QLever gives the flat version all of them, so this difference comes from Virtuoso's evaluation of the flat
  query, not from the assignment. It is unexplained.

FedShop200: `../../fedshop200/truth/assignment.md`. 179 of the 180 SERVICE-IRI queries have the answers of their flat
version. On q07i, whose `OPTIONAL` on the offers is inside the `SERVICE` clause of each member, the query has 7 more
distinct answers: the product without its offer at the rating sites.

Since 2026-12-06, `scripts/ground_truth.py` no longer computes the flat versions for the reference answers. The rule
`check_assignment` computes them (`ground_truth.py --flat`, for the forms that `scripts/check_assignment.py` reads),
then runs the check:

    snakemake -c1 output/<federation>/truth/assignment.md
