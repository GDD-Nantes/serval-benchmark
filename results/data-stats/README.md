# Data statistics of the SERVAL federations

- `fedshop200.csv`: computed by `scripts/data_stats.py` from the 200 N-Quads files of the FedShop dump (Zenodo record 12204740), the data of the SERVAL endpoint; `fedshop200.log` has one line per file.
- `largerdfbench.csv`: transcribed from the dataset table of the LargeRDFBench README (github.com/dice-group/LargeRDFBench, commit b60e598), i.e., the statistics of Saleem et al. (JWS 2018); links are rounded to hundreds as published ("251.3k"). The Interoperable Edition used by SERVAL keeps every triple (1,003,960,176 in total, as in this table; 1,003,737,267 distinct in the SERVAL index), but repairs malformed terms, so the distinct counts may differ slightly. To be recomputed on the endpoint after the campaigns.
