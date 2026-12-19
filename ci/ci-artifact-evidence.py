#!/usr/bin/env python3
"""Seal, authenticate, and independently verify an entire ci-results artifact.

The outer inventory includes environment metadata, all collected CI stage logs,
Automake logs, reports, and per-module Docker diagnostics. Generate the seal
only AFTER final diagnostics and BEFORE upload. A detached Ed25519 signature is
optional and requires a separately trusted public key to verify authenticity.
"""

import argparse
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import platform
import re
import stat
import subprocess
import sys
import tempfile
import zipfile

_module_spec = importlib.util.spec_from_file_location(
    "vigilia_evidence", Path(__file__).with_name("evidence.py"))
ev = importlib.util.module_from_spec(_module_spec)
_module_spec.loader.exec_module(ev)

_execution_spec = importlib.util.spec_from_file_location(
    "vigilia_execution_metadata", Path(__file__).with_name("execution_metadata.py"))
execution = importlib.util.module_from_spec(_execution_spec)
_execution_spec.loader.exec_module(execution)

MANIFEST = "ci-evidence-manifest.json"
SIGNATURE = "ci-evidence-manifest.sig"
DESCRIPTOR = "ci-evidence-signature.json"
CONTEXT = "ci-artifact-context.json"
EXCLUDED = {MANIFEST, SIGNATURE, DESCRIPTOR}
KIND = "vigilia-ci-artifact"
MAX_UNCOMPRESSED_BYTES = 2 * 1024 * 1024 * 1024


def require(condition, message):
    ev.require(condition, message)


def git_revision():
    try:
        result = subprocess.run(["git", "rev-parse", "HEAD"],
                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                check=False, timeout=5)
    except (OSError, subprocess.TimeoutExpired):
        return None
    revision = result.stdout.decode("ascii", "replace").strip()
    return revision if result.returncode == 0 and re.fullmatch(r"[0-9a-f]{40}", revision) else None


def context():
    """Use a fixed allowlist; never serialize a process environment or secrets."""
    provider = "github" if os.environ.get("GITHUB_ACTIONS") == "true" else (
        "gitlab" if os.environ.get("GITLAB_CI") == "true" else "local")
    revision = git_revision()
    advertised = (os.environ.get("GITHUB_SHA") if provider == "github" else
                  os.environ.get("CI_COMMIT_SHA") if provider == "gitlab" else None)
    if advertised:
        require(bool(re.fullmatch(r"[0-9a-f]{40}", advertised)),
                "invalid CI source revision")
        if revision is not None:
            require(revision == advertised, "CI source revision differs from checkout")
        revision = advertised
    return {
        "schema_version": 1,
        "captured_at": datetime.now(timezone.utc).isoformat(),
        "phase": "after-diagnostics-before-upload",
        "source_revision": revision,
        "provider": provider,
        "job": {
            "id": os.environ.get("GITHUB_JOB") if provider == "github" else (
                os.environ.get("CI_JOB_ID") if provider == "gitlab" else None),
            "pipeline_id": os.environ.get("GITHUB_RUN_ID") if provider == "github" else (
                os.environ.get("CI_PIPELINE_ID") if provider == "gitlab" else None),
            "attempt": os.environ.get("GITHUB_RUN_ATTEMPT") if provider == "github" else None,
        },
        "platform": {"system": platform.system(), "machine": platform.machine(),
                     "release": platform.release(), "python": platform.python_version()},
    }


def validate_context(data):
    require(isinstance(data, dict) and set(data) == {
        "schema_version", "captured_at", "phase", "source_revision", "provider", "job", "platform"},
        "invalid CI context structure")
    require(type(data["schema_version"]) is int and data["schema_version"] == 1,
            "unsupported CI context schema")
    require(data["phase"] == "after-diagnostics-before-upload", "invalid CI seal phase")
    require(data["provider"] in ("github", "gitlab", "local"), "unknown CI provider")
    revision = data["source_revision"]
    require(revision is None or (isinstance(revision, str) and
            re.fullmatch(r"[0-9a-f]{40}", revision)), "invalid CI source revision")
    require(isinstance(data["job"], dict) and set(data["job"]) == {
        "id", "pipeline_id", "attempt"}, "invalid CI job metadata")
    require(all(value is None or isinstance(value, str) for value in data["job"].values()),
            "invalid CI job identifier")
    require(isinstance(data["platform"], dict) and set(data["platform"]) == {
        "system", "machine", "release", "python"}, "invalid CI platform metadata")
    require(all(isinstance(value, str) for value in data["platform"].values()),
            "invalid CI platform field")
    require(isinstance(data["captured_at"], str) and data["captured_at"],
            "missing CI capture timestamp")
    return data


