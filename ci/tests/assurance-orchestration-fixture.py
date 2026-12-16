#!/usr/bin/env python3
"""Disposable, real ResultRecorder fixture for assurance orchestration tests.

Usage: python3 ci/tests/assurance-orchestration-fixture.py ROOT [--case MODE]
Creates ROOT/report, ROOT/catalog.json and ROOT/policy.json. Never creates
private keys or writes to repository-owned evidence directories.
"""

import argparse
import importlib.util
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
TRACE_TEST = Path(__file__).with_name('test-requirements-trace.py')


def create(work, case='success'):
    work.mkdir(parents=True, exist_ok=True)
    report = work / 'report'
    report.mkdir()  # never reuse existing evidence output
    catalog = work / 'catalog.json'
    policy = work / 'policy.json'
    catalog.write_text(json.dumps({
        'schema_version': 1,
        'requirements': [{'id': f'WV-REQ-{number:03}',
                          'statement': f'Disposable assurance requirement {number}'}
                         for number in (1, 2, 3)],
    }), encoding='utf-8')
    policy.write_text(json.dumps({
        'schema_version': 1,
        'policy_id': 'WV-POLICY-DISPOSABLE-001',
        'execution': {'require_unfiltered': True,
                      'require_successful_run': True,
                      'require_clean_source': False},
        'requirements': [
            {'id': f'WV-REQ-{number:03}', 'mandatory': number != 3, 'min_tests': 1}
            for number in (1, 2, 3)
        ],
    }), encoding='utf-8')
    spec = importlib.util.spec_from_file_location('orchestration_trace_fixture', TRACE_TEST)
    fixture = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fixture)
    first = 'failed' if case == 'failed' else 'passed'
    unselected = '1' if case == 'incomplete' else '0'
    result = subprocess.run(
        ['perl', f'-I{ROOT / "perl"}', '-e', fixture.FIXTURE,
         str(report), first, 'passed', unselected],
        cwd=ROOT, capture_output=True, text=True, check=False)
    if result.returncode:
        raise RuntimeError(f'ResultRecorder fixture failed: {result.stderr}')
    if case == 'filtered':
        metadata = report / 'run.json'
        data = json.loads(metadata.read_text(encoding='utf-8'))
        data['selection'] = {'mode': 'filtered', 'filters': ['tags']}
        metadata.write_text(json.dumps(data), encoding='utf-8')
    (report / 'assertion-output.txt').write_text('Disposably generated evidence\n',
                                                  encoding='utf-8')
    return report, catalog, policy


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    parser.add_argument('--case', choices=('success', 'failed', 'incomplete', 'filtered'),
                        default='success')
    args = parser.parse_args(argv)
    create(args.directory, args.case)
    return 0


if __name__ == '__main__':
    sys.exit(main())
