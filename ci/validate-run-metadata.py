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
import hashlib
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
            for name in ("result_recorder", "junit", "provenance"):
                _digest_identity(modules.get(name), f"executor module {name}")
            for name in ("docker_provenance", "docker_build"):
                if name in modules:
                    _digest_identity(modules[name], f"executor module {name}")



def validate_docker_provenance(metadata, require_complete=False):
    environment = metadata.get("environment")
    if environment is None:
        require(not require_complete, "missing Docker provenance")
        return
    require(isinstance(environment, dict), "environment must be an object")
    docker = environment.get("docker")
    if docker is None:
        require(not require_complete, "missing Docker provenance")
        return
    require(isinstance(docker, dict), "Docker provenance must be an object")
    resources = docker.get("resources")
    require(isinstance(resources, list), "Docker resources must be an array")
    if require_complete:
        require(bool(resources), "no Docker resources recorded")
    if resources and metadata.get("executor", {}).get("status") == "recorded":
        require("docker_provenance" in metadata["executor"]["modules"],
                "Docker observations require the loaded Docker provenance module identity")

    for number, item in enumerate(resources, 1):
        label = f"Docker resource {number}"
        status = _provenance_status(item, label)
        require(item.get("type") in ("container", "image_snapshot"),
                f"invalid {label} type")
        require(isinstance(item.get("harness_id"), str) and bool(item["harness_id"]),
                f"missing {label} harness identity")
        utc_timestamp(item.get("observed_at"), f"{label} observed_at")
        container = item.get("container")
        require(isinstance(container, dict) and isinstance(container.get("name"), str),
                f"invalid {label} container name")
        image = item.get("image")
        require(isinstance(image, dict) and isinstance(image.get("configured_name"), str),
                f"invalid {label} image name")
        if status == "unavailable":
            require(not require_complete, f"{label} provenance is unavailable")
            continue
        if item["type"] == "container":
            container_id = container.get("id")
            require(isinstance(container_id, str) and
                    re.fullmatch(r"[a-fA-F0-9]{64}", container_id),
                    f"invalid {label} container ID")
        image_id = image.get("id")
        require(isinstance(image_id, str) and
                re.fullmatch(r"sha256:[a-fA-F0-9]{64}", image_id),
                f"invalid {label} immutable image ID")
        digests = image.get("repository_digests")
        require(isinstance(digests, list), f"invalid {label} repository digests")
        for value in digests:
            require(isinstance(value, str) and
                    re.fullmatch(r"[^\s]+@sha256:[a-fA-F0-9]{64}", value),
                    f"invalid {label} repository digest")


