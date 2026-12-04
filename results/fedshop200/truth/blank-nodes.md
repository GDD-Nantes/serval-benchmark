# Blank nodes of fedshop200: SERVICE as GRAPH

The reference answers are those of the iri queries with SERVICE evaluated as GRAPH. Sufficient condition for this to be the semantics of SERVICE (`scripts/check_assignment.py --blank-nodes`): (1) in each form of a query, at most one SERVICE clause may address a member that has blank nodes; (2) no reference answer holds a blank node.

## Members with blank nodes

- none of the 196 members that the queries address

## Clauses on these members

- none in the 180 queries

## Reference answers

- 780 GRAPH reference files, 0 with a blank node

## Result

- The condition holds for the 180 queries, in all their forms: SERVICE as GRAPH has the semantics of SERVICE.
