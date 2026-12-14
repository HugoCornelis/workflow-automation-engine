#!/usr/bin/env python3
"""Seal, verify, and optionally sign a finalized vigilia evidence directory.

The manifest hashes the complete inventory of regular files. It excludes only
its own envelope (manifest, detached signature, signature descriptor), avoiding
self-referential hashes. A trusted Ed25519 public key must be supplied by the
verifier to establish authenticity. Private keys never enter the evidence.
"""

import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import subprocess
import sys
import tempfile

MANIFEST = "evidence-manifest.json"
SIGNATURE = "evidence-manifest.sig"
SIGNATURE_INFO = "evidence-signature.json"
EXCLUDED = {MANIFEST, SIGNATURE, SIGNATURE_INFO}
MAX_FILES = 100000
ED25519_SPKI_PREFIX = bytes.fromhex("302a300506032b6570032100")


class EvidenceError(ValueError):
    pass


def require(condition, message):
    if not condition:
        raise EvidenceError(message)


def canonical_json(data):
    return (json.dumps(data, sort_keys=True, ensure_ascii=False,
                       separators=(",", ":")) + "\n").encode("utf-8")


def read_json(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, ValueError) as error:
        raise EvidenceError(f"cannot read {path}: {error}") from error


def safe_relative(value):
    require(isinstance(value, str) and value and "\\" not in value and "\0" not in value,
            "invalid evidence path")
    relative = PurePosixPath(value)
    require(not relative.is_absolute() and value == relative.as_posix()
            and all(part not in ("", ".", "..") for part in value.split("/")),
            f"unsafe evidence path: {value!r}")
    require(value not in EXCLUDED, "envelope file cannot be included in inventory")
    return relative


def inventory(directory):
    """Walk without following symlinks or accepting devices/special files."""
    require(directory.is_dir() and not directory.is_symlink(),
            f"invalid evidence directory: {directory}")
    paths = []
    def walk(folder, prefix=""):
        with os.scandir(folder) as entries:
            for entry in entries:
                relative = f"{prefix}{entry.name}"
                mode = entry.stat(follow_symlinks=False).st_mode
                if stat.S_ISDIR(mode):
                    walk(Path(entry.path), relative + "/")
                elif stat.S_ISREG(mode):
                    # Only the three fixed top-level envelope entries are excluded.
                    if relative not in EXCLUDED:
                        safe_relative(relative)
                        paths.append(relative)
                        require(len(paths) <= MAX_FILES, "evidence file limit exceeded")
                else:
                    raise EvidenceError(f"symlink or special file in evidence: {relative}")
    try:
        walk(directory)
    except OSError as error:
        raise EvidenceError(f"cannot inventory evidence: {error}") from error
    return sorted(paths)


def sha256_file(path):
    digest = hashlib.sha256()
    count = 0
    try:
        with path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
                count += len(chunk)
    except OSError as error:
        raise EvidenceError(f"cannot hash {path}: {error}") from error
    return digest.hexdigest(), count


def atomic_write(path, data, mode=0o644):
    temporary = None
    try:
        fd, temporary = tempfile.mkstemp(prefix=".evidence-", dir=path.parent)
        os.fchmod(fd, mode)
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    except OSError as error:
        raise EvidenceError(f"cannot write {path}: {error}") from error
    finally:
        if temporary and os.path.exists(temporary):
            os.unlink(temporary)


def check_run_metadata(directory):
    # Use the independent run-metadata validator, including the journal and
    # finalized lifecycle checks, instead of reimplementing its rules.
    module_file = Path(__file__).with_name("validate-run-metadata.py")
    spec = importlib.util.spec_from_file_location("vigilia_run_metadata_validator", module_file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    try:
        return module.validate(directory / "run.json")
    except module.MetadataError as error:
        raise EvidenceError(f"invalid run metadata: {error}") from error


def seal(directory):
    check_run_metadata(directory)
    require(not any((directory / name).exists() or (directory / name).is_symlink()
                    for name in EXCLUDED),
            "report already sealed or signed; use a new report directory")
    filenames = inventory(directory)
    require(all(name in filenames for name in ("run.json", "results.jsonl")),
            "report lacks required evidence")
    run = read_json(directory / "run.json")
    files = []
    for name in filenames:
        digest, size = sha256_file(directory / name)
        files.append({"path": name, "sha256": digest, "size": size})
    manifest = {"schema_version": 1, "algorithm": "sha256",
                "run_id": run["run_id"], "files": files}
    # Catch modifications during inventory/hash collection before committing.
    require(inventory(directory) == filenames, "evidence inventory changed while sealing")
    for entry in files:
        require(sha256_file(directory / entry["path"]) ==
                (entry["sha256"], entry["size"]),
                f"evidence changed while sealing: {entry['path']}")
    atomic_write(directory / MANIFEST, canonical_json(manifest))
    return len(files)


def verify_integrity(directory):
    require((directory / MANIFEST).is_file() and
            not (directory / MANIFEST).is_symlink(), "missing or unsafe evidence manifest")
    manifest = read_json(directory / MANIFEST)
    require(isinstance(manifest, dict) and set(manifest) ==
            {"schema_version", "algorithm", "run_id", "files"},
            "invalid evidence manifest structure")
    require(type(manifest["schema_version"]) is int and manifest["schema_version"] == 1,
            "unsupported evidence manifest schema")
    require(manifest["algorithm"] == "sha256", "unsupported hash algorithm")
    require(isinstance(manifest["run_id"], str) and manifest["run_id"],
            "invalid evidence run_id")
    entries = manifest["files"]
    require(isinstance(entries, list) and 0 < len(entries) <= MAX_FILES,
            "invalid evidence file list")
    expected_paths = []
    for item in entries:
        require(isinstance(item, dict) and set(item) == {"path", "sha256", "size"},
                "invalid evidence file entry")
        safe_relative(item["path"])
        require(isinstance(item["sha256"], str) and
                re.fullmatch(r"[0-9a-f]{64}", item["sha256"]),
                f"invalid digest for {item['path']}")
        require(type(item["size"]) is int and item["size"] >= 0,
                "invalid evidence file size")
        expected_paths.append(item["path"])
    require(expected_paths == sorted(set(expected_paths)),
            "evidence inventory must be sorted and contain no duplicates")
    actual = inventory(directory)
    require(actual == expected_paths,
            f"evidence inventory changed: missing={sorted(set(expected_paths)-set(actual))}, "
            f"added={sorted(set(actual)-set(expected_paths))}")
    for entry in entries:
        digest, size = sha256_file(directory / entry["path"])
        require((digest, size) == (entry["sha256"], entry["size"]),
                f"evidence digest/size mismatch: {entry['path']}")
    result = check_run_metadata(directory)
    require(result["run_id"] == manifest["run_id"],
            "evidence manifest and run.json have different run IDs")
    # Once signed, the original serialized manifest bytes matter. Require
    # canonical serialization even for integrity-only verification.
    require((directory / MANIFEST).read_bytes() == canonical_json(manifest),
            "evidence manifest is not canonically serialized")
    return len(entries)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    for name in ("seal", "verify"):
        command = sub.add_parser(name)
        command.add_argument("report_dir", type=Path)
    args = parser.parse_args()
    try:
        directory = args.report_dir.resolve()
        if args.action == "seal":
            count = seal(directory)
            print(f"Sealed {count} evidence files in {directory}")
        else:
            count = verify_integrity(directory)
            print(f"Verified SHA-256 inventory of {count} evidence files "
                  "(UNSIGNED; no authenticity established)")
        return 0
    except (EvidenceError, OSError) as error:
        print(f"Evidence {args.action} failed: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
