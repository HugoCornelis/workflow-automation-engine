#!/usr/bin/env python3
"""Validate the CI execution state model without provider or Perl dependencies."""
import copy
import json
import os
import shutil
import subprocess
import sys
import importlib.util
from pathlib import Path
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / 'execution_metadata.py'
spec = importlib.util.spec_from_file_location('execution_metadata', SCRIPT)
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
SHA = 'a' * 40


def fixture():
    return m.new_record(SHA, 'local', 'explicit', dict(regex='.*', exact_module='',
                        build=False, focused=True, continue_independent=False),
                        [('build', False, 'test-only', []), ('check', True, 'selected', [])])


class ReportGateDiagnosticsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if shutil.which('perl') is None or subprocess.run(
                ['perl', '-MYAML::PP', '-e', '1'], capture_output=True).returncode:
            raise unittest.SkipTest('native report validator requires Perl YAML::PP')

    def test_failed_report_lists_bounded_identities_without_command_output(self):
        report = {'global': {'status': 'Finished', 'non_success_count': 23,
                             'failure_count': 22, 'execution_error_count': 1,
                             'test_counters': {'current': {'command_test': 72}}},
                  'errors': {'error_reports': {
                      str(i): {'outcome': 'error' if i == 23 else 'failed',
                               'module_name': 'module\nname',
                               'executed_command': 'private-command',
                               'error': 'private-diagnostic'} for i in range(1, 24)}}}
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / 'report.yml'
            # JSON is a subset of YAML; use the actual validator and loader.
            path.write_text(json.dumps(report), encoding='utf-8')
            result = subprocess.run(['perl', str(SCRIPT.parent / 'validate-report.pl'), str(path)],
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 255, result.stderr)
            self.assertIn('Non-success count: 23\nAssertion failures: 22\nExecution errors: 1', result.stdout)
            self.assertNotIn('\nErrors:', result.stdout)
            self.assertIn('Diagnostic 1: failed; module: module?name', result.stdout)
            self.assertIn('Diagnostic 20: failed', result.stdout)
            self.assertNotIn('Diagnostic 21:', result.stdout)
            self.assertIn('Additional diagnostic records: 3', result.stdout)
            self.assertIn(str(path), result.stdout)
            self.assertNotIn('private-', result.stdout + result.stderr)
            # Historical reports need not include the split or diagnostic map.
            report['global']['error_count'] = report['global'].pop('non_success_count')
            report['global'].pop('failure_count')
            report['global'].pop('execution_error_count')
            report.pop('errors')
            path.write_text(json.dumps(report), encoding='utf-8')
            result = subprocess.run(['perl', str(SCRIPT.parent / 'validate-report.pl'), str(path)],
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 255)
            self.assertIn(str(path), result.stdout)
            self.assertIn('Assertion failures: unknown (historical report)', result.stdout)
            report['global']['error_count'] = 0
            path.write_text(json.dumps(report), encoding='utf-8')
            result = subprocess.run(['perl', str(SCRIPT.parent / 'validate-report.pl'), str(path)],
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertNotIn('Full native diagnostics:', result.stdout)

    def test_inconsistent_counters_fail_closed(self):
        counters = {'status': 'Finished', 'non_success_count': 0,
                    'failure_count': 0, 'execution_error_count': 0,
                    'test_counters': {'current': {'command_test': 1}}}
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / 'report.yml'
            for change in ({}, {'failure_count': 1}, {'execution_error_count': 1},
                           {'error_count': 1}, {'execution_error_count': None},
                           {'non_success_count': None}):
                with self.subTest(change=change):
                    path.write_text(json.dumps({'global': counters | change}), encoding='utf-8')
                    result = subprocess.run(['perl', str(SCRIPT.parent / 'validate-report.pl'), str(path)],
                                            capture_output=True, text=True)
                    self.assertEqual(result.returncode, 255 if change else 0, result.stdout + result.stderr)
                    if not change:
                        self.assertIn('Non-success count: 0\nAssertion failures: 0\nExecution errors: 0', result.stdout)


class ExecutionTests(unittest.TestCase):
    def test_roundtrip(self):
        data = fixture()
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / m.NAME
            m.atomic_write(path, data)
            self.assertEqual(m.load(path), data)
            self.assertEqual(list(Path(root).iterdir()), [path])

    def test_transitions_and_interruption(self):
        data = fixture()
        with self.assertRaises(ValueError):
            m.start(data, 'build')
        m.start(data, 'check')
        with self.assertRaises(ValueError):
            m.start(data, 'check')
        m.finish(data, 'check', 17)
        m.finalize(data, 17)
        self.assertEqual(data['stages'][1]['status'], 'failed')
        self.assertEqual(data['exit_code'], 17)
        with self.assertRaises(ValueError):
            m.finish(data, 'check', 0)
        data = fixture()
        m.start(data, 'check')
        m.finalize(data, 143)
        self.assertEqual(data['stages'][1]['status'], 'cancelled')
        self.assertIsNone(data['stages'][1]['exit_code'])
        data = fixture()
        m.finalize(data, 1)
        self.assertEqual(data['stages'][1]['status'], 'not-run')

    def test_monotonic_timings(self):
        from unittest.mock import patch
        with patch.object(m.time, 'monotonic_ns', side_effect=[100, 120, 180, 200]):
            data = fixture()
            m.start(data, 'check')
            m.finish(data, 'check', 0)
            m.finalize(data, 0)
        self.assertEqual(data['duration_ns'], 100)
        self.assertEqual(data['stages'][1]['duration_ns'], 60)
        self.assertIsNone(data['stages'][0]['duration_ns'])
        for change in (lambda d: d.update(duration_ns=-1),
                       lambda d: d['stages'][1].update(started_at='not a date'),
                       lambda d: d['stages'][1].update(monotonic_end_ns=300, duration_ns=180)):
            damaged = copy.deepcopy(data)
            change(damaged)
            with self.assertRaises(ValueError):
                m.validate(damaged)

    def test_dependencies_distinguish_failure_and_completion(self):
        data = m.new_record(SHA, 'local', 'explicit', fixture()['selection'], m.stage_plan(False, True))
        m.start(data, 'make-check')
        m.finish(data, 'make-check', 2)
        for name, rc in [('validate-report', 255), ('validate-junit', 0), ('validate-run-metadata', 1)]:
            m.start(data, name)
            m.finish(data, name, rc)
        with self.assertRaisesRegex(ValueError, 'unmet stage dependency'):
            m.start(data, 'assurance-generate')
        m.start(data, 'evidence-seal')
        m.finish(data, 'evidence-seal', 0)
        m.start(data, 'evidence-verify')
        m.finish(data, 'evidence-verify', 0)
        m.finalize(data, 2)
        by_name = {s['stage']: s for s in data['stages']}
        self.assertEqual(by_name['requirements-generate']['status'], 'blocked')
        self.assertEqual(by_name['assurance-generate']['status'], 'blocked')
        self.assertEqual(by_name['evidence-verify']['status'], 'passed')
        self.assertEqual(by_name['build']['status'], 'skipped')

    def test_failed_preliminary_gate_blocks_main_run(self):
        data = m.new_record(SHA, 'local', 'full', fixture()['selection'], m.stage_plan(True, False))
        m.start(data, 'cpan-regression')
        m.finish(data, 'cpan-regression', 7)
        m.finalize(data, 7)
        states = {s['stage']: s['status'] for s in data['stages']}
        self.assertEqual(states['artifact-regression'], 'not-run')
        self.assertEqual(states['sudo-check'], 'blocked')
        self.assertEqual(states['make-check'], 'blocked')

    def test_stage_dispatch_matches_selected_plan(self):
        for build in (False, True):
            for focused in (False, True):
                with self.subTest(build=build, focused=focused):
                    selection = dict(fixture()['selection'], build=build, focused=focused)
                    plan = m.stage_plan(build, focused)
                    self.assertEqual(len(plan), 39)
                    self.assertEqual(len({s[0] for s in plan}), 39)
                    data = m.new_record(SHA, 'local', 'explicit', selection, plan)
                    names = []
                    while dispatch := m.next_stage(data, '/tmp/report with spaces', True):
                        group, name, *argv = dispatch
                        names.append(name)
                        self.assertIn(group, ('preliminary', 'gate', 'report'))
                        if name == 'markdown-view-regression':
                            self.assertEqual(argv, ['python3', 'ci/tests/test-markdown-view.py'])
                        if name == 'install':
                            self.assertEqual(argv, ['sudo', '-n', 'env', 'CPAN_INSTALL_STRICT_TESTS=1', 'make', 'install'])
                        if name == 'validate-report':
                            self.assertEqual(argv, ['perl', 'ci/validate-report.pl', '/tmp/report with spaces/report.yml'])
                        if name == 'assurance-verify':
                            self.assertEqual(argv[-1], '--require-satisfied')
                        m.start(data, name)
                        with self.assertRaisesRegex(ValueError, 'another stage is running'):
                            m.next_stage(data, '/tmp/report')
                        m.finish(data, name, 0)
                    self.assertEqual(names, [s[0] for s in plan if s[1]])
                    self.assertEqual(len(names), 10 + 5 * build + 24 * (not focused))
                    m.finalize(data, 0)
                    with self.assertRaisesRegex(ValueError, 'already finalized'):
                        m.next_stage(data, '/tmp/report')

    def test_native_preliminary_inventory_and_dependencies(self):
        plan = m.live_plan()
        expected = {
            'artifact-workflow': 'ci/tests/test-workflow-artifacts.py',
            'knowledge-authoring-regression': 'ci/tests/test-knowledge-authoring.py',
            'workflow-export-sh-regression': 'ci/tests/test-workflow-export-sh.py',
            'workflow-python-cache-regression': 'ci/tests/test-workflow-python-cache.py',
            'report-analysis-regression': 'ci/tests/test-report-analysis.py',
        }
        import yaml
        root = SCRIPT.parent / 'preliminary-specifications'
        self.assertEqual({p.name.removesuffix('.module.yml') for p in root.glob('*.module.yml')}, set(expected))
        for name, script in expected.items():
            spec = yaml.safe_load((root / (name + '.module.yml')).read_text())
            self.assertEqual(spec['name'], name + '.module.yml')
            scripts = [script]
            if name == 'workflow-export-sh-regression':
                scripts.append('ci/tests/test-workflow-export-artifacts.py')
            self.assertEqual(len(spec['command_definitions']), len(scripts))
            for command, expected_script in zip(spec['command_definitions'], scripts):
                self.assertEqual(command['command'], 'python3')
                self.assertEqual(command['arguments'], [expected_script])
                self.assertEqual(len(command['command_tests']), 1)
                self.assertEqual(command['command_tests'][0]['exit_code'], 0)
        for build in (False, True):
            for focused in (False, True):
                definitions = plan.stage_definitions(build, focused, '/report path')
                by_name = {d[0]: d for d in definitions}
                for name, script in expected.items():
                    native = by_name[name]
                    self.assertEqual(native[1], not focused)
                    self.assertEqual(native[4], 'preliminary')
                    self.assertEqual(native[5], ('bash', 'ci/run-preliminary-specification.sh', name,
                                               '/report path/../preliminary-reports/' + name))
                    self.assertNotIn(script, [arg for d in definitions for arg in d[5]])
                    if not focused:
                        self.assertEqual({d['stage'] for d in native[3]},
                                         {'module-selection-regression', 'report-counters'})
                        self.assertIn({'stage': name, 'condition': 'passed'}, by_name['make-check'][3])
                    else:
                        self.assertEqual(native[3], [])
                self.assertEqual(len(definitions), 39)

    def test_native_preliminary_failure_policy(self):
        for continuation in (False, True):
            selection = dict(fixture()['selection'], build=False, focused=False,
                             continue_independent=continuation)
            data = m.new_record(SHA, 'local', 'explicit', selection, m.stage_plan(False, False))
            names = []
            while dispatch := m.next_stage(data, '/report'):
                _, name, *argv = dispatch
                names.append(name)
                m.start(data, name)
                m.finish(data, name, 1 if name == 'artifact-workflow' else 0)
            self.assertIn('module-selection-regression', names)
            self.assertIn('report-counters', names)
            self.assertIn('artifact-workflow', names)
            self.assertEqual('report-analysis-regression' in names, continuation)
            self.assertNotIn('make-check', names)
            m.finalize(data, 1)
            by_name = {s['stage']: s for s in data['stages']}
            self.assertEqual(by_name['make-check']['status'], 'blocked')

    def test_dispatch_respects_failed_dependencies(self):
        data = m.new_record(SHA, 'local', 'explicit', fixture()['selection'], m.stage_plan(False, True))
        dispatched = []
        while dispatch := m.next_stage(data, '/tmp/report'):
            _, name, *argv = dispatch
            dispatched.append(name)
            self.assertNotIn('--require-satisfied', argv)
            m.start(data, name)
            m.finish(data, name, 3 if name == 'validate-run-metadata' else 0)
        self.assertEqual(dispatched, ['make-check', 'validate-report', 'validate-junit',
                                     'validate-run-metadata', 'evidence-seal', 'evidence-verify'])
        m.finalize(data, 3)

    def test_historical_records_are_not_bound_to_current_plan(self):
        data = fixture()
        m.start(data, 'check')
        m.finish(data, 'check', 0)
        m.validate(data)
        with self.assertRaisesRegex(ValueError, 'does not match stage plan'):
            m.next_stage(data, '/tmp/report')
        m.finalize(data, 0)
        m.validate(data)

    def test_project_policy_stops_failed_gates_and_preliminary_by_default(self):
        for continuation in (False, True):
            selection = dict(fixture()['selection'], build=True, focused=False,
                             continue_independent=continuation)
            data = m.new_record(SHA, 'local', 'explicit', selection, m.stage_plan(True, False))
            m.start(data, 'cpan-regression')
            m.finish(data, 'cpan-regression', 7)
            if continuation:
                self.assertEqual(m.next_stage(data, '/tmp/report')[1], 'execution-metadata-regression')
            else:
                self.assertEqual(m.next_stage(data, '/tmp/report'), ())
        for continuation in (False, True):
            selection = dict(fixture()['selection'], build=True, continue_independent=continuation)
            data = m.new_record(SHA, 'local', 'explicit', selection, m.stage_plan(True, True))
            m.start(data, 'sudo-check')
            m.finish(data, 'sudo-check', 4)
            self.assertEqual(m.next_stage(data, '/tmp/report'), ())

    def test_plan_inspection_matches_dispatch_without_execution(self):
        import json
        plan = m.live_plan()
        for build in (False, True):
            for focused in (False, True):
                for continuation in (False, True):
                    description = plan.describe_plan(build, focused, '/report path', True, continuation)
                    self.assertEqual(description['kind'], 'ci-stage-plan')
                    self.assertEqual([(s['stage'], s['selected'], s['selection_reason'], s['dependencies'])
                                      for s in description['stages']], m.stage_plan(build, focused))
                    selection = dict(fixture()['selection'], build=build, focused=focused,
                                     continue_independent=continuation)
                    data = m.new_record(SHA, 'local', 'explicit', selection, m.stage_plan(build, focused))
                    for stage in description['stages']:
                        if not stage['selected']:
                            continue
                        self.assertEqual(m.next_stage(data, '/report path', True),
                                         (stage['group'], stage['stage'], *stage['argv']))
                        m.start(data, stage['stage'])
                        m.finish(data, stage['stage'], 0)
        with tempfile.TemporaryDirectory() as tmp:
            path = SCRIPT.parents[1] / 'configured-workflows/ci_stage_plan.py'
            output = subprocess.check_output([sys.executable, str(path), '--test-only', '--focused'],
                                             cwd=tmp, text=True)
            self.assertEqual(json.loads(output), plan.describe_plan(False, True, '<report-directory>'))
            self.assertEqual(list(Path(tmp).iterdir()), [])

    def test_historical_verification_does_not_load_current_configuration(self):
        from unittest.mock import patch
        data = fixture()
        m.start(data, 'check')
        m.finish(data, 'check', 0)
        m.finalize(data, 0)
        with patch.object(m, 'live_plan', side_effect=AssertionError('live plan must not load')):
            m.validate(data)
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / m.NAME
                m.atomic_write(path, data)
                self.assertEqual(m.load(path), data)

    def test_invalid_records(self):
        for change in (lambda d: d.update(schema_version=True),
                       lambda d: d.update(revision='wrong'),
                       lambda d: d.update(finalized=True, exit_code=0),
                       lambda d: d['stages'][1].update(log='../outside.log'),
                       lambda d: d['stages'][1].update(stage='build'),
                       lambda d: d['stages'][1].update(status='passed', exit_code=1),
                       lambda d: d['stages'][1].update(status='skipped'),
                       lambda d: d['stages'][1].update(dependencies=[{'stage':'check','condition':'passed'}])):
            data = fixture()
            change(data)
            with self.assertRaises(ValueError):
                m.validate(data)
        with self.assertRaises(ValueError):
            m.decode(b'{"a":1,"a":2}')
        with self.assertRaises(ValueError):
            m.validate(fixture(), 'b' * 40)


class LocalStageRuntimeTests(unittest.TestCase):
    """Exercise the shared workflow runtime without a CI plan or Perl engine."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix='workflow-local-stages-')
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.output = self.root / 'output with spaces; $(touch unwanted)'
        self.output.mkdir()
        self.runtime = SCRIPT.parents[1] / 'bin/workflow-files/local-stage-execution.bash'

    def invoke(self, script, **changes):
        env = dict(os.environ, RUNTIME=str(self.runtime), OUTPUT=str(self.output),
                   EVENTS=str(self.root / 'events'), **changes)
        return subprocess.run(['bash', '-c', 'set -euo pipefail\nsource "$RUNTIME"\n' + script],
                              cwd=self.root, env=env, capture_output=True, text=True, timeout=30)

    def events(self):
        return (self.root / 'events').read_text().splitlines()

    def test_literal_argv_order_and_first_failure(self):
        result = self.invoke(r"""
index=0
next() {
    local -n reply=$1
    case $index in
        0) reply=(first bash -c 'printf "%s\n" "$1"; exit 7' _ 'literal ; $(touch unwanted)') ;;
        1) reply=(second bash -c 'echo diagnostic >&2; exit 9') ;;
        2) reply=(third printf '%s\n' '');;
    esac
    index=$((index + 1))
}
start() { printf 'start %s\n' "$1" >> "$EVENTS"; }
finish() {
    # The independent status must exist before the finish callback runs.
    [[ $(cat "$OUTPUT/$1.exit-code.txt") == "$2" ]] || return 1
    printf 'finish %s %s\n' "$1" "$2" >> "$EVENTS"
}
workflow_run_local_stages "$OUTPUT" next start finish Demo
""")
        self.assertEqual(result.returncode, 7, result.stderr)
        self.assertEqual(self.events(), ['start first', 'finish first 7', 'start second',
                                         'finish second 9', 'start third', 'finish third 0'])
        self.assertEqual((self.output / 'first.log').read_text(), 'literal ; $(touch unwanted)\n')
        self.assertEqual((self.output / 'second.log').read_text(), 'diagnostic\n')
        self.assertEqual((self.output / 'third.log').read_text(), '\n')
        self.assertFalse((self.root / 'unwanted').exists())

    def test_empty_dispatch_and_missing_command(self):
        result = self.invoke(r"""
