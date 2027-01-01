#!/usr/bin/env python3
"""Analyze locally verified Vigilia CI artifacts without contacting providers.

The native YAML report remains authoritative. This interface emits bounded JSON
summaries from the artifact bundles already downloaded with automation-workflow.
"""
import argparse
from collections import Counter, deque
from datetime import datetime
import importlib.util
import json
import os
from pathlib import Path, PurePosixPath
import re
import sys
import stat
import subprocess
import zipfile
import unicodedata

import yaml

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location('vigilia_artifacts', ROOT / 'ci/download-artifacts.py')
artifacts = importlib.util.module_from_spec(spec)
spec.loader.exec_module(artifacts)

execution_spec = importlib.util.spec_from_file_location('vigilia_execution_metadata', ROOT / 'ci/execution_metadata.py')
execution = importlib.util.module_from_spec(execution_spec)
execution_spec.loader.exec_module(execution)


def structured_diagnostics(bundle, run_path, revision, provider):
    prefix = run_path + '/'
    names = {n[len(prefix):] for n in bundle.namelist() if n.startswith(prefix) and '/' not in n[len(prefix):]}
    if execution.NAME not in names:
        return None

    def read(name, limit):
        info = bundle.getinfo(prefix + name)
        if info.file_size > limit:
            raise artifacts.ArtifactError(f'Oversized execution metadata member: {info.filename}')
        return bundle.read(info)

    try:
        data = execution.validate_evidence(execution.decode(read(execution.NAME, execution.MAX_BYTES)), names, read,
                                           revision=revision, provider=provider)
    except ValueError as exc:
        raise artifacts.ArtifactError(str(exc)) from exc
    stages = [stage | {'log_path': prefix + stage['log'] if stage['log'] in names else None}
              for stage in data['stages']]
    return {'run_path': run_path, 'exit_code': data['exit_code'], 'stages': stages,
            'stage_source': 'structured', 'execution_metadata': {k: v for k, v in data.items() if k != 'stages'},
            'stage_counts': dict(Counter(stage['status'] for stage in stages)),
            'incomplete_stages': [stage for stage in stages if stage['status'] not in ('passed', 'failed', 'skipped')]}


def run_diagnostics(bundle, run_path, revision=None, provider=None):
    """Recorded stage outcomes, separate from native assertion counters."""
    if run_path is None:
        return {'run_path': None, 'exit_code': None, 'stages': [], 'stage_source': 'unavailable', 'execution_metadata': None}
    structured = structured_diagnostics(bundle, run_path, revision, provider)
    if structured is not None:
        return structured
    prefix = run_path + '/'
    stages = []
    overall = None
    for info in sorted(bundle.infolist(), key=lambda entry: entry.filename):
        name = info.filename
        if not name.startswith(prefix):
            continue
        leaf = name[len(prefix):]
        if '/' in leaf or not (leaf == 'exit-code.txt' or leaf.endswith('.exit-code.txt')):
            continue
        if info.file_size > 32:
            raise artifacts.ArtifactError(f'Oversized stage exit code: {name}')
        value = bundle.read(info).strip()
        if not re.fullmatch(rb'[0-9]{1,3}', value) or int(value) > 255:
            raise artifacts.ArtifactError(f'Malformed stage exit code: {name}')
        code = int(value)
        if leaf == 'exit-code.txt':
            overall = code
            continue
        stage = leaf[:-len('.exit-code.txt')]
        log = prefix + stage + '.log'
        stages.append({'stage': stage, 'exit_code': code,
                       'log_path': log if log in bundle.namelist() else None})
    return {'run_path': run_path, 'exit_code': overall, 'stages': stages,
            'stage_source': 'legacy-exit-codes', 'execution_metadata': None}


def failed_stages(record):
    return [stage for stage in record['stages'] if stage['exit_code'] not in (None, 0)]


def stage_details(record):
    return {key: record.get(key) for key in ('stage_source', 'execution_metadata', 'stage_counts', 'incomplete_stages')}


def verified_manifest(directory, manifest_file, *, require_ci_seal=False, ci_public_key=None):
    directory = directory.resolve()
    if not manifest_file.resolve().is_relative_to(directory):
        raise artifacts.ArtifactError('Manifest outside artifact directory')
    # Refuse a manifest placed under another SHA before following its
    # artifact paths. The original archive integrity checks remain mandatory.
    with manifest_file.open(encoding='utf-8') as stream:
        header = json.load(stream)
    if header.get('revision') != manifest_file.parent.name:
        raise artifacts.ArtifactError('Manifest revision does not match its directory')
    return artifacts.artifact_verify(manifest_file, require_ci_seal=require_ci_seal,
                                     ci_public_key=ci_public_key)


def outcome_counts(report, diagnostic_count):
    """Normalize historical aggregate counters without guessing their split."""
    modern = 'non_success_count' in report
    total = report.get('non_success_count', report.get('error_count', diagnostic_count))
    failures = report.get('failure_count')
    errors = report.get('execution_error_count')

    def valid(value):
        return type(value) is int and value >= 0

    if not valid(total):
        raise artifacts.ArtifactError('Invalid native non-success count')
    if modern or 'failure_count' in report or 'execution_error_count' in report:
        if not (valid(failures) and valid(errors) and failures + errors == total):
            raise artifacts.ArtifactError('Inconsistent native failure and execution-error counters')
    if modern and 'error_count' in report:
        if not valid(report['error_count']) or report['error_count'] != total:
            raise artifacts.ArtifactError('Conflicting historical non-success counter')
    return {'non_success_count': total, 'failure_count': failures, 'execution_error_count': errors}


