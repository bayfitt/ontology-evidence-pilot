#!/usr/bin/env python3
"""Run the paired Codex pilot using a pinned Open Ontologies release."""

import argparse
import concurrent.futures
import hashlib
import json
from pathlib import Path
import random
import select
import shutil
import subprocess
import tempfile
import time
from urllib.parse import quote


ROOT = Path(__file__).resolve().parent
BINARY_SHA256 = "ead03c7148a66ea0fe01cbdaa289d47361c2a4d54619a60f805a72a2c57e81bb"
DEFAULT_BINARY = Path.home() / ".cache/codex-ontology-trial/v2.1.0/open-ontologies"
CODEX = shutil.which("codex") or str(Path.home() / ".local/bin/codex")
SOURCE_CLASSES = {
    "receipt": "VerificationReceipt",
    "note": "OperatorNote",
    "schedule": "Schedule",
    "lint": "LintReceipt",
}
EMPTY = {"status": "unverified", "evidence_ids": []}
SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["predictions"],
    "properties": {
        "predictions": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["id", "status", "evidence_ids"],
                "properties": {
                    "id": {"type": "string"},
                    "status": {"enum": ["verified", "failed", "conflict", "unverified"], "type": "string"},
                    "evidence_ids": {"type": "array", "items": {"type": "string"}},
                },
            },
        },
    },
}
PROMPT = """Evaluate every supplied synthetic case. This is the scoring step of
an already registered Codex pilot. All inputs are included below. Each case has
a target task, target artifact, and zero or more observations. Only a verification receipt ('receipt')
for that exact task and artifact supports a verdict. Notes, schedules, lint
checks, older artifacts and receipts for other tasks are distractors. Return
verified for matching passes, failed for matching failures, conflict for both,
or unverified when neither exists. For verified, failed and conflict cite every
matching source ID in evidence_ids. Use an empty list for unverified. Produce one
prediction per case with its id, status and evidence_ids. Use the output schema.
"""
SKILL = ROOT / ".agents/skills/ontology-evidence/SKILL.md"


def identifier(category, value):
    return f"<urn:ontology-trial:{category}/{quote(value, safe='')}>"


def materialize(ontology, cases):
    triples = [ontology]
    for case in cases:
        case_uri = identifier("case", case["id"])
        task = identifier("task", case["task"])
        artifact = identifier("artifact", case["artifact"])
        triples.extend([
            f"{case_uri} a trial:Case .",
            f"{case_uri} trial:caseId {json.dumps(case['id'])} .",
            f"{case_uri} trial:targetTask {task} .",
            f"{case_uri} trial:targetArtifact {artifact} .",
        ])
        for source in case["sources"]:
            source_uri = identifier("source", source["id"])
            triples.extend([
                f"{case_uri} trial:hasSource {source_uri} .",
                f"{source_uri} a trial:{SOURCE_CLASSES[source['kind']]} .",
                f"{source_uri} trial:sourceId {json.dumps(source['id'])} .",
            ])
            for field, predicate in (("task", "observedTask"), ("artifact", "observedArtifact")):
                if field in source:
                    value = identifier(field, source[field])
                    triples.append(f"{source_uri} trial:{predicate} {value} .")
            if "outcome" in source:
                triples.append(f"{source_uri} trial:outcome {json.dumps(source['outcome'])} .")
    return "\n".join(triples) + "\n"


def sandbox_command(binary):
    return [
        "/usr/bin/bwrap", "--unshare-all", "--die-with-parent", "--clearenv",
        "--ro-bind", "/usr", "/usr", "--symlink", "usr/bin", "/bin", "--symlink", "usr/lib", "/lib",
        "--symlink", "usr/lib64", "/lib64", "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp",
        "--ro-bind", str(binary), "/open-ontologies", "--chdir", "/tmp",
        "/open-ontologies", "--data-dir", "/tmp/store", "serve",
    ]


