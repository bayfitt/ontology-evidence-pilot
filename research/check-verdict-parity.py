"""Compare Python and Rust verdicts for all short sequences of receipt outcomes."""

from itertools import product
import json
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pilot import receipt_verdict


RUST = r"""
use std::io::{self, BufRead};

fn main() {
    let prefer_pass = std::env::args().any(|argument| argument == "--prefer-pass");
    for line in io::stdin().lock().lines() {
        let line = line.expect("read a case");
        let outcomes: Vec<&str> = line.split_whitespace().collect();
        let passed = outcomes.contains(&"passed");
        let failed = outcomes.contains(&"failed");
        let status = match (passed, failed, prefer_pass) {
            (true, true, false) => "conflict",
            (true, _, _) => "verified",
            (false, true, _) => "failed",
            (false, false, _) => "unverified",
        };
        let sources = (0..outcomes.len())
            .map(|index| format!("receipt-{index}"))
            .collect::<Vec<_>>()
            .join(",");
        println!("{status}\t{sources}");
    }
}
"""


def rust_outputs(binary, inputs, *flags):
    result = subprocess.run(
        [str(binary), *flags], input=inputs, capture_output=True, text=True, check=True, timeout=10,
    )
    outputs = []
    for line in result.stdout.splitlines():
        status, sources = line.split("\t", 1)
        outputs.append({"status": status, "evidence_ids": sources.split(",") if sources else []})
    return outputs


def main():
    cases = [
        outcomes
        for length in range(7)
        for outcomes in product(("passed", "failed"), repeat=length)
    ]
    inputs = "".join(" ".join(case) + "\n" for case in cases)
    expected = [
        receipt_verdict([(f"receipt-{index}", value) for index, value in enumerate(case)])
        for case in cases
    ]
    with tempfile.TemporaryDirectory(prefix="receipt-parity-") as directory:
        work = Path(directory)
        source = work / "verdict.rs"
        binary = work / "verdict"
        source.write_text(RUST)
        subprocess.run(["rustc", "--edition=2021", str(source), "-o", str(binary)], check=True, timeout=30)
        actual = rust_outputs(binary, inputs)
        faulty = rust_outputs(binary, inputs, "--prefer-pass")
    if actual != expected or len(faulty) != len(expected):
        raise RuntimeError("The verdict parity check failed.")
    caught = sum(reference != changed for reference, changed in zip(expected, faulty, strict=True))
    if caught != 114:
        raise RuntimeError("The deliberate conflict defect did not produce the expected mismatches.")
    print(json.dumps({"cases": len(cases), "matching": len(actual), "deliberate_defect_mismatches": caught}))


if __name__ == "__main__":
    main()
