---
name: ontology-evidence
description: Verify a task or artifact outcome against source receipts. Use when a claim needs a matching verification record and source IDs, or when evidence may be missing, stale, or conflicting.
---

# Verify an outcome against its evidence

Identify the exact task and artifact version in the claim. Look for receipts that explicitly record a verification outcome for both. Preserve their source IDs. Check the cited evidence for the recorded outcome and for the task and artifact identities.

Return `verified` when matching receipts record a pass, `failed` when they record a failure, and `conflict` when they record both. Return `unverified` with an empty evidence list when there are no matching receipts. Cite every matching source ID, including both sides of a conflict.

When an Open Ontologies graph is available, load the supplied Turtle with `onto_load`. Use `onto_query` with a SPARQL query that joins the target task and artifact to the exact receipt. Use `onto_shacl` to check required evidence fields against supplied shapes. A structurally valid receipt still needs a credible source.

The synthetic pilot uses [`evidence.rq`](../../../evidence.rq). Its runner materializes the graph in memory from the fixtures. When a caller supplies the query results, apply the verdict rules directly to those rows and retain their source IDs.
