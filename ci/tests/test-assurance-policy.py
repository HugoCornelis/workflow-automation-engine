#!/usr/bin/env python3
"""Independent policy evaluation: positive, negative, and no-approval cases."""

import importlib.util
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
POLICY = ROOT / 'ci' / 'assurance-policy.py'
CATALOG = ROOT / 'ci' / 'requirements' / 'catalog.json'
SAMPLE_POLICY = ROOT / 'ci' / 'requirements' / 'assurance-policy.json'
lib = ROOT / 'perl'
spec = importlib.util.spec_from_file_location('trace_fixture', ROOT / 'ci' / 'tests' / 'test-requirements-trace.py')
fixture_module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fixture_module)


class AssurancePolicyTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.report = self.root / 'report'
        self.report.mkdir()
        self.catalog = self.root / 'catalog.json'
        self.policy = self.root / 'policy.json'
        self.catalog.write_text(json.dumps({
            'schema_version': 1,
            'requirements': [{'id': f'WV-REQ-{number:03}', 'statement': f'Requirement {number}'}
                             for number in (1, 2, 3)],
        }))
        self.set_policy([True, True, False])

    def set_policy(self, mandatory, *, unfiltered=True, successful=True, clean=False, minimum=None):
        self.policy.write_text(json.dumps({
            'schema_version': 1, 'policy_id': 'WV-POLICY-TEST-001',
            'execution': {'require_unfiltered': unfiltered,
                          'require_successful_run': successful,
                          'require_clean_source': clean},
            'requirements': [
                {'id': f'WV-REQ-{number:03}', 'mandatory': required,
                 'min_tests': 1 if minimum is None else minimum}
                for number, required in zip((1, 2, 3), mandatory)],
        }))

    def run_fixture(self, *, first='passed', second='passed', unselected='0', filtered=False):
        proc = subprocess.run(['perl', f'-I{lib}', '-e', fixture_module.FIXTURE,
                               str(self.report), first, second, unselected],
                              cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        if filtered:
            path = self.report / 'run.json'
            run = json.loads(path.read_text())
            run['selection'] = {'mode': 'filtered', 'filters': ['tags']}
            path.write_text(json.dumps(run))
        result = subprocess.run(['python3', str(ROOT / 'ci' / 'requirements-trace.py'),
                                 'generate', str(self.report), '--catalog', str(self.catalog)],
                                cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def invoke(self, action, *, strict=False, external=False, succeeds=True):
        args = ['python3', str(POLICY), action, str(self.report)]
        if action == 'generate' or external:
            args += ['--policy', str(self.policy), '--catalog', str(self.catalog)]
        if strict:
            args.append('--require-satisfied')
        result = subprocess.run(args, cwd=ROOT, capture_output=True, text=True)
        if succeeds:
            self.assertEqual(result.returncode, 0, result.stderr)
        else:
            self.assertNotEqual(result.returncode, 0, result.stdout)
        return result

    def assessment(self):
        return json.loads((self.report / 'assurance-assessment.json').read_text())

    def test_satisfied_mandatory_optional_not_automatically_approved(self):
        self.run_fixture()
        self.invoke('generate')
        result = self.assessment()
        self.assertEqual(result['verdict'], 'satisfied')
        self.assertEqual(result['claim_approval'], 'not_assessed')
        self.assertEqual(result['summary']['mandatory_satisfied'], 2)
        self.assertEqual(result['requirements'][2]['trace_status'], 'unmapped')
        self.invoke('verify', strict=True, external=True)

    def test_missing_mandatory_requirement_is_not_satisfied(self):
        self.set_policy([True, True, True])
        self.run_fixture()
        self.invoke('generate')
        self.assertEqual(self.assessment()['verdict'], 'not_satisfied')
        self.invoke('verify')  # descriptive verification succeeds
        self.invoke('verify', strict=True, succeeds=False)

    def test_unexecuted_mandatory_test_is_not_verified(self):
        self.run_fixture(unselected='1')
        self.invoke('generate')
        self.assertFalse(self.assessment()['requirements'][1]['satisfied'])
        self.invoke('verify', strict=True, succeeds=False)

    def test_filtered_invocation_is_not_policy_complete(self):
        self.run_fixture(filtered=True)
        self.invoke('generate')
        self.assertEqual(self.assessment()['verdict'], 'not_satisfied')
        self.assertFalse(self.assessment()['execution_checks']['require_unfiltered']['satisfied'])
        self.invoke('verify', strict=True, succeeds=False)

    def test_failure_blocks_mandatory_coverage(self):
        self.run_fixture(first='failed')
        self.invoke('generate')
        self.assertEqual(self.assessment()['verdict'], 'not_satisfied')
        self.invoke('verify', strict=True, succeeds=False)

    def test_minimum_distinct_tests_is_enforced(self):
        self.set_policy([True, True, False], minimum=3)
        self.run_fixture()
        self.invoke('generate')
        self.assertIn('insufficient_mapped_tests', self.assessment()['requirements'][0]['reasons'])
        self.invoke('verify', strict=True, succeeds=False)

    def test_catalog_must_be_fully_classified_and_mandatory(self):
        self.run_fixture()
        policy = json.loads(self.policy.read_text())
        policy['requirements'].pop()
        self.policy.write_text(json.dumps(policy))
        self.invoke('generate', succeeds=False)

    def test_tampering_and_external_policy_substitution_are_rejected(self):
        self.run_fixture()
        self.invoke('generate')
        self.policy.write_text(self.policy.read_text().replace('WV-POLICY-TEST-001', 'WV-POLICY-TEST-002'))
        self.invoke('verify')  # stored snapshot is still intact
        self.invoke('verify', external=True, succeeds=False)
        assessment_path = self.report / 'assurance-assessment.json'
        obj = self.assessment()
        obj['verdict'] = 'not_satisfied'
        assessment_path.write_text(json.dumps(obj))
        self.invoke('verify', succeeds=False)

    def test_already_generated_report_never_overwritten(self):
        self.run_fixture()
        self.invoke('generate')
        self.invoke('generate', succeeds=False)

    def test_require_clean_source_needs_proven_clean_baseline(self):
        self.set_policy([True, True, False], clean=True)
        self.run_fixture()
        self.invoke('generate')
        self.assertEqual(self.assessment()['verdict'], 'not_satisfied')
        self.invoke('verify', strict=True, succeeds=False)


if __name__ == '__main__':
    unittest.main(verbosity=2)