def read_selection(directory, manifest_file, *, manifest=None, include_sources=False):
    if manifest is None:
        manifest = verified_manifest(directory, manifest_file)
    records = []
    for item in manifest['artifacts']:
        archive = manifest_file.parent / item['file']
        start_index = len(records)
        with zipfile.ZipFile(archive) as bundle:
            # A negative probe is deliberately rejected; do not confuse its
            # expected failures with the selected test execution.
            members = [n for n in bundle.namelist() if 'negative-probe' not in n.split('/')]
            if any(n == execution.NAME or n.endswith('/' + execution.NAME) for n in members):
                # Legacy unsealed ZIPs did not all undergo the outer inventory
                # safety checks. A structured record must be unambiguous.
                log_inventory(bundle)
                if any(n == execution.NAME or (n.endswith('/' + execution.NAME) and
                       not n.rsplit('/', 2)[-2].startswith('run.')) for n in members):
                    raise artifacts.ArtifactError('CI execution record outside run directory')
            names = [n for n in members if n.endswith('/report/report.yml')]
            report_runs = {n[:-len('/report/report.yml')] for n in names}
            recorded_runs = {n.rsplit('/', 1)[0] for n in members
                             if n.endswith(('/environment.txt', '/exit-code.txt', '/' + execution.NAME))
                             and n.rsplit('/', 1)[0].split('/')[-1].startswith('run.')}
            missing_runs = sorted(recorded_runs - report_runs)
            if not names and not missing_runs:
                missing_runs = [None]  # failure before a run directory was created
            for run_path in missing_runs:
                records.append({'provider': item['provider'], 'profile': item['profile'],
                                'run_status': item['run_status'], 'job_status': item['job_status'],
                                'status': 'missing-report', 'diagnostics': [], 'non_success_count': None,
                                'failure_count': None, 'execution_error_count': None,
                                'executed': None, 'discovered': None, 'duration_seconds': None,
                                **run_diagnostics(bundle, run_path, manifest['revision'], item['provider'])})
            if len(names) > 1000:
                raise artifacts.ArtifactError('Too many report files in archive')
            for name in names:
                info = bundle.getinfo(name)
                if info.file_size > 32 * 1024 * 1024:
                    raise artifacts.ArtifactError('Native report exceeds size limit')
                report = yaml.safe_load(bundle.read(info))
                if not isinstance(report, dict):
                    raise artifacts.ArtifactError('Malformed native Vigilia report')
                global_report = report.get('global') or {}
                counters = global_report.get('test_counters') or {}
                errors = []
                for key, error in (report.get('errors') or {}).get('error_reports', {}).items():
                    errors.append({
                        'id': key,
                        'outcome': error.get('outcome'),
                        'module': error.get('module_name'),
                        'description': error.get('description'),
                        'error': error.get('error'),
                        'command': error.get('executed_command'),
                    })
                start = global_report.get('time_start')
                end = global_report.get('time_end')
                try:
                    if isinstance(start, str):
                        start = datetime.fromisoformat(start)
                    if isinstance(end, str):
                        end = datetime.fromisoformat(end)
                    duration = round((end - start).total_seconds(), 3)
                except (TypeError, ValueError):
                    duration = None
                per_module = report.get('timings') or {}
                module_timings = []
                for module, timings in per_module.items():
                    if not isinstance(timings, dict):
                        continue
                    times = [v for v in timings.values() if isinstance(v, (float, int))]
                    module_timings.append({'module': module, 'assertion_seconds': round(sum(times), 3),
                                           'timed_assertions': len(times)})
                records.append({
                    'provider': item['provider'], 'profile': item['profile'],
                    'run_status': item['run_status'], 'job_status': item['job_status'],
                    'status': global_report.get('status'),
                    **outcome_counts(global_report, len(errors)),
                    'diagnostics': errors,
                    'executed': (counters.get('executed_totals') or {}).get('command_test'),
                    'discovered': (counters.get('discovered_totals') or {}).get('command_test'),
                    'duration_seconds': duration,
                    'module_timings': sorted(module_timings,
                                            key=lambda x: x['assertion_seconds'], reverse=True),
                    'report_path': name,
                    **run_diagnostics(bundle, name[:-len('/report/report.yml')], manifest['revision'], item['provider']),
                })
        if include_sources:
            for record in records[start_index:]:
                record['archive_file'] = item['file']
    return {'revision': manifest['revision'], 'records': records}


def latest_manifest(directory):
    pointer = directory / 'latest.json'
    if not pointer.is_file():
        raise artifacts.ArtifactError(f'Missing latest artifact selection: {pointer}')
    latest = json.loads(pointer.read_text(encoding='utf-8'))
    sha = latest['revision']
    manifest = directory / latest['manifest']
    if not manifest.resolve().is_relative_to((directory / sha).resolve()):
        raise artifacts.ArtifactError('Unsafe latest manifest path')
    return explicit_manifest(directory, manifest)


def explicit_manifest(directory, argument):
    """Resolve a manifest without modifying the latest-selection pointer.

    Paths supplied relative to the current directory work directly (for
    example ci-artifacts/SHA/manifest.json). Alternatively SHA/manifest.json
    is resolved beneath --directory. Do not follow symlinks out of that root.
    """
    path = argument.expanduser()
    if not path.is_absolute():
        path = path if path.is_file() else directory / path
    path = path.resolve()
    if not path.is_relative_to(directory):
        raise artifacts.ArtifactError(f'Manifest outside artifact directory: {path}')
    if path.parent.parent != directory or not re.fullmatch(r'[0-9a-f]{40}', path.parent.name):
        raise artifacts.ArtifactError('Manifest must be inside a revision directory (<SHA>/manifest*.json)')
    if not path.is_file():
        raise artifacts.ArtifactError(f'Manifest not found: {path}')
    return path


