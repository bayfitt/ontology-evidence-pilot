---
name: python-to-rust-parity
description: Verify a Python-to-Rust port or transpilation with automated behavior checks. Use for migration planning, functional equivalence testing, and diagnosing differences between Python and Rust implementations.
---

# Verify a Python-to-Rust port

Identify the exact Python source and Rust revision, entry points, runtimes, and intended behavior changes. Save the reference revision and replay commands before translating. Keep a source-only checkpoint when the project uses one.

## Build the behavior comparison

1. Choose the observable contract for the entry point. Compare structured results, exit codes, errors, and expected file or state changes. Record the narrow normalization needed for order, timestamps, temporary paths, or numeric tolerances.
2. Run both implementations from one driver using identical inputs and independent temporary state. Use a stub or replayed responses for remote dependencies. Keep the original Python run as the reference and preserve both outputs on a mismatch.
3. Replay existing and independently authored fixtures first. Include missing fields, malformed input, empty inputs, and failure paths. Then exhaust small domains or generate cases with the project's existing property-based testing tools. Record the seed, shrink mismatches, and add the reduced examples to the regression suite.
4. Run a negative control by introducing a known wrong result or error in the test specimen. Confirm that the comparison catches it. For receipt verification, check that a conflicting pass and fail remains `conflict`, and changing an unrelated receipt leaves the verdict alone.
5. Report the revision, commands, fixture and generated-case counts, mismatches, and coverage limits. Use Rust verification and a scoped proof for a defined pure invariant when the project has a suitable checker. State what the proof covers and its assumptions.

Useful references include the [RepoMod-Bench black-box evaluation](https://arxiv.org/abs/2602.22518), the [Messages API shadow comparison](https://www.anthropic.com/research/migrating-api-to-rust), and the [Hypothesis documentation](https://hypothesis.readthedocs.io/en/latest/).
