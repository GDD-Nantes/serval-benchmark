# hefquin-serval on largerdfbench: 96 queries, 3 repetitions (median run)

## Iri (as written) (32 queries)

| Engine | correct | W | E | T | median (s) | total (s) |
|---|---|---|---|---|---|---|
| Jena 6.3.0 | 26 | 1 | 0 | 5 | 2.27 | 327 |
| RDF4J 6.1.0 | 23 | 0 | 1 | 8 | 1.59 | 212 |
| FedX 6.1.0 | 25 | 0 | 3 | 4 | 1.42 | 94 |
| FeDivers-exec | 24 | 0 | 3 | 5 | 1.84 | 94 |
| HeFQUIN 0.0.14 | 28 | 1 | 0 | 3 | 1.33 | 179 |
| HeFQUIN-serval (main eefe6c0) | 29 | 0 | 0 | 3 | 0.50 | 163 |
| Comunica 5.5.1 | 28 | 0 | 0 | 4 | 1.57 | 173 |
| QLever 0.6.0 (client) | 25 | 2 | 0 | 5 | 1.24 | 82 |
| Virtuoso 7.2.17 (client) | 15 | 1 | 9 | 7 | 0.13 | 155 |
| Virtual best engine, without hefquin-serval | 30 | | | | 0.59 | 51 |
| Virtual best engine, with hefquin-serval | 30 | | | | 0.47 | 45 |

| HeFQUIN 0.0.14 → hefquin-serval | queries | |
|---|---|---|
| correct → correct | 28 | C1 C10 C2 C3 C4 C6 C7 C8 C9 L1 L3 L4 L7 L8 S1 S10 S11 S12 S13 S14 S2 S3 S4 S5 S6 S7 S8 S9 |
| timeout → timeout | 3 | C5 L5 L6 |
| wrong → correct | 1 | L2 |

Both correct on 28 queries: total 179.2 s (0.14) against 146.6 s (serval); median ratio serval/0.14 0.72

## Jou (32 queries)

| Engine | correct | W | E | T | median (s) | total (s) |
|---|---|---|---|---|---|---|
| Jena 6.3.0 | 26 | 1 | 0 | 5 | 2.34 | 332 |
| RDF4J 6.1.0 | 18 | 0 | 1 | 13 | 1.06 | 153 |
| FedX 6.1.0 | 22 | 0 | 1 | 9 | 0.67 | 139 |
| FeDivers-exec | 25 | 0 | 2 | 5 | 0.66 | 111 |
| HeFQUIN 0.0.14 | 0 | 0 | 32 | 0 | nan | 0 |
| HeFQUIN-serval (main eefe6c0) | 21 | 0 | 8 | 3 | 0.47 | 70 |
| Comunica 5.5.1 | 23 | 0 | 2 | 7 | 0.93 | 53 |
| QLever 0.6.0 (client) | 0 | 0 | 32 | 0 | nan | 0 |
| Virtuoso 7.2.17 (client) | 0 | 0 | 32 | 0 | nan | 0 |
| Virtual best engine, without hefquin-serval | 29 | | | | 0.64 | 98 |
| Virtual best engine, with hefquin-serval | 29 | | | | 0.47 | 43 |

| HeFQUIN 0.0.14 → hefquin-serval | queries | |
|---|---|---|
| error → error | 8 | C1 C2 C3 C4 C7 C8 C9 S14 |
| error → correct | 21 | C10 C6 L1 L2 L3 L4 L7 L8 S1 S10 S11 S12 S13 S2 S3 S4 S5 S6 S7 S8 S9 |
| error → timeout | 3 | C5 L5 L6 |

## Uoj (32 queries)

| Engine | correct | W | E | T | median (s) | total (s) |
|---|---|---|---|---|---|---|
| Jena 6.3.0 | 26 | 1 | 0 | 5 | 2.32 | 331 |
| RDF4J 6.1.0 | 18 | 0 | 1 | 13 | 1.15 | 150 |
| FedX 6.1.0 | 22 | 0 | 1 | 9 | 0.66 | 139 |
| FeDivers-exec | 25 | 0 | 2 | 5 | 0.48 | 107 |
| HeFQUIN 0.0.14 | 20 | 1 | 8 | 3 | 0.84 | 71 |
| HeFQUIN-serval (main eefe6c0) | 21 | 0 | 8 | 3 | 0.42 | 80 |
| Comunica 5.5.1 | 22 | 0 | 4 | 6 | 0.77 | 45 |
| QLever 0.6.0 (client) | 0 | 0 | 32 | 0 | nan | 0 |
| Virtuoso 7.2.17 (client) | 0 | 0 | 32 | 0 | nan | 0 |
| Virtual best engine, without hefquin-serval | 29 | | | | 0.48 | 55 |
| Virtual best engine, with hefquin-serval | 29 | | | | 0.42 | 55 |

| HeFQUIN 0.0.14 → hefquin-serval | queries | |
|---|---|---|
| correct → correct | 20 | C10 C6 L1 L3 L4 L7 L8 S1 S10 S11 S12 S13 S2 S3 S4 S5 S6 S7 S8 S9 |
| error → error | 8 | C1 C2 C3 C4 C7 C8 C9 S14 |
| timeout → timeout | 3 | C5 L5 L6 |
| wrong → correct | 1 | L2 |

Both correct on 20 queries: total 71.0 s (0.14) against 64.2 s (serval); median ratio serval/0.14 0.74

## Why hefquin-serval fails (repetition 1, scripts/failures.py)

| outcome | reason | runs | |
|---|---|---|---|
| timeout | stopped by the timeout | 9 | C5-jou C5-svc C5-uoj L5-jou L5-svc L5-uoj L6-jou L6-svc L6-uoj |
| error | Exception 1: Executing a SELECT query using the Jena machinery failed with an exception (java.lang.IllegalArgumentException): unsupported SERVICE clau | 8 | C1-jou C2-jou C3-jou C4-jou C7-jou C8-jou C9-jou S14-jou |
| error | The given query is not supported by HeFQUIN: HeFQUIN does not support VALUES clauses with variables that are mentioned anywhere else than as the varia | 8 | C1-uoj C2-uoj C3-uoj C4-uoj C7-uoj C8-uoj C9-uoj S14-uoj |
