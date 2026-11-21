# SERVAL: Outcomes

Per engine: correct cases (W wrong answers, E errors, T timeouts), median and total execution time (s) of the correct cases. LargeRDFBench: median run of the repetitions.

## largerdfbench, as-written (24 cases, 3 repetitions)

| Engine | correct | W | E | T | median (s) | total (s) |
|---|---|---|---|---|---|---|
| Jena 6.2.0 | 20 | 1 | 0 | 3 | 0.72 | 241 |
| RDF4J 5.3.2 | 21 | 0 | 1 | 2 | 1.35 | 222 |
| FedX 5.3.2 | 20 | 1 | 2 | 1 | 0.75 | 76 |
| FedX (modified) | 20 | 0 | 2 | 2 | 0.71 | 76 |
| HeFQUIN 0.0.14 | 23 | 0 | 0 | 1 | 0.90 | 142 |
| HeFQUIN (patched) | 23 | 0 | 0 | 1 | 0.87 | 137 |
| Comunica (dev.) | 22 | 0 | 0 | 2 | 0.51 | 44 |
| QLever (client) | 20 | 2 | 0 | 2 | 0.90 | 51 |
| Virtuoso (client) | 13 | 1 | 8 | 2 | 0.10 | 92 |
| Virtual best engine | 24 | | | | 0.28 | 43 |

## largerdfbench, service-iri (24 cases, 3 repetitions)

| Engine | correct | W | E | T | median (s) | total (s) |
|---|---|---|---|---|---|---|
| Jena 6.2.0 | 20 | 0 | 0 | 4 | 2.34 | 298 |
| RDF4J 5.3.2 | 21 | 0 | 1 | 2 | 1.34 | 169 |
| FedX 5.3.2 | 19 | 0 | 3 | 2 | 1.68 | 122 |
| FedX (modified) | 19 | 0 | 3 | 2 | 1.72 | 116 |
| HeFQUIN 0.0.14 | 2 | 3 | 18 | 1 | 1.62 | 3 |
| HeFQUIN (patched) | 22 | 0 | 0 | 2 | 0.58 | 94 |
| Comunica (dev.) | 22 | 0 | 0 | 2 | 0.61 | 46 |
| QLever (client) | 19 | 2 | 0 | 3 | 0.79 | 39 |
| Virtuoso (client) | 13 | 0 | 8 | 3 | 0.11 | 119 |
| Virtual best engine | 24 | | | | 0.28 | 35 |

## largerdfbench, gp-aware (24 cases, 3 repetitions)

| Engine | correct | W | E | T | median (s) | total (s) |
|---|---|---|---|---|---|---|
| Jena 6.2.0 | 19 | 0 | 0 | 5 | 0.63 | 291 |
| RDF4J 5.3.2 | 11 | 0 | 4 | 9 | 1.71 | 112 |
| FedX 5.3.2 | 17 | 0 | 1 | 6 | 0.30 | 48 |
| FedX (modified) | 20 | 0 | 2 | 2 | 0.36 | 36 |
| HeFQUIN 0.0.14 | 0 | 0 | 24 | 0 | nan | 0 |
| HeFQUIN (patched) | 22 | 0 | 0 | 2 | 0.63 | 107 |
| Comunica (dev.) | 19 | 0 | 0 | 5 | 0.67 | 27 |
| QLever (client) | 0 | 0 | 24 | 0 | nan | 0 |
| Virtuoso (client) | 0 | 0 | 24 | 0 | nan | 0 |
| Virtual best engine | 23 | | | | 0.40 | 14 |

## largerdfbench, result-aware (24 cases, 3 repetitions)

