#!/usr/bin/env python3
"""Evaluate an explicit requirements assurance policy, without granting approval.

This produces descriptive, reproducible assessment evidence. A successful CLI
exit means the assessment was generated/verified, NOT that claims were approved.
Use --require-satisfied for a separate, fail-closed quality gate.
"""

import argparse
import importlib.util
import json
from pathlib import Path
import sys


POLICY = 'assurance-policy.json'
ASSESSMENT = 'assurance-assessment.json'


def load_module(name, filename):
    spec = importlib.util.spec_from_file_location(name, Path(__file__).with_name(filename))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


trace = load_module('vigilia_assurance_trace', 'requirements-trace.py')


class PolicyError(ValueError):
    pass


def require(condition, message):
    if not condition:
        raise PolicyError(message)


def read_json_bytes(data, label):
    try:
        return json.loads(data)
    except (ValueError, UnicodeError) as error:
        raise PolicyError(f'invalid JSON in {label}: {error}') from error


def policy_definition(policy, catalog_ids):
    require(isinstance(policy, dict) and set(policy) ==
            {'schema_version', 'policy_id', 'execution', 'requirements'},
            'invalid assurance policy schema')
    require(type(policy['schema_version']) is int and policy['schema_version'] == 1,
            'unsupported assurance policy version')
    trace.requirement_id(policy['policy_id'])
    execution = policy['execution']
    require(isinstance(execution, dict) and set(execution) ==
            {'require_unfiltered', 'require_successful_run', 'require_clean_source'},
            'invalid execution requirements')
    require(all(type(value) is bool for value in execution.values()),
            'execution requirements must be boolean')
    entries = policy['requirements']
    require(isinstance(entries, list) and bool(entries),
            'policy must classify every catalog requirement')
    classified = {}
    for entry in entries:
        require(isinstance(entry, dict) and set(entry) ==
                {'id', 'mandatory', 'min_tests'}, 'invalid policy requirement entry')
        rid = trace.requirement_id(entry['id'])
        require(rid not in classified, f'duplicate policy requirement: {rid}')
        require(type(entry['mandatory']) is bool, f'mandatory must be boolean: {rid}')
        require(type(entry['min_tests']) is int and entry['min_tests'] >= 0,
                f'invalid minimum test count: {rid}')
        require(not entry['mandatory'] or entry['min_tests'] >= 1,
                f'mandatory requirement must demand at least one test: {rid}')
        classified[rid] = entry
    require(set(classified) == set(catalog_ids),
            f'policy/catalog mismatch: missing={sorted(set(catalog_ids) - set(classified))}, '
            f'extra={sorted(set(classified) - set(catalog_ids))}')
    require(any(entry['mandatory'] for entry in classified.values()),
            'policy must identify at least one mandatory requirement')
    return classified


def validate_trace(directory, catalog_bytes):
    snapshot = trace.raw(directory / trace.CATALOG)
    require(snapshot == catalog_bytes, 'catalog snapshot differs from report')
    expected = trace.build(directory, catalog_bytes)
    require(trace.raw(directory / trace.TRACE) == trace.canonical(expected),
            'requirements trace does not match the execution evidence')
    return expected