def validate_docker_builds(metadata, directory):
    docker = (metadata.get("environment") or {}).get("docker") or {}
    builds = docker.get("builds", [])
    require(isinstance(builds, list), "Docker builds must be an array")
    if builds and metadata.get("executor", {}).get("status") == "recorded":
        require("docker_build" in metadata["executor"]["modules"],
                "Docker builds require the loaded Docker build module identity")
    originals = {}
    for number, build in enumerate(builds, 1):
        label = f"Docker build record {number}"
        require(isinstance(build, dict), f"{label} must be an object")
        build_id = build.get("build_id")
        require(type(build_id) is int and build_id > 0, f"invalid {label} ID")
        for field in ("reused", "ok", "pull"):
            require(type(build.get(field)) is int and build[field] in (0, 1),
                    f"invalid {label} {field}")
        for field in ("image", "dockerfile", "context", "harness_id", "module", "scope"):
            require(isinstance(build.get(field), str), f"invalid {label} {field}")
        require(build.get("cache") in ("normal", "no-cache")
                and build.get("recovery") in ("apt", "none"), f"invalid {label} policy")
        utc_timestamp(build.get("observed_at"), f"{label} observed_at")
        if "dockerfile_sha256" in build:
            require(isinstance(build["dockerfile_sha256"], str)
                    and re.fullmatch(r"[a-f0-9]{64}", build["dockerfile_sha256"]),
                    f"invalid {label} Dockerfile digest")
        if build["ok"]:
            require(isinstance(build.get("image_id"), str)
                    and re.fullmatch(r"sha256:[a-f0-9]{64}", build["image_id"]),
                    f"invalid {label} immutable image ID")
        else:
            require(isinstance(build.get("error"), str) and build["error"],
                    f"missing {label} error")
        attempts = build.get("attempts")
        require(isinstance(attempts, list) and len(attempts) <= 2,
                f"invalid {label} attempts")
        if build["reused"]:
            require(not attempts and build_id in originals,
                    f"{label} reuse must refer to an earlier build without new attempts")
            previous = originals[build_id]
            for field in ("ok", "image", "dockerfile", "context", "cache", "recovery",
                          "pull", "image_id", "dockerfile_sha256"):
                require(build.get(field) == previous.get(field),
                        f"inconsistent {label} reused {field}")
            continue
        require(build_id not in originals, f"duplicate {label} ID")
        originals[build_id] = build
        require(not build["ok"] or attempts, f"successful {label} without an attempt")
        for index, attempt in enumerate(attempts, 1):
            require(isinstance(attempt, dict) and attempt.get("number") == index,
                    f"invalid {label} attempt ordering")
            require(type(attempt.get("raw_status")) is int,
                    f"invalid {label} wait status")
            require(type(attempt.get("no_cache")) is int and attempt["no_cache"] in (0, 1)
                    and attempt.get("pull") == build["pull"], f"invalid {label} attempt policy")
            utc_timestamp(attempt.get("started_at"), f"{label} attempt started_at")
            log = attempt.get("log")
            require(isinstance(log, dict), f"missing {label} attempt log")
            expected = f"docker-builds/build-{build_id:06d}-attempt-{index:02d}.log"
            require(log.get("path") == expected, f"invalid {label} attempt log path")
            path = artifact_path(directory, expected)
            try:
                content = path.read_bytes()
            except OSError as error:
                raise MetadataError(f"cannot read {label} attempt log: {error}") from error
            require(log.get("size") == len(content)
                    and log.get("sha256") == hashlib.sha256(content).hexdigest(),
                    f"{label} attempt log digest/size mismatch")
        if len(attempts) == 2:
            require(build["cache"] == "normal" and build["recovery"] == "apt"
                    and attempts[0]["raw_status"] != 0 and not attempts[0]["no_cache"]
                    and attempts[0].get("recovery_reason") and attempts[1]["no_cache"],
                    f"invalid {label} retry transition")
        if attempts:
            require(attempts[0]["no_cache"] == int(build["cache"] == "no-cache"),
                    f"inconsistent {label} initial cache policy")
        if build["ok"]:
            require(attempts[-1]["raw_status"] == 0, f"successful {label} with failed attempt")



def validate(filename, require_docker=False, require_source_executor=False):
    metadata = read_json(filename)
    require(isinstance(metadata, dict), "run.json must contain a JSON object")
    require(type(metadata.get("schema_version")) is int
            and metadata["schema_version"] == 1,
            "unsupported run.json schema_version (expected 1)")
    require(metadata.get("producer") == {"name": "vigilia"},
            "invalid run.json producer")
    validate_source_and_executor(metadata)
    validate_docker_provenance(metadata, require_complete=require_docker)
    if require_source_executor:
        for name in ("source", "executor"):
            require(isinstance(metadata.get(name), dict) and
                    metadata[name].get("status") == "recorded",
                    f"{name} provenance is unavailable")
    if "selection" in metadata:
        selection = metadata["selection"]
        require(isinstance(selection, dict) and set(selection) == {"mode", "filters"},
                "invalid selection scope")
        require(selection.get("mode") in ("unknown", "filtered", "unfiltered"),
                "invalid selection mode")
        filters = selection.get("filters")
        require(isinstance(filters, list) and all(isinstance(item, str)
                and re.fullmatch(r"[a-z_]+", item) for item in filters),
                "invalid selection filters")
        require(selection["mode"] != "unfiltered" or not filters,
                "unfiltered selection has active filters")
        require(selection["mode"] != "filtered" or bool(filters),
                "filtered selection has no filters")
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
    validate_docker_builds(metadata, directory)
    for name in ("results_jsonl", "report_yml", "junit_xml", "requirements_index"):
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
    docker = (metadata.get("environment") or {}).get("docker") or {}
    require(exit_code != 0 or all(build["ok"] for build in docker.get("builds", [])),
            "exit_code 0 cannot describe a failed Docker build")
    return {"status": status, "exit_code": exit_code,
            "run_id": run_id, "journal_records": counts["journal_records"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_json", type=Path, help="Path to run.json")
    parser.add_argument("--require-source-executor", action="store_true",
                        help="Reject missing Git or executable/module provenance")
    parser.add_argument("--require-docker-provenance", action="store_true",
                        help="Require at least one Docker resource and no unavailable identities")
    args = parser.parse_args()
    try:
        result = validate(args.run_json,
                          require_docker=args.require_docker_provenance,
                          require_source_executor=args.require_source_executor)
    except MetadataError as error:
        print(f"Invalid run metadata {args.run_json}: {error}", file=sys.stderr)
        return 1
    print(f"Valid run metadata: {result}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
