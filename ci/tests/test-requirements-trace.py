#!/usr/bin/env python3
"""Exercise specification links through the Perl recorder and independent policy checks."""

import json
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
TRACE = ROOT / 'ci' / 'requirements-trace.py'
LIB = ROOT / 'perl'

# Three mapped test definitions; a fourth definition has no requirements.
# Only two are executed, so report distinguishes unexecuted from unmapped.
FIXTURE = r'''
use strict;
use warnings;
use Neurospaces::Tester::ResultRecorder;
my ($directory, $first_status, $second_status, $unselected) = @ARGV;
my $rec = Neurospaces::Tester::ResultRecorder->new(directory => $directory);
my $a = {description => 'one', requirements => ['WV-REQ-001']};
my $b = {description => 'two', requirements => ['WV-REQ-001', 'WV-REQ-002']};
my $c = {description => 'three', requirements => ['WV-REQ-002']};
my $d = {description => 'unmapped setup'};
$rec->set_selection_scope([]);
$rec->register_definitions([{name => 'example.module.yml', command_definitions => [{
   command_tests => [$a, $b, $c, $d],
}]}]);
$rec->record_test($a, {status => $first_status});
$rec->record_test($b, {status => $second_status});
$rec->record_test($c, {status => 'passed'}) unless $unselected;
$rec->close();
$rec->finish(status => 'Finished', exit_code =>
  ($first_status eq 'passed' && $second_status eq 'passed' ? 0 : 1));
'''


class RequirementTraceTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.report = Path(temporary.name)
        self.catalog = self.report.parent / (self.report.name + '.catalog.json')
        self.addCleanup(lambda: self.catalog.unlink(missing_ok=True))
        self.write_catalog()

    def write_catalog(self):
        self.catalog.write_text(json.dumps({
            'schema_version': 1,
            'requirements': [{'id': rid, 'statement': text} for rid, text in [
                ('WV-REQ-001', 'First requirement'),
                ('WV-REQ-002', 'Second requirement'),
                ('WV-REQ-003', 'Requirement without any mapped test'),
            ]],
        }))

    def fixture(self, first='passed', second='passed', unselected='1'):
        proc = subprocess.run(['perl', f'-I{LIB}', '-e', FIXTURE,
                               str(self.report), first, second, unselected],
                              cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)

    def command(self, action, *, require_all=False, external=False):
        args = ['python3', str(TRACE), action, str(self.report)]
        if action == 'generate' or external:
            args += ['--catalog', str(self.catalog)]
        if require_all:
            args.append('--require-all-verified')
        return subprocess.run(args, cwd=ROOT, capture_output=True, text=True)

    def build(self, first='passed', second='passed', unselected='1'):
        self.fixture(first, second, unselected)
        proc = self.command('generate')
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return json.loads((self.report / 'requirements-trace.json').read_text())

    def test_partial_run_does_not_claim_unexecuted_or_unmapped_as_verified(self):
        result = self.build()
        self.assertEqual({r['id']: r['status'] for r in result['requirements']}, {
            'WV-REQ-001': 'verified',
            'WV-REQ-002': 'not_executed',
            'WV-REQ-003': 'unmapped',
        })
        self.assertEqual(result['summary']['verified'], 1)
        self.assertEqual(self.command('verify').returncode, 0)
        self.assertNotEqual(self.command('verify', require_all=True).returncode, 0)

    def test_complete_run_and_policy_all_verified(self):
        # Unmapped requirements must remain uncovered despite all tests passing.
        result = self.build(unselected='0')
        self.assertEqual(result['requirements'][1]['status'], 'verified')
        self.assertEqual(result['requirements'][2]['status'], 'unmapped')
        self.assertNotEqual(self.command('verify', require_all=True).returncode, 0)

    def test_strict_policy_succeeds_when_entire_catalog_is_verified(self):
        catalog = json.loads(self.catalog.read_text())
        catalog['requirements'] = catalog['requirements'][:2]
        self.catalog.write_text(json.dumps(catalog))
        report = self.build(unselected='0')
        self.assertEqual(report['summary']['verified'], 2)
        self.assertEqual(self.command('verify', require_all=True, external=True).returncode, 0)

    def test_strict_policy_rejects_filtered_run_even_if_every_link_passes(self):
        catalog = json.loads(self.catalog.read_text())
        catalog['requirements'] = catalog['requirements'][:2]
        self.catalog.write_text(json.dumps(catalog))
        # Both mapped requirements pass, but the invocation was filtered.
        self.fixture(unselected='0')
        run_path = self.report / 'run.json'
        run = json.loads(run_path.read_text())
        run['selection'] = {'mode': 'filtered', 'filters': ['tags']}
        run_path.write_text(json.dumps(run))
        self.assertEqual(self.command('generate').returncode, 0)
        self.assertNotEqual(self.command('verify', require_all=True).returncode, 0)

    def test_failure_overrides_pass_and_blocks_unrelated_verification(self):
        result = self.build(first='failed', unselected='0')
        self.assertEqual(result['requirements'][0]['status'], 'failed')
        self.assertEqual(result['requirements'][1]['status'], 'blocked')
        self.assertEqual(self.command('verify').returncode, 0)

    def test_skipped_test_is_not_verified(self):
        result = self.build(first='skipped', unselected='0')
        self.assertEqual(result['requirements'][0]['status'], 'skipped')

    def test_modified_index_or_journal_fails(self):
        self.build()
        index_path = self.report / 'requirements-index.json'
        index = json.loads(index_path.read_text())
        index['tests'][0]['requirements'] = ['WV-REQ-002']
        index_path.write_text(json.dumps(index))
        self.assertNotEqual(self.command('verify').returncode, 0)

    def test_altered_report_is_rejected(self):
        self.build()
        path = self.report / 'requirements-trace.json'
        result = json.loads(path.read_text())
        result['requirements'][0]['status'] = 'verified'
        path.write_text(json.dumps(result))
        self.assertNotEqual(self.command('verify').returncode, 0)

    def test_catalog_snapshotted_and_external_catalog_pinned(self):
        self.build()
        self.assertEqual(self.command('verify').returncode, 0)
        self.catalog.write_text(self.catalog.read_text().replace('First', 'Forged'))
        self.assertEqual(self.command('verify').returncode, 0)
        self.assertNotEqual(self.command('verify', external=True).returncode, 0)

    def test_unknown_requirement_id_is_rejected(self):
        self.fixture()
        index_path = self.report / 'requirements-index.json'
        data = json.loads(index_path.read_text())
        data['tests'][0]['requirements'].append('WV-UNKNOWN-999')
        index_path.write_text(json.dumps(data))
        self.assertNotEqual(self.command('generate').returncode, 0)

    def test_duplicate_and_invalid_ids_fail_closed_before_test_execution(self):
        for value in ("['WV-REQ-001', 'WV-REQ-001']", "['invalid id']", "'WV-REQ-001'"):
            script = FIXTURE.replace("requirements => ['WV-REQ-001']", f"requirements => {value}")
            proc = subprocess.run(['perl', f'-I{LIB}', '-e', script,
                                   str(self.report), 'passed', 'passed', '1'],
                                  cwd=ROOT, capture_output=True, text=True)
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn('requirement', proc.stderr)

    def test_trace_report_not_overwritten(self):
        self.build()
        self.assertNotEqual(self.command('generate').returncode, 0)


if __name__ == '__main__':
    unittest.main(verbosity=2)
