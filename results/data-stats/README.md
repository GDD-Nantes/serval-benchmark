# Data statistics of the SERVAL federations

Per member: distinct triples, distinct subjects, predicates, and objects, classes (distinct objects of `rdf:type`), and
`owl:sameAs` triples.

- `fedshop200.csv`: computed by `scripts/data_stats.py` from the 200 N-Quads files of the FedShop dump (Zenodo record
  12204740), the data of the SERVAL endpoint; `fedshop200.log` has one line per file.
- `largerdfbench.csv`: computed on 2026-11-22 by `scripts/data_stats_endpoint.py` on the SERVAL endpoint of
  LargeRDFBench (the QLever index of the Interoperable Edition, Zenodo record 22140177, queried directly, after the
  campaigns); `largerdfbench.log` has one line per member, with the time of its queries. The members total
  1,003,737,267 triples, the number of triples of the index.
- `largerdfbench-authors.csv`: for comparison, the dataset table of the LargeRDFBench README
  (github.com/dice-group/LargeRDFBench, commit b60e598), i.e., the statistics of Saleem et al. (JWS 2018), transcribed;
  its last column counts the links to other datasets, rounded to hundreds as published ("251.3k"), not the
  `owl:sameAs` triples. Against this table, `largerdfbench.csv` has, for DBPedia-Subset, 222,908 triples fewer (the
  table totals 1,003,960,176) and 157,273 distinct objects fewer, for LinkedTCGA-A 40,247 distinct objects fewer, and
  for Jamendo, LMDB, LinkedTCGA-M and NYT at most 7 distinct objects (and NYT 1 triple) fewer; every other count is
  equal.

**The missing triples of DBPedia-Subset are merged by QLever, not removed from the data.** QLever stores numeric
literals by value: two distinct literals of the same numeric value (e.g., the longitude of `dbpedia:United_Kingdom`,
given both as `xsd:float` and as `xsd:double`) become one term, so two triples that differ only there become one, and
lexical forms and datatypes are not kept (`"52.516666666666666"^^xsd:float` comes back as `52.51666666667`, typed
`xsd:double`). Evidence:
- Virtuoso 7.2.7, loading the same files into the same graphs (`scripts/index.py build largerdfbench --backend
  virtuoso`, 2026-11-30), has 42,849,609 triples in DBPedia-Subset, the number of the authors' table, and QLever's
  number in each of the 12 other members.
- The dump of DBPedia-Subset has 42,855,253 distinct lines (`sort -u`; lines, not RDF terms). Normalizing its numeric
  literals as QLever does (one integer type; `xsd:decimal`, `xsd:float` and `xsd:double` as one double) leaves 42,626,714
  distinct triples, against QLever's 42,626,701: the normalization accounts for 228,539 of the 228,552 lines missing in
  QLever (2026-10-28; the other 13 presumably booleans or dates).
- NYT: the dump has one duplicate line (335,198 lines, 335,197 distinct triples).
- The fewer distinct objects presumably have the same cause (numeric objects merged); not checked.

The merged triples are 0.02 % of the federation, all in DBPedia-Subset; FedShop200 has none (Virtuoso: the 200
members have QLever's numbers). The engines and the reference answers read the same endpoint, hence the same merged
data, so the judgement of a run is not affected; but an answer of the endpoint can differ from the RDF data: C7 has
92 reference answers on QLever, 112 in the expected results of the Interoperable Edition (`endpoint/README.md`).
