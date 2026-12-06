# hefquin-serval on fedshop200: 540 queries, 3 repetitions (median run)

## Iri (180 queries)

| Engine | correct | W | E | T | median (s) | total (s) |
|---|---|---|---|---|---|---|
| Jena 6.3.0 | 170 | 0 | 0 | 10 | 0.24 | 223 |
| RDF4J 6.1.0 | 162 | 0 | 0 | 18 | 0.25 | 320 |
| FedX 6.1.0 | 180 | 0 | 0 | 0 | 0.15 | 83 |
| FeDivers-exec | 180 | 0 | 0 | 0 | 0.13 | 87 |
| HeFQUIN 0.0.14 | 140 | 30 | 10 | 0 | 0.33 | 92 |
| HeFQUIN-serval (main eefe6c0) | 160 | 10 | 10 | 0 | 0.24 | 49 |
| Comunica 5.5.1 | 156 | 0 | 0 | 24 | 0.39 | 386 |
| QLever 0.6.0 (client) | 179 | 0 | 0 | 1 | 0.33 | 646 |
| Virtuoso 7.2.17 (client) | 151 | 0 | 19 | 10 | 0.25 | 193 |
| Virtual best engine, without hefquin-serval | 180 | | | | 0.13 | 61 |
| Virtual best engine, with hefquin-serval | 180 | | | | 0.13 | 49 |

| HeFQUIN 0.0.14 → hefquin-serval | queries | |
|---|---|---|
| correct → correct | 140 | q01a q01b q01c q01d q01e q01f q01g q01h q01i q01j q03a q03b q03c q03d q03e q03f q03g q03h q03i q03j q04a q04b q04c q04d q04e q04f q04g q04h q04i q04j q06a q06b q06c q06d q06e q06f q06g q06h q06i q06j … |
| error → error | 10 | q07a q07b q07c q07d q07e q07f q07g q07h q07i q07j |
| wrong → wrong | 10 | q05a q05b q05c q05d q05e q05f q05g q05h q05i q05j |
| wrong → correct | 20 | q02a q02b q02c q02d q02e q02f q02g q02h q02i q02j q11a q11b q11c q11d q11e q11f q11g q11h q11i q11j |

Both correct on 140 queries: total 92.4 s (0.14) against 45.0 s (serval); median ratio serval/0.14 0.76

## Jou (180 queries)

| Engine | correct | W | E | T | median (s) | total (s) |
|---|---|---|---|---|---|---|
| Jena 6.3.0 | 170 | 0 | 0 | 10 | 0.32 | 217 |
| RDF4J 6.1.0 | 130 | 0 | 40 | 10 | 0.33 | 200 |
| FedX 6.1.0 | 165 | 0 | 0 | 15 | 0.26 | 405 |
| FeDivers-exec | 180 | 0 | 0 | 0 | 0.14 | 40 |
| HeFQUIN 0.0.14 | 50 | 0 | 130 | 0 | 0.21 | 12 |
| HeFQUIN-serval (main eefe6c0) | 151 | 19 | 10 | 0 | 0.22 | 43 |
| Comunica 5.5.1 | 120 | 0 | 60 | 0 | 0.64 | 590 |
| QLever 0.6.0 (client) | 0 | 0 | 180 | 0 | nan | 0 |
| Virtuoso 7.2.17 (client) | 0 | 0 | 180 | 0 | nan | 0 |
| Virtual best engine, without hefquin-serval | 180 | | | | 0.14 | 37 |
| Virtual best engine, with hefquin-serval | 180 | | | | 0.14 | 36 |

| HeFQUIN 0.0.14 → hefquin-serval | queries | |
|---|---|---|
| correct → correct | 50 | q01a q01b q01c q01d q01e q01f q01g q01h q01i q01j q03a q03b q03c q03d q03e q03f q03g q03h q03i q03j q08a q08b q08c q08d q08e q08f q08g q08h q08i q08j q10a q10b q10c q10d q10e q10f q10g q10h q10i q10j … |
| error → error | 10 | q07a q07b q07c q07d q07e q07f q07g q07h q07i q07j |
| error → correct | 101 | q02a q02b q02c q02d q02e q02f q02g q02h q02i q02j q04f q06a q06b q06c q06d q06e q06f q06g q06h q06i q06j q09a q09b q09c q09d q09e q09f q09g q09h q09i q09j q11a q11b q11c q11d q11e q11f q11g q11h q11i … |
| error → wrong | 19 | q04a q04b q04c q04d q04e q04g q04h q04i q04j q05a q05b q05c q05d q05e q05f q05g q05h q05i q05j |

Both correct on 50 queries: total 12.4 s (0.14) against 10.0 s (serval); median ratio serval/0.14 0.85

## Uoj (180 queries)

| Engine | correct | W | E | T | median (s) | total (s) |
|---|---|---|---|---|---|---|
| Jena 6.3.0 | 170 | 0 | 0 | 10 | 0.33 | 235 |
| RDF4J 6.1.0 | 80 | 0 | 100 | 0 | 0.31 | 78 |
| FedX 6.1.0 | 165 | 0 | 0 | 15 | 0.24 | 384 |
| FeDivers-exec | 179 | 0 | 0 | 1 | 0.14 | 375 |
| HeFQUIN 0.0.14 | 109 | 10 | 61 | 0 | 0.32 | 75 |
| HeFQUIN-serval (main eefe6c0) | 150 | 19 | 11 | 0 | 0.22 | 43 |
| Comunica 5.5.1 | 50 | 0 | 130 | 0 | 0.13 | 30 |
| QLever 0.6.0 (client) | 0 | 0 | 180 | 0 | nan | 0 |
| Virtuoso 7.2.17 (client) | 0 | 0 | 180 | 0 | nan | 0 |
| Virtual best engine, without hefquin-serval | 180 | | | | 0.14 | 58 |
| Virtual best engine, with hefquin-serval | 180 | | | | 0.14 | 42 |