def walk(directory):
    return ev.inventory(directory, excluded=EXCLUDED)


def entries(directory):
    return [{"path": name, "sha256": digest, "size": size}
            for name in walk(directory)
            for digest, size in [ev.sha256_file(directory / name)]]


def validate_manifest(manifest):
    require(isinstance(manifest, dict) and set(manifest) == {
        "schema_version", "kind", "algorithm", "files"},
        "invalid CI evidence manifest structure")
    require(type(manifest["schema_version"]) is int and manifest["schema_version"] == 1,
            "unsupported CI evidence manifest schema")
    require(manifest["kind"] == KIND and manifest["algorithm"] == "sha256",
            "unsupported CI evidence manifest kind/algorithm")
    files = manifest["files"]
    require(isinstance(files, list) and 1 <= len(files) <= ev.MAX_FILES,
            "invalid CI evidence file list")
    paths = []
    for item in files:
        require(isinstance(item, dict) and set(item) == {"path", "sha256", "size"},
                "invalid CI evidence file entry")
        ev.safe_relative(item["path"], excluded=EXCLUDED)
        require(isinstance(item["sha256"], str) and
                re.fullmatch(r"[0-9a-f]{64}", item["sha256"]),
                f"invalid SHA-256 digest for {item['path']}")
        require(type(item["size"]) is int and item["size"] >= 0,
                "invalid CI evidence file size")
        paths.append(item["path"])
    require(paths == sorted(set(paths)), "CI evidence paths must be sorted and unique")
    require(CONTEXT in paths, "CI evidence inventory lacks CI context")
    return {entry["path"]: entry for entry in files}


def verify_nested(directory):
    # A partial or interrupted CI run may have no report-level seal. Validate
    # each existing nested report seal, but never confuse missing evidence with
    # successful tests: the CI exit-code files remain in the outer inventory.
    for name in walk(directory):
        if name.endswith("/report/evidence-manifest.json"):
            ev.verify_integrity(directory / name.rsplit("/", 1)[0])


def verify_execution_records(directory, metadata):
    def read(name, limit):
        with (directory / name).open('rb') as stream:
            raw = stream.read(limit + 1)
        require(len(raw) <= limit, f"oversized execution evidence: {name}")
        return raw
    execution.verify_records(walk(directory), read,
                             revision=metadata['source_revision'], provider=metadata['provider'])


def seal(directory):
    require(not any((directory / name).exists() or (directory / name).is_symlink()
                    for name in EXCLUDED | {CONTEXT}),
            "CI evidence already sealed or context exists; use a fresh CI_RESULTS_DIR")
    # Inspect before writing the context, rejecting untracked symlinks/special files.
    walk(directory)
    metadata = context()
    verify_execution_records(directory, metadata)
    ev.atomic_write(directory / CONTEXT, ev.canonical_json(metadata))
    files = entries(directory)
    require([entry["path"] for entry in files] == walk(directory),
            "CI evidence inventory changed while sealing")
    for item in files:
        require(ev.sha256_file(directory / item["path"]) ==
                (item["sha256"], item["size"]),
                f"CI evidence changed while sealing: {item['path']}")
    verify_nested(directory)
    manifest = {"schema_version": 1, "kind": KIND, "algorithm": "sha256",
                "files": files}
    ev.atomic_write(directory / MANIFEST, ev.canonical_json(manifest))
    return len(files)


def verify(directory):
    require((directory / MANIFEST).is_file() and
            not (directory / MANIFEST).is_symlink(), "missing or unsafe CI evidence manifest")
    manifest = ev.read_json(directory / MANIFEST)
    indexed = validate_manifest(manifest)
    require(walk(directory) == list(indexed), "CI evidence inventory changed")
    for name, item in indexed.items():
        require(ev.sha256_file(directory / name) == (item["sha256"], item["size"]),
                f"CI evidence SHA-256/size mismatch: {name}")
    require((directory / MANIFEST).read_bytes() == ev.canonical_json(manifest),
            "CI evidence manifest must be canonically serialized")
    metadata = validate_context(ev.read_json(directory / CONTEXT))
    verify_execution_records(directory, metadata)
    verify_nested(directory)
    return len(indexed)