next() { :; }
never() { return 1; }
workflow_run_local_stages "$OUTPUT" next never never
""")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(list(self.output.iterdir()), [])
        result = self.invoke(r"""
index=0
next() {
    local -n reply=$1
    if (( index == 0 )); then reply=(missing /nonexistent/workflow-stage-command); fi
    index=$((index + 1))
}
start() { :; }
finish() { printf '%s %s\n' "$1" "$2" > "$EVENTS"; }
workflow_run_local_stages "$OUTPUT" next start finish
""")
        self.assertEqual(result.returncode, 127, result.stderr)
        self.assertEqual(self.events(), ['missing 127'])
        self.assertEqual((self.output / 'missing.exit-code.txt').read_text(), '127\n')

    def test_invalid_dispatch_never_executes(self):
        for args in ('../escape touch unwanted', 'bad', 'bad ""'):
            with self.subTest(args=args):
                result = self.invoke(f"""
next() {{ local -n reply=$1; reply=({args}); }}
never() {{ touch unwanted; }}
workflow_run_local_stages "$OUTPUT" next never never
""")
                self.assertEqual(result.returncode, 125, result.stderr)
                self.assertEqual(list(self.output.iterdir()), [])
                self.assertFalse((self.root / 'unwanted').exists())

    def test_existing_output_and_duplicate_refused(self):
        result = self.invoke(r"""
