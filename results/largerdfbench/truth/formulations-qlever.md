# LargeRDFBench formulations from the queries as written: check on qlever (http://localhost:7011/)

Members with blank nodes: http://example.org/SWDFood.

| query | reference (GRAPH) | four forms equal as bags | blank-node joins possible | flat query, as sets |
|---|---|---|---|---|
| C1 | 3,690 rows, 3,690 distinct | not all computed | no | equal |
|  | gp-aware: HTTPError: HTTP Error 500: Internal Server Error {
    "exception": "Tried to allocate 3.3 GB, but only 2.9 GB were available",
    "query": "PREFIX d | | | |
|  | result-aware: HTTPError: HTTP Error 500: Internal Server Error {
    "exception": "Tried to allocate 3.3 GB, but only 2.9 GB were available",
    "query": "PREFIX d | | | |
| C2 | 4 rows, 4 distinct | yes | no | equal |
| C3 | 9 rows, 9 distinct | yes | no | equal |
| C4 | 70,819 rows, 70,819 distinct | yes | no | differs: 4,117 only in the flat query, 0 only in the reference |
| C5 | not computed: JSONDecodeError: Expecting property name enclosed in double quotes: line 2 column 2 (char 2096949) | – | no | not computed: JSONDecodeError: Expecting property name enclosed in double quotes: line 2 column 2 (char 2096949) |
|  | as-written: JSONDecodeError: Expecting property name enclosed in double quotes: line 2 column 2 (char 2096949) | | | |
|  | service-iri: JSONDecodeError: Expecting property name enclosed in double quotes: line 2 column 2 (char 2096949) | | | |
|  | gp-aware: HTTPError: HTTP Error 500: Internal Server Error {
    "exception": "Tried to allocate 3.3 GB, but only 2.4 GB were available",
    "query": "PREFIX l | | | |
|  | result-aware: HTTPError: HTTP Error 500: Internal Server Error {
    "exception": "Tried to allocate 3.3 GB, but only 2.9 GB were available",
    "query": "PREFIX l | | | |
| C6 | 148 rows, 145 distinct | not all computed | no | equal |
|  | gp-aware: HTTPError: HTTP Error 500: Internal Server Error {
    "exception": "Tried to allocate 3.3 GB, but only 2.9 GB were available",
    "query": "PREFIX l | | | |
|  | result-aware: HTTPError: HTTP Error 500: Internal Server Error {
    "exception": "Tried to allocate 3.3 GB, but only 2.9 GB were available",
    "query": "PREFIX l | | | |
| C7 | 82 rows, 82 distinct | yes | no | equal |
| C8 | 3,073 rows, 3,073 distinct | yes | no | equal |
| C9 | 9,054 rows, 9,054 distinct | yes | no | equal |
| C10 | 102 rows, 102 distinct | yes | no | equal |
| L1 | 227,192 rows, 92,364 distinct | yes | no | equal |
| L2 | 152,899 rows, 152,899 distinct | yes | no | equal |
| L3 | 257,158 rows, 23,368 distinct | yes | no | equal |
| L4 | 0 rows, 0 distinct | not all computed | no | equal |
|  | gp-aware: HTTPError: HTTP Error 500: Internal Server Error {
    "exception": "Tried to allocate 3.3 GB, but only 2.7 GB were available",
    "query": "PREFIX t | | | |
|  | result-aware: HTTPError: HTTP Error 500: Internal Server Error {
    "exception": "Tried to allocate 3.3 GB, but only 2.7 GB were available",
    "query": "PREFIX t | | | |
| L5 | not computed: JSONDecodeError: Invalid control character at: line 1 column 3145729 (char 3145728) | – | no | not computed: HTTPError: HTTP Error 500: Internal Server Error {
    "exception": "Tried to allocate 3.3 GB, but only 2.8 GB were avai |
|  | as-written: JSONDecodeError: Invalid control character at: line 1 column 3145729 (char 3145728) | | | |
|  | service-iri: JSONDecodeError: Invalid control character at: line 1 column 3145729 (char 3145728) | | | |
|  | gp-aware: HTTPError: HTTP Error 500: Internal Server Error {
    "exception": "Tried to allocate 1.6 GB, but only 903.4 MB were available",
    "query": "PREFIX | | | |
|  | result-aware: HTTPError: HTTP Error 500: Internal Server Error {
    "exception": "Tried to allocate 1.6 GB, but only 902.6 MB were available",
    "query": "PREFIX | | | |
| L6 | not computed: HTTPError: HTTP Error 429: Too Many Requests {
    "exception": "Operation timed out. Last operation: Sort (internal ord | – | no | not computed: HTTPError: HTTP Error 429: Too Many Requests {
    "exception": "Operation timed out. Last operation: Sort (internal ord |
|  | as-written: HTTPError: HTTP Error 429: Too Many Requests {
    "exception": "Operation timed out. Last operation: Sort (internal order) on ?geneId",
    "query":  | | | |
|  | service-iri: HTTPError: HTTP Error 429: Too Many Requests {
    "exception": "Operation timed out. Last operation: Sort (internal order) on ?geneId",
    "query":  | | | |
|  | gp-aware: HTTPError: HTTP Error 500: Internal Server Error {
    "exception": "Tried to allocate 3.3 GB, but only 3 GB were available",
    "query": "PREFIX tcg | | | |
|  | result-aware: HTTPError: HTTP Error 500: Internal Server Error {
    "exception": "Tried to allocate 3.3 GB, but only 3 GB were available",
    "query": "PREFIX tcg | | | |
| L7 | 80,459 rows, 80,459 distinct | not all computed | no | equal |
|  | gp-aware: HTTPError: HTTP Error 500: Internal Server Error {
    "exception": "Tried to allocate 8 GB, but only 6 GB were available",
    "query": "PREFIX tcga: | | | |
|  | result-aware: HTTPError: HTTP Error 500: Internal Server Error {
    "exception": "Tried to allocate 8 GB, but only 6 GB were available",
    "query": "PREFIX tcga: | | | |
| L8 | 306,705 rows, 306,419 distinct | yes | no | equal |
| S1 | 90 rows, 90 distinct | not all computed | no | equal |
|  | gp-aware: HTTPError: HTTP Error 500: Internal Server Error {
    "exception": "Tried to allocate 8 GB, but only 6 GB were available",
    "query": "SELECT ?pred | | | |
|  | result-aware: HTTPError: HTTP Error 500: Internal Server Error {
    "exception": "Tried to allocate 8 GB, but only 6 GB were available",
    "query": "SELECT ?pred | | | |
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
