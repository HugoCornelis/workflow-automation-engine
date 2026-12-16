#!/usr/bin/env python3
"""Issue or independently verify a detached, manually authorized assurance approval.

An approval is NOT produced by vigilia or CI. It resides OUTSIDE the signed
report, is bound to the exact signed report and independently pinned policy,
and requires a distinct Ed25519 approver key supplied through a trust channel.
"""

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import stat
import sys
import tempfile
import os

from importlib.util import module_from_spec, spec_from_file_location


def load(name, filename):
    spec = spec_from_file_location(name, Path(__file__).with_name(filename))
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


policy = load('vigilia_assurance_policy', 'assurance-policy.py')
evidence = load('vigilia_assurance_evidence', 'evidence.py')
trace = policy.trace

APPROVAL = 'assurance-approval.json'
SIGNATURE = 'assurance-approval.sig'


class ApprovalError(ValueError):
    pass


def require(condition, message):
    if not condition:
        raise ApprovalError(message)


def read_file(path):
    require(path.is_file() and not path.is_symlink(), f'missing or unsafe file: {path}')
    try:
        return path.read_bytes()
    except OSError as error:
        raise ApprovalError(f'cannot read {path}: {error}') from error


def check_output(report, output):
    require(output.is_dir() and not output.is_symlink(),
            'approval output must be an existing real directory')
    require(report.is_dir() and not report.is_symlink(), 'unsafe evidence report directory')
    resolved_report = report.resolve()
    resolved_output = output.resolve()
    require(not resolved_output.is_relative_to(resolved_report),
            'approval output must be outside the sealed evidence report')
    require(resolved_output != resolved_report, 'approval output must be independent')


def fingerprint(key):
    return hashlib.sha256(evidence.public_spki(key)).hexdigest()


def bindings(report, policy_file, catalog_file, evidence_public_key):
    # The evidence and policy baselines MUST be independently trusted. A seal
    # without a trusted signature is not sufficient to issue an approval.
    signer = evidence.verify_signature(report, evidence_public_key)
    assessed = policy.verify(report, policy_file, catalog_file)
    require(assessed['verdict'] == 'satisfied',
            'assurance policy is not satisfied; refusing approval')
    return {
        'run_id': assessed['run_id'],
        'policy_id': assessed['policy_id'],
        'policy_sha256': trace.sha(read_file(report / policy.POLICY)),
        'catalog_sha256': trace.sha(read_file(report / trace.CATALOG)),
        'assessment_sha256': trace.sha(read_file(report / policy.ASSESSMENT)),
        'evidence_manifest_sha256': trace.sha(read_file(report / evidence.MANIFEST)),
        'evidence_signer_spki_sha256': signer,
    }


def signing_bytes(private_key, payload, output_dir):
    # OpenSSL signs bytes from a file for the one-shot Ed25519 pkeyutl API.
    fd, temporary = tempfile.mkstemp(prefix='.approval-input-', dir=output_dir)
    try:
        with os.fdopen(fd, 'wb') as handle:
            handle.write(payload)
        signature = evidence.run_openssl('pkeyutl', '-sign', '-rawin',
                                         '-inkey', private_key, '-in', temporary)
        require(len(signature) == 64, 'invalid Ed25519 approval signature length')
        return signature
    finally:
        os.unlink(temporary)


def issue(report, output, policy_file, catalog_file, evidence_public_key,
          approver_private_key, approver_public_key, approver_id, scope):
    check_output(report, output)
    require(not any((output / name).exists() or (output / name).is_symlink()
                    for name in (APPROVAL, SIGNATURE)),
            'approval record already exists; never overwrite')
    require(isinstance(approver_id, str) and
            re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._@+-]{2,127}', approver_id),
            'invalid approver identifier')
    require(isinstance(scope, str) and 5 <= len(scope.strip()) <= 1024,
            'approval scope must be a nonempty explicit statement')
    require(approver_private_key.is_file() and not approver_private_key.is_symlink(),
            'missing or unsafe approver private key')
    require(not approver_private_key.resolve().is_relative_to(report.resolve())
            and not approver_private_key.resolve().is_relative_to(output.resolve()),
            'approver private key must stay outside the report and approval archive')
    require(stat.S_IMODE(approver_private_key.stat().st_mode) & 0o077 == 0,
            'approver private key must not be accessible to group or others')
    expected_pub = evidence.public_spki(approver_public_key)
    actual_pub = evidence.public_spki(approver_private_key, private=True)
    require(actual_pub == expected_pub, 'approver private/public key mismatch')
    approver_fingerprint = hashlib.sha256(expected_pub).hexdigest()
    ids = bindings(report, policy_file, catalog_file, evidence_public_key)
    require(approver_fingerprint != ids['evidence_signer_spki_sha256'],
            'approver must not reuse evidence-signing key')
    doc = {
        'schema_version': 1,
        'decision': 'approved',
        'approved_by': approver_id,
        'scope': scope.strip(),
        'approved_at': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
        'approver_public_key_spki_sha256': approver_fingerprint,
        'bindings': ids,
    }
    bytes_ = trace.canonical(doc)
    sig = signing_bytes(approver_private_key, bytes_, output)
    trace.atomic_new(output / APPROVAL, bytes_)
    trace.atomic_new(output / SIGNATURE, sig)
    return doc


