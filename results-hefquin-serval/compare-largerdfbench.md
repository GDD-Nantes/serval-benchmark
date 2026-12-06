# hefquin-serval on largerdfbench: 96 queries, 3 repetitions (median run)

## Iri (as written) (32 queries)

| Engine | correct | W | E | T | median (s) | total (s) |
|---|---|---|---|---|---|---|
| Jena 6.3.0 | 26 | 1 | 0 | 5 | 3.04 | 331 |
| RDF4J 6.1.0 | 23 | 0 | 1 | 8 | 1.59 | 212 |
| FedX 6.1.0 | 25 | 0 | 3 | 4 | 1.98 | 96 |
| FeDivers-exec | 24 | 0 | 3 | 5 | 1.84 | 94 |
| HeFQUIN 0.0.14 | 28 | 1 | 0 | 3 | 1.33 | 189 |
| HeFQUIN-serval (0.0.15) | 29 | 0 | 0 | 3 | 0.49 | 169 |
| Comunica 5.5.1 | 28 | 0 | 0 | 4 | 1.57 | 181 |
| QLever 0.6.0 (client) | 25 | 2 | 0 | 5 | 1.24 | 82 |
| Virtuoso 7.2.17 (client) | 14 | 1 | 9 | 8 | 0.19 | 155 |
| Virtual best engine, without hefquin-serval | 30 | | | | 0.71 | 53 |
| Virtual best engine, with hefquin-serval | 30 | | | | 0.48 | 47 |

| HeFQUIN 0.0.14 → hefquin-serval | queries | |
|---|---|---|
| correct → correct | 28 | C1 C10 C2 C3 C4 C6 C7 C8 C9 L1 L3 L4 L7 L8 S1 S10 S11 S12 S13 S14 S2 S3 S4 S5 S6 S7 S8 S9 |
| timeout → timeout | 3 | C5 L5 L6 |
| wrong → correct | 1 | L2 |

Both correct on 28 queries: total 189.4 s (0.14) against 152.5 s (serval); median ratio serval/0.14 0.74

## Jou (32 queries)

| Engine | correct | W | E | T | median (s) | total (s) |
|---|---|---|---|---|---|---|
| Jena 6.3.0 | 26 | 1 | 0 | 5 | 3.22 | 335 |
| RDF4J 6.1.0 | 18 | 0 | 1 | 13 | 1.06 | 153 |
| FedX 6.1.0 | 22 | 0 | 1 | 9 | 1.62 | 142 |
| FeDivers-exec | 25 | 0 | 2 | 5 | 0.76 | 114 |
| HeFQUIN 0.0.14 | 0 | 0 | 32 | 0 | nan | 0 |
| HeFQUIN-serval (0.0.15) | 28 | 0 | 1 | 3 | 0.54 | 90 |
| Comunica 5.5.1 | 23 | 0 | 2 | 7 | 0.93 | 53 |
| QLever 0.6.0 (client) | 0 | 0 | 32 | 0 | nan | 0 |
| Virtuoso 7.2.17 (client) | 0 | 0 | 32 | 0 | nan | 0 |
| Virtual best engine, without hefquin-serval | 29 | | | | 0.66 | 101 |
| Virtual best engine, with hefquin-serval | 29 | | | | 0.51 | 39 |

| HeFQUIN 0.0.14 → hefquin-serval | queries | |
|---|---|---|
| error → error | 1 | C2 |
| error → correct | 28 | C1 C10 C3 C4 C6 C7 C8 C9 L1 L2 L3 L4 L7 L8 S1 S10 S11 S12 S13 S14 S2 S3 S4 S5 S6 S7 S8 S9 |
| error → timeout | 3 | C5 L5 L6 |

## Uoj (32 queries)

| Engine | correct | W | E | T | median (s) | total (s) |
|---|---|---|---|---|---|---|
| Jena 6.3.0 | 26 | 1 | 0 | 5 | 3.08 | 334 |
| RDF4J 6.1.0 | 18 | 0 | 1 | 13 | 1.15 | 150 |
| FedX 6.1.0 | 22 | 0 | 1 | 9 | 1.62 | 142 |
| FeDivers-exec | 25 | 0 | 2 | 5 | 0.65 | 110 |
| HeFQUIN 0.0.14 | 20 | 1 | 8 | 3 | 0.84 | 83 |
| HeFQUIN-serval (0.0.15) | 21 | 0 | 8 | 3 | 0.42 | 93 |
| Comunica 5.5.1 | 22 | 0 | 4 | 6 | 0.77 | 45 |
| QLever 0.6.0 (client) | 0 | 0 | 32 | 0 | nan | 0 |
| Virtuoso 7.2.17 (client) | 0 | 0 | 32 | 0 | nan | 0 |
| Virtual best engine, without hefquin-serval | 29 | | | | 0.53 | 58 |
| Virtual best engine, with hefquin-serval | 29 | | | | 0.48 | 58 |

| HeFQUIN 0.0.14 → hefquin-serval | queries | |
|---|---|---|
| correct → correct | 20 | C10 C6 L1 L3 L4 L7 L8 S1 S10 S11 S12 S13 S2 S3 S4 S5 S6 S7 S8 S9 |
| error → error | 8 | C1 C2 C3 C4 C7 C8 C9 S14 |
| timeout → timeout | 3 | C5 L5 L6 |
| wrong → correct | 1 | L2 |

Both correct on 20 queries: total 82.8 s (0.14) against 77.0 s (serval); median ratio serval/0.14 0.75

## Why hefquin-serval fails (repetition 1, scripts/failures.py)

| outcome | reason | runs | |
|---|---|---|---|
| timeout | stopped by the timeout | 9 | C5-jou C5-svc C5-uoj L5-jou L5-svc L5-uoj L6-jou L6-svc L6-uoj |
| error | The given query is not supported by HeFQUIN: HeFQUIN does not support VALUES clauses with variables that are mentioned anywhere else than as the varia | 8 | C1-uoj C2-uoj C3-uoj C4-uoj C7-uoj C8-uoj C9-uoj S14-uoj |
| error | Exception 1: Processing the query using HeFQUIN caused an exception with the following message: Consuming the solution mappings caused an exception. | 1 | C2-jou |
