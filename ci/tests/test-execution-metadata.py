#!/usr/bin/env python3
"""Validate the CI execution state model without provider or Perl dependencies."""
import copy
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
        actual = re.findall(r'^\s*run_step ([a-z0-9-]+) ', script, re.M)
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


if __name__ == '__main__':
    unittest.main(verbosity=2)
