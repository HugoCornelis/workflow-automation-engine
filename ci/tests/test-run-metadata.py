#!/usr/bin/env python3
"""Offline regression tests for run.json v1 and its independent validator."""

import json
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
PERL_LIB = ROOT / "perl"
VALIDATOR = ROOT / "ci" / "validate-run-metadata.py"

FIXTURE = r'''
use strict;
use warnings;
use Neurospaces::Tester::ResultRecorder;
my ($directory, $outcome, $status) = @ARGV;
my $recorder = Neurospaces::Tester::ResultRecorder->new(directory => $directory);
my $test = {description => 'a test case'};
$recorder->register_definitions([{name => 'example/summary.yml', command_definitions => [{
    command_tests => [$test],
}]}]);
$recorder->record_test($test, {status => $outcome});
$recorder->close();
$recorder->finish(status => $status,
                  exit_code => ($outcome eq 'passed' && $status eq 'Finished' ? 0 : 1));
'''


def invoke_validator(path):
    return subprocess.run(["python3", str(VALIDATOR), str(path)],
                          capture_output=True, text=True, check=False)


class RunMetadataTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.run_json = self.directory / "run.json"

    def generate(self, outcome="passed", status="Finished"):
        proc = subprocess.run(["perl", f"-I{PERL_LIB}", "-e", FIXTURE,
                               str(self.directory), outcome, status],
                              capture_output=True, text=True, cwd=ROOT, check=False)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return json.loads(self.run_json.read_text())

    def assert_valid(self):
        result = invoke_validator(self.run_json)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result

    def assert_invalid(self, phrase):
        result = invoke_validator(self.run_json)
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertIn(phrase, result.stderr)

    def test_completed_success(self):
        run = self.generate()
        self.assertEqual(run["status"], "Finished")
        self.assertEqual(run["exit_code"], 0)
        self.assertEqual(run["result_counts"]["passed"], 1)
        self.assert_valid()

    def test_completed_assertion_failure_is_valid_evidence(self):
        run = self.generate(outcome="failed")
        self.assertEqual(run["status"], "Finished")
        self.assertEqual(run["exit_code"], 1)
        self.assert_valid()

    def test_interrupted_run_is_valid_non_success_evidence(self):
        run = self.generate(outcome="passed", status="Interrupted")
        self.assertEqual(run["exit_code"], 1)
        self.assert_valid()

    def test_incomplete_run_is_rejected(self):
        self.generate()
        run = json.loads(self.run_json.read_text())
        run.update(status="Running", exit_code=None, finished_at=None)
        self.run_json.write_text(json.dumps(run))
        self.assert_invalid("not describe a finalized run")

    def test_mutated_counts_are_rejected(self):
        run = self.generate()
        run["result_counts"]["passed"] += 1
        self.run_json.write_text(json.dumps(run))
        self.assert_invalid("counts disagree")

    def test_mixed_run_journal_is_rejected(self):
        self.generate()
        journal = self.directory / "results.jsonl"
        record = json.loads(journal.read_text().strip())
        record["run_id"] = "foreign-run"
        journal.write_text(json.dumps(record) + "\n")
        self.assert_invalid("another run")

    def test_missing_journal_is_rejected(self):
        self.generate()
        (self.directory / "results.jsonl").unlink()
        self.assert_invalid("missing report artifact")

    def test_unknown_version_is_rejected(self):
        run = self.generate()
        run["schema_version"] = 2
        self.run_json.write_text(json.dumps(run))
        self.assert_invalid("schema_version")

    def test_external_artifact_symlink_is_rejected(self):
        run = self.generate()
        run["artifacts"]["report_yml"] = "external.yml"
        # Avoid creating or removing anything outside the test directory.
        (self.directory / "external.yml").symlink_to("../../outside-artifact")
        self.run_json.write_text(json.dumps(run))
        self.assert_invalid("outside reporting directory")

    def test_invalid_zero_exit_with_error_is_rejected(self):
        run = self.generate(outcome="error")
        run["exit_code"] = 0
        self.run_json.write_text(json.dumps(run))
        self.assert_invalid("exit_code 0")


if __name__ == "__main__":
    unittest.main()
