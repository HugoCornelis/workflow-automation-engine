#!/usr/bin/env python3
"""Inspect or build private sets of resolved workflow Bash artifacts."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import subprocess
import sys
import tempfile


MARKER = b'# Replay payload SHA-256: '
MANIFEST = b'# Export manifest: '


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def inspect_script(path):
    path = Path(path)
    require(path.is_file() and not path.is_symlink(), 'script must be a regular non-symlink file')
    return inspect_bytes(path.read_bytes())


def inspect_bytes(data):
    # The digest marker belongs to the wrapper, not to shell source. Reject
    # ambiguous markers rather than selecting one based on attacker content.
    require(data.startswith(b'#!/bin/bash\n# workflow resolved shell export, format 1\n'), 'unsupported shell export format')
    require(data.count(b'\n' + MARKER) == 1, 'missing or ambiguous replay payload marker')
    digest, payload = data.split(b'\n' + MARKER, 1)[1].split(b'\n', 1)
    require(digest == sha256(payload).encode('ascii'), 'replay payload digest mismatch')
    lines = payload.splitlines()
    manifests = [line[len(MANIFEST):] for line in lines if line.startswith(MANIFEST)]
    require(len(manifests) == 1, 'missing or ambiguous export manifest')
    manifest = json.loads(manifests[0])
    require(isinstance(manifest, dict) and manifest.get('schema_version') == 1, 'unsupported manifest schema')
    return {'script_sha256': sha256(data), 'payload_sha256': digest.decode('ascii'), 'manifest': manifest}


def write_json(path, value):
    with os.fdopen(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), 'w') as stream:
        json.dump(value, stream, sort_keys=True, indent=2)
        stream.write('\n')


def per_role(destination, roles, invocation):
    destination = Path(destination).absolute()
    require(not destination.exists() and not destination.is_symlink(), 'output directory must be new')
    require(destination.parent.is_dir(), 'output parent must exist')
    require(roles and len(set(roles)) == len(roles), 'roles must be distinct and nonempty')
    require(all(re.fullmatch(r'[A-Za-z0-9_][A-Za-z0-9_.@:-]*', role) and role != '0' for role in roles),
            'select explicit individual role names or positive role numbers')
    require(len(invocation) >= 3, 'provide a trusted workflow executable, target and operation')
    require(not any(a.startswith('--export-sh') or a.startswith('--export-role') for a in invocation[1:]),
            'do not supply shell export or role options in the invocation')
    # Output filenames are independent of role names. A trusted parent is
    # required; never place these artifacts in a shared writable directory.
    with tempfile.TemporaryDirectory(prefix='.workflow-export-', dir=destination.parent) as tmp:
        stage = Path(tmp) / 'artifacts'
        stage.mkdir(mode=0o700)
        entries = []
        for index, role in enumerate(roles, 1):
            filename = f'role-{index:03d}.sh'
            args = list(invocation)
            separator = args.index('--') if '--' in args else len(args)
            args[separator:separator] = [f'--export-sh={stage / filename}', f'--export-role={role}']
            subprocess.run(args, check=True, timeout=180, stdout=sys.stderr)
            inspected = inspect_script(stage / filename)
            require(inspected['manifest'].get('projection') == 'single-role local projection', 'unexpected role projection')
            require(inspected['manifest'].get('role_count') == 1, 'expected exactly one selected role')
            entries.append({'selector': role, 'filename': filename, **inspected})
        write_json(stage / 'index.json', {'schema_version': 1, 'artifacts': entries,
                                          'equivalence': 'not established; projections planned independently'})
        require(not destination.exists() and not destination.is_symlink(), 'output directory appeared during generation')
        stage.rename(destination)
    return destination / 'index.json'



# A binding records artifact identity next to a finalized run. It is not a
# claim that the run exercised that artifact; only independently specified
# assertions and reviewed requirements can establish that relationship.
BINDING_DIRECTORY = 'workflow-export'
SEAL_FILES = ('evidence-manifest.json', 'evidence-manifest.sig', 'evidence-signature.json')


def report_identity(report):
    report = Path(report)
    require(report.is_dir() and not report.is_symlink(), 'report must be a non-symlink directory')
    for name in ('run.json', 'results.jsonl'):
        require((report / name).is_file() and not (report / name).is_symlink(), 'missing or unsafe report artifact: ' + name)
    validator = Path(__file__).resolve().parents[1] / 'bin/vigilia-validate-run-metadata'
    result = runpy.run_path(str(validator))['validate'](report / 'run.json')
    require(result['status'] == 'Finished', 'report must describe a finished execution')
    require(result['journal_records'] > 0, 'report must contain assertion evidence')
    return {**result, 'run_sha256': sha256((report / 'run.json').read_bytes()),
            'journal_sha256': sha256((report / 'results.jsonl').read_bytes())}


def attach(report, script, expected_sha256):
    report, script = Path(report), Path(script)
    require(re.fullmatch(r'[0-9a-f]{64}', expected_sha256), 'an independently recorded full script SHA-256 is required')
    require(not any((report / n).exists() or (report / n).is_symlink() for n in SEAL_FILES),
            'report already sealed or signed; use fresh evidence')
    target = report / BINDING_DIRECTORY
    require(not target.exists() and not target.is_symlink(), 'artifact binding already exists')
    require(script.is_file() and not script.is_symlink(), 'script must be a regular non-symlink file')
    data = script.read_bytes()
    inspected = inspect_bytes(data)
    require(inspected['script_sha256'] == expected_sha256, 'full script digest does not match expected SHA-256')
    identity = report_identity(report)
    binding = {'schema_version': 1, 'artifact': 'procedure.sh', **inspected,
               'run': identity, 'claim': 'artifact retained with run; equivalence and approval not established'}
    with tempfile.TemporaryDirectory(prefix='.workflow-export-', dir=report) as tmp:
        stage = Path(tmp) / 'binding'
        stage.mkdir(mode=0o700)
        with os.fdopen(os.open(stage / 'procedure.sh', os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), 'wb') as stream:
            stream.write(data)
        write_json(stage / 'binding.json', binding)
        require(report_identity(report) == identity, 'report changed while attaching artifact')
        require(not any((report / n).exists() or (report / n).is_symlink() for n in SEAL_FILES),
                'report sealed during attachment')
        require(not target.exists() and not target.is_symlink(), 'artifact binding appeared during attachment')
        stage.rename(target)
    return target / 'binding.json'


def verify_binding(report, expected_sha256):
    report = Path(report)
    target = report / BINDING_DIRECTORY
    require(target.is_dir() and not target.is_symlink(), 'missing or unsafe artifact binding directory')
    record = target / 'binding.json'
    require(record.is_file() and not record.is_symlink(), 'missing or unsafe binding record')
    binding = json.loads(record.read_text())
    inspected = inspect_script(target / 'procedure.sh')
    require(inspected['script_sha256'] == expected_sha256, 'full script digest does not match expected SHA-256')
    expected = {'schema_version': 1, 'artifact': 'procedure.sh', **inspected,
                'run': report_identity(report), 'claim': 'artifact retained with run; equivalence and approval not established'}
    require(binding == expected, 'artifact binding does not match retained script and run')
    return binding

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='operation', required=True)
    inspect = sub.add_parser('inspect', help='verify the public payload digest and read prerequisites')
    inspect.add_argument('script', type=Path)
    roles = sub.add_parser('per-role', help='export an explicit set of independent role projections')
    roles.add_argument('--output-directory', required=True, type=Path)
    roles.add_argument('--role', required=True, action='append')
    roles.add_argument('invocation', nargs=argparse.REMAINDER)
    for name in ('attach', 'verify-binding'):
        binding = sub.add_parser(name, help='retain or verify a script identity alongside finalized evidence')
        binding.add_argument('report', type=Path)
        if name == 'attach':
            binding.add_argument('script', type=Path)
        binding.add_argument('--expected-sha256', required=True)
    args = parser.parse_args()
    try:
        if args.operation == 'inspect':
            print(json.dumps(inspect_script(args.script), sort_keys=True, indent=2))
        elif args.operation == 'per-role':
            invocation = args.invocation[1:] if args.invocation[:1] == ['--'] else args.invocation
            print(per_role(args.output_directory, args.role, invocation))
        elif args.operation == 'attach':
            print(attach(args.report, args.script, args.expected_sha256))
        elif args.operation == 'verify-binding':
            print(json.dumps(verify_binding(args.report, args.expected_sha256), sort_keys=True, indent=2))
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        print(f'workflow export artifacts: {error}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
