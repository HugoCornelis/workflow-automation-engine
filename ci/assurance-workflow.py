#!/usr/bin/env python3
"""Explicit, fail-closed orchestration for assurance preparation, signing, approval.

This orchestrates the independent evidence tools, without replacing their
validation or granting approval based on successful test execution. Private keys
are used only for explicitly requested sign/approve operations. In particular,
prepare *never* signs or approves a claim, and sign *never* approves one.

All operations reject pre-existing output rather than silently overwriting it.
A failed stage may leave partial, unsealed output for investigation; do not
retry in-place or delete evidence to conceal a failure. Start a fresh report.
"""

import argparse
from pathlib import Path
import stat
import subprocess
import sys


class OrchestrationError(ValueError):
    pass


def require(condition, explanation):
    if not condition:
        raise OrchestrationError(explanation)


def real_directory(path, label):
    require(path.is_dir() and not path.is_symlink(),
            f'{label} must be an existing, non-symlink directory: {path}')
    return path.resolve()


def trusted_file(path, label, forbidden_directory=None):
    require(path.is_file() and not path.is_symlink(),
            f'{label} must be an existing, non-symlink file: {path}')
    resolved = path.resolve()
    if forbidden_directory is not None:
        require(not resolved.is_relative_to(forbidden_directory),
                f'{label} must be outside the sealed evidence report')
    return resolved


def private_key(path, report):
    checked = trusted_file(path, 'private signing key', report)
    require(stat.S_IMODE(checked.stat().st_mode) & 0o077 == 0,
            'private signing key must be owner-only')
    return checked


def run_tool(filename, action, *arguments):
    """Use argument vectors and stop immediately on failure; never use a shell."""
    command = [sys.executable, str(Path(__file__).with_name(filename)), action,
               *[str(arg) for arg in arguments]]
    print(f'Assurance stage: {filename} {action}', flush=True)
    result = subprocess.run(command, check=False)
    if result.returncode:
        raise OrchestrationError(
            f'{filename} {action} failed (exit {result.returncode}); '
            'existing evidence is preserved, do not overwrite or retry in-place')


def check_baselines(report, catalog, policy):
    return (trusted_file(catalog, 'trusted requirements catalog', report),
            trusted_file(policy, 'trusted assurance policy', report))


def verify_assessment(report, catalog, policy, *, require_satisfied=False):
    run_tool('requirements-trace.py', 'verify', report, '--catalog', catalog)
    options = ['--require-satisfied'] if require_satisfied else []
    run_tool('assurance-policy.py', 'verify', report, '--catalog', catalog,
             '--policy', policy, *options)


def prepare(args):
    report = real_directory(args.report_directory, 'report')
    catalog, policy = check_baselines(report, args.catalog, args.policy)
    # Reject partially prepared, signed or already sealed evidence BEFORE any
    # changes. The independent producers also refuse to overwrite their files.
    produced = ('requirements-catalog.json', 'requirements-trace.json',
                'assurance-policy.json', 'assurance-assessment.json',
                'evidence-manifest.json', 'evidence-manifest.sig',
                'evidence-signature.json')
    require(not any((report / name).exists() or (report / name).is_symlink()
                    for name in produced),
            'report already prepared or partially prepared; use a fresh report')
    run_tool('requirements-trace.py', 'generate', report, '--catalog', catalog)
    run_tool('requirements-trace.py', 'verify', report, '--catalog', catalog)
    run_tool('assurance-policy.py', 'generate', report,
             '--catalog', catalog, '--policy', policy)
    verify_assessment(report, catalog, policy,
                      require_satisfied=args.require_satisfied)
    run_tool('evidence.py', 'seal', report)
    run_tool('evidence.py', 'verify', report)
    print('Assurance preparation complete: policy evaluated; '
          'SHA-256 inventory verified (UNSIGNED; NO CLAIM APPROVAL)', flush=True)