def descriptor_data(fingerprint):
    return {"schema_version": 1, "algorithm": "ed25519", "signed_file": MANIFEST,
            "signature_file": SIGNATURE, "public_key_spki_sha256": fingerprint}


def verify_signature_bytes(manifest_bytes, signature_bytes, descriptor_bytes, public_key):
    try:
        descriptor = json.loads(descriptor_bytes)
    except (ValueError, UnicodeDecodeError) as error:
        raise ev.EvidenceError(f"invalid CI signature descriptor: {error}") from error
    require(isinstance(descriptor, dict) and set(descriptor) == set(descriptor_data("")),
            "invalid CI signature descriptor")
    public = ev.public_spki(public_key)
    fingerprint = hashlib.sha256(public).hexdigest()
    require(descriptor == descriptor_data(fingerprint),
            "CI signature trust anchor/descriptor mismatch")
    require(descriptor_bytes == ev.canonical_json(descriptor),
            "CI signature descriptor is noncanonical")
    require(len(signature_bytes) == 64, "invalid CI Ed25519 signature length")
    with tempfile.TemporaryDirectory(prefix="vigilia-ci-signature-") as temp:
        manifest_path = Path(temp) / "manifest.json"
        signature_path = Path(temp) / "manifest.sig"
        manifest_path.write_bytes(manifest_bytes)
        signature_path.write_bytes(signature_bytes)
        ev.run_openssl("pkeyutl", "-verify", "-rawin", "-pubin", "-inkey",
                       public_key, "-sigfile", signature_path, "-in", manifest_path)
    return fingerprint


def sign(directory, private_key, public_key):
    verify(directory)
    require(not any((directory / name).exists() or (directory / name).is_symlink()
                    for name in (SIGNATURE, DESCRIPTOR)), "CI evidence already signed")
    private = ev.public_spki(private_key, private=True)
    trusted = ev.public_spki(public_key)
    require(private == trusted, "CI private/public signing keys do not match")
    signature = ev.run_openssl("pkeyutl", "-sign", "-rawin", "-inkey", private_key,
                               "-in", directory / MANIFEST)
    require(len(signature) == 64, "invalid CI Ed25519 signature length")
    fingerprint = hashlib.sha256(trusted).hexdigest()
    ev.atomic_write(directory / SIGNATURE, signature)
    ev.atomic_write(directory / DESCRIPTOR, ev.canonical_json(descriptor_data(fingerprint)))
    verify_signature_bytes((directory / MANIFEST).read_bytes(), signature,
                           (directory / DESCRIPTOR).read_bytes(), public_key)
    return fingerprint


def verify_directory_signature(directory, public_key):
    verify(directory)
    require((directory / SIGNATURE).is_file() and not (directory / SIGNATURE).is_symlink(),
            "missing CI detached signature")
    require((directory / DESCRIPTOR).is_file() and not (directory / DESCRIPTOR).is_symlink(),
            "missing CI signature descriptor")
    return verify_signature_bytes((directory / MANIFEST).read_bytes(),
                                  (directory / SIGNATURE).read_bytes(),
                                  (directory / DESCRIPTOR).read_bytes(), public_key)


def zip_members(archive):
    """Normalize GitHub (flat) and GitLab (ci-results/ prefix) archives."""
    infos = archive.infolist()
    require(0 < len(infos) <= ev.MAX_FILES, "invalid CI ZIP member count")
    names = [entry.filename for entry in infos if not entry.is_dir()]
    markers = [m for m in (MANIFEST, f"ci-results/{MANIFEST}") if m in names]
    require(len(markers) == 1, "CI ZIP must contain exactly one outer manifest")
    prefix = "ci-results/" if markers[0].startswith("ci-results/") else ""
    results = {}
    size_sum = 0
    for info in infos:
        raw = info.filename
        if raw == "ci-results/" and prefix:
            continue
        require(raw.startswith(prefix), f"file outside sealed CI artifact: {raw!r}")
        relative = raw[len(prefix):]
        if info.is_dir():
            ev.safe_relative(relative.rstrip("/"), excluded=set())
            continue
        ev.safe_relative(relative, excluded=set())
        require(relative not in results, f"duplicate ZIP member: {relative}")
        file_type = (info.external_attr >> 16) & 0o170000
        require(file_type in (0, stat.S_IFREG), f"nonregular file in CI ZIP: {relative}")
        require(not info.flag_bits & 1, "encrypted CI ZIP member not supported")
        size_sum += info.file_size
        require(size_sum <= MAX_UNCOMPRESSED_BYTES, "CI ZIP uncompressed size too large")
        results[relative] = info
    return prefix, results