| HeFQUIN 0.0.14 → hefquin-serval | queries | |
|---|---|---|
| correct → correct | 109 | q01a q01b q01c q01d q01e q01f q01g q01h q01i q01j q03a q03b q03c q03d q03e q03f q03g q03h q03i q03j q08a q08b q08c q08d q08e q08f q08g q08h q08i q08j q10a q10b q10c q10d q10e q10f q10g q10h q10i q10j … |
| error → error | 11 | q07a q07b q07c q07d q07e q07f q07g q07h q07i q07j qe15b |
| wrong → wrong | 10 | q05a q05b q05c q05d q05e q05f q05g q05h q05i q05j |
| error → correct | 41 | q02a q02b q02c q02d q02e q02f q02g q02h q02i q02j q04f q06a q06b q06c q06d q06e q06f q06g q06h q06i q06j q09a q09b q09c q09d q09e q09f q09g q09h q09i q09j q11a q11b q11c q11d q11e q11f q11g q11h q11i … |
| error → wrong | 9 | q04a q04b q04c q04d q04e q04g q04h q04i q04j |

Both correct on 109 queries: total 74.8 s (0.14) against 34.2 s (serval); median ratio serval/0.14 0.73

## Why hefquin-serval fails (repetition 1, scripts/failures.py)

| outcome | reason | runs | |
|---|---|---|---|
| error | The given query is not supported by HeFQUIN: HeFQUIN does not support SERVICE clauses with a variable that is not bound by the VALUES clause that come | 10 | q07a-jou q07b-jou q07c-jou q07d-jou q07e-jou q07f-jou q07g-jou q07h-jou q07i-jou q07j-jou |
| error | Exception 1: Executing a SELECT query using the Jena machinery failed with an exception (java.util.NoSuchElementException): Unsupported type of logica | 10 | q07a-pure q07b-pure q07c-pure q07d-pure q07e-pure q07f-pure q07g-pure q07h-pure q07i-pure q07j-pure |
| error | The given query is not supported by HeFQUIN: HeFQUIN does not support VALUES clauses with variables that are mentioned anywhere else than as the varia | 10 | q07a-uoj q07b-uoj q07c-uoj q07d-uoj q07e-uoj q07f-uoj q07g-uoj q07h-uoj q07i-uoj q07j-uoj |
| wrong | 5 rows returned (1 distinct); the reference has 2 distinct rows; 4 duplicate rows under SELECT DISTINCT | 9 | q05a-jou q05a-pure q05a-uoj q05f-jou q05f-pure q05f-uoj q05i-jou q05i-pure q05i-uoj |
| wrong | 5 rows returned (1 distinct); the reference has 5 distinct rows; 4 duplicate rows under SELECT DISTINCT | 9 | q05b-jou q05b-pure q05b-uoj q05g-jou q05g-pure q05g-uoj q05h-jou q05h-pure q05h-uoj |
| wrong | 5 rows returned (1 distinct); the reference has 1 distinct rows; 4 duplicate rows under SELECT DISTINCT | 6 | q05c-jou q05c-pure q05c-uoj q05e-jou q05e-pure q05e-uoj |
| wrong | 5 rows returned (2 distinct); the reference has 3 distinct rows; 3 duplicate rows under SELECT DISTINCT | 6 | q05d-jou q05d-pure q05d-uoj q05j-jou q05j-pure q05j-uoj |
| wrong | 10 rows returned (5 distinct); the reference has 6 distinct rows; 5 duplicate rows under SELECT DISTINCT | 4 | q04b-jou q04b-uoj q04e-jou q04e-uoj |
| wrong | 10 rows returned (5 distinct); the reference has 8 distinct rows; 5 duplicate rows under SELECT DISTINCT | 4 | q04g-jou q04g-uoj q04i-jou q04i-uoj |
| wrong | 10 rows returned (5 distinct); the reference has 7 distinct rows; 5 duplicate rows under SELECT DISTINCT | 2 | q04a-jou q04a-uoj |
| wrong | 10 rows returned (5 distinct); the reference has 10 distinct rows; 5 duplicate rows under SELECT DISTINCT | 2 | q04c-jou q04c-uoj |
| wrong | 2 rows returned (1 distinct); the reference has 1 distinct rows; 1 duplicate rows under SELECT DISTINCT | 2 | q04d-jou q04d-uoj |
| wrong | 10 rows returned (5 distinct); the reference has 9 distinct rows; 5 duplicate rows under SELECT DISTINCT | 2 | q04h-jou q04h-uoj |
| wrong | 8 rows returned (4 distinct); the reference has 4 distinct rows; 4 duplicate rows under SELECT DISTINCT | 2 | q04j-jou q04j-uoj |
| error | java.lang.StackOverflowError | 1 | qe15b-uoj |
