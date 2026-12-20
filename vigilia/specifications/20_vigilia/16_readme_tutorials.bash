#!/usr/bin/env bash
# Run only explicitly marked, local tutorial examples from the README.
# Neither installation commands nor external AI requests belong in this test.
set -euo pipefail

repo=$(cd -- "$(dirname -- "$0")/../../.." && pwd -P)
work=$(mktemp -d "${TMPDIR:-/tmp}/wv-readme.XXXXXX")
trap 'rc=$?; if (( rc == 0 )); then rm -rf -- "$work"; else printf "README tutorial evidence: %s\n" "$work" >&2; fi' EXIT

# Require the complete, ordered set: a missing marker must not turn this
# regression into a successful empty or partial tutorial execution.
processor="$repo/configured-workflows/document-workflows.py"
python3 "$processor" list "$repo/README.md" --tags tutorial --format json > "$work/blocks.json"
python3 - "$work/blocks.json" <<'PY_CHECK'
import json
import sys
from pathlib import Path

blocks = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
expected = ["workflow-setup", "workflow-artifact", "vigilia-setup",
            "vigilia-regression", "combined-recovery"]
if [block["id"] for block in blocks] != expected:
    raise SystemExit("README tutorial workflows are missing or out of order")
PY_CHECK
python3 "$processor" validate "$repo/README.md" --tags tutorial
python3 "$processor" extract "$repo/README.md" --tags tutorial > "$work/tutorial.bash"
bash -n "$work/tutorial.bash"

# Permit syntax-only validation on hosts without the installed engines.
if [[ ${1:-} == --extract-only ]]; then
    printf 'README tutorial blocks extracted and passed bash -n\n'
    exit 0
fi
if (( $# != 0 )); then
    echo "Usage: $0 [--extract-only]" >&2
    exit 2
fi

# CI has installed the checkout at the default prefix. Project launchers
# currently point to /usr/local/bin/workflow, so do not select a stale
# per-user installation. Never alter the real user's .bashrc or bin directory.
export HOME="$work/home" TMPDIR="$work/tmp"
mkdir -p "$HOME/.local/bin" "$TMPDIR"
export PATH="/usr/local/bin:$PATH" WORKFLOW_NO_COLOR=1
export NEUROSPACES_HARNESS_OPTION_EMAIL=0
export LC_ALL=C.UTF-8 TERM=dumb
[[ -x /usr/local/bin/workflow && -x /usr/local/bin/vigilia ]]
cd "$work"
# Source the extracted examples in one shell, just as a reader follows them.
# On failure, the trace and nested reports identify the failing tutorial step.
set -x
source "$work/tutorial.bash"
set +x

python3 - "$demo_root/workflow-demo" "$vigilia_demo" <<'PY'
import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

workflow_demo, vigilia_demo = map(Path, sys.argv[1:])
assert (workflow_demo / "greeting.txt").read_bytes() == b"hello from workflow"
assert (vigilia_demo / "greeting.txt").read_bytes() == b"unexpected greeting"
assert (workflow_demo / "vigilia/specifications/greeting.module.yml").read_bytes() == (
    vigilia_demo / "vigilia/specifications/greeting.module.yml").read_bytes()

for directory, expected in (
    (vigilia_demo / "report-pass", "passed"),
    (vigilia_demo / "report-fail", "failed"),
    (workflow_demo / "report-combined", "passed"),
):
    # Reject infrastructure errors, an empty selection or a failure caused by
    # something other than the single product assertion in the example.
    records = [json.loads(line) for line in (directory / "results.jsonl").read_text().splitlines()]
    assert len(records) == 1, (directory, records)
    record = records[0]
    assert record["kind"] == "test" and record["status"] == expected, (directory, record)
    assert record["description"] == "The greeting has the required content", record
    assert record["actual_exit_code"] == record["expected_exit_code"] == 0, record
    if expected == "failed":
        assert "does not exactly match the expected output" in record["error"], record
    metadata = json.loads((directory / "run.json").read_text())
    assert metadata["status"] == "Finished", metadata
    assert metadata["exit_code"] == (1 if expected == "failed" else 0), metadata
    assert (directory / "report.yml").stat().st_size > 0
    cases = ET.parse(directory / "junit.xml").findall(".//testcase")
    assert len(cases) == 1, (directory, cases)
    case = cases[0]
    assert (case.find("failure") is not None) == (expected == "failed"), directory
    assert case.find("error") is None and case.find("skipped") is None, directory
PY
printf 'README tutorials passed (including the expected regression failure)\n'