def selections(directory, last, manifest=None):
    first = explicit_manifest(directory, manifest) if manifest else latest_manifest(directory)
    if last == 1:
        return [first]
    others = [p for p in directory.glob('*/manifest*.json') if p != first]
    # Metadata belongs to a previously downloaded revision, not the live API.
    others.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    distinct = {first.parent.name}
    chosen = [first]
    for path in others:
        if path.parent.name in distinct:
            continue
        distinct.add(path.parent.name)
        chosen.append(path)
        if len(chosen) >= last:
            break
    return chosen


# Log output is data, never executed or extracted. JSON escapes control characters.
MAX_EXCERPT_BYTES = 64 * 1024
MAX_LOG_EXCERPTS = 100


def selected_items(manifest, args):
    return [item for item in manifest['artifacts']
            if item['profile'] == args.profile and
            (not args.provider or item['provider'] in args.provider)]


def log_inventory(bundle):
    """Return primary logs, including bootstrap and harness logs, not probes."""
    names = set()
    logs = {}
    for info in bundle.infolist():
        name = info.filename
        path = PurePosixPath(name)
        if (name in names or path.is_absolute() or '..' in path.parts or
                '\\' in name or re.match(r'^[A-Za-z]:', name) or
                stat.S_ISLNK(info.external_attr >> 16)):
            raise artifacts.ArtifactError(f'Unsafe or duplicate ZIP member: {name}')
        names.add(name)
        if not info.is_dir() and name.endswith('.log') and 'negative-probe' not in path.parts:
            logs[name] = info
    return logs


def log_excerpt(bundle, info, tail, contains=None, context=0, *, matcher=None):
    """Search the whole member, keeping bounded, merged context windows.

    ``tail`` bounds all returned fragments, including context. Long lines
    are read in bounded fragments. The newest selected fragments are retained.
    A matcher is internal (never a user-supplied regular expression).
    """
    kept = deque()
    history = deque(maxlen=context)
    size = 0
    dropped = False
    matches = 0
    last_emitted = -1
    after = 0
    filtered = contains is not None or matcher is not None

    def retain(index, line):
        nonlocal size, dropped, last_emitted
        if index <= last_emitted:
            return
        last_emitted = index
        kept.append(line)
        size += len(line)
        while len(kept) > tail or size > MAX_EXCERPT_BYTES:
            size -= len(kept.popleft())
            dropped = True

    with bundle.open(info) as stream:
        if not filtered and info.file_size > MAX_EXCERPT_BYTES:
            stream.seek(info.file_size - MAX_EXCERPT_BYTES)
            dropped = True
        index = 0
        while True:
            line = stream.readline(MAX_EXCERPT_BYTES)
            if not line:
                break
            if not filtered:
                retain(index, line)
            else:
                decoded = line.decode('utf-8', 'replace')
                matched = matcher(decoded) if matcher is not None else contains in decoded
                if matched:
                    matches += 1
                    for prior, fragment in history:
                        retain(prior, fragment)
                    retain(index, line)
                    after = context
                elif after:
                    retain(index, line)
                    after -= 1
                history.append((index, line))
            index += 1
    result = {'text': b''.join(kept).decode('utf-8', 'replace'),
              'truncated': dropped, 'contains': contains,
              'matched_fragments': matches if filtered else None}
    if context:
        result['context'] = context
    return result


def log_record(item, name, info):
    return {'provider': item['provider'], 'profile': item['profile'],
            'archive_file': item['file'], 'log_path': name,
            'size_bytes': info.file_size}


def archived_logs(manifest_file, manifest, args):
    logs = []
    items = selected_items(manifest, args)
    if not items:
        raise artifacts.ArtifactError('No matching artifact in selected manifest')
    for item in items:
        with zipfile.ZipFile(manifest_file.parent / item['file']) as bundle:
            for name, info in sorted(log_inventory(bundle).items()):
                if args.log and args.log not in (name, PurePosixPath(name).name,
                                                 PurePosixPath(name).stem):
                    continue
                record = log_record(item, name, info)
                if args.log and not args.summary:
                    if len(logs) >= MAX_LOG_EXCERPTS:
                        raise artifacts.ArtifactError('Too many matching logs; narrow the selection')
                    record.update(log_excerpt(bundle, info, args.tail, args.contains, args.context or 0))
                logs.append(record)
    if args.log and not logs:
        raise artifacts.ArtifactError(f'No archived log matches {args.log!r}')
    return {'revision': manifest['revision'], 'logs': logs}



def record_failed(record):
    return bool(record['non_success_count'] or record['status'] != 'Finished' or
                failed_stages(record) or record['exit_code'] not in (None, 0) or
                (record.get('execution_metadata') is not None and not record['execution_metadata']['finalized']) or
                record['run_status'] != 'success' or
                record['job_status'] not in ('success', 'available'))


