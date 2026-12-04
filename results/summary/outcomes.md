# SERVAL: Outcomes

Per engine: queries answered correctly (W wrong answers, E errors, T timeouts), median and total execution time (s) of the correct answers. Each formulation of a query counts as one query; an engine's result on a query is its median run.

LargeRDFBench's queries as written (as-written) are its iri workload (config/config.yaml).

## largerdfbench, as-written (32 queries, 3 repetitions)

| Engine | correct | W | E | T | median (s) | total (s) |
|---|---|---|---|---|---|---|
| Jena 6.3.0 | 26 | 1 | 0 | 5 | 2.27 | 327 |
| RDF4J 6.1.0 | 23 | 0 | 1 | 8 | 1.59 | 212 |
| FedX 6.1.0 | 25 | 0 | 3 | 4 | 1.42 | 94 |
| FedX (modified) | 24 | 0 | 3 | 5 | 1.84 | 94 |
| HeFQUIN 0.0.14 | 29 | 0 | 0 | 3 | 1.37 | 197 |
| Comunica 5.5.1 | 28 | 0 | 0 | 4 | 1.57 | 173 |
| QLever 0.6.0 (client) | 25 | 2 | 0 | 5 | 1.24 | 82 |
| Virtuoso 7.2.17 (client) | 15 | 1 | 9 | 7 | 0.13 | 155 |
| Virtual best engine | 30 | | | | 0.59 | 51 |

## largerdfbench, gp-aware (32 queries, 3 repetitions)

| Engine | correct | W | E | T | median (s) | total (s) |
|---|---|---|---|---|---|---|
| Jena 6.3.0 | 26 | 1 | 0 | 5 | 2.34 | 332 |
| RDF4J 6.1.0 | 18 | 0 | 1 | 13 | 1.06 | 153 |
| FedX 6.1.0 | 22 | 0 | 1 | 9 | 0.67 | 139 |
| FedX (modified) | 25 | 0 | 2 | 5 | 0.66 | 111 |
| HeFQUIN 0.0.14 | 0 | 0 | 32 | 0 | nan | 0 |
| Comunica 5.5.1 | 23 | 0 | 2 | 7 | 0.93 | 53 |
| QLever 0.6.0 (client) | 0 | 0 | 32 | 0 | nan | 0 |
| Virtuoso 7.2.17 (client) | 0 | 0 | 32 | 0 | nan | 0 |
| Virtual best engine | 29 | | | | 0.64 | 98 |

## largerdfbench, result-aware (32 queries, 3 repetitions)

| Engine | correct | W | E | T | median (s) | total (s) |
|---|---|---|---|---|---|---|
| Jena 6.3.0 | 26 | 1 | 0 | 5 | 2.32 | 331 |
| RDF4J 6.1.0 | 18 | 0 | 1 | 13 | 1.15 | 150 |
| FedX 6.1.0 | 22 | 0 | 1 | 9 | 0.66 | 139 |
| FedX (modified) | 25 | 0 | 2 | 5 | 0.48 | 107 |
| HeFQUIN 0.0.14 | 21 | 0 | 8 | 3 | 1.28 | 89 |
| Comunica 5.5.1 | 22 | 0 | 4 | 6 | 0.77 | 45 |
| QLever 0.6.0 (client) | 0 | 0 | 32 | 0 | nan | 0 |
| Virtuoso 7.2.17 (client) | 0 | 0 | 32 | 0 | nan | 0 |
| Virtual best engine | 29 | | | | 0.48 | 55 |

## fedshop200, service-iri (180 queries, 3 repetitions)

| Engine | correct | W | E | T | median (s) | total (s) |
|---|---|---|---|---|---|---|
| Jena 6.3.0 | 169 | 1 | 0 | 10 | 0.23 | 221 |
| RDF4J 6.1.0 | 161 | 1 | 0 | 18 | 0.24 | 318 |
| FedX 6.1.0 | 179 | 1 | 0 | 0 | 0.15 | 83 |
| FedX (modified) | 179 | 1 | 0 | 0 | 0.13 | 87 |
| HeFQUIN 0.0.14 | 140 | 30 | 10 | 0 | 0.33 | 92 |
| Comunica 5.5.1 | 155 | 1 | 0 | 24 | 0.39 | 386 |
| QLever 0.6.0 (client) | 178 | 1 | 0 | 1 | 0.33 | 646 |
| Virtuoso 7.2.17 (client) | 150 | 1 | 19 | 10 | 0.24 | 192 |
| Virtual best engine | 179 | | | | 0.13 | 60 |

## fedshop200, gp-aware (180 queries, 3 repetitions)

| Engine | correct | W | E | T | median (s) | total (s) |
|---|---|---|---|---|---|---|
| Jena 6.3.0 | 169 | 1 | 0 | 10 | 0.32 | 216 |
| RDF4J 6.1.0 | 129 | 1 | 40 | 10 | 0.32 | 199 |
| FedX 6.1.0 | 164 | 1 | 0 | 15 | 0.26 | 404 |
| FedX (modified) | 179 | 1 | 0 | 0 | 0.14 | 39 |
| HeFQUIN 0.0.14 | 50 | 0 | 130 | 0 | 0.21 | 12 |
| Comunica 5.5.1 | 119 | 1 | 60 | 0 | 0.63 | 589 |
| QLever 0.6.0 (client) | 0 | 0 | 180 | 0 | nan | 0 |
| Virtuoso 7.2.17 (client) | 0 | 0 | 180 | 0 | nan | 0 |
| Virtual best engine | 179 | | | | 0.14 | 37 |

## fedshop200, result-aware (180 queries, 3 repetitions)

| Engine | correct | W | E | T | median (s) | total (s) |
|---|---|---|---|---|---|---|
| Jena 6.3.0 | 169 | 1 | 0 | 10 | 0.33 | 234 |
| RDF4J 6.1.0 | 79 | 1 | 100 | 0 | 0.30 | 76 |
| FedX 6.1.0 | 164 | 1 | 0 | 15 | 0.24 | 383 |
| FedX (modified) | 178 | 1 | 0 | 1 | 0.14 | 374 |
| HeFQUIN 0.0.14 | 109 | 10 | 61 | 0 | 0.32 | 75 |
| Comunica 5.5.1 | 49 | 1 | 130 | 0 | 0.13 | 28 |
| QLever 0.6.0 (client) | 0 | 0 | 180 | 0 | nan | 0 |
| Virtuoso 7.2.17 (client) | 0 | 0 | 180 | 0 | nan | 0 |
| Virtual best engine | 179 | | | | 0.14 | 57 |