next() { local -n reply=$1; reply=(repeat printf original); }
start() { printf 'start %s\n' "$1" >> "$EVENTS"; }
finish() { printf 'finish %s %s\n' "$1" "$2" >> "$EVENTS"; }
workflow_run_local_stages "$OUTPUT" next start finish
""")
        self.assertEqual(result.returncode, 125, result.stderr)
        self.assertEqual(self.events(), ['start repeat', 'finish repeat 0'])
        self.assertEqual((self.output / 'repeat.log').read_text(), 'original')
        result = self.invoke(r"""
next() { local -n reply=$1; reply=(repeat touch unwanted); }
never() { touch unwanted; }
workflow_run_local_stages "$OUTPUT" next never never
""")
        self.assertEqual(result.returncode, 125, result.stderr)
        self.assertFalse((self.root / 'unwanted').exists())
        self.assertEqual((self.output / 'repeat.log').read_text(), 'original')

    def test_callback_failures_stop_without_inventing_outcomes(self):
        for boundary, expected in (('next', 125), ('start', 125), ('finish', 7), ('status', 7)):
            with self.subTest(boundary=boundary):
                for path in self.output.iterdir():
                    if path.is_dir():
                        path.rmdir()
                    else:
                        path.unlink()
                events = self.root / 'events'
                events.unlink(missing_ok=True)
                result = self.invoke(r"""