def native_failure_excerpt(bundle, info, record, args):
    """Use native report error IDs and messages to locate failure anchors.

    This is correlation with the harness diagnostic, not authentication of
    the text or a claim that adjacent lines caused the assertion failure.
    Older/unrecognizable logs fall back to explicitly unattributed matching.
    """
    if args.contains is not None:
        return log_excerpt(bundle, info, args.tail, args.contains, args.context or 0) | {
            'selection': 'explicit-literal'}
    anchors = {}
    for error in record['diagnostics']:
        if error['id'] is not None and error['error']:
            anchors[str(error['id'])] = tuple(
                f"*** {label} {error['id']}: {str(error['error']).splitlines()[0]}"
                for label in ('Error', 'Failure'))
    matched_ids = set()

    def matches(line):
        line = line.rstrip('\r\n')
        for identifier, candidates in anchors.items():
            if any(line == anchor or line.startswith(anchor + ' (') for anchor in candidates):
                matched_ids.add(identifier)
                return True
        return False

    if anchors:
        # Failure output can precede the assertion banner. Include nearby
        # command diagnostics without scanning generic expected-error tests.
        context = 10 if args.context is None else args.context
        result = log_excerpt(bundle, info, args.tail, context=context, matcher=matches)
        if matched_ids:
            return result | {'selection': 'native-assertion-anchors',
                             'matched_assertion_ids': sorted(matched_ids),
                             'unmatched_assertion_ids': sorted(set(anchors) - matched_ids)}
    result = log_excerpt(bundle, info, args.tail, context=args.context or 0,
                         matcher=lambda line: '*** Error' in line or '*** Failure' in line)
    if not result['text']:
        result = log_excerpt(bundle, info, args.tail)
    return result | {'selection': 'unattributed-harness-context',
                     'matched_assertion_ids': [], 'unmatched_assertion_ids': sorted(anchors)}


def deduplicate_harness_excerpts(logs):
    """Coalesce equal returned harness excerpts within one run only.

    This is not a claim that the complete archive members are equal. Keep
    alternate member paths and sizes so users can retrieve either original.
    Distinct diagnostics and empty/summary-only excerpts are never discarded.
    """
    retained = []
    prior = {}
    for entry in logs:
        if entry['reason'] != 'native-harness' or not entry.get('text'):
            retained.append(entry)
            continue
        key = json.dumps({k: v for k, v in entry.items() if k not in ('log_path', 'size_bytes')},
                         sort_keys=True)
        if key in prior:
            prior[key].setdefault('also_in', []).append({
                'log_path': entry['log_path'], 'size_bytes': entry['size_bytes']})
        else:
            prior[key] = entry
            retained.append(entry)
    return retained


def failure_log_records(manifest_file, manifest, records, args):
    """Associate stage failures with actual archive members, not guessed paths."""
    failures = []
    excerpt_count = 0
    for item in selected_items(manifest, args):
        with zipfile.ZipFile(manifest_file.parent / item['file']) as bundle:
            inventory = log_inventory(bundle)
            for record in records:
                if record['archive_file'] != item['file'] or not record_failed(record):
                    continue
                run = record['run_path']
                prefix = run + '/' if run else ''
                wanted = {}
                missing = []
                stages = failed_stages(record)
                for stage in stages:
                    name = stage['log_path']
                    if name is None or name not in inventory:
                        missing.append(stage['stage'])
                    else:
                        wanted[name] = ('failed-stage', args.contains)
                interrupted = [s for s in record.get('incomplete_stages', [])
                               if s['status'] in ('running', 'cancelled')]
                for stage in interrupted:
                    name = stage['log_path']
                    if name is None or name not in inventory:
                        missing.append(stage['stage'])
                    else:
                        wanted[name] = ('interrupted-stage-context', args.contains)
                if record['non_success_count'] or any(s['stage'] == 'make-check' for s in stages + interrupted):
                    for leaf in ('run_harness.sh.log', 'test-suite.log'):
                        name = prefix + leaf
                        if name in inventory:
                            # make-check.log often contains only Automake's summary.
                            # The assertion diagnostic may occur thousands of lines
                            # before the end of the actual harness log.
                            wanted.setdefault(name, ('native-harness', args.contains or '*** Error'))
                        else:
                            missing.append(leaf)
                if not wanted and not stages:
                    # No stage evidence: expose bootstrap or run-local logs as
                    # context, without claiming they identify the failed stage.
                    for name in sorted(inventory):
                        parent = str(PurePosixPath(name).parent)
                        if parent in ('.', 'ci-results') or (run and parent == run):
                            wanted[name] = ('unattributed-context', args.contains)
                logs = []
                for name, (reason, contains) in wanted.items():
                    if args.summary:
                        logs.append(log_record(item, name, inventory[name]) | {'reason': reason})
                        continue
                    if excerpt_count >= MAX_LOG_EXCERPTS:
                        raise artifacts.ArtifactError('Too many failure logs; narrow provider/profile selection')
                    excerpt_count += 1
                    info = inventory[name]
                    if reason == 'native-harness':
                        result = native_failure_excerpt(bundle, info, record, args)
                    else:
                        result = log_excerpt(bundle, info, args.tail, contains, args.context or 0)
                    logs.append(log_record(item, name, info) | {'reason': reason} | result)
                failures.append({k: record[k] for k in ('provider', 'profile', 'archive_file',
                                 'run_path', 'run_status', 'job_status', 'status', 'exit_code',
                                 'non_success_count', 'failure_count', 'execution_error_count', 'diagnostics')} | {'failed_stages': stages,
                                 'missing_logs': missing, 'logs': deduplicate_harness_excerpts(logs)} | stage_details(record))
    return failures



def selected_records(directory, manifest_file, manifest, args):
    selection = read_selection(directory, manifest_file, manifest=manifest, include_sources=True)
    return [r for r in selection['records'] if r['profile'] == args.profile and
            (not args.provider or r['provider'] in args.provider)]


def evidence_status(manifest_file, manifest, args):
    result = []
    for item in selected_items(manifest, args):
        with zipfile.ZipFile(manifest_file.parent / item['file']) as bundle:
            log_inventory(bundle)  # reject ambiguous/unsafe archive paths
            names = set(bundle.namelist())
        seal = bool({'ci-evidence-manifest.json', 'ci-results/ci-evidence-manifest.json'} & names)
        signature = bool({'ci-evidence-manifest.sig', 'ci-results/ci-evidence-manifest.sig'} & names)
        result.append({'provider': item['provider'], 'profile': item['profile'],
                       'archive_file': item['file'], 'run_id': item.get('run_id'),
                       'artifact_id': item.get('artifact_id'), 'run_status': item['run_status'],
                       'job_status': item['job_status'], 'archive_integrity': 'verified',
                       'embedded_revision_verified': item.get('embedded_revision_verified', True),
                       'outer_seal': 'verified' if seal else 'missing',
                       'signature': ('verified' if args.ci_public_key else
                                     'present-unverified' if signature else 'absent')})
    return result