def verify(report, output, policy_file, catalog_file, evidence_public_key,
           approver_public_key):
    check_output(report, output)
    approval_bytes = read_file(output / APPROVAL)
    signature = read_file(output / SIGNATURE)
    require(len(signature) == 64, 'invalid Ed25519 approval signature size')
    doc = policy.read_json_bytes(approval_bytes, APPROVAL)
    require(isinstance(doc, dict) and set(doc) == {
        'schema_version', 'decision', 'approved_by', 'scope', 'approved_at',
        'approver_public_key_spki_sha256', 'bindings'},
        'invalid approval document structure')
    require(type(doc['schema_version']) is int and doc['schema_version'] == 1,
            'unsupported approval version')
    require(doc['decision'] == 'approved', 'unsupported approval decision')
    require(isinstance(doc['approved_by'], str) and bool(doc['approved_by']) and
            isinstance(doc['scope'], str) and bool(doc['scope']),
            'missing approval authority or scope')
    require(isinstance(doc['approved_at'], str) and
            re.fullmatch(r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ', doc['approved_at']),
            'invalid approval date')
    require(approval_bytes == trace.canonical(doc), 'approval document must be canonical JSON')
    fp = fingerprint(approver_public_key)
    require(doc['approver_public_key_spki_sha256'] == fp,
            'approval public-key fingerprint disagrees with the trusted approver key')
    ids = bindings(report, policy_file, catalog_file, evidence_public_key)
    require(doc['bindings'] == ids, 'approval references different evidence/policy/run')
    require(fp != ids['evidence_signer_spki_sha256'],
            'approver must not reuse evidence-signing key')
    # Verify the exact signed bytes via an input file. No untrusted shell.
    fd, temporary = tempfile.mkstemp(prefix='.approval-verify-', dir=output)
    try:
        with os.fdopen(fd, 'wb') as handle:
            handle.write(approval_bytes)
        evidence.run_openssl('pkeyutl', '-verify', '-rawin', '-pubin',
                             '-inkey', approver_public_key,
                             '-sigfile', output / SIGNATURE, '-in', temporary)
    finally:
        os.unlink(temporary)
    return doc


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('issue', 'verify'))
    parser.add_argument('report_directory', type=Path)
    parser.add_argument('approval_directory', type=Path)
    parser.add_argument('--trusted-policy', type=Path, required=True)
    parser.add_argument('--trusted-catalog', type=Path, required=True)
    parser.add_argument('--evidence-public-key', type=Path, required=True)
    parser.add_argument('--approver-public-key', type=Path, required=True)
    parser.add_argument('--approver-private-key', type=Path)
    parser.add_argument('--approver-id')
    parser.add_argument('--scope')
    args = parser.parse_args(argv)
    try:
        if args.action == 'issue':
            require(args.approver_private_key is not None and args.approver_id is not None
                    and args.scope is not None,
                    'issue needs --approver-private-key, --approver-id and --scope')
            doc = issue(args.report_directory, args.approval_directory,
                        args.trusted_policy, args.trusted_catalog,
                        args.evidence_public_key, args.approver_private_key,
                        args.approver_public_key, args.approver_id, args.scope)
        else:
            require(args.approver_private_key is None and args.approver_id is None
                    and args.scope is None,
                    'verify must not accept private keys or self-declared approval fields')
            doc = verify(args.report_directory, args.approval_directory,
                         args.trusted_policy, args.trusted_catalog,
                         args.evidence_public_key, args.approver_public_key)
        print(f"Assurance approval {args.action}: run={doc['bindings']['run_id']}, "
              f"decision={doc['decision']}, approver={doc['approved_by']}")
        return 0
    except (ApprovalError, policy.PolicyError, trace.TraceError,
            evidence.EvidenceError, OSError) as error:
        print(f'Assurance approval failed: {error}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
