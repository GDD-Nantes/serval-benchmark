# Calibration of the measures

The measures of SERVAL are computed by code written for the benchmark: the harness
([`scripts/run_engines.py`](../scripts/run_engines.py)), the proxy ([`endpoint/serval_proxy.py`](../endpoint/serval_proxy.py)),
[`scripts/evaluate.py`](../scripts/evaluate.py), [`scripts/exec_times.py`](../scripts/exec_times.py) and
[`scripts/summarize.py`](../scripts/summarize.py). This directory checks that code end to end against a known truth.
A fake engine executes a scripted plan of requests against a stub endpoint. It records, with its own clock, when it
sent each request, how many bytes it received, and when it wrote its answers. Every measure of
[`benchmark/README.md`](../benchmark/README.md#5-measures) is then compared with these records.

## What runs as it is, and what is replaced

| Component | In the calibration |
|---|---|
| Harness: idle wait, clear-cache, start and end of each run, `timeout -k 10 T bash -c`, answers redirected to their file, curl for server engines | as it is |
| Proxy, with `--max-concurrent 4` and `--backend-token`, as on wan | as it is |
| `evaluate.py` (outcome, requests, data received, failed calls), `exec_times.py` (execution time), `summarize.combine` (median run) | as they are |
| QLever | [`stub_endpoint.py`](stub_endpoint.py): each query carries its instructions (delay, status, body size, chunked, deflate) |
| The engines | [`fake_engine.py`](fake_engine.py), as a client engine (a process, like Jena) and as a server engine (queried by curl, like the QLever client) |
| The engine container | a local process: the image has no Python. The command and its timeout wrapper are those of the campaigns, without `docker run`, which adds time only before the first request |

## Scenarios

| Scenario | What it tests | Expected outcome |
|---|---|---|
| `cal_seq` | 1.5 s before the first request and 1.0 s after the answers, both to be excluded; 6 sequential GETs to 6 members; backend times of 50 to 800 ms; bodies of 200 B to 1 MB | correct |
| `cal_burst` | 40 POSTs at once; the proxy admits 4 at a time, so most of them wait in its queue | correct |
| `cal_stream` | answers written in pieces: the head before any request, a row after each request, the end after 0.5 s of local work | correct |
| `cal_mixed` | a service description (a GET without query, answered by the proxy); a form POST; a member path (`/Affymetrix/sparql`); a status 500; a deflate-encoded body | correct |
| `cal_large` | one chunked response of 30,000,000 B, streamed over 0.6 s | correct |
| `cal_abandon` | a request still in flight (backend 3 s) when the engine ends | correct |
| `cal_none` | answers without any request | correct |
| `cal_hang` | 2 requests, then no end (client only) | timeout |
| `cal_fail` | 1 request, an incomplete answer document, exit code 3 (client only) | error |

## Checks

Each run is checked as follows:
- **Outcome:** the expected one.
- **Requests:** as many as the engine received answers to.
- **Data received:** the bytes that the engine received, within the 100 B rounding of `mb`.
- **Each request:** status and size in the proxy log, compared with those seen by the engine.
- **Failed calls:** the requests with a status other than 200.
- **Execution time:** the true time is from the first request sent to the last answer written. The measured time must be within the tolerance, 10 ms by default.
- **Start-up and exit:** excluded from the execution time.
- **No requests:** a run without requests has no execution time.
- **Request left in flight:** it is not counted, and the next run starts after it has completed.

Per working directory, the request counts of `exec_times.py` must equal those of `results.csv`. Per case, the run
chosen by `summarize.combine` must have the median execution time of the repetitions.

## Usage

    python3 calibration/calibrate.py [--reps 3] [--tolerance-ms 10]
    python3 calibration/mutants.py

`calibrate.py` uses ports 7291, 7293 and 7295, and takes about 4 minutes. It writes
`output/calibration/<UTC time>/REPORT.md` and exits with code 1 if a check fails. `mutants.py` takes about 10 minutes. It copies the
repository four times and injects one known bug into each copy:
- the first request counted from its completion instead of its arrival;
- the proxy counting only the last piece of each response;
- no idle wait;
- the answers taken as written at the end of the process.

The calibration must fail on every copy.

## Results

Run on 2026-11-20 on a Mac (macOS 27, Apple silicon, Python 3.12):
- 48 runs (2 engine kinds, 9 and 7 scenarios, 3 repetitions) and 342 checks, all passed.
- Median run: correct for all 12 cases. Request counts: equal in all 6 working directories.
- Execution time minus true time: −0.5 to +1.0 ms for the client engine (median +0.2 ms), and −1.0 to +2.5 ms for the server engine (median +0.8 ms).
- `mutants.py`: each of the four bugs was detected, with 10 to 12 failed checks.

Run on 2026-11-21 on wan (Linux 5.4, ext4, Python 3.8.10), at `d5b37ca`, with Docker unreachable (`DOCKER_HOST` on a
missing socket), so that a failure could not restart the endpoint or the clients; no check needed it:
- 48 runs and 342 checks, all passed.
- Median run: correct for all 12 cases. Request counts: equal in all 6 working directories.
- Execution time minus true time: −7.2 to −0.3 ms for the client engine (median −3.5 ms), and −5.6 to −0.6 ms for the
  server engine (median −3.5 ms). The first request is within 1 ms of the instant it was sent; the answers' modification
  times are 0.1 to 7.0 ms before the writes (kernel 5.4, 250 Hz), hence the negative error.
- `mutants.py`: each of the four bugs was detected, with 10 to 12 failed checks.

The execution times of the 17,172 runs of the replay (FedShop200 and LargeRDFBench, three repetitions each) were also
recomputed, by code independent of `exec_times.py`, from the raw proxy log, the trace and the modification times of the
answer files: they agree with `exec-times.csv` within 0.5 ms for every run, with equal request counts (2026-11-21).

## Properties of the measures that the calibration shows

- A request still in flight when the engine ends, and completed more than 1 s after the end of the run, is counted
  in no run (`cal_abandon`): a run's window is [start, end + 1 s], on completion times. The idle wait keeps the request
  out of the next run.
- `summarize.py` stops on a correct run without any request (`cal_none`), since such a run has no execution time. It
  stops rather than report a wrong time.

## What the calibration does not cover

- **The engine container:** it adds time only before the first request and after the exit, and both are excluded.
- **QLever itself:** the stub answers as instructed. [`engines/defaults/README.md`](../engines/defaults/README.md)
  records the result format and the compression that QLever negotiates with each engine.
- **The comparison of answers:** one reference of three answers. The rules of `evaluate.py` for `LIMIT`, `DISTINCT`
  and numeric literals are not exercised.
- **The engines:** what an engine does is its own. The calibration checks only that it is measured correctly.
