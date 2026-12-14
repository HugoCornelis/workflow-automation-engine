#!/usr/bin/env python3
"""Validate vigilia run.json v1 against its append-only execution journal.

This validates record consistency, not source authenticity or completeness of
requirements coverage. In particular, a status of Running is never accepted as
finished evidence after abrupt termination.
"""

import argparse
from collections import Counter
from datetime import datetime, timezone
import json
import re
from pathlib import Path
import sys


class MetadataError(ValueError):
    pass


def require(condition, message):
    if not condition:
        raise MetadataError(message)


def read_json(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise MetadataError(f"cannot read {path}: {error}") from error


def utc_timestamp(value, field):
    require(isinstance(value, str) and value.endswith("Z"),
            f"{field} must be an RFC3339 UTC timestamp")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as error:
        raise MetadataError(f"invalid {field}: {error}") from error
    require(parsed.utcoffset() == timezone.utc.utcoffset(parsed),
            f"{field} is not UTC")
    return parsed


def artifact_path(directory, value):
    require(isinstance(value, str) and value not in ("", ".", ".."),
            "artifact must have a relative filename")
    path = Path(value)
    require(not path.is_absolute() and not any(p == ".." for p in path.parts),
            "artifact path must remain inside the reporting directory")
    target = directory / path
    require(target.resolve().is_relative_to(directory.resolve()),
            "artifact symlink points outside reporting directory")
    require(target.is_file(), f"missing report artifact: {target}")
    return target



def _provenance_status(record, label):
    require(isinstance(record, dict), f"{label} must be an object")
    status = record.get("status")
    require(status in ("recorded", "unavailable"), f"invalid {label} status")
    if status == "unavailable":
        require(isinstance(record.get("reason"), str) and bool(record["reason"]),
                f"unavailable {label} needs a reason")
    return status


def _digest_identity(value, label):
    require(isinstance(value, dict), f"{label} must be an object")
    require(isinstance(value.get("path"), str) and value["path"].startswith("/"),
            f"{label} must name the resolved executable/module path")
    digest = value.get("sha256")
    require(isinstance(digest, str) and re.fullmatch(r"[a-f0-9]{64}", digest),
            f"invalid SHA-256 for {label}")


def validate_source_and_executor(metadata):
    if "source" in metadata:
        source = metadata["source"]
        if _provenance_status(source, "source") == "recorded":
            require(isinstance(source.get("repository"), str) and bool(source["repository"]),
                    "missing source repository")
            revision = source.get("revision")
            require(isinstance(revision, str) and re.fullmatch(r"[a-fA-F0-9]{40,64}", revision),
                    "invalid Git revision")
            require(source.get("branch") is None or
                    (isinstance(source["branch"], str) and bool(source["branch"])),
                    "invalid Git branch")
            for field in ("dirty", "tracked_dirty", "untracked"):
                require(type(source.get(field)) is bool, f"invalid source {field}")
            require(source["dirty"] == (source["tracked_dirty"] or source["untracked"]),
                    "inconsistent Git dirty state")
    if "executor" in metadata:
        executor = metadata["executor"]
        if _provenance_status(executor, "executor") == "recorded":
            _digest_identity(executor.get("script"), "executor script")
            modules = executor.get("modules")
            require(isinstance(modules, dict), "missing executor module identities")
            for name in ("result_recorder", "junit"):
                _digest_identity(modules.get(name), f"executor module {name}")


def validate(filename):
    metadata = read_json(filename)
    require(isinstance(metadata, dict), "run.json must contain a JSON object")
    require(type(metadata.get("schema_version")) is int
            and metadata["schema_version"] == 1,
            "unsupported run.json schema_version (expected 1)")
    require(metadata.get("producer") == {"name": "vigilia"},
            "invalid run.json producer")
    validate_source_and_executor(metadata)
    run_id = metadata.get("run_id")
    require(isinstance(run_id, str) and bool(run_id), "missing run_id")
    status = metadata.get("status")
    require(status in ("Finished", "Interrupted", "Died", "ReportingError"),
            f"run.json does not describe a finalized run: {status!r}")
    exit_code = metadata.get("exit_code")
    require(type(exit_code) is int and exit_code >= 0,
            "finalized run.json must contain a nonnegative integer exit_code")
    require(status == "Finished" or exit_code != 0,
            "non-finished run cannot have exit_code 0")
    started = utc_timestamp(metadata.get("started_at"), "started_at")
    finished = utc_timestamp(metadata.get("finished_at"), "finished_at")
    require(started <= finished, "run finished before it started")

    artifacts = metadata.get("artifacts")
    require(isinstance(artifacts, dict), "missing artifact references")
    require(artifacts.get("results_jsonl") == "results.jsonl",
            "unexpected journal artifact path")
    directory = filename.parent
    for name in ("results_jsonl", "report_yml", "junit_xml"):
        if name in artifacts:
            artifact_path(directory, artifacts[name])
    journal = artifact_path(directory, artifacts["results_jsonl"])

    counts = Counter({"journal_records": 0, "passed": 0, "failed": 0,
                      "skipped": 0, "error": 0, "infrastructure_errors": 0})
    try:
        with journal.open("r", encoding="utf-8") as source:
            for number, line in enumerate(source, 1):
                try:
                    record = json.loads(line)
                except json.JSONDecodeError as error:
                    raise MetadataError(f"malformed journal line {number}: {error}") from error
                require(isinstance(record, dict),
                        f"journal line {number} is not an object")
                require(record.get("run_id") == run_id,
                        f"journal line {number} belongs to another run")
                outcome = record.get("status")
                kind = record.get("kind")
                require(outcome in ("passed", "failed", "skipped", "error"),
                        f"invalid outcome on journal line {number}")
                require(kind in ("test", "infrastructure_error"),
                        f"invalid event kind on journal line {number}")
                require(kind != "infrastructure_error" or outcome == "error",
                        f"infrastructure event without error outcome on line {number}")
                counts["journal_records"] += 1
                counts[outcome] += 1
                if kind == "infrastructure_error":
                    counts["infrastructure_errors"] += 1
    except (OSError, UnicodeError) as error:
        raise MetadataError(f"cannot read journal: {error}") from error

    result_counts = metadata.get("result_counts")
    require(isinstance(result_counts, dict), "missing finalized result_counts")
    require(set(result_counts) == set(counts), "incorrect result_counts fields")
    for key, value in result_counts.items():
        require(type(value) is int and value >= 0, f"invalid count: {key}")
    require(result_counts == dict(counts),
            f"run.json counts disagree with journal: {result_counts} != {dict(counts)}")
    require(exit_code != 0 or (counts["failed"] == 0 and counts["error"] == 0),
            "exit_code 0 cannot describe failed or erroneous results")
    return {"status": status, "exit_code": exit_code,
            "run_id": run_id, "journal_records": counts["journal_records"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_json", type=Path, help="Path to run.json")
    args = parser.parse_args()
    try:
        result = validate(args.run_json)
    except MetadataError as error:
        print(f"Invalid run metadata {args.run_json}: {error}", file=sys.stderr)
        return 1
    print(f"Valid run metadata: {result}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
