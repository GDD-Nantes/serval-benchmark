# Strategies of the engines, from their requests

`scripts/infer_strategy.py features` over the trace sample: the first run (r1) of every LargeRDFBench query and the run of
instance a of every FedShop200 template (r1), all engines, with each request in the proxy's trace classified against
the query of its run (binding mechanism, probes, repeated requests, requests in flight, pushed-down modifiers).
Computed on wan on 2026-12-04 from the full traces of the campaign of 2026-12; the traces themselves are not in the
repository.

- `lrb-features.csv`: 768 runs (32 queries × 3 formulations × 8 engines). The formulations are iri (the queries as
  written, form `svc`), var-jou (`jou`) and var-uoj (`uoj`). The runs of the generated `service-iri` queries (`pure`),
  identical to the queries as written, are left out. 5 lines of the LargeRDFBench trace could not be read.
- `fs-features.csv`: 432 runs (18 templates × 3 formulations × 8 engines). The formulations are iri (`pure`), var-jou
  (`jou`) and var-uoj (`uoj`). 2 lines of the FedShop200 trace could not be read.

The per-run endpoint metrics of the same runs are the rows of `../largerdfbench/r1/trace-runs.csv` (forms `svc`, `jou`
and `uoj`) and the instance-a rows of `../fedshop200/r1/trace-runs.csv`. To summarize per engine, run
`scripts/infer_strategy.py summary FILE... --markdown OUT.md [--exclude ENGINE]`.
