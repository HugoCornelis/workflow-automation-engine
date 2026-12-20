"""Versioned shared CI harness execution records (standard library only)."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time

NAME = 'ci-execution.json'
MAX_BYTES = 1024 * 1024
TIMING = ('started_at', 'finished_at', 'monotonic_start_ns', 'monotonic_end_ns', 'duration_ns')
STATES = {'pending', 'running', 'passed', 'failed', 'skipped', 'blocked', 'not-run', 'cancelled'}
COMPLETED = {'passed', 'failed'}
TERMINAL = STATES - {'pending', 'running'}


def require(condition, message):
    if not condition:
        raise ValueError('CI execution metadata: ' + message)


def unique_object(pairs):
    obj = {}
    for key, value in pairs:
        require(key not in obj, 'duplicate JSON key: ' + key)
        obj[key] = value
    return obj


def decode(raw):
    require(len(raw) <= MAX_BYTES, 'record exceeds size limit')
    return json.loads(raw, object_pairs_hook=unique_object)


def code(value):
    return type(value) is int and 0 <= value <= 255


def shape(obj, fields, label):
    require(isinstance(obj, dict) and set(obj) == set(fields), 'invalid ' + label + ' fields')


def dependency_satisfied(dep, prior):
    status = prior[dep['stage']]['status']
    return status == 'passed' if dep['condition'] == 'passed' else status in COMPLETED


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def start_timing(record):
    record.update(started_at=utc_now(), monotonic_start_ns=time.monotonic_ns())


def finish_timing(record):
    end = time.monotonic_ns()
    record.update(finished_at=utc_now(), monotonic_end_ns=end,
                  duration_ns=end - record['monotonic_start_ns'])


def timestamp(value):
    if not isinstance(value, str):
        return False
    try:
        parsed = datetime.fromisoformat(value)
        return parsed.utcoffset() is not None and parsed.utcoffset().total_seconds() == 0
    except (ValueError, OverflowError):
        return False


def validate_timing(record, started, finished):
    require(timestamp(record['started_at']) if started else record['started_at'] is None,
            'invalid start timestamp')
    require(timestamp(record['finished_at']) if finished else record['finished_at'] is None,
            'invalid finish timestamp')
    start, end, duration = (record[k] for k in ('monotonic_start_ns', 'monotonic_end_ns', 'duration_ns'))
    require(type(start) is int and 0 <= start <= 2**63 - 1 if started else start is None, 'invalid monotonic start')
    if finished:
        require(type(end) is int and start <= end <= 2**63 - 1 and type(duration) is int and duration == end - start,
                'invalid monotonic duration')
    else:
        require(end is None and duration is None, 'unfinished record has duration')


def validate(data, revision=None):
    shape(data, ('schema_version', 'revision', 'provider', 'profile', 'selection',
                 'finalized', 'exit_code', 'stages', *TIMING), 'record')
    require(type(data['schema_version']) is int and data['schema_version'] == 1, 'unsupported schema')
    require(isinstance(data['revision'], str) and re.fullmatch(r'[0-9a-f]{40}', data['revision']), 'invalid revision')
    require(revision is None or revision == data['revision'], 'revision mismatch')
    require(data['provider'] in ('github', 'gitlab', 'local'), 'invalid provider')
    require(data['profile'] in ('full', 'regression', 'smoke', 'explicit'), 'invalid profile')
    sel = data['selection']
    shape(sel, ('regex', 'exact_module', 'build', 'focused', 'continue_independent'), 'selection')
    require(all(isinstance(sel[k], str) for k in ('regex', 'exact_module')), 'invalid selector')
    require(all(type(sel[k]) is bool for k in ('build', 'focused', 'continue_independent')), 'invalid selection flag')
    require(type(data['finalized']) is bool, 'invalid finalized flag')
    require(code(data['exit_code']) if data['finalized'] else data['exit_code'] is None, 'invalid overall exit code')
    require(isinstance(data['stages'], list) and 0 < len(data['stages']) <= 256, 'invalid stage count')
    validate_timing(data, True, data['finalized'])
    prior = {}
    running = 0
    last_end = data['monotonic_start_ns']
    for stage in data['stages']:
        shape(stage, ('stage', 'selected', 'selection_reason', 'dependencies', 'status', 'reason',
                      'exit_code', 'log', *TIMING), 'stage')
        name = stage['stage']
        require(isinstance(name, str) and re.fullmatch(r'[a-z][a-z0-9-]{0,79}', name) and name not in prior,
                'invalid or duplicate stage ID')
        require(stage['log'] == name + '.log', 'invalid stage log path')
        require(type(stage['selected']) is bool and isinstance(stage['selection_reason'], str)
                and bool(stage['selection_reason']), 'invalid stage selection')
        status = stage['status']
        require(isinstance(status, str) and status in STATES, 'invalid stage status')
        require((status == 'skipped') == (not stage['selected']), 'stage selection/status mismatch')
        require(not data['finalized'] or status in TERMINAL, 'nonterminal finalized stage')
        require(data['finalized'] or status not in ('blocked', 'not-run', 'cancelled'), 'finalization state in live record')
        require(isinstance(stage['reason'], str) and bool(stage['reason']), 'missing stage reason')
        rc = stage['exit_code']
        require(code(rc) if status in COMPLETED else rc is None, 'invalid stage exit code')
        require(status not in COMPLETED or (status == 'passed') == (rc == 0), 'stage status/exit mismatch')
        deps = stage['dependencies']
        require(isinstance(deps, list), 'invalid dependencies')
        seen = set()
        for dep in deps:
            shape(dep, ('stage', 'condition'), 'dependency')
            require(isinstance(dep['stage'], str) and dep['stage'] in prior and dep['stage'] not in seen,
                    'dependency must be unique and precede stage')
            require(dep['condition'] in ('passed', 'finished'), 'invalid dependency condition')
            require(not stage['selected'] or prior[dep['stage']]['selected'], 'selected stage depends on excluded stage')
            seen.add(dep['stage'])
        unmet = [dep for dep in deps if not dependency_satisfied(dep, prior)]
        require(status not in COMPLETED | {'running', 'cancelled'} or not unmet, 'executed stage has unmet dependency')
        require(status != 'blocked' or bool(unmet), 'blocked stage has no unmet dependency')
        require(status != 'not-run' or not unmet, 'not-run stage has unmet dependency')
        started = status in COMPLETED | {'running', 'cancelled'}
        validate_timing(stage, started, status in COMPLETED)
        if started:
            require(stage['monotonic_start_ns'] >= last_end, 'overlapping or out-of-order stage timings')
            last_end = (stage['monotonic_end_ns'] if status in COMPLETED else stage['monotonic_start_ns'])
            require(not data['finalized'] or last_end <= data['monotonic_end_ns'], 'stage outside run timing')
        running += status == 'running'
        prior[name] = stage
    require(running <= 1, 'multiple running stages')
    if data['exit_code'] == 0:
        require(all(s['status'] in ('passed', 'skipped') for s in data['stages']), 'successful run has unsuccessful stages')
    return data


def blank_timing():
    return dict.fromkeys(TIMING)


def new_record(revision, provider, profile, selection, plan):
    stages = []
    for name, selected, reason, deps in plan:
        stages.append({'stage': name, 'selected': selected, 'selection_reason': reason,
                       'dependencies': deps, 'status': 'pending' if selected else 'skipped',
                       'reason': 'awaiting execution' if selected else reason,
                       'exit_code': None, 'log': name + '.log', **blank_timing()})
    data = {'schema_version': 1, 'revision': revision, 'provider': provider,
                     'profile': profile, 'selection': selection, 'finalized': False,
                     'exit_code': None, 'stages': stages, **blank_timing()}
    start_timing(data)
    return validate(data)


def atomic_write(path, data):
    raw = (json.dumps(validate(data), indent=2, sort_keys=True) + '\n').encode('utf-8')
    require(len(raw) <= MAX_BYTES, 'record exceeds size limit')
    fd, temp = tempfile.mkstemp(prefix='.ci-execution-', dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)


def load(path):
    with path.open('rb') as stream:
        return validate(decode(stream.read(MAX_BYTES + 1)))


def validate_evidence(data, names, read, *, revision=None, provider=None):
    """Cross-check a run-local record against independently retained sidecars.

    names are run-local file basenames; read(name, limit) must enforce a size
    bound. Missing metadata is handled by callers as a legacy artifact.
    """
    validate(data, revision)
    require(provider is None or provider == 'local' or data['provider'] == provider,
            'provider mismatch')
    names = set(names)
    require('environment.txt' in names, 'missing run environment')
    environment = read('environment.txt', 256 * 1024).splitlines()
    require(bool(environment) and environment[0] == data['revision'].encode('ascii'),
            'environment revision mismatch')

    def read_code(name):
        raw = read(name, 32).strip()
        require(bool(re.fullmatch(rb'[0-9]{1,3}', raw)) and int(raw) <= 255,
                'malformed exit sidecar: ' + name)
        return int(raw)

    expected = set()
    for stage in data['stages']:
        name = stage['stage'] + '.exit-code.txt'
        if stage['status'] in COMPLETED:
            expected.add(name)
            require(name in names and read_code(name) == stage['exit_code'],
                    'stage exit sidecar mismatch: ' + name)
            require(stage['log'] in names, 'missing stage log: ' + stage['log'])
    require({n for n in names if n.endswith('.exit-code.txt')} == expected,
            'unexpected stage exit sidecar')
    if data['finalized']:
        require('exit-code.txt' in names and read_code('exit-code.txt') == data['exit_code'],
                'overall exit sidecar mismatch')
    else:
        require('exit-code.txt' not in names, 'unfinalized record has overall exit sidecar')
    return data


def verify_records(names, read, *, revision=None, provider=None):
    """Validate all present run records in a directory or normalized ZIP."""
    names = set(names)
    require(NAME not in names, 'record outside run directory')
    for path in sorted(names):
        if not path.endswith('/' + NAME):
            continue
        prefix = path[:-len(NAME)]
        require(prefix.rstrip('/').rsplit('/', 1)[-1].startswith('run.'), 'record outside run directory')
        leaves = {n[len(prefix):] for n in names if n.startswith(prefix) and '/' not in n[len(prefix):]}
        validate_evidence(decode(read(path, MAX_BYTES)), leaves,
                          lambda name, limit: read(prefix + name, limit), revision=revision, provider=provider)


# This is the current shared CI process definition, including executable argv.
# Keep historical evidence validation independent of the current definition:
# only initialization and dispatch of a live run consult this plan.
PRELIMINARY = (
    ('cpan-regression', ('bash', 'ci/tests/test-cpan-install-strict.sh')),
    ('execution-metadata-regression', ('python3', 'ci/tests/test-execution-metadata.py')),
    ('artifact-regression', ('python3', 'ci/tests/test-download-artifacts.py')),
    ('artifact-workflow', ('python3', 'ci/tests/test-workflow-artifacts.py')),
    ('workflow-native-colour-regression', ('python3', 'ci/tests/test-workflow-native-colour.py')),
    ('workflow-python-cache-regression', ('python3', 'ci/tests/test-workflow-python-cache.py')),
    ('docker-build-regression', ('python3', 'ci/tests/test-docker-build.py')),
    ('docker-network-regression', ('python3', 'ci/tests/test-docker-network.py')),
    ('docker-suite-regression', ('python3', 'ci/tests/test-docker-suite.py')),
    ('report-analysis-regression', ('python3', 'ci/tests/test-report-analysis.py')),
    ('junit-regression', ('python3', 'ci/tests/test-junit-report.py')),
    ('run-metadata-regression', ('python3', 'ci/tests/test-run-metadata.py')),
    ('evidence-integrity-regression', ('python3', 'ci/tests/test-evidence-integrity.py')),
    ('ci-artifact-evidence-regression', ('python3', 'ci/tests/test-ci-artifact-evidence.py')),
    ('evidence-keys-regression', ('python3', 'ci/tests/test-evidence-keys.py')),
    ('requirements-trace-regression', ('python3', 'ci/tests/test-requirements-trace.py')),
    ('assurance-policy-regression', ('python3', 'ci/tests/test-assurance-policy.py')),
    ('assurance-orchestration-regression', ('python3', 'ci/tests/test-assurance-orchestration.py')),
    ('docker-file-content-regression', ('python3', 'ci/tests/test-vigilia-file-content.py')),
)
BUILD = (
    ('sudo-check', ('sudo', '-n', 'true')),
    ('autogen', ('./autogen.sh',)),
    ('configure', ('./configure',)),
    ('build', ('make',)),
    ('install', ('sudo', '-n', 'env', 'CPAN_INSTALL_STRICT_TESTS=1', 'make', 'install')),
)
SELECTION_CHECKS = (
    ('module-selection-regression', ('bash', 'ci/tests/test-exact-module-selection.sh')),
    ('report-counters', ('bash', 'ci/tests/test-report-counters.sh')),
)


def stage_definitions(build, focused, report_dir='', require_satisfied=False):
    """Ordered graph with argv and failure-policy group for each stage."""
    plan = []

    def add(name, argv, group='report', selected=True, reason='selected', passed=(), finished=()):
        deps = ([{'stage': stage, 'condition': 'passed'} for stage in passed] +
                [{'stage': stage, 'condition': 'finished'} for stage in finished])
        plan.append((name, selected, reason, deps if selected else [], group, argv))

    for name, argv in PRELIMINARY:
        add(name, argv, 'preliminary', not focused, 'focused mode' if focused else 'selected')
    gate = () if focused else tuple(name for name, _ in PRELIMINARY)
    for name, argv in BUILD:
        add(name, argv, 'gate', build, 'selected' if build else 'test-only', passed=gate)
        if build:
            gate = (name,)
    for name, argv in SELECTION_CHECKS:
        add(name, argv, 'gate', not focused, 'focused mode' if focused else 'selected', passed=gate)
    if not focused:
        gate = tuple(name for name, _ in SELECTION_CHECKS)
    add('make-check', ('make', 'check'), passed=gate)
    add('validate-report', ('perl', 'ci/validate-report.pl', report_dir + '/report.yml'), finished=('make-check',))
    add('validate-junit', ('python3', 'ci/validate-junit.py', report_dir + '/junit.xml'), finished=('make-check',))
    add('validate-run-metadata', ('python3', 'ci/validate-run-metadata.py', report_dir + '/run.json'), finished=('make-check',))
    for action, prerequisite in (('generate', 'validate-run-metadata'), ('verify', 'requirements-generate')):
        add('requirements-' + action, ('python3', 'ci/requirements-trace.py', action,
            report_dir, '--catalog', 'ci/requirements/catalog.json'), passed=(prerequisite,))
    for action, prerequisite in (('generate', 'requirements-verify'), ('verify', 'assurance-generate')):
        argv = ('python3', 'ci/assurance-policy.py', action, report_dir,
                '--policy', 'ci/requirements/assurance-policy.json', '--catalog', 'ci/requirements/catalog.json')
        if action == 'verify' and require_satisfied:
            argv += ('--require-satisfied',)
        add('assurance-' + action, argv, passed=(prerequisite,))
    # Seal whatever native evidence exists, even after unsuccessful tests
    # or policy validation. This is not a successful assurance decision.
    add('evidence-seal', ('python3', 'ci/evidence.py', 'seal', report_dir), finished=('make-check',))
    add('evidence-verify', ('python3', 'ci/evidence.py', 'verify', report_dir), passed=('evidence-seal',))
    return plan


def stage_plan(build, focused):
    """Metadata projection; external installation is not an observed success."""
    return [definition[:4] for definition in stage_definitions(build, focused)]


def next_stage(data, report_dir, require_satisfied=False):
    """Return the next eligible stage's group, name and argv, or nothing.

    Only the live harness calls this function. Do not compare historical
    execution records with today's plan during evidence validation.
    """
    require(not data['finalized'], 'record already finalized')
    selection = data['selection']
    definitions = stage_definitions(selection['build'], selection['focused'], report_dir, require_satisfied)
    recorded = [(s['stage'], s['selected'], s['selection_reason'], s['dependencies']) for s in data['stages']]
    require(recorded == [d[:4] for d in definitions], 'live record does not match stage plan')
    prior = {s['stage']: s for s in data['stages']}
    require(not any(s['status'] == 'running' for s in prior.values()), 'another stage is running')
    for name, _, _, deps, group, argv in definitions:
        if prior[name]['status'] == 'pending' and all(dependency_satisfied(dep, prior) for dep in deps):
            return (group, name, *argv)
    return ()


def start(data, name):
    require(not data['finalized'], 'record already finalized')
    prior = {s['stage']: s for s in data['stages']}
    require(name in prior, 'unknown stage: ' + name)
    stage = prior[name]
    require(stage['status'] == 'pending', 'stage is not pending: ' + name)
    require(not any(s['status'] == 'running' for s in prior.values()), 'another stage is running')
    require(all(dependency_satisfied(dep, prior) for dep in stage['dependencies']), 'unmet stage dependency: ' + name)
    stage.update(status='running', reason='execution started')
    start_timing(stage)
    return validate(data)


def finish(data, name, rc):
    require(not data['finalized'] and code(rc), 'invalid stage completion')
    stage = next((s for s in data['stages'] if s['stage'] == name), None)
    require(stage is not None and stage['status'] == 'running', 'stage is not running: ' + name)
    stage.update(status='passed' if rc == 0 else 'failed', reason='command exited', exit_code=rc)
    finish_timing(stage)
    return validate(data)


def finalize(data, rc):
    require(not data['finalized'] and code(rc), 'invalid finalization')
    prior = {}
    for stage in data['stages']:
        if stage['status'] == 'running':
            stage.update(status='cancelled', reason='no completed outcome recorded')
        elif stage['status'] == 'pending':
            unmet = [d['stage'] for d in stage['dependencies'] if not dependency_satisfied(d, prior)]
            if unmet:
                stage.update(status='blocked', reason='unmet prerequisites: ' + ', '.join(unmet))
            else:
                stage.update(status='not-run', reason='execution stopped before stage')
        prior[stage['stage']] = stage
    data.update(finalized=True, exit_code=rc)
    finish_timing(data)
    return validate(data)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run_directory', type=Path)
    sub = parser.add_subparsers(dest='action', required=True)
    init = sub.add_parser('init')
    init.add_argument('--build', type=int, choices=(0, 1), required=True)
    init.add_argument('--focused', type=int, choices=(0, 1), required=True)
    init.add_argument('--continue-independent', action='store_true')
    sub.add_parser('start').add_argument('stage')
    end = sub.add_parser('finish')
    end.add_argument('stage')
    end.add_argument('exit_code', type=int)
    sub.add_parser('finalize').add_argument('exit_code', type=int)
    sub.add_parser('validate')
    sub.add_parser('next')
    args = parser.parse_args(argv)
    path = args.run_directory / NAME
    if args.action == 'init':
        require(not path.exists() and not path.is_symlink(), 'record already exists')
        revision = subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip()
        provider = os.environ.get('VIGILIA_EXECUTION_PROVIDER') or (
            'github' if os.environ.get('GITHUB_ACTIONS') == 'true' else
            'gitlab' if os.environ.get('GITLAB_CI') == 'true' else 'local')
        selection = dict(regex=os.environ.get('VIGILIA_REGEX_SELECTOR', ''),
                         exact_module=os.environ.get('VIGILIA_EXACT_MODULE', ''),
                         build=bool(args.build), focused=bool(args.focused),
                         continue_independent=args.continue_independent)
        data = new_record(revision, provider, os.environ.get('VIGILIA_TEST_PROFILE') or 'explicit',
                          selection, stage_plan(args.build == 1, args.focused == 1))
    else:
        require(not path.is_symlink(), 'unsafe execution record')
        data = load(path)
        if args.action == 'next':
            report_dir = os.environ.get('VIGILIA_REPORT_DIR')
            require(bool(report_dir), 'missing report directory for dispatch')
            argv = next_stage(data, report_dir, os.environ.get('VIGILIA_ASSURANCE_REQUIRE_SATISFIED') == '1')
            # NUL-delimited argv: the shell must not evaluate generated code.
            sys.stdout.buffer.write(b''.join(os.fsencode(arg) + b'\0' for arg in argv))
            return 0
        if args.action == 'validate':
            def read(name, limit):
                with (args.run_directory / name).open('rb') as stream:
                    raw = stream.read(limit + 1)
                require(len(raw) <= limit, 'oversized run evidence: ' + name)
                return raw
            names = [entry.name for entry in args.run_directory.iterdir()
                     if entry.is_file() and not entry.is_symlink()]
            validate_evidence(data, names, read)
            print('Valid CI execution metadata and sidecars:', path)
            return 0
        if args.action == 'start':
            start(data, args.stage)
        elif args.action == 'finish':
            finish(data, args.stage, args.exit_code)
        else:
            finalize(data, args.exit_code)
    atomic_write(path, data)
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (ValueError, OSError, subprocess.SubprocessError) as error:
        print(error, file=sys.stderr)
        sys.exit(1)
