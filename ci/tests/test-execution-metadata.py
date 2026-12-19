#!/usr/bin/env python3
"""Validate the CI execution state model without provider or Perl dependencies."""
import copy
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

    def test_plan_matches_harness(self):
        import re
        script = (SCRIPT.parent / 'test.sh').read_text()
        actual = re.findall(r'^\s*run_(?:step|preliminary) ([a-z0-9-]+) ', script, re.M)
        planned = [s[0] for s in m.stage_plan(True, False)]
        self.assertEqual(actual, planned)
        self.assertEqual(len(planned), len(set(planned)))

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
        stub = """#!/bin/sh
name=${0##*/}
if [ "$name" = python3 ] && [ "$1" = ci/execution_metadata.py ]; then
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
if [ -n "$CANCEL_KEY" ] && [ "$key" = "$CANCEL_KEY" ]; then
    kill -TERM "$PPID"
    exit 143
fi
printf '%s\\n' "$name:$key" >> "$FAKE_COMMANDS"
case "$key" in
    test-cpan-install-strict.sh) exit "$CPAN_RC" ;;
    test-download-artifacts.py) exit "$ARTIFACT_RC" ;;
    check) exit "$CHECK_RC" ;;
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
                        VIGILIA_EXECUTION_PROVIDER='local', CPAN_RC='0', ARTIFACT_RC='0', CHECK_RC='0', METADATA_RC='0', CANCEL_KEY='')
        self.bash = shutil.which('bash')

    def invoke(self, *args, **changes):
        result = subprocess.run([self.bash, 'ci/test.sh', *args], cwd=self.root,
                                env=dict(self.env, **changes), capture_output=True, text=True, timeout=120)
        runs = list((self.root / 'results').glob('run.*'))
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

    def test_native_failure_preserves_exit_and_blocks_assurance(self):
        result, stages, data = self.invoke('--focused', '--test-only', CHECK_RC='2', METADATA_RC='3')
        self.assertEqual(result.returncode, 2)
        self.assertEqual(stages['make-check']['exit_code'], 2)
        self.assertEqual(stages['validate-report']['status'], 'passed')
        self.assertEqual(stages['validate-run-metadata']['exit_code'], 3)
        self.assertEqual(stages['requirements-generate']['status'], 'blocked')
        self.assertEqual(stages['assurance-generate']['status'], 'blocked')
        self.assertEqual(stages['evidence-verify']['status'], 'passed')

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


if __name__ == '__main__':
    unittest.main(verbosity=2)