def known_success(records, providers):
    return (set(r['provider'] for r in records) == set(providers) and
            all(not record_failed(r) and r['exit_code'] == 0 and
                r['non_success_count'] == 0 and r['executed'] is not None for r in records))


def first_parent_ancestors(revision):
    # Download order is not commit order. Only infer a historical baseline
    # from source history that is actually available in this checkout.
    if not re.fullmatch(r'[0-9a-f]{40}', revision):
        return []
    try:
        command = subprocess.run(['git', '-C', str(ROOT), 'rev-list', '--first-parent',
                                  '--max-count=1001', revision], capture_output=True,
                                 text=True, timeout=10, check=True)
    except (OSError, subprocess.SubprocessError):
        return []
    return command.stdout.splitlines()[1:]


def baseline_selection(directory, current, args, providers):
    if args.no_baseline:
        return None, [], 'disabled'
    explicit = args.baseline_manifest is not None
    if explicit:
        candidates = [explicit_manifest(directory, args.baseline_manifest)]
    else:
        ancestors = first_parent_ancestors(current['revision'])
        # At most 50 candidate manifests, most recent first-parent revision
        # first. Multiple downloads of a revision may cover different profiles.
        candidates = []
        for sha in ancestors:
            paths = sorted((directory / sha).glob('manifest*.json'),
                           key=lambda p: p.stat().st_mtime, reverse=True)
            candidates.extend(paths)
            if len(candidates) >= 50:
                break
        candidates = candidates[:50]
    rejected = []
    for path in candidates:
        try:
            path = explicit_manifest(directory, path)
            manifest = verified_manifest(directory, path, require_ci_seal=args.require_ci_seal,
                                         ci_public_key=args.ci_public_key)
            if manifest['revision'] == current['revision']:
                raise artifacts.ArtifactError('Baseline must be a different revision')
            records = selected_records(directory, path, manifest, args)
            if not known_success(records, providers):
                raise artifacts.ArtifactError('Baseline lacks successful complete reports for the requested providers/profile')
            return {'revision': manifest['revision'], 'manifest': str(path.relative_to(directory)),
                    'records': records}, rejected, 'explicit' if explicit else 'first-parent-ancestor'
        except (artifacts.ArtifactError, OSError, ValueError, zipfile.BadZipFile, yaml.YAMLError) as exc:
            if explicit:
                raise
            rejected.append({'manifest': str(path), 'reason': str(exc)})
    return None, rejected, 'no verified successful local ancestor found'


def seconds(ns):
    return round(ns / 1_000_000_000, 6) if ns is not None else None


def stage_timings(record, top=None):
    if record.get('execution_metadata') is None:
        return None
    timings = [{'stage': s['stage'], 'status': s['status'],
                'duration_seconds': seconds(s['duration_ns'])}
               for s in record['stages'] if s['duration_ns'] is not None]
    timings.sort(key=lambda row: (-row['duration_seconds'], row['stage']))
    return timings if top is None else timings[:top]


def stage_timing_totals(records):
    # Never substitute zero for an unknown timing, or mix legacy and structured
    # records into a total that appears complete.
    if not records or any(r.get('execution_metadata') is None for r in records):
        return None
    grouped = {}
    for r in records:
        for stage in r['stages']:
            grouped.setdefault(stage['stage'], []).append((stage, r['execution_metadata']))
    totals = {}
    for name, entries in sorted(grouped.items()):
        stages = [stage for stage, _ in entries]
        times = [s['duration_ns'] for s in stages if s['duration_ns'] is not None]
        selectors = sorted(json.dumps({'profile': metadata['profile'], 'selection': metadata['selection']},
                                      sort_keys=True) for stage, metadata in entries if stage['duration_ns'] is not None)
        totals[name] = {'observed_seconds': seconds(sum(times)) if times else None,
                        'timed_runs': len(times), 'runs': len(records),
                        'states': dict(Counter(s['status'] for s in stages)),
                        'timed_selections': [json.loads(selector) for selector in selectors]}
    return totals


def stage_timing_delta(current, baseline):
    if current is None or baseline is None:
        return None
    result = {}
    for name in sorted(set(current) & set(baseline)):
        now, before = current[name], baseline[name]
        # Compare only equal, fully timed coverage. Timing a subset of a
        # serial Docker suite is not equivalent to timing the whole suite.
        comparable = (now['timed_runs'] == now['runs'] == before['timed_runs'] == before['runs'] and
                      now.get('timed_selections') == before.get('timed_selections'))
        delta = round(now['observed_seconds'] - before['observed_seconds'], 6) if comparable else None
        result[name] = {'delta_seconds': delta, 'current': now, 'baseline': before,
                        'change_percent': round(100 * delta / before['observed_seconds'], 2)
                        if delta is not None and before['observed_seconds'] else None}
    return result


def harness_seconds(record):
    metadata = record.get('execution_metadata')
    return seconds(metadata['duration_ns']) if metadata is not None else None


def aggregate(records):
    def total(key):
        values = [r[key] for r in records]
        return round(sum(values), 3) if values and all(isinstance(v, (int, float)) for v in values) else None
    return {'runs': len(records), 'discovered': total('discovered'), 'executed': total('executed'),
            'non_success_count': total('non_success_count'), 'failure_count': total('failure_count'),
            'execution_error_count': total('execution_error_count'), 'report_duration_seconds': total('duration_seconds'),
            'failed_stages': sorted({s['stage'] for r in records for s in failed_stages(r)}),
            'stage_timings': stage_timing_totals(records)}


