# SERVAL: Outcomes

Per engine: queries answered correctly (W wrong answers, E errors, T timeouts), median and total execution time (s) of the correct answers. Each formulation of a query counts as one query; an engine's result on a query is its median run.

LargeRDFBench's queries as written (as-written) are its iri workload (config/config.yaml).

## largerdfbench, as-written (32 queries, 3 repetitions)

| Engine | correct | W | E | T | median (s) | total (s) |
|---|---|---|---|---|---|---|
| Jena 6.3.0 | 26 | 1 | 0 | 5 | 3.04 | 331 |
| RDF4J 6.1.0 | 23 | 0 | 1 | 8 | 1.59 | 212 |
| FedX 6.1.0 | 25 | 0 | 3 | 4 | 1.98 | 96 |
| FeDivers-exec | 24 | 0 | 3 | 5 | 1.84 | 94 |
| HeFQUIN 0.0.14 | 28 | 1 | 0 | 3 | 1.33 | 189 |
| Comunica 5.5.1 | 28 | 0 | 0 | 4 | 1.57 | 181 |
| QLever 0.6.0 (client) | 25 | 2 | 0 | 5 | 1.24 | 82 |
| Virtuoso 7.2.17 (client) | 14 | 1 | 9 | 8 | 0.19 | 155 |
| Virtual best engine | 30 | | | | 0.71 | 53 |

## largerdfbench, gp-aware (32 queries, 3 repetitions)

| Engine | correct | W | E | T | median (s) | total (s) |
|---|---|---|---|---|---|---|
| Jena 6.3.0 | 26 | 1 | 0 | 5 | 3.22 | 335 |
| RDF4J 6.1.0 | 18 | 0 | 1 | 13 | 1.06 | 153 |
| FedX 6.1.0 | 22 | 0 | 1 | 9 | 1.62 | 142 |
| FeDivers-exec | 25 | 0 | 2 | 5 | 0.76 | 114 |
| HeFQUIN 0.0.14 | 0 | 0 | 32 | 0 | nan | 0 |
| Comunica 5.5.1 | 23 | 0 | 2 | 7 | 0.93 | 53 |
| QLever 0.6.0 (client) | 0 | 0 | 32 | 0 | nan | 0 |
| Virtuoso 7.2.17 (client) | 0 | 0 | 32 | 0 | nan | 0 |
| Virtual best engine | 29 | | | | 0.66 | 101 |

## largerdfbench, result-aware (32 queries, 3 repetitions)

| Engine | correct | W | E | T | median (s) | total (s) |
|---|---|---|---|---|---|---|
| Jena 6.3.0 | 26 | 1 | 0 | 5 | 3.08 | 334 |
| RDF4J 6.1.0 | 18 | 0 | 1 | 13 | 1.15 | 150 |
| FedX 6.1.0 | 22 | 0 | 1 | 9 | 1.62 | 142 |
| FeDivers-exec | 25 | 0 | 2 | 5 | 0.65 | 110 |
| HeFQUIN 0.0.14 | 20 | 1 | 8 | 3 | 0.84 | 83 |
| Comunica 5.5.1 | 22 | 0 | 4 | 6 | 0.77 | 45 |
| QLever 0.6.0 (client) | 0 | 0 | 32 | 0 | nan | 0 |
| Virtuoso 7.2.17 (client) | 0 | 0 | 32 | 0 | nan | 0 |
| Virtual best engine | 29 | | | | 0.53 | 58 |

## fedshop200, service-iri (180 queries, 3 repetitions)

| Engine | correct | W | E | T | median (s) | total (s) |
|---|---|---|---|---|---|---|
| Jena 6.3.0 | 170 | 0 | 0 | 10 | 0.24 | 223 |
| RDF4J 6.1.0 | 162 | 0 | 0 | 18 | 0.25 | 320 |
| FedX 6.1.0 | 180 | 0 | 0 | 0 | 0.15 | 83 |
| FeDivers-exec | 180 | 0 | 0 | 0 | 0.13 | 87 |
| HeFQUIN 0.0.14 | 140 | 30 | 10 | 0 | 0.33 | 92 |
| Comunica 5.5.1 | 156 | 0 | 0 | 24 | 0.39 | 386 |
| QLever 0.6.0 (client) | 179 | 0 | 0 | 1 | 0.33 | 646 |
| Virtuoso 7.2.17 (client) | 151 | 0 | 19 | 10 | 0.25 | 193 |
| Virtual best engine | 180 | | | | 0.13 | 61 |

## fedshop200, gp-aware (180 queries, 3 repetitions)

| Engine | correct | W | E | T | median (s) | total (s) |
|---|---|---|---|---|---|---|
| Jena 6.3.0 | 170 | 0 | 0 | 10 | 0.32 | 217 |
| RDF4J 6.1.0 | 130 | 0 | 40 | 10 | 0.33 | 200 |
| FedX 6.1.0 | 165 | 0 | 0 | 15 | 0.26 | 405 |
| FeDivers-exec | 180 | 0 | 0 | 0 | 0.14 | 40 |
| HeFQUIN 0.0.14 | 50 | 0 | 130 | 0 | 0.21 | 12 |
| Comunica 5.5.1 | 120 | 0 | 60 | 0 | 0.64 | 590 |
| QLever 0.6.0 (client) | 0 | 0 | 180 | 0 | nan | 0 |
| Virtuoso 7.2.17 (client) | 0 | 0 | 180 | 0 | nan | 0 |
| Virtual best engine | 180 | | | | 0.14 | 37 |

## fedshop200, result-aware (180 queries, 3 repetitions)

| Engine | correct | W | E | T | median (s) | total (s) |
|---|---|---|---|---|---|---|
| Jena 6.3.0 | 170 | 0 | 0 | 10 | 0.33 | 235 |
| RDF4J 6.1.0 | 80 | 0 | 100 | 0 | 0.31 | 78 |
| FedX 6.1.0 | 165 | 0 | 0 | 15 | 0.24 | 384 |
| FeDivers-exec | 179 | 0 | 0 | 1 | 0.14 | 375 |
| HeFQUIN 0.0.14 | 109 | 10 | 61 | 0 | 0.32 | 75 |
| Comunica 5.5.1 | 50 | 0 | 130 | 0 | 0.13 | 30 |
| QLever 0.6.0 (client) | 0 | 0 | 180 | 0 | nan | 0 |
| Virtuoso 7.2.17 (client) | 0 | 0 | 180 | 0 | nan | 0 |
| Virtual best engine | 180 | | | | 0.14 | 58 |

