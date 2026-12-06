# LargeRDFBench formulations from the queries as written: check on virtuoso (http://localhost:7041/sparql)

Members with blank nodes: http://example.org/SWDFood.

| query | reference (GRAPH) | four forms equal as bags | blank-node joins possible | flat query, as sets |
|---|---|---|---|---|
| C1 | 3,690 rows, 3,690 distinct | yes | no | equal |
| C2 | 4 rows, 4 distinct | yes | no | equal |
| C3 | 9 rows, 9 distinct | yes | no | equal |
| C4 | 70,819 rows, 70,819 distinct | no: gp-aware, result-aware | no | differs: 4,117 only in the flat query, 0 only in the reference |
|  | gp-aware: 71,227 rows, 70,819 distinct; 0 distinct answers not in the reference, 0 missing | | | |
|  | result-aware: 71,277 rows, 70,819 distinct; 0 distinct answers not in the reference, 0 missing | | | |
| C5 | 39,437 rows, 39,317 distinct | yes | no | equal |
| C6 | 148 rows, 145 distinct | yes | no | equal |
| C7 | 85 rows, 85 distinct | yes | no | equal |
| C8 | 3,073 rows, 3,073 distinct | yes | no | equal |
| C9 | 9,054 rows, 9,054 distinct | yes | no | equal |
| C10 | 102 rows, 102 distinct | yes | no | equal |
| L1 | 227,192 rows, 92,364 distinct | yes | no | equal |
| L2 | 152,899 rows, 152,899 distinct | yes | no | equal |
| L3 | 257,158 rows, 23,368 distinct | yes | no | equal |
| L4 | 397,204 rows, 86,425 distinct | yes | no | equal |
| L5 | not computed: HTTPError: HTTP Error 500: SPARQL Request Failed 
{ "head": { "link": [], "vars": ["methylationCNTNAP2"] },
  "results": | – | no | 9,075 distinct |
|  | as-written: HTTPError: HTTP Error 500: SPARQL Request Failed 
{ "head": { "link": [], "vars": ["methylationCNTNAP2"] },
  "results": { "distinct": false, "ordered | | | |
|  | service-iri: HTTPError: HTTP Error 500: SPARQL Request Failed 
{ "head": { "link": [], "vars": ["methylationCNTNAP2"] },
  "results": { "distinct": false, "ordered | | | |
| L6 | 282,154 rows, 282,154 distinct | yes | no | equal |
| L7 | 80,459 rows, 80,459 distinct | yes | no | equal |
| L8 | 306,705 rows, 306,419 distinct | yes | no | differs: 0 only in the flat query, 131,707 only in the reference |
| S1 | 90 rows, 90 distinct | yes | no | equal |
| S2 | 1 rows, 1 distinct | yes | no | equal |
| S3 | 2 rows, 2 distinct | yes | no | equal |
| S4 | 1 rows, 1 distinct | yes | no | equal |
| S5 | 2 rows, 2 distinct | yes | no | equal |
| S6 | 11 rows, 11 distinct | yes | no | equal |
| S7 | 1 rows, 1 distinct | yes | no | equal |
| S8 | 1,159 rows, 1,159 distinct | yes | no | equal |
| S9 | 333 rows, 333 distinct | yes | no | equal |
| S10 | 9,054 rows, 9,054 distinct | yes | no | equal |
| S11 | 3 rows, 3 distinct | yes | no | equal |
| S12 | 393 rows, 393 distinct | yes | no | equal |
| S13 | 28 rows, 28 distinct | yes | no | equal |
| S14 | 1,620 rows, 1,054 distinct | yes | no | equal |