def diagnose(directory, manifest_file, manifest, records, args):
    providers = set(args.provider or ('github', 'gitlab'))
    available = {r['provider'] for r in records}
    baseline, rejected, method = baseline_selection(directory, manifest, args, providers)
    comparison = {}
    for provider in sorted(providers):
        now = aggregate([r for r in records if r['provider'] == provider])
        entry = {'current': now}
        if baseline:
            before = aggregate([r for r in baseline['records'] if r['provider'] == provider])
            entry['baseline'] = before
            entry['deltas'] = {key: round(now[key] - before[key], 3)
                               if now[key] is not None and before[key] is not None else None
                               for key in ('discovered', 'executed', 'non_success_count', 'failure_count', 'execution_error_count', 'report_duration_seconds')}
            entry['stage_timing_deltas'] = stage_timing_delta(now['stage_timings'], before['stage_timings'])
            duration = before['report_duration_seconds']
            delta = entry['deltas']['report_duration_seconds']
            entry['report_duration_change_percent'] = round(100 * delta / duration, 2) if duration and delta is not None else None
        comparison[provider] = entry
    failures = failure_log_records(manifest_file, manifest, records, args)
    return {'revision': manifest['revision'], 'manifest': str(manifest_file.relative_to(directory)),
            'profile': args.profile, 'missing_providers': sorted(providers - available),
            'assessment': ('incomplete-selection' if providers - available else
                           'passed' if known_success(records, providers) else 'failed-or-incomplete'),
            'artifacts': evidence_status(manifest_file, manifest, args),
            'records': [r | {'module_timings': r.get('module_timings', [])[:10]} for r in records],
            'failures': failures, 'comparison': comparison,
            'baseline': ({k: v for k, v in baseline.items() if k != 'records'} if baseline else None),
            'baseline_selection': method, 'rejected_baselines': rejected,
            'notes': ['Archive integrity and report availability do not establish completeness of testing or approval.',
                      'Native report elapsed time and monotonic shared harness stage timings are distinct; neither is provider job wall time.',
                      'Stage timing deltas require equal fully timed run and selection coverage; durations alone do not prove a performance regression.',
                      'Structured stage states are validated against sidecars. Legacy artifacts expose observed exit codes only; missing stages are not inferred as passed or blocked.']}


def text_value(value):
    """Display untrusted strings without allowing terminal control sequences."""
    if value is None:
        return 'unknown'
    return ''.join(ch if ch in '\n\t' or unicodedata.category(ch)[0] != 'C'
                   else ch.encode('unicode_escape').decode('ascii') for ch in str(value))


def render_text(command, answer, summary=False):
    lines = []

    def emit(*parts):
        lines.append(' '.join(text_value(part) for part in parts))

    def logs(entries):
        for entry in entries:
            emit(f"  {entry['provider']}/{entry['profile']}", entry['log_path'],
                 f"({entry['size_bytes']} bytes)", entry.get('reason', ''))
            for alternate in entry.get('also_in', []):
                emit('    Same excerpt in:', alternate['log_path'], f"({alternate['size_bytes']} bytes)")
            if not summary and 'text' in entry:
                if entry.get('truncated'):
                    emit('    [excerpt truncated]')
                if entry.get('selection'):
                    emit('    Selection:', entry['selection'])
                if 'matched_assertion_ids' in entry:
                    emit('    Assertion IDs matched in source:', ', '.join(entry['matched_assertion_ids']) or 'none',
                         '| unmatched:', ', '.join(entry['unmatched_assertion_ids']) or 'none')
                if entry.get('contains') is not None:
                    emit('    Filter:', entry['contains'], f"({entry['matched_fragments']} matching fragments)")
                emit(entry['text'].rstrip('\n') or '[no matching text]')

    emit('Revision:', answer['revision'])
    if command == 'logs':
        emit(f"Archived logs: {len(answer['logs'])}")
        logs(answer['logs'])
        return '\n'.join(lines) + '\n'
    if command == 'diagnose':
        emit('Assessment:', answer['assessment'], '| Profile:', answer['profile'])
        if answer['missing_providers']:
            emit('Missing providers:', ', '.join(answer['missing_providers']))
        for item in answer['artifacts']:
            emit(item['provider'], 'run:', item['run_id'], 'status:', item['run_status'],
                 '| archive:', item['archive_integrity'], '| seal:', item['outer_seal'],
                 '| signature:', item['signature'], '| embedded revision:', item['embedded_revision_verified'])
        emit('Baseline:', answer['baseline']['revision'] if answer['baseline'] else 'unavailable',
             f"({answer['baseline_selection']})")
        for provider, comparison in answer['comparison'].items():
            now = comparison['current']
            emit(provider, '| runs:', now['runs'], '| discovered:', now['discovered'],
                 '| executed:', now['executed'], '| non-success:', now['non_success_count'],
                 '| failures:', now['failure_count'], '| execution errors:', now['execution_error_count'],
                 '| report seconds:', now['report_duration_seconds'])
            if 'deltas' in comparison:
                emit('  Delta (current minus baseline):', ', '.join(f'{k}={text_value(v)}' for k, v in comparison['deltas'].items()))
        for record in answer['records']:
            counts = record.get('stage_counts')
            if counts is not None:
                emit(record['provider'], 'stage states:', ', '.join(f'{key}={value}' for key, value in sorted(counts.items())),
                     '| finalized:', record['execution_metadata']['finalized'], '| harness seconds:', harness_seconds(record))
            else:
                emit(record['provider'], 'stage metadata:', record['stage_source'])
        if not summary:
            for record in answer['records']:
                emit(record['provider'], 'run:', record['run_path'], 'status:', record['status'],
                     'exit:', record['exit_code'])
                for stage in record['stages']:
                    emit('  Stage:', stage['stage'], 'status:', stage.get('status', 'observed-exit-code'), 'exit:', stage['exit_code'],
                         'seconds:', seconds(stage.get('duration_ns')))
                for timing in record['module_timings']:
                    emit('  Timing:', timing['module'], timing['assertion_seconds'], 'assertion seconds')
            for provider, comparison in answer['comparison'].items():
                for stage, delta in (comparison.get('stage_timing_deltas') or {}).items():
                    emit('Stage delta:', provider, stage, 'seconds:', delta['delta_seconds'])
            for rejected in answer['rejected_baselines']:
                emit('Rejected baseline:', rejected['manifest'], rejected['reason'])
    emit(f"Failed/incomplete runs: {len(answer['failures'])}")
    for failure in answer['failures']:
        emit(f"{failure['provider']}/{failure['profile']}", 'run:', failure['run_path'],
             'status:', failure['status'], 'exit:', failure['exit_code'], 'non-success:', failure['non_success_count'],
             'failures:', failure['failure_count'], 'execution errors:', failure['execution_error_count'])
        for stage in failure['failed_stages']:
            emit('  Failed stage:', stage['stage'], 'exit:', stage['exit_code'])
        for stage in failure.get('incomplete_stages') or []:
            emit('  Incomplete stage:', stage['stage'], stage['status'], '|', stage['reason'])
        for error in failure['diagnostics']:
            emit('  Diagnostic:', error['id'], error['module'], error['description'], '|', error['error'])
        if failure['missing_logs']:
            emit('  Missing logs:', ', '.join(failure['missing_logs']))
        if not summary:
            logs(failure['logs'])
    for note in answer.get('notes', []):
        emit('Note:', note)
    return '\n'.join(lines) + '\n'