def evaluate(directory, policy_bytes, catalog_bytes):
    catalog = trace.read_catalog(read_json_bytes(catalog_bytes, 'catalog'))
    policy = read_json_bytes(policy_bytes, 'policy')
    requirements = policy_definition(policy, catalog)
    result = validate_trace(directory, catalog_bytes)
    checks = {}
    execution = policy['execution']
    selected = result['selection'].get('mode') == 'unfiltered'
    finished = (result['run_status'] == 'Finished' and
                result['run_exit_code'] == 0 and result['infrastructure_errors'] == 0)
    run = trace.json_file(directory / 'run.json')
    source = run.get('source') or {}
    clean = source.get('status') == 'recorded' and source.get('dirty') is False
    for name, actual in (('require_unfiltered', selected),
                         ('require_successful_run', finished),
                         ('require_clean_source', clean)):
        checks[name] = {'required': execution[name], 'satisfied': actual}

    assessment = []
    mandatory_ok = 0
    for item in result['requirements']:
        rid = item['id']
        rule = requirements[rid]
        count = len(item['tests'])
        # A trace's 'verified' outcome describes loaded test definitions;
        # policy-level execution constraints are assessed separately.
        satisfied = item['status'] == 'verified' and count >= rule['min_tests']
        reasons = []
        if item['status'] != 'verified':
            reasons.append(f"trace_status:{item['status']}")
        if count < rule['min_tests']:
            reasons.append('insufficient_mapped_tests')
        assessment.append({'id': rid, 'mandatory': rule['mandatory'],
                           'min_tests': rule['min_tests'], 'mapped_tests': count,
                           'trace_status': item['status'],
                           'satisfied': satisfied, 'reasons': reasons})
        if rule['mandatory'] and satisfied:
            mandatory_ok += 1
    mandatory_total = sum(r['mandatory'] for r in requirements.values())
    global_ok = all(not v['required'] or v['satisfied'] for v in checks.values())
    satisfied = mandatory_ok == mandatory_total and global_ok
    return {
        'schema_version': 1, 'policy_id': policy['policy_id'],
        'run_id': result['run_id'],
        'verdict': 'satisfied' if satisfied else 'not_satisfied',
        # No tool may infer an independently approved assurance claim here.
        'claim_approval': 'not_assessed',
        'inputs_sha256': {
            'policy': trace.sha(policy_bytes),
            'catalog': trace.sha(catalog_bytes),
            'requirements_trace': trace.sha(trace.raw(directory / trace.TRACE)),
            'run_json': trace.sha(trace.raw(directory / 'run.json')),
        },
        'execution_checks': checks,
        'summary': {'mandatory_total': mandatory_total,
                    'mandatory_satisfied': mandatory_ok,
                    'optional_total': len(requirements) - mandatory_total},
        'requirements': assessment,
    }


def generate(directory, policy_path, catalog_path):
    require(policy_path is not None and catalog_path is not None,
            'generate requires --policy and --catalog')
    require(not (directory / POLICY).exists() and not (directory / ASSESSMENT).exists(),
            'assurance evidence already exists')
    policy_bytes = trace.raw(policy_path)
    catalog_bytes = trace.raw(catalog_path)
    result = evaluate(directory, policy_bytes, catalog_bytes)
    # Store immutable input bytes inside the soon-to-be sealed report.
    trace.atomic_new(directory / POLICY, policy_bytes)
    trace.atomic_new(directory / ASSESSMENT, trace.canonical(result))
    return result


def verify(directory, policy_path=None, catalog_path=None):
    policy_bytes = trace.raw(directory / POLICY)
    catalog_bytes = trace.raw(directory / trace.CATALOG)
    if policy_path is not None:
        require(trace.raw(policy_path) == policy_bytes,
                'trusted external policy differs from report snapshot')
    if catalog_path is not None:
        require(trace.raw(catalog_path) == catalog_bytes,
                'trusted external catalog differs from report snapshot')
    result = evaluate(directory, policy_bytes, catalog_bytes)
    require(trace.raw(directory / ASSESSMENT) == trace.canonical(result),
            'assurance assessment differs from inputs')
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('generate', 'verify'))
    parser.add_argument('report_directory', type=Path)
    parser.add_argument('--policy', type=Path, help='External policy baseline')
    parser.add_argument('--catalog', type=Path, help='External requirement catalog baseline')
    parser.add_argument('--require-satisfied', action='store_true',
                        help='Fail if mandatory claims or execution conditions are unsatisfied')
    args = parser.parse_args(argv)
    try:
        directory = args.report_directory
        require(directory.is_dir() and not directory.is_symlink(), 'unsafe report directory')
        if args.action == 'generate':
            result = generate(directory, args.policy, args.catalog)
        else:
            result = verify(directory, args.policy, args.catalog)
        if args.require_satisfied:
            require(result['verdict'] == 'satisfied',
                    'mandatory requirements or execution conditions not satisfied')
        print(f"Assurance policy {args.action}: run={result['run_id']}, "
              f"mandatory={result['summary']['mandatory_satisfied']}/"
              f"{result['summary']['mandatory_total']}, verdict={result['verdict']} "
              '(NO CLAIM APPROVAL)')
        return 0
    except (PolicyError, trace.TraceError, OSError) as error:
        print(f'Assurance policy error: {error}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