index=0
next() {
    [[ $BOUNDARY != next ]] || return 3
    local -n reply=$1
    if (( index == 0 )); then
        reply=(first bash -c 'echo ran; if [[ $BOUNDARY == status ]]; then mkdir "$OUTPUT/first.exit-code.txt"; fi; exit 7')
    else
        reply=(later touch unwanted)
    fi
    index=$((index + 1))
}
start() { [[ $BOUNDARY != start ]]; }
finish() { printf 'finish %s %s\n' "$1" "$2" >> "$EVENTS"; [[ $BOUNDARY != finish ]]; }
workflow_run_local_stages "$OUTPUT" next start finish
""", BOUNDARY=boundary)
                self.assertEqual(result.returncode, expected, result.stderr)
                self.assertFalse((self.root / 'unwanted').exists())
                self.assertFalse((self.output / 'later.log').exists())
                if boundary in ('next', 'start'):
                    self.assertFalse((self.output / 'first.exit-code.txt').exists())
                    self.assertFalse(events.exists())
                elif boundary == 'finish':
                    self.assertEqual(self.events(), ['finish first 7'])
                    self.assertEqual((self.output / 'first.exit-code.txt').read_text(), '7\n')
                else:
                    self.assertFalse(events.exists())

    def test_recording_failure_after_success_is_nonzero(self):
        for boundary in ('finish', 'status'):
            with self.subTest(boundary=boundary):
                for path in self.output.iterdir():
                    if path.is_dir():
                        path.rmdir()
                    else:
                        path.unlink()
                result = self.invoke(r"""