def emit_answer(command, answer, args, directory):
    if args.summary:
        # JSON remains structured. Omit only verbose detail, not evidence
        # status, failed assertions, failed stages or comparison results.
        for record in answer.get('records', []):
            record.pop('module_timings', None)
            record.pop('stages', None)
        for comparison in answer.get('comparison', {}).values():
            comparison['current'].pop('stage_timings', None)
            if 'baseline' in comparison:
                comparison['baseline'].pop('stage_timings', None)
            comparison.pop('stage_timing_deltas', None)
        answer['summary'] = True
    payload = (render_text(command, answer, args.summary) if args.format == 'text'
               else json.dumps(answer, indent=2, sort_keys=True) + '\n')
    if args.output is None:
        print(payload, end='')
        return
    # Do not overwrite an existing report or mutate downloaded evidence.
    output = args.output.expanduser()
    if output.resolve().is_relative_to(directory):
        raise artifacts.ArtifactError('Diagnostic output must be outside the artifact directory')
    with os.fdopen(os.open(output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), 'w', encoding='utf-8') as stream:
        stream.write(payload)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=('results', 'failures', 'compare', 'timings', 'logs', 'failure_logs', 'diagnose'))
    parser.add_argument('log_provider', nargs='?', choices=('github', 'gitlab'),
                        help='Optional positional provider for logs')
    parser.add_argument('log', nargs='?', help='Exact log name, stem or archive path for logs')
    parser.add_argument('--directory', type=Path, default=ROOT / 'ci-artifacts')
    parser.add_argument('--manifest', type=Path,
                        help='Use a previously downloaded selection; do not change latest.json')
    parser.add_argument('--profile', choices=artifacts.PROFILES, default='full')
    parser.add_argument('--provider', action='append', choices=('github', 'gitlab'))
    parser.add_argument('--last', type=int, default=1, help='Recent distinct revisions (timings only)')
    parser.add_argument('--top', type=int, default=10, help='Slowest modules and stages to show (timings only)')
    parser.add_argument('--tail', type=int, default=100, help='Maximum log fragments per excerpt (1..2000)')
    parser.add_argument('--context', type=int, help='Adjacent log fragments before and after a match (0..100)')
    parser.add_argument('--contains', help='Literal log text filter (requires log selection)')
    parser.add_argument('--require-ci-seal', action='store_true', help='Reject archives without an outer evidence seal')
    parser.add_argument('--ci-public-key', type=Path, help='Require CI signature verified with this trusted key')
    parser.add_argument('--format', choices=('json', 'text'), default='json', help='Diagnostic output format')
    parser.add_argument('--summary', action='store_true', help='Omit verbose log excerpts and stage/timing detail')
    parser.add_argument('--output', type=Path, help='Write to a new file outside the artifact directory')
    baseline = parser.add_mutually_exclusive_group()
    baseline.add_argument('--baseline-manifest', type=Path, help='Explicit verified successful comparison baseline')
    baseline.add_argument('--no-baseline', action='store_true', help='Do not search local history for a baseline')
    # Python 3.10's parse_args can reject optional positionals following
    # named options. Support both CLI argument orders (including adapter calls).
    args = parser.parse_intermixed_args(argv)
    if args.command not in ('logs', 'failure_logs', 'diagnose') and (args.format != 'json' or args.summary):
        parser.error('--format text and --summary are for logs, failure_logs and diagnose')
    if args.context is not None and (not 0 <= args.context <= 100 or args.summary or
                                    args.command not in ('logs', 'failure_logs', 'diagnose') or
                                    (args.command == 'logs' and args.contains is None)):
        parser.error('--context must be 0..100 and requires log matching outside summary mode')
    if args.summary and args.contains is not None:
        parser.error('--summary cannot be combined with --contains')
    if args.command != 'diagnose' and (args.baseline_manifest or args.no_baseline):
        parser.error('Baseline options are for diagnose')
    if not 1 <= args.tail <= 2000:
        parser.error('--tail must be 1..2000')
    if args.log_provider:
        if args.command != 'logs' or args.provider:
            parser.error('Positional provider is only for logs and cannot be combined with --provider')
        args.provider = [args.log_provider]
    if args.command not in ('logs', 'failure_logs', 'diagnose') and (args.tail != 100 or args.contains is not None
                                   or args.require_ci_seal or args.ci_public_key):
        parser.error('Log and evidence options are for logs, failure_logs and diagnose')
    if args.contains is not None and (not args.contains or (args.command == 'logs' and not args.log)):
        parser.error('--contains requires a selected log or failure_logs and nonempty text')
    if not 1 <= args.last <= 50 or not 1 <= args.top <= 100:
        parser.error('--last must be 1..50; --top must be 1..100')
    if args.command != 'timings' and (args.last != 1 or args.top != 10):
        parser.error('--last and --top are for timings')
    if args.manifest is not None and args.last != 1:
        parser.error('--manifest cannot be combined with --last other than 1')
    directory = args.directory.resolve()
    if args.command in ('logs', 'failure_logs', 'diagnose'):
        manifest_file = selections(directory, 1, args.manifest)[0]
        manifest = verified_manifest(directory, manifest_file, require_ci_seal=args.require_ci_seal,
                                     ci_public_key=args.ci_public_key)
        if args.command == 'logs':
            answer = archived_logs(manifest_file, manifest, args)
        else:
            records = selected_records(directory, manifest_file, manifest, args)
            if not records:
                raise artifacts.ArtifactError('No matching artifact in selected manifest')
            if args.command == 'diagnose':
                answer = diagnose(directory, manifest_file, manifest, records, args)
            else:
                answer = {'revision': manifest['revision'], 'failures':
                          failure_log_records(manifest_file, manifest, records, args)}
        emit_answer(args.command, answer, args, directory)
        return 0
    results = []
    for manifest in selections(directory, args.last if args.command == 'timings' else 1,
                               args.manifest):
        selection = read_selection(directory, manifest)
        selection['records'] = [r for r in selection['records']
                                if r['profile'] == args.profile and
                                (not args.provider or r['provider'] in args.provider)]
        if selection['records']:
            results.append(selection)
    if not results:
        raise artifacts.ArtifactError('No matching report found in downloaded artifacts')
    if args.command == 'results':
        answer = results[0]
        for record in answer['records']:
            record.pop('module_timings', None)
            record.pop('diagnostics', None)
    elif args.command == 'failures':
        answer = {'revision': results[0]['revision'], 'failures': [
            {'provider': r['provider'], 'profile': r['profile'],
             'run_status': r['run_status'], 'job_status': r['job_status'],
             'status': r['status'], 'non_success_count': r['non_success_count'],
             'failure_count': r['failure_count'], 'execution_error_count': r['execution_error_count'],
             'diagnostics': r.get('diagnostics', []), 'run_path': r['run_path'],
             'exit_code': r['exit_code'], 'failed_stages': failed_stages(r)} | stage_details(r)
            for r in results[0]['records'] if record_failed(r)]}
    elif args.command == 'compare':
        records = results[0]['records']
        answer = {'revision': results[0]['revision'], 'providers': {r['provider']: {
            'status': r['status'], 'run_status': r['run_status'],
            'executed': r['executed'], 'non_success_count': r['non_success_count'],
            'failure_count': r['failure_count'], 'execution_error_count': r['execution_error_count'],
            'duration_seconds': r['duration_seconds'], 'exit_code': r['exit_code'],
            'failed_stages': failed_stages(r), 'run_path': r['run_path'],
            'stage_source': r['stage_source'], 'harness_duration_seconds': harness_seconds(r),
            'stage_timings': stage_timings(r)} for r in records}}
        github_times = stage_timing_totals([r for r in records if r['provider'] == 'github'])
        gitlab_times = stage_timing_totals([r for r in records if r['provider'] == 'gitlab'])
        answer['stage_timing_comparison'] = {'github': github_times, 'gitlab': gitlab_times,
                                             'gitlab_minus_github': stage_timing_delta(gitlab_times, github_times)}
        # Preserve the existing single-run summary and expose all module runs
        # where an archive contains more than one (e.g. serial Docker suites).
        if len(records) != len(answer['providers']):
            answer['runs'] = [{k: r[k] for k in ('provider', 'run_path', 'status',
                                                'exit_code', 'non_success_count', 'failure_count', 'execution_error_count')}
                              | {'failed_stages': failed_stages(r), 'stage_source': r['stage_source'],
                                 'harness_duration_seconds': harness_seconds(r), 'stage_timings': stage_timings(r)} for r in records]
        if len(answer['providers']) != 2:
            answer['note'] = 'Comparison requires both GitHub and GitLab in the selected bundle'
    else:
        answer = {'runs': []}
        for selection in results:
            answer['runs'].append({'revision': selection['revision'], 'providers': [
                {'provider': r['provider'], 'duration_seconds': r['duration_seconds'],
                 'slowest_modules': r.get('module_timings', [])[:args.top],
                 'run_path': r['run_path'], 'stage_source': r['stage_source'],
                 'harness_duration_seconds': harness_seconds(r), 'slowest_stages': stage_timings(r, args.top)}
                for r in selection['records']]})
    emit_answer(args.command, answer, args, directory)
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (artifacts.ArtifactError, OSError, ValueError, zipfile.BadZipFile, yaml.YAMLError) as exc:
        print(f'Report analysis failed: {exc}', file=sys.stderr)
        sys.exit(1)