| Engine | correct | W | E | T | median (s) | total (s) |
|---|---|---|---|---|---|---|
| Jena 6.2.0 | 19 | 0 | 0 | 5 | 0.64 | 200 |
| RDF4J 5.3.2 | 11 | 0 | 4 | 9 | 2.90 | 112 |
| FedX 5.3.2 | 17 | 0 | 1 | 6 | 0.30 | 48 |
| FedX (modified) | 20 | 0 | 2 | 2 | 0.25 | 35 |
| HeFQUIN 0.0.14 | 0 | 0 | 23 | 1 | nan | 0 |
| HeFQUIN (patched) | 21 | 0 | 0 | 3 | 0.64 | 91 |
| Comunica (dev.) | 20 | 0 | 2 | 2 | 0.66 | 130 |
| QLever (client) | 0 | 0 | 24 | 0 | nan | 0 |
| Virtuoso (client) | 0 | 0 | 24 | 0 | nan | 0 |
| Virtual best engine | 23 | | | | 0.33 | 16 |

## fedshop200, service-iri (180 cases, 3 repetitions)

| Engine | correct | W | E | T | median (s) | total (s) |
|---|---|---|---|---|---|---|
| Jena 6.2.0 | 170 | 0 | 0 | 10 | 0.24 | 228 |
| RDF4J 5.3.2 | 162 | 0 | 0 | 18 | 0.24 | 334 |
| FedX 5.3.2 | 180 | 0 | 0 | 0 | 0.18 | 165 |
| FedX (modified) | 180 | 0 | 0 | 0 | 0.18 | 170 |
| HeFQUIN 0.0.14 | 140 | 30 | 10 | 0 | 0.39 | 165 |
| HeFQUIN (patched) | 170 | 0 | 10 | 0 | 0.41 | 188 |
| Comunica (dev.) | 155 | 0 | 0 | 25 | 0.49 | 589 |
| QLever (client) | 180 | 0 | 0 | 0 | 0.35 | 771 |
| Virtuoso (client) | 141 | 10 | 19 | 10 | 0.31 | 194 |
| Virtual best engine | 180 | | | | 0.16 | 65 |

## fedshop200, gp-aware (180 cases, 3 repetitions)

| Engine | correct | W | E | T | median (s) | total (s) |
|---|---|---|---|---|---|---|
| Jena 6.2.0 | 170 | 0 | 0 | 10 | 0.32 | 224 |
| RDF4J 5.3.2 | 130 | 0 | 40 | 10 | 0.33 | 205 |
| FedX 5.3.2 | 165 | 0 | 0 | 15 | 0.27 | 495 |
| FedX (modified) | 180 | 0 | 0 | 0 | 0.16 | 75 |
| HeFQUIN 0.0.14 | 50 | 0 | 130 | 0 | 0.22 | 24 |
| HeFQUIN (patched) | 170 | 0 | 10 | 0 | 0.41 | 190 |
| Comunica (dev.) | 120 | 0 | 60 | 0 | 0.67 | 636 |
| QLever (client) | 0 | 0 | 180 | 0 | nan | 0 |
| Virtuoso (client) | 0 | 0 | 180 | 0 | nan | 0 |
| Virtual best engine | 180 | | | | 0.16 | 53 |

## fedshop200, result-aware (180 cases, 3 repetitions)

| Engine | correct | W | E | T | median (s) | total (s) |
|---|---|---|---|---|---|---|
| Jena 6.2.0 | 170 | 0 | 0 | 10 | 0.34 | 240 |
| RDF4J 5.3.2 | 80 | 0 | 100 | 0 | 0.29 | 81 |
| FedX 5.3.2 | 165 | 0 | 0 | 15 | 0.24 | 472 |
| FedX (modified) | 179 | 0 | 0 | 1 | 0.18 | 460 |
| HeFQUIN 0.0.14 | 109 | 10 | 61 | 0 | 0.39 | 88 |
| HeFQUIN (patched) | 173 | 0 | 7 | 0 | 0.41 | 196 |
| Comunica (dev.) | 50 | 0 | 130 | 0 | 0.13 | 37 |
| QLever (client) | 0 | 0 | 180 | 0 | nan | 0 |
| Virtuoso (client) | 0 | 0 | 180 | 0 | nan | 0 |
| Virtual best engine | 180 | | | | 0.18 | 75 |