index=0
next() {
    local -n reply=$1
    if (( index == 0 )); then
        reply=(first bash -c 'if [[ $BOUNDARY == status ]]; then mkdir "$OUTPUT/first.exit-code.txt"; fi; exit 0')
    else
        reply=(later touch unwanted)
    fi
    index=$((index + 1))
}
start() { :; }
finish() { return 1; }
workflow_run_local_stages "$OUTPUT" next start finish
""", BOUNDARY=boundary)
                self.assertEqual(result.returncode, 125, result.stderr)
                self.assertFalse((self.root / 'unwanted').exists())
                self.assertFalse((self.output / 'later.log').exists())
                if boundary == 'finish':
                    self.assertEqual((self.output / 'first.exit-code.txt').read_text(), '0\n')

    def test_existing_symlink_is_not_followed(self):
        target = self.root / 'protected'
        target.write_text('preserve')
        (self.output / 'probe.log').symlink_to(target)
        result = self.invoke(r"""
next() { local -n reply=$1; reply=(probe touch unwanted); }
never() { touch unwanted; }
workflow_run_local_stages "$OUTPUT" next never never
""")
        self.assertEqual(result.returncode, 125, result.stderr)
        self.assertEqual(target.read_text(), 'preserve')
        self.assertFalse((self.root / 'unwanted').exists())

    def test_infrastructure_failure_after_success_and_after_prior_failure(self):
        for previous in (0, 6):
            with self.subTest(previous=previous):
                for path in self.output.iterdir():
                    path.unlink()
                result = self.invoke(r"""
index=0
next() {
    local -n reply=$1
    if (( index == 0 )); then reply=(first bash -c 'exit "$PREVIOUS"');
    else return 1; fi
    index=$((index + 1))
}
start() { :; }
finish() { :; }
workflow_run_local_stages "$OUTPUT" next start finish
""", PREVIOUS=str(previous))
                self.assertEqual(result.returncode, previous or 125, result.stderr)
                self.assertEqual((self.output / 'first.exit-code.txt').read_text(), f'{previous}\n')

    def test_caller_signal_trap_retains_incomplete_stage(self):
        result = self.invoke(r"""
