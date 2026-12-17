# Ontology Evidence Pilot

This small Codex experiment checks whether a reported test result has a receipt for the exact task and artifact. [Open Ontologies](https://github.com/fabio-rovai/open-ontologies) loads the synthetic records, validates their structure with SHACL, and uses SPARQL to find matching receipts.

Both arms received the same 12 synthetic cases and used GPT-6 Luna at low reasoning effort. The ontology arm also received the skill instructions and the independently executed query results. Each arm returned 12 correct verdicts with the expected source IDs and made zero unsupported confirmations. The evidence gate rejected both a wrong citation and a receipt for a different task. SHACL reported the intentionally missing artifact ID.

This single synthetic run measured a tie. The ontology arm received additional instructions and evidence rows together, so the experiment leaves their individual effects open. The checks establish the shape and correspondence of a receipt. The person or system supplying it establishes its authenticity.

## Run the local checks

Use Python 3.11 or newer, `curl`, and Bubblewrap with user namespaces on x86-64 glibc Linux. Download the pinned MIT-licensed Open Ontologies release binary. The runner checks its SHA-256 against the pinned value before starting it.

```sh
curl --fail --location --output open-ontologies https://github.com/fabio-rovai/open-ontologies/releases/download/v2.1.0/open-ontologies-x86_64-unknown-linux-gnu
chmod +x open-ontologies
python3 pilot.py --binary ./open-ontologies --verify-only
```

The runner materializes Turtle from `ontology.ttl` and `cases.json`, loads it through MCP, and runs `evidence.rq`. The expected output includes one SHACL violation for `s10`, eight matching receipts, and three passing evidence controls. This mode runs locally without Codex or an API key.

## Rerun the comparison

Install and sign in to the Codex CLI, then run `python3 pilot.py --binary ./open-ontologies --output run.json`. A full run makes two Codex model calls and sends the supplied synthetic records to the configured model service. Its output includes the model usage reported by the CLI. The archived observations from the original run are in [results.json](results.json).

## Use the skill in a chat

Open this checkout in Codex and say **“Use $ontology-evidence to verify this task and artifact against these receipts. Cite the matching source, and say unverified if the evidence is missing.”** From another workspace, give Codex the link to [the skill file](.agents/skills/ontology-evidence/SKILL.md) and supply the records you want checked.

## Related research

Read the [Python-to-Rust findings](research/python-to-rust.md) and run the example that compares Python and Rust verdicts across 127 cases. The [parity skill](.agents/skills/python-to-rust-parity/SKILL.md) turns that procedure into a reusable Codex workflow.

## References

- [Open Ontologies v2.1.0](https://github.com/fabio-rovai/open-ontologies/releases/tag/v2.1.0)
- [W3C SHACL recommendation](https://www.w3.org/TR/shacl/)
- [AutoOntologyBench](https://arxiv.org/abs/2611.27734) and [ProvenanceGuard](https://arxiv.org/abs/2606.18037v3) informed the experimental framing.
