#!/usr/bin/env python3
"""Generate and independently verify requirement-to-test traceability evidence.

The report is descriptive by default; --require-all-verified is the optional
fail-closed policy gate. Signing/sealing remains a separate operation.
"""

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import sys
import tempfile
import os

CATALOG = 'requirements-catalog.json'
INDEX = 'requirements-index.json'
TRACE = 'requirements-trace.json'
REQ = re.compile(r'[A-Z][A-Z0-9]*(?:[-._][A-Z0-9]+)+\Z')
OUTCOMES = {'passed', 'failed', 'skipped', 'error'}
STATUSES = ('verified', 'failed', 'error', 'not_executed', 'skipped',
            'unmapped', 'blocked')


class TraceError(ValueError):
    pass


def require(condition, message):
    if not condition:
        raise TraceError(message)


def raw(path):
    require(path.is_file() and not path.is_symlink(), f'missing or unsafe file: {path}')
    try:
        return path.read_bytes()
    except OSError as error:
        raise TraceError(f'cannot read {path}: {error}') from error


def sha(data):
    return hashlib.sha256(data).hexdigest()


def json_file(path):
    try:
        return json.loads(raw(path))
    except (ValueError, UnicodeError) as error:
        raise TraceError(f'invalid JSON in {path}: {error}') from error


def canonical(value):
    return (json.dumps(value, sort_keys=True, ensure_ascii=False,
                       separators=(',', ':')) + '\n').encode('utf-8')


def requirement_id(value):
    require(isinstance(value, str) and REQ.fullmatch(value) is not None,
            f'invalid requirement ID: {value!r}')
    return value


def read_catalog(catalog):
    require(isinstance(catalog, dict) and set(catalog) == {'schema_version', 'requirements'}
            and type(catalog['schema_version']) is int and catalog['schema_version'] == 1,
            'unsupported requirements catalog schema')
    entries = catalog['requirements']
    require(isinstance(entries, list) and bool(entries), 'catalog needs requirements')
    seen = set()
    for item in entries:
        require(isinstance(item, dict) and set(item) == {'id', 'statement'},
                'catalog requirement needs id and statement')
        rid = requirement_id(item['id'])
        require(rid not in seen, f'duplicate catalog requirement: {rid}')
        seen.add(rid)
        require(isinstance(item['statement'], str) and item['statement'].strip(),
                f'empty requirement statement: {rid}')
    return {entry['id']: entry['statement'] for entry in entries}


def read_index(index, run_id):
    require(isinstance(index, dict) and set(index) == {'schema_version', 'run_id', 'tests'}
            and type(index['schema_version']) is int and index['schema_version'] == 1,
            'unsupported requirements index schema')
    require(index['run_id'] == run_id, 'requirements index belongs to another run')
    require(isinstance(index['tests'], list), 'requirements index tests must be an array')
    mapping = {}
    for test in index['tests']:
        require(isinstance(test, dict) and set(test) == {'id', 'requirements'},
                'invalid requirements index test entry')
        tid = test['id']
        require(isinstance(tid, str) and tid and tid not in mapping,
                f'duplicate or invalid test identifier: {tid!r}')
        ids = test['requirements']
        require(isinstance(ids, list) and bool(ids), f'empty requirements link for {tid}')
        require(len(ids) == len(set(ids)) if all(isinstance(x, str) for x in ids) else False,
                f'duplicate requirements for {tid}')
        for rid in ids:
            requirement_id(rid)
        mapping[tid] = ids
    return mapping


def read_journal(data, run_id, index):
    outcomes = {}
    infra = 0
    try:
        lines = data.decode('utf-8').splitlines()
    except UnicodeError as error:
        raise TraceError(f'journal is not UTF-8: {error}') from error
    for number, line in enumerate(lines, 1):
        try:
            record = json.loads(line)
        except ValueError as error:
            raise TraceError(f'bad journal row {number}: {error}') from error
        require(isinstance(record, dict), f'journal row {number} is not an object')
        require(record.get('run_id') == run_id, f'journal row {number} has wrong run_id')
        rid, kind, status = record.get('id'), record.get('kind'), record.get('status')
        require(kind in ('test', 'infrastructure_error') and status in OUTCOMES,
                f'invalid journal event at row {number}')
        require(isinstance(rid, str) and rid not in outcomes,
                f'duplicate or invalid journal test ID: {rid!r}')
        outcomes[rid] = status
        if kind == 'infrastructure_error':
            require(status == 'error', f'invalid infrastructure status at row {number}')
            infra += 1
            require('requirements' not in record, 'infrastructure event claims requirements')
        else:
            expected = index.get(rid, [])
            actual = record.get('requirements', [])
            require(actual == expected,
                    f'journal/index requirement links disagree for {rid}')
    return outcomes, infra