trap 'printf "interrupted\n" >> "$EVENTS"; exit 143' TERM
next() { local -n reply=$1; reply=(cancel bash -c 'kill -TERM "$PPID"; exit 143'); }
start() { printf 'start %s\n' "$1" >> "$EVENTS"; }
finish() { printf 'unexpected finish\n' >> "$EVENTS"; }
workflow_run_local_stages "$OUTPUT" next start finish
""")
        self.assertEqual(result.returncode, 143, result.stderr)
        self.assertEqual(self.events(), ['start cancel', 'interrupted'])
        self.assertTrue((self.output / 'cancel.log').exists())
        self.assertFalse((self.output / 'cancel.exit-code.txt').exists())


class PreliminarySpecificationTests(unittest.TestCase):
    """Use the real invocation bridge, with a stub engine and validators."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix='preliminary-specification-')
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        (self.root / 'ci').mkdir()
        (self.root / 'bin').mkdir()
        shutil.copyfile(SCRIPT.parent / 'run-preliminary-specification.sh',
                        self.root / 'ci/run-preliminary-specification.sh')
        self.report = self.root / 'report path; $(touch unwanted)'
        self.calls = self.root / 'calls'
        self.env = dict(os.environ, PATH=str(self.root / 'bin') + ':' + os.environ['PATH'],
                        CALLS=str(self.calls), ENGINE_RC='0', VALIDATOR_RC='0',
                        VIGILIA_TEST_PROFILE='full', VIGILIA_EXACT_MODULE='other.module.yml',
                        VIGILIA_REGEX_SELECTOR='unrelated')
        stub = """#!/bin/sh
printf '%s\\n' "${0##*/}:$*" >> "$CALLS"
case ${0##*/} in
    vigilia) exit "$ENGINE_RC" ;;
    perl) exit "$VALIDATOR_RC" ;;
esac
"""
        for name in ('vigilia', 'perl', 'python3'):
            path = self.root / 'bin' / name
            path.write_text(stub)
            path.chmod(0o755)

    def invoke(self, stage='report-analysis-regression', **changes):
        return subprocess.run(['bash', 'ci/run-preliminary-specification.sh', stage, str(self.report)],
                              cwd=self.root, env=dict(self.env, **changes),
                              capture_output=True, text=True, timeout=20)

    def test_exact_native_invocation_and_independent_validators(self):
        result = self.invoke()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.calls.read_text().splitlines(), [
            'vigilia:--config-filename ./ci/preliminary-vigilia.config --module '
            'report-analysis-regression.module.yml --console-type linear --output-xml-junit '
            '--reporting-directory ' + str(self.report),
            'perl:ci/validate-report.pl ' + str(self.report / 'report.yml'),
            'python3:ci/validate-junit.py ' + str(self.report / 'junit.xml'),
            'python3:ci/validate-run-metadata.py ' + str(self.report / 'run.json'),
        ])
        self.assertFalse((self.root / 'unwanted').exists())
        self.assertNotEqual(self.invoke().returncode, 0)
        self.assertEqual(len(self.calls.read_text().splitlines()), 4)

    def test_failure_retains_report_and_never_accepts_invalid_report(self):
        self.assertEqual(self.invoke(ENGINE_RC='7').returncode, 7)
        self.assertTrue(self.report.is_dir())
        self.assertEqual(len(self.calls.read_text().splitlines()), 1)
        self.report.rmdir()
        self.calls.unlink()
        self.assertEqual(self.invoke(VALIDATOR_RC='9').returncode, 9)
        self.assertEqual(len(self.calls.read_text().splitlines()), 2)

    def test_invalid_module_and_existing_symlink_are_refused(self):
        self.assertEqual(self.invoke('../unwanted').returncode, 2)
        self.assertFalse(self.calls.exists())
        self.report.symlink_to(self.root / 'missing')
        self.assertEqual(self.invoke().returncode, 2)
        self.assertFalse(self.calls.exists())


