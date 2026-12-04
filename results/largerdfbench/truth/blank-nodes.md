# Blank nodes of largerdfbench: SERVICE as GRAPH

The reference answers are those of the iri queries with SERVICE evaluated as GRAPH. Sufficient condition for this to be the semantics of SERVICE (`scripts/check_assignment.py --blank-nodes`): (1) in each form of a query, at most one SERVICE clause may address a member that has blank nodes; (2) no reference answer holds a blank node.

## Members with blank nodes

- http://example.org/SWDFood: 9,380 triples with a blank node

## Clauses on these members

- C7: jou 1, pure 1, svc 1, uoj 1 clause(s); http://example.org/SWDFood: 0 of 77 solutions of the clause bind a blank node
- C8: jou 1, pure 1, svc 1, uoj 1 clause(s); http://example.org/SWDFood: 0 of 612 solutions of the clause bind a blank node
- S6: jou 1, pure 1, svc 1, uoj 1 clause(s); http://example.org/SWDFood: 511 of 3,187 solutions of the clause bind a blank node

## Reference answers

- 140 GRAPH reference files, 0 with a blank node

## Result

- The condition holds for the 32 queries, in all their forms: SERVICE as GRAPH has the semantics of SERVICE.