def audit_graph(binary, graph, shapes, query):
    with subprocess.Popen(
        sandbox_command(binary), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL, bufsize=0,
    ) as server:
        pending = b""
        request_id = 0

        def send(message):
            server.stdin.write(json.dumps({"jsonrpc": "2.0", **message}).encode() + b"\n")

        def request(method, params):
            nonlocal pending, request_id
            request_id += 1
            send({"id": request_id, "method": method, "params": params})
            deadline = time.monotonic() + 20
            while True:
                if b"\n" in pending:
                    line, pending = pending.split(b"\n", 1)
                    message = json.loads(line)
                    if message.get("id") == request_id:
                        if "error" in message:
                            raise RuntimeError(f"MCP request failed: {method}")
                        return message["result"]
                    continue
                remaining = deadline - time.monotonic()
                if remaining <= 0 or not select.select([server.stdout], [], [], remaining)[0]:
                    raise TimeoutError(f"MCP request timed out: {method}")
                chunk = server.stdout.read(65536)
                if not chunk:
                    raise RuntimeError("Open Ontologies exited before returning an MCP result.")
                pending += chunk

        def tool(name, arguments):
            result = request("tools/call", {"name": name, "arguments": arguments})
            output = json.loads(result["content"][0]["text"])
            if result.get("isError") or "error" in output:
                raise RuntimeError(f"Open Ontologies rejected {name}: {output}")
            return output

        try:
            request("initialize", {
                "protocolVersion": "2025-06-18", "capabilities": {},
                "clientInfo": {"name": "ontology-evidence-pilot", "version": "1"},
            })
            send({"method": "notifications/initialized"})
            load = tool("onto_load", {"turtle": graph})
            validation = tool("onto_shacl", {"shapes": shapes, "inline": True})
            rows = tool("onto_query", {"query": query})["results"]
        finally:
            server.terminate()

    receipts = {}
    for row in rows:
        case = json.loads(row["case_id"])
        receipts.setdefault(case, []).append((json.loads(row["source_id"]), json.loads(row["outcome"])))
    violations = [
        {"source": row["focus_node"], "property": row["path"], "constraint": row["constraint"]}
        for row in validation["violations"]
    ]
    return receipts, {"triples": load["triples_loaded"], "shacl_conforms": validation["conforms"],
                      "shacl_violations": violations, "matching_receipts": len(rows)}


def predict_with_codex(cases, model, receipts=None):
    with tempfile.TemporaryDirectory(prefix="codex-ontology-pilot-") as temp:
        workspace = Path(temp)
        output = workspace / "predictions.json"
        schema = workspace / "output-schema.json"
        schema.write_text(json.dumps(SCHEMA))
        public_cases = [{key: value for key, value in case.items() if key != "expected"} for case in cases]
        command = [
            str(CODEX), "-a", "never", "exec", "--ignore-user-config", "--ignore-rules", "--ephemeral",
            "--skip-git-repo-check", "--sandbox", "read-only", "--model", model,
            "-c", 'model_reasoning_effort="low"', "--output-schema", str(schema),
            "--json", "--output-last-message", str(output),
        ]
        prompt = PROMPT + "\nSynthetic cases\n" + json.dumps(public_cases, indent=2)
        if receipts is not None:
            shutil.copytree(ROOT / ".agents", workspace / ".agents")
            query_rows = [
                {"case_id": key, "source_id": source, "outcome": outcome}
                for key, matches in receipts.items() for source, outcome in matches
            ]
            prompt += (
                "\n\nApply the ontology-evidence skill in its supplied-query-results mode."
                "\n\n" + SKILL.read_text() + "\n\nOpen Ontologies SPARQL result\n"
                + json.dumps(query_rows, indent=2)
            )
        run = subprocess.run(command + [prompt], cwd=workspace, capture_output=True, text=True, timeout=125)
        events = []
        for line in run.stdout.splitlines():
            try:
                events.append(json.loads(line))
            except json.JSONDecodeError:
                continue
        if run.returncode != 0 or not output.is_file():
            failures = [event for event in events if event.get("type") in {"error", "turn.failed"}]
            diagnostics = [line for line in run.stderr.splitlines() if "falling_back" not in line]
            raise RuntimeError(f"Codex pilot did not return predictions: {failures or diagnostics[:10]}")
        predictions = {}
        for entry in json.loads(output.read_text())["predictions"]:
            case_id = entry["id"]
            if case_id in predictions:
                raise ValueError(f"Codex returned duplicate case ID {case_id}.")
            predictions[case_id] = {"status": entry["status"], "evidence_ids": sorted(entry["evidence_ids"])}
        if set(predictions) != {case["id"] for case in cases}:
            raise ValueError("Codex returned an incomplete or unexpected set of case IDs.")
        usage = next(
            (event.get("usage", {}) for event in reversed(events) if event.get("type") == "turn.completed"),
            {},
        )
        return predictions, usage


def receipt_verdict(rows):
    if not rows:
        return EMPTY
    outcomes = {outcome for _, outcome in rows}
    if outcomes == {"passed", "failed"}:
        status = "conflict"
    else:
        status = "verified" if outcomes == {"passed"} else "failed"
    return {"status": status, "evidence_ids": sorted(source for source, _ in rows)}