def verify_zip(path, public_key=None, require_signature=False):
    try:
        with zipfile.ZipFile(path) as archive:
            prefix, members = zip_members(archive)
            require(members[MANIFEST].file_size <= 16 * 1024 * 1024,
                    "CI ZIP manifest too large")
            manifest_bytes = archive.read(members[MANIFEST])
            manifest = json.loads(manifest_bytes)
            indexed = validate_manifest(manifest)
            require(manifest_bytes == ev.canonical_json(manifest),
                    "noncanonical CI evidence manifest in ZIP")
            expected = set(indexed) | {MANIFEST}
            signed = SIGNATURE in members or DESCRIPTOR in members
            if signed:
                require(SIGNATURE in members and DESCRIPTOR in members,
                        "incomplete CI signature envelope")
                expected.update((SIGNATURE, DESCRIPTOR))
            require(set(members) == expected,
                    f"CI ZIP inventory changed: missing={sorted(expected-set(members))}, "
                    f"added={sorted(set(members)-expected)}")
            for name, item in indexed.items():
                digest = hashlib.sha256()
                size = 0
                with archive.open(members[name]) as stream:
                    for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                        digest.update(chunk)
                        size += len(chunk)
                        require(size <= item["size"], f"CI ZIP size mismatch: {name}")
                require(size == item["size"] and digest.hexdigest() == item["sha256"],
                        f"CI ZIP SHA-256/size mismatch: {name}")
            require(members[CONTEXT].file_size <= 256 * 1024,
                    "CI ZIP context too large")
            metadata = validate_context(json.loads(archive.read(members[CONTEXT])))

            def read(name, limit):
                require(members[name].file_size <= limit, f"oversized execution evidence: {name}")
                return archive.read(members[name])

            execution.verify_records(indexed, read, revision=metadata['source_revision'],
                                     provider=metadata['provider'])
            if public_key:
                require(signed, "missing CI ZIP detached signature")
                require(members[SIGNATURE].file_size == 64 and
                        members[DESCRIPTOR].file_size <= 4096,
                        "invalid CI ZIP signature envelope sizes")
                verify_signature_bytes(manifest_bytes,
                                       archive.read(members[SIGNATURE]),
                                       archive.read(members[DESCRIPTOR]), public_key)
            elif require_signature:
                raise ev.EvidenceError("--require-signature needs a trusted --public-key")
            return len(indexed), signed
    except (OSError, ValueError, zipfile.BadZipFile, RuntimeError) as error:
        if isinstance(error, ev.EvidenceError):
            raise
        raise ev.EvidenceError(f"cannot verify CI ZIP: {error}") from error


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    for command in ("seal", "verify", "sign", "verify-zip"):
        p = sub.add_parser(command)
        p.add_argument("path", type=Path)
        if command == "sign":
            p.add_argument("--private-key", type=Path, required=True)
            p.add_argument("--public-key", type=Path, required=True)
        if command in ("verify", "verify-zip"):
            p.add_argument("--public-key", type=Path)
            p.add_argument("--require-signature", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.action == "verify-zip":
            n, signed = verify_zip(args.path, args.public_key, args.require_signature)
            authenticated = bool(args.public_key)
        else:
            directory = args.path.resolve()
            if args.action == "seal":
                n = seal(directory)
                print(f"Sealed complete CI artifact: {n} files in {directory}")
                return 0
            if args.action == "sign":
                fingerprint = sign(directory, args.private_key, args.public_key)
                print(f"Signed CI artifact with trusted public-key fingerprint {fingerprint}")
                return 0
            if args.require_signature and not args.public_key:
                raise ev.EvidenceError("--require-signature needs a trusted --public-key")
            n = verify(directory)
            signed = (directory / SIGNATURE).exists() or (directory / DESCRIPTOR).exists()
            if args.public_key:
                verify_directory_signature(directory, args.public_key)
            authenticated = bool(args.public_key)
        if authenticated:
            print(f"Verified {n} CI evidence files and trusted Ed25519 signature")
        elif signed:
            print(f"Verified {n} CI evidence files (SIGNATURE NOT VERIFIED; no trusted public key)")
        else:
            print(f"Verified {n} CI evidence files (UNSIGNED; integrity only)")
        return 0
    except (ev.EvidenceError, OSError, ValueError) as error:
        print(f"CI evidence {args.action} failed: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
