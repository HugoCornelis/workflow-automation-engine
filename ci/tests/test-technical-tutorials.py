#!/usr/bin/env python3
"""Verify the actual technical tutorial documents, not duplicated examples."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
PROCESSOR = ROOT / 'configured-workflows/document-workflows.py'
DOCS = ROOT / 'docs/tutorials'
GUIDES = {
    'basic-workflow': ('workflow.md', ['project', 'artifact', 'manual']),
    'basic-vigilia': ('vigilia.md', ['specification', 'pass', 'regression', 'manual-recover']),
    'basic-integrated': ('using-workflow-and-vigilia.md', ['process', 'product', 'recovery']),
}
TUTORIALS = {
    'knowledge-authoring': [
        'project-setup', 'workflow-preview', 'workflow-create', 'workflow-validate',
        'workflow-execute', 'specification-preview', 'specification-create',
        'specification-validate', 'verification-pass', 'verification-fail',
        'review-correction', 'verification-recover', 'evidence-publish',
    ],
    'workflow-extension-programming': ['project', 'python-plugin', 'completion', 'perl-and-shell'],
    'workflow-execution-and-composition': ['setup', 'inspection', 'packages', 'export-replay'],
    'spring-mass-export': ['scientific-replay', 'target-handover'],
    'vigilia-specification-development': ['product', 'verify'],
    'ai-assisted-engineering': ['reviewed-change'],
    'integrated-engineering-example': ['build', 'specification', 'regression', 'recovery'],
    'cpu-scheduling-verification': ['inspect', 'reference', 'verification', 'publication'],
    'signal-processing-verification': ['inspect', 'reference', 'verification', 'publication'],
    'statistical-verification': ['inspect', 'reference', 'verification', 'publication'],
}
TUTORIALS.update({name: ids for name, (_, ids) in GUIDES.items()})


def run(operation, path, *args, **kwargs):
    return subprocess.run([sys.executable, str(PROCESSOR), operation, str(path), *args],
                          cwd=ROOT, check=True, **kwargs)


def check(name, execute):
    path = (ROOT / 'docs/user-guide' / GUIDES[name][0] if name in GUIDES
            else DOCS / (name + '.md'))
    result = run('list', path, '--format', 'json', capture_output=True, text=True)
    blocks = json.loads(result.stdout)
    if [block['id'] for block in blocks] != TUTORIALS[name]:
        raise ValueError(f'{path}: missing, extra or reordered tutorial blocks')
    for block in blocks:
        if not {'tutorial', 'local', 'ci:smoke', 'ci:regression'} <= set(block['tags']):
            raise ValueError(f'{path}: incorrect tutorial tags on {block["id"]}')
    run('validate', path, '--tags', 'tutorial')
    if execute:
        # Prefer the same installed tools as the introductory README test.
        # The document processor supplies an isolated temporary HOME and cwd.
        env = dict(os.environ, PATH='/usr/local/bin:' + os.environ['PATH'],
                   WORKFLOW_NO_COLOR='1', TERM='dumb', LC_ALL='C.UTF-8',
                   NEUROSPACES_HARNESS_OPTION_EMAIL='0')
        run('execute', path, '--tags', 'tutorial', '--trusted', env=env, timeout=180)
    print(f'{name}: {"executed" if execute else "validated"}', flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--validate-only', action='store_true')
    parser.add_argument('--tutorial', choices=TUTORIALS)
    args = parser.parse_args()
    for name in ([args.tutorial] if args.tutorial else TUTORIALS):
        check(name, not args.validate_only)
    return 0


if __name__ == '__main__':
    sys.exit(main())
