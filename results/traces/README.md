# Strategies of the engines, from their requests

`scripts/infer_strategy.py features` over the trace sample of the replay: the first run (r1) of every LargeRDFBench
case and the run of instance a of every FedShop200 template (r1), all engines, each request of the proxy's trace
classified against the query of its run (binding mechanism, probes, repeated requests, requests in flight, pushed-down
modifiers). Computed on wan from the full traces (2026-11-15); the traces themselves (about 1 GB compressed) are not in
the repository.

- `lrb-features.csv`: 864 runs (96 cases × 9 engines).
- `fs-features.csv`: 486 runs (54 cases × 9 engines).

The per-run endpoint metrics of the same runs are the rows of `../largerdfbench/r1/trace-runs.csv` and the instance-a
rows of `../fedshop200/r1/trace-runs.csv`. Summary per engine: `scripts/infer_strategy.py summary FILE... --markdown
OUT.md [--exclude ENGINE]`.
