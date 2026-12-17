# Python-to-Rust conversion and automated behavior checks

Automatic conversion is most practical for small, typed Python functions. [py2many](https://github.com/py2many/py2many) emits Rust and other languages. [Depyler v4.1.2](https://github.com/paiml/depyler/releases/tag/v4.1.2) is a Rust-built translator with a documented Python subset. The [Spicycrab Language Summit report](https://blog.python.org/2026/09/language-summit-2026-spicycrab/) describes another translator that can be extended with library mappings. Its upstream implementation is mainly Python.

Fork activity needs a branch comparison. The default branch of [jayvdb/py2many](https://github.com/jayvdb/py2many) was behind upstream in the checked comparison, [alinandrei2004/py2many](https://github.com/alinandrei2004/py2many) matched upstream, and [MiguelMarcelino/py2many](https://github.com/MiguelMarcelino/py2many) had diverged with older work. These snapshots are evidence about the inspected branches. An [upstream feature branch](https://github.com/py2many/py2many/compare/main...result-in-match-expr) adds match-expression work in the Rust backend.

For incremental migration, [PyO3](https://pyo3.rs/) provides Rust extensions callable from Python and [Maturin](https://www.maturin.rs/) packages them. Profile first to identify a CPU-heavy function. This pilot already runs RDF checks in Rust and spends most of a full run waiting for the invoked processes and model service. A Rust rewrite of the small runner would still invoke the ontology engine and Codex.

## What the research measured

- [RustRepoTrans, ASE 2025](https://mingwei-liu.github.io/assets/pdf/ase2025rustrepotrans.pdf) includes 108 Python-to-Rust function-level tasks inside real repositories. The reported headline rates combine Python, C, and Java source tasks. [Benchmark code](https://github.com/SYSUSELab/RustRepoTrans)
- [RepoMod-Bench, 2026 preprint](https://arxiv.org/abs/2602.22518) uses hidden, language-independent tests to compare whole ports. On its Python HTTP client task, the tested agent configurations ranged from 0% to 96% of tests passing.
- [Anthropic's November 2026 production migration](https://www.anthropic.com/research/migrating-api-to-rust) gives a direct Python-to-Rust example. Its Rust API passed about 98% of tests in an early run, while only about a quarter of the constructed inputs matched on mirrored production traffic. Running the same requests through both implementations surfaced differences the existing tests missed.

## Check behavior before adopting a port

Send identical inputs to Python and Rust and compare the results and failures at the public entry point. Add deterministic stubs for external calls, independently authored edge cases, and generated inputs. Include a deliberate defect as a negative control. Keep the smallest failing case as a regression fixture. [Hypothesis](https://hypothesis.readthedocs.io/en/latest/) and [Proptest](https://proptest-rs.github.io/proptest/) are tools for generating cases and reducing failures.

```sh
python3 -B research/check-verdict-parity.py
```

The runnable probe compares the Python receipt-verdict function with a Rust version over all 127 pass/fail sequences through length six. They matched on every verdict and evidence list. A deliberately faulty Rust version that treats a conflicting receipt as a pass differed in 114 cases. The probe covers the verdict function and its finite input domain. The full pilot also handles subprocesses, file operations, and model calls that would need their own parity tests.

Codex can apply this workflow through [the Python-to-Rust parity skill](../.agents/skills/python-to-rust-parity/SKILL.md).