# Use the actual Bash entry point and recorder, but substitute every tested
# command. No installation, Docker daemon or real Vigilia execution occurs.
@unittest.skipIf(os.geteuid() == 0, 'ci/test.sh requires a non-root caller')
class HarnessTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix='execution-harness-')
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        (self.root / 'ci').mkdir()
        (self.root / 'bin').mkdir()
        shutil.copyfile(SCRIPT, self.root / 'ci' / SCRIPT.name)
        shutil.copyfile(SCRIPT.parent / 'test.sh', self.root / 'ci/test.sh')
        runtime = Path('bin/workflow-files/local-stage-execution.bash')
        (self.root / runtime.parent).mkdir()
        shutil.copyfile(SCRIPT.parents[1] / runtime, self.root / runtime)
        (self.root / 'configured-workflows').mkdir()
        shutil.copyfile(SCRIPT.parents[1] / 'configured-workflows/ci_stage_plan.py',
                        self.root / 'configured-workflows/ci_stage_plan.py')
        stub = """#!/bin/sh
name=${0##*/}
if [ "$name" = python3 ] && [ "$1" = ci/execution_metadata.py ]; then
    if [ "${3:-}" = next ] && [ "$DISPATCH_RC" != 0 ]; then
        exit "$DISPATCH_RC"
    fi
    exec "$REAL_PYTHON" "$@"
fi
if [ "$name" = git ]; then
    printf '%s\\n' "$FAKE_SHA"
    exit 0
fi
if [ "$name" = make ] && [ "${1:-}" = check ]; then
    : > run_harness.sh.log
    : > run_harness.sh.trs
    : > test-suite.log
fi
key=${1##*/}
if [ "$name" = sudo ] && [ "${2:-}" = true ]; then
    exit "$SUDO_RC"
fi
if [ -n "$CANCEL_KEY" ] && [ "$key" = "$CANCEL_KEY" ]; then
    kill -TERM "$PPID"
    exit 143
fi
printf '%s\\n' "$name:$key" >> "$FAKE_COMMANDS"
if [ "$key" = validate-report.pl ]; then
    printf '%s\\n' "$2" > "$FAKE_COMMANDS.report-path"
fi
if [ "$key" = assurance-policy.py ] && [ "$2" = verify ]; then
    printf '%s\\n' "$@" > "$FAKE_COMMANDS.assurance-argv"
fi
case "$key" in
    run-preliminary-specification.sh)
        printf '%s\\n' "$2" >> "$FAKE_COMMANDS.native-stages"
        if [ "$2" = artifact-workflow ]; then exit "$NATIVE_RC"; fi ;;
    test-cpan-install-strict.sh) exit "$CPAN_RC" ;;
    test-download-artifacts.py) exit "$ARTIFACT_RC" ;;
    check) exit "$CHECK_RC" ;;
    validate-report.pl) exit "$REPORT_RC" ;;
    validate-junit.py) exit "$JUNIT_RC" ;;
    requirements-trace.py) exit "$REQUIREMENTS_RC" ;;
    ci/validate-run-metadata.py|validate-run-metadata.py) exit "$METADATA_RC" ;;
esac
exit 0
"""
        for name in ('python3', 'git', 'bash', 'make', 'perl', 'sudo'):
            path = self.root / 'bin' / name
            path.write_text(stub)
            path.chmod(0o755)
        for name in ('autogen.sh', 'configure'):
            path = self.root / name
            path.write_text('#!/bin/sh\nexit 0\n')
            path.chmod(0o755)
        self.env = os.environ.copy()
        for key in ('VIGILIA_EXACT_MODULE', 'VIGILIA_REGEX_SELECTOR', 'VIGILIA_TEST_PROFILE',
                    'VIGILIA_CONTINUE_INDEPENDENT', 'VIGILIA_ASSURANCE_REQUIRE_SATISFIED'):
            self.env.pop(key, None)
        self.env.update(PATH=str(self.root / 'bin') + ':' + self.env['PATH'],
                        REAL_PYTHON=sys.executable, FAKE_SHA=SHA, FAKE_COMMANDS=str(self.root / 'commands'),
                        CI_RESULTS_DIR=str(self.root / 'results'), VIGILIA_REGEX_SELECTOR='.*',
                        VIGILIA_EXECUTION_PROVIDER='local', CPAN_RC='0', ARTIFACT_RC='0', CHECK_RC='0', METADATA_RC='0', CANCEL_KEY='',
                        SUDO_RC='0', REPORT_RC='0', JUNIT_RC='0', REQUIREMENTS_RC='0', DISPATCH_RC='0', NATIVE_RC='0')
        self.bash = shutil.which('bash')

    def invoke(self, *args, **changes):
        result = subprocess.run([self.bash, 'ci/test.sh', *args], cwd=self.root,
                                env=dict(self.env, **changes), capture_output=True, text=True, timeout=120)
        runs = list(Path(changes.get('CI_RESULTS_DIR', self.env['CI_RESULTS_DIR'])).glob('run.*'))
        self.assertEqual(len(runs), 1, result.stdout + result.stderr)
        run = runs[0]
        data = m.load(run / m.NAME)
        m.validate_evidence(data, [p.name for p in run.iterdir() if p.is_file()],
                            lambda name, limit: (run / name).read_bytes(), revision=SHA, provider='local')
        self.assertEqual(data['exit_code'], result.returncode, result.stdout + result.stderr)
        return result, {s['stage']: s for s in data['stages']}, data

    def test_default_fail_fast(self):
        result, stages, data = self.invoke(CPAN_RC='7', ARTIFACT_RC='9')
        self.assertEqual(result.returncode, 7)
        self.assertEqual(stages['cpan-regression']['status'], 'failed')
        self.assertEqual(stages['artifact-regression']['status'], 'not-run')
        self.assertEqual(stages['make-check']['status'], 'blocked')
        self.assertFalse(data['selection']['continue_independent'])

    def test_continuation_retains_first_failure_and_blocks_build(self):
        result, stages, data = self.invoke('--continue-independent', CPAN_RC='7', ARTIFACT_RC='9')
        self.assertEqual(result.returncode, 7)
        self.assertEqual(stages['cpan-regression']['exit_code'], 7)
        self.assertEqual(stages['artifact-regression']['exit_code'], 9)
        self.assertEqual(stages['docker-file-content-regression']['status'], 'passed')
        self.assertEqual(stages['sudo-check']['status'], 'blocked')
        self.assertEqual(stages['make-check']['status'], 'blocked')
        self.assertTrue(data['selection']['continue_independent'])

    def test_focused_success_and_evidence_collection(self):
        result, stages, data = self.invoke('--focused', '--test-only')
        self.assertEqual(result.returncode, 0)
        self.assertTrue(data['finalized'])
        self.assertEqual(stages['cpan-regression']['status'], 'skipped')
        self.assertEqual(stages['install']['status'], 'skipped')
        self.assertEqual(stages['make-check']['status'], 'passed')
        self.assertEqual(stages['evidence-verify']['status'], 'passed')
        self.assertNotIn('CI native test diagnostics', result.stderr)

    def test_native_failure_preserves_exit_and_blocks_assurance(self):
        result, stages, data = self.invoke('--focused', '--test-only', CHECK_RC='2', METADATA_RC='3')
        self.assertEqual(result.returncode, 2)
        self.assertEqual(stages['make-check']['exit_code'], 2)
        self.assertEqual(stages['validate-report']['status'], 'passed')
        self.assertEqual(stages['validate-run-metadata']['exit_code'], 3)
        self.assertEqual(stages['requirements-generate']['status'], 'blocked')
        self.assertEqual(stages['assurance-generate']['status'], 'blocked')
        self.assertEqual(stages['evidence-verify']['status'], 'passed')
        run = next((self.root / 'results').glob('run.*'))
        self.assertIn('CI native test diagnostics', result.stderr)
        self.assertIn(str(run / 'run_harness.sh.log'), result.stderr)
        self.assertIn(str(run / 'test-suite.log'), result.stderr)
        self.assertNotIn(str(run / 'report/report.yml'), result.stderr)

    def test_build_gate_failure_does_not_collect_stale_logs(self):
        (self.root / 'run_harness.sh.log').write_text('stale')
        result, stages, data = self.invoke('--focused', SUDO_RC='4')
        self.assertEqual(result.returncode, 4)
        self.assertEqual(stages['sudo-check']['status'], 'failed')
        self.assertEqual(stages['make-check']['status'], 'blocked')
        self.assertEqual((self.root / 'run_harness.sh.log').read_text(), 'stale')
        run = next((self.root / 'results').glob('run.*'))
        self.assertFalse((run / 'run_harness.sh.log').exists())
        self.assertNotIn('CI native test diagnostics', result.stderr)

    def test_report_failure_priority_and_independent_evidence(self):
        result, stages, data = self.invoke('--focused', '--test-only', REPORT_RC='4', JUNIT_RC='5', REQUIREMENTS_RC='6')
        self.assertEqual(result.returncode, 4)
        self.assertEqual(stages['validate-junit']['exit_code'], 5)
        self.assertEqual(stages['requirements-generate']['exit_code'], 6)
        self.assertEqual(stages['requirements-verify']['status'], 'blocked')
        self.assertEqual(stages['assurance-generate']['status'], 'blocked')
        self.assertEqual(stages['evidence-verify']['status'], 'passed')

    def test_dispatch_preserves_literal_paths_and_strict_policy(self):
        root = self.root / 'results with spaces; $(touch unwanted)'
        result, stages, data = self.invoke('--focused', '--test-only', CI_RESULTS_DIR=str(root),
                                          VIGILIA_ASSURANCE_REQUIRE_SATISFIED='1')
        self.assertEqual(result.returncode, 0)
        run = next(root.glob('run.*'))
        self.assertEqual((self.root / 'commands.report-path').read_text().splitlines(),
                         [str(run / 'report/report.yml')])
        self.assertEqual((self.root / 'commands.assurance-argv').read_text().splitlines(),
                         ['ci/assurance-policy.py', 'verify', str(run / 'report'), '--policy',
                          'ci/requirements/assurance-policy.json', '--catalog',
                          'ci/requirements/catalog.json', '--require-satisfied'])
        self.assertFalse((self.root / 'unwanted').exists())
        self.assertFalse((run / '.next-stage').exists())

    def test_dispatch_failure_stops_without_running_stages(self):
        result, stages, data = self.invoke('--focused', '--test-only', DISPATCH_RC='1')
        self.assertEqual(result.returncode, 125)
        self.assertEqual(stages['make-check']['status'], 'not-run')
        self.assertEqual(stages['validate-report']['status'], 'blocked')
        self.assertFalse((self.root / 'commands').exists())

    def test_term_records_interrupted_stage_without_fabricated_duration(self):
        result, stages, data = self.invoke('--focused', '--test-only', CANCEL_KEY='check')
        self.assertEqual(result.returncode, 143)
        self.assertTrue(data['finalized'])
        self.assertEqual(stages['make-check']['status'], 'cancelled')
        self.assertIsNone(stages['make-check']['duration_ns'])
        self.assertEqual(stages['validate-report']['status'], 'blocked')

    def test_successful_full_gate_with_continuation(self):
        result, stages, data = self.invoke('--continue-independent')
        self.assertEqual(result.returncode, 0)
        self.assertTrue(all(s['status'] == 'passed' for s in stages.values()))
        self.assertEqual((self.root / 'commands.native-stages').read_text().splitlines(),
                         list(m.live_plan().NATIVE_PRELIMINARY))

    def test_native_gate_failure_continues_independent_native_checks(self):
        result, stages, data = self.invoke('--test-only', '--continue-independent', NATIVE_RC='7')
        self.assertEqual(result.returncode, 7)
        self.assertEqual(stages['artifact-workflow']['exit_code'], 7)
        self.assertEqual(stages['report-analysis-regression']['status'], 'passed')
        self.assertEqual(stages['make-check']['status'], 'blocked')
        self.assertEqual((self.root / 'commands.native-stages').read_text().splitlines(),
                         list(m.live_plan().NATIVE_PRELIMINARY))


if __name__ == '__main__':
    unittest.main(verbosity=2)