def sign(args):
    report = real_directory(args.report_directory, 'report')
    catalog, policy = check_baselines(report, args.catalog, args.policy)
    signing_key = private_key(args.private_key, report)
    verification_key = trusted_file(args.public_key, 'signer public key', report)
    require(not any((report / name).exists() or (report / name).is_symlink()
                    for name in ('evidence-manifest.sig', 'evidence-signature.json')),
            'report already signed or partially signed')
    verify_assessment(report, catalog, policy,
                      require_satisfied=args.require_satisfied)
    run_tool('evidence.py', 'verify', report)
    run_tool('evidence.py', 'sign', report, '--private-key', signing_key,
             '--public-key', verification_key)
    run_tool('evidence.py', 'verify', report, '--public-key', verification_key,
             '--require-signature')
    print('Assurance evidence signed and verified (NO CLAIM APPROVAL)', flush=True)


def approve(args):
    require(args.confirm_approval,
            'approval requires explicit --confirm-approval by an authorized reviewer')
    report = real_directory(args.report_directory, 'report')
    output = real_directory(args.approval_directory, 'approval output')
    require(not output.is_relative_to(report) and output != report,
            'approval directory must be outside the sealed report')
    catalog, policy = check_baselines(report, args.trusted_catalog,
                                      args.trusted_policy)
    evidence_key = trusted_file(args.evidence_public_key, 'evidence public key', report)
    approver_public = trusted_file(args.approver_public_key, 'approver public key', report)
    approver_private = private_key(args.approver_private_key, report)
    require(not approver_private.is_relative_to(output),
            'approver private key must stay outside the approval archive')
    require(not any((output / name).exists() or (output / name).is_symlink()
                    for name in ('assurance-approval.json', 'assurance-approval.sig')),
            'approval already issued or partially issued; never overwrite')
    # The independent approval implementation performs its own fully pinned
    # re-validation, checks key separation and binds the signature to evidence.
    common = [report, output, '--trusted-policy', policy, '--trusted-catalog', catalog,
              '--evidence-public-key', evidence_key,
              '--approver-public-key', approver_public]
    run_tool('assurance-approval.py', 'issue', *common,
             '--approver-private-key', approver_private,
             '--approver-id', args.approver_id, '--scope', args.scope)
    run_tool('assurance-approval.py', 'verify', *common)
    print('Independent approval record issued and cryptographically verified; '
          'organizational authority remains an external governance decision',
          flush=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='operation', required=True)
    prepare_parser = sub.add_parser('prepare', help='Evaluate, seal and verify; never sign')
    prepare_parser.add_argument('report_directory', type=Path)
    prepare_parser.add_argument('--catalog', required=True, type=Path)
    prepare_parser.add_argument('--policy', required=True, type=Path)
    prepare_parser.add_argument('--require-satisfied', action='store_true',
                                help='Fail if mandatory assurance policy is not satisfied')

    sign_parser = sub.add_parser('sign', help='Verify then sign the sealed report')
    sign_parser.add_argument('report_directory', type=Path)
    sign_parser.add_argument('--catalog', required=True, type=Path)
    sign_parser.add_argument('--policy', required=True, type=Path)
    sign_parser.add_argument('--private-key', required=True, type=Path)
    sign_parser.add_argument('--public-key', required=True, type=Path)
    sign_parser.add_argument('--require-satisfied', action='store_true')

    approve_parser = sub.add_parser('approve', help='Issue a separately signed approval')
    approve_parser.add_argument('report_directory', type=Path)
    approve_parser.add_argument('approval_directory', type=Path)
    approve_parser.add_argument('--trusted-policy', required=True, type=Path)
    approve_parser.add_argument('--trusted-catalog', required=True, type=Path)
    approve_parser.add_argument('--evidence-public-key', required=True, type=Path)
    approve_parser.add_argument('--approver-private-key', required=True, type=Path)
    approve_parser.add_argument('--approver-public-key', required=True, type=Path)
    approve_parser.add_argument('--approver-id', required=True)
    approve_parser.add_argument('--scope', required=True)
    approve_parser.add_argument('--confirm-approval', action='store_true',
                                help='Explicitly authorize issuance (no CI automatic approval)')
    args = parser.parse_args(argv)
    try:
        {'prepare': prepare, 'sign': sign, 'approve': approve}[args.operation](args)
        return 0
    except (OrchestrationError, OSError) as error:
        print(f'Assurance {args.operation} failed: {error}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
