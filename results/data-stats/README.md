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
  `owl:sameAs` triples. The Interoperable Edition repairs malformed terms: against this table, DBPedia-Subset has
  222,908 triples fewer (the table totals 1,003,960,176) and 157,273 distinct objects fewer, LinkedTCGA-A 40,247 distinct objects
  fewer, and Jamendo, LMDB, LinkedTCGA-M and NYT at most 7 distinct objects (and NYT 1 triple) fewer; every other count
  is equal.