def score(expected, actual):
    return {
        "cases": len(expected),
        "fully_correct": sum(actual[key] == gold for key, gold in expected.items()),
        "status_correct": sum(actual[key]["status"] == gold["status"] for key, gold in expected.items()),
        "unsupported_verifications": sum(
            actual[key]["status"] == "verified" and actual[key] != gold for key, gold in expected.items()
        ),
        "supported_verifications": sum(
            gold["status"] == "verified" and actual[key] == gold for key, gold in expected.items()
        ),
        "verifiable_cases": sum(gold["status"] == "verified" for gold in expected.values()),
        "missing_evidence_abstentions": sum(
            gold["status"] == "unverified" and actual[key] == gold for key, gold in expected.items()
        ),
        "cases_without_matching_evidence": sum(gold["status"] == "unverified" for gold in expected.values()),
    }


def apply_evidence_gate(proposed, evidence):
    return {key: verdict if verdict == evidence[key] else EMPTY for key, verdict in proposed.items()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", type=Path, default=DEFAULT_BINARY)
    parser.add_argument("--model", default="gpt-6-luna")
    parser.add_argument("--output", type=Path, default=ROOT / "results.json")
    parser.add_argument(
        "--verify-only", action="store_true",
        help="Run the local ontology and evidence checks and print their results.",
    )
    args = parser.parse_args()
    binary = args.binary.resolve(strict=True)
    with binary.open("rb") as source:
        if hashlib.file_digest(source, "sha256").hexdigest() != BINARY_SHA256:
            raise SystemExit("Expected the Linux x86-64 Open Ontologies v2.1.0 release.")

    cases = json.loads((ROOT / "cases.json").read_text())
    expected = {case["id"]: case["expected"] for case in cases}
    random.Random(17).shuffle(cases)
    ontology = (ROOT / "ontology.ttl").read_text()
    query = (ROOT / "evidence.rq").read_text()
    graph = materialize(ontology, cases)
    started = time.perf_counter()
    receipts, validation = audit_graph(binary, graph, ontology, query)
    engine_wall_ms = round((time.perf_counter() - started) * 1000, 3)
    evidence_verdicts = {key: receipt_verdict(receipts.get(key, [])) for key in expected}
    if evidence_verdicts != expected:
        raise RuntimeError("The frozen graph query disagrees with the manually labeled fixtures.")
    bad_receipt = identifier("source", "s10")[1:-1]
    expected_violation = {"source": bad_receipt, "property": "urn:ontology-trial:observedArtifact", "constraint": "minCount"}
    if validation["shacl_conforms"] or validation["shacl_violations"] != [expected_violation]:
        raise RuntimeError("The malformed-receipt control did not produce the expected SHACL violation.")

    controls = {
        "wrong_citation": apply_evidence_gate(
            {"A14": {"status": "verified", "evidence_ids": ["s02"]}}, evidence_verdicts,
        )["A14"] == EMPTY,
        "unsupported_confirmation": apply_evidence_gate(
            {"D42": {"status": "verified", "evidence_ids": ["s05"]}}, evidence_verdicts,
        )["D42"] == EMPTY,
        "supported_confirmation": apply_evidence_gate(
            {"A14": expected["A14"]}, evidence_verdicts,
        )["A14"] == expected["A14"],
    }
    if not all(controls.values()):
        raise RuntimeError("The evidence gate failed a control.")

    checks = {
        "runtime": {"version": "2.1.0", "sha256": BINARY_SHA256},
        "graph_check": validation,
        "evidence_gate_controls": controls,
        "engine_wall_ms": engine_wall_ms,
    }
    if args.verify_only:
        print(json.dumps(checks, indent=2))
        return

    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        baseline_run = pool.submit(predict_with_codex, cases, args.model)
        grounded_run = pool.submit(predict_with_codex, cases, args.model, receipts)
        baseline, baseline_usage = baseline_run.result()
        grounded, grounded_usage = grounded_run.result()

    checked = apply_evidence_gate(grounded, evidence_verdicts)
    report = {
        "model": args.model, "reasoning_effort": "low",
        **checks,
        "model_usage": {"baseline": baseline_usage, "ontology": grounded_usage},
        "model_input": "Both arms received the same synthetic records. The ontology arm also received the skill and independently executed MCP query result.",
        "metrics": {
            "baseline": score(expected, baseline),
            "ontology": score(expected, grounded),
            "ontology_with_evidence_gate": score(expected, checked),
        },
        "cases": [
            {"id": key, "expected": expected[key], "baseline": baseline[key],
             "ontology": grounded[key], "ontology_with_evidence_gate": checked[key]}
            for key in expected
        ],
    }
    args.output.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report["metrics"], indent=2))


if __name__ == "__main__":
    main()