def build(directory, catalog_bytes):
    import importlib.util
    validator_path = Path(__file__).with_name('validate-run-metadata.py')
    spec = importlib.util.spec_from_file_location('vigilia_metadata_validator', validator_path)
    validator = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(validator)
    try:
        validator.validate(directory / 'run.json')
    except validator.MetadataError as error:
        raise TraceError(f'invalid run metadata: {error}') from error
    run = json_file(directory / 'run.json')
    index = json_file(directory / INDEX)
    try:
        catalog_data = json.loads(catalog_bytes)
    except (ValueError, UnicodeError) as error:
        raise TraceError(f'invalid catalog: {error}') from error
    catalog = read_catalog(catalog_data)
    links = read_index(index, run['run_id'])
    unknown = {rid for ids in links.values() for rid in ids} - set(catalog)
    require(not unknown, f'unknown catalog requirement IDs: {sorted(unknown)}')
    journal_bytes = raw(directory / 'results.jsonl')
    outcomes, infra = read_journal(journal_bytes, run['run_id'], links)
    require(infra == run['result_counts']['infrastructure_errors'],
            'infrastructure error count differs from run metadata')
    entries = []
    for rid in sorted(catalog):
        tests = sorted(tid for tid, ids in links.items() if rid in ids)
        observed = [{'id': tid, 'status': outcomes.get(tid, 'not_executed')}
                    for tid in tests]
        statuses = {test['status'] for test in observed}
        if not observed:
            status = 'unmapped'
        elif 'error' in statuses:
            status = 'error'
        elif 'failed' in statuses:
            status = 'failed'
        elif 'not_executed' in statuses:
            status = 'not_executed'
        elif 'skipped' in statuses:
            status = 'skipped'
        elif run['status'] != 'Finished' or run['exit_code'] or infra:
            status = 'blocked'
        else:
            status = 'verified'
        entries.append({'id': rid, 'statement': catalog[rid], 'status': status,
                        'tests': observed})
    counts = Counter(entry['status'] for entry in entries)
    return {
        'schema_version': 1,
        'run_id': run['run_id'],
        'source_revision': run.get('source', {}).get('revision'),
        'selection': run.get('selection', {'mode': 'unknown', 'filters': []}),
        'run_status': run['status'],
        'run_exit_code': run['exit_code'],
        'infrastructure_errors': infra,
        'inputs_sha256': {
            'run_json': sha(raw(directory / 'run.json')),
            'results_jsonl': sha(journal_bytes),
            'requirements_index': sha(raw(directory / INDEX)),
            'requirements_catalog': sha(catalog_bytes),
        },
        'summary': {'total': len(entries), **{key: counts[key] for key in STATUSES}},
        'requirements': entries,
    }


def atomic_new(path, data):
    require(not path.exists() and not path.is_symlink(),
            f'report already exists: {path}; use a fresh reporting directory')
    fd, temporary = tempfile.mkstemp(prefix='.requirements-', dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as out:
            out.write(data)
            out.flush()
            os.fsync(out.fileno())
        # Do not silently overwrite evidence created by a concurrent process.
        require(not path.exists() and not path.is_symlink(), f'file exists: {path}')
        os.link(temporary, path)
    finally:
        os.unlink(temporary)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('generate', 'verify'))
    parser.add_argument('report_directory', type=Path)
    parser.add_argument('--catalog', type=Path,
                        help='Source catalog for generate, optionally assert same catalog for verify')
    parser.add_argument('--require-all-verified', action='store_true',
                        help='Fail if any requirement is not verified, or the run did not succeed')
    args = parser.parse_args(argv)
    try:
        directory = args.report_directory
        require(directory.is_dir() and not directory.is_symlink(),
                'report must be a real directory')
        if args.action == 'generate':
            require(args.catalog is not None, '--catalog is required for generate')
            require(not (directory / TRACE).exists() and not (directory / CATALOG).exists(),
                    'traceability evidence already exists')
            catalog_bytes = raw(args.catalog)
            result = build(directory, catalog_bytes)
            # A report is self-contained: the exact catalog bytes are copied
            # before sealing, so later verification need not fetch the source.
            atomic_new(directory / CATALOG, catalog_bytes)
            atomic_new(directory / TRACE, canonical(result))
        else:
            catalog_bytes = raw(directory / CATALOG)
            if args.catalog is not None:
                require(raw(args.catalog) == catalog_bytes,
                        'external requirement catalog differs from evidence snapshot')
            result = build(directory, catalog_bytes)
            require(raw(directory / TRACE) == canonical(result),
                    'requirement trace does not match run, catalog, index or journal')
        if args.require_all_verified:
            require(result['selection'].get('mode') == 'unfiltered',
                    'strict coverage requires an unfiltered test invocation')
            require(result['run_status'] == 'Finished' and result['run_exit_code'] == 0
                    and result['infrastructure_errors'] == 0
                    and result['summary']['verified'] == result['summary']['total'],
                    'not all requirements are independently verified')
        print(f"Requirement trace {args.action}: run={result['run_id']}, "
              f"verified={result['summary']['verified']}/{result['summary']['total']}")
        return 0
    except (TraceError, OSError) as error:
        print(f'Requirement trace error: {error}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
