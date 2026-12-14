#!/usr/bin/env python3
"""Offline regression tests for run.json v1 and its independent validator."""

import json
import os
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

    def test_source_module_bootstrap_precedes_stale_installed_module(self):
        # Exercise the exact bootstrap from bin/vigilia without depending on
        # all other Perl modules required to start the full test harness.
        executable = (ROOT / "bin" / "vigilia").read_text()
        bootstrap = executable.split("use strict;", 1)[1].split(
            "my $loaded_mail_sender", 1
        )[0]
        checkout = self.directory / "checkout"
        bin_dir = checkout / "bin"
        source_module = checkout / "perl" / "Neurospaces" / "Tester"
        stale_module = self.directory / "stale" / "Neurospaces" / "Tester"
        for path in (bin_dir, source_module, stale_module):
            path.mkdir(parents=True, exist_ok=True)
        (source_module / "ResultRecorder.pm").write_text(
            "package Neurospaces::Tester::ResultRecorder; "
            "sub finish { return 'source' } 1;\n"
        )
        (stale_module / "ResultRecorder.pm").write_text(
            "die 'STALE RESULT RECORDER LOADED';\n"
        )
        probe = bin_dir / "vigilia-probe.pl"
        probe.write_text(
            "use strict;" + bootstrap +
            "use Neurospaces::Tester::ResultRecorder;\n" +
            "print Neurospaces::Tester::ResultRecorder->finish(), qq(\\n);\n"
        )
        env = os.environ.copy()
        env["PERL5LIB"] = str(self.directory / "stale")
        result = subprocess.run(
            ["perl", str(probe)], cwd=ROOT, env=env,
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "source")

    def test_source_executable_prefers_its_recorder_over_stale_perl5lib(self):
        # The real executable must use modules co-located with the checkout.
        # In a minimal offline test environment without the application's
        # normal Perl dependencies, the other recorder tests still run.
        prerequisites = subprocess.run(
            ["perl", "-MData::Transformator", "-MYAML::PP", "-e", "1"],
            capture_output=True, text=True, cwd=ROOT, check=False,
        )
        if prerequisites.returncode != 0:
            self.skipTest("full vigilia Perl dependencies are not installed")

        shadow = self.directory / "stale" / "Neurospaces" / "Tester"
        shadow.mkdir(parents=True)
        (shadow / "ResultRecorder.pm").write_text(
            "die 'STALE RESULT RECORDER LOADED\\n';\n"
        )
        env = os.environ.copy()
        env["PERL5LIB"] = str(self.directory / "stale") + (
            os.pathsep + env["PERL5LIB"] if env.get("PERL5LIB") else ""
        )
        report = self.directory / "real-vigilia-report"
        report.mkdir()
        result = subprocess.run(
            [str(ROOT / "bin" / "vigilia"),
             "--module", "20_vigilia/10_help/summary.yml",
             "--reporting-directory", str(report),
             "--console-type", "linear", "--output-xml-junit"],
            capture_output=True, text=True, cwd=ROOT, env=env, check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout[-3000:])
        self.assertNotIn("STALE RESULT RECORDER LOADED", result.stderr)
        self.assertEqual(json.loads((report / "run.json").read_text())["exit_code"], 0)
        self.assertEqual(invoke_validator(report / "run.json").returncode, 0)

    def test_git_source_and_actual_executor_digest(self):
        # Obtain real Git state, and hash the exact module files Perl loads.
        fixture = r'''
use strict;
use warnings;
use JSON::PP;
use Neurospaces::Tester::ResultRecorder;
use Neurospaces::Tester::JUnit;
my ($report, $source, $script) = @ARGV;
my $rec = Neurospaces::Tester::ResultRecorder->new(
    directory => $report, source_directory => $source, executor_path => $script);
$rec->close();
$rec->finish(status => 'Finished', exit_code => 0);
'''
        result = subprocess.run(
            ["perl", f"-I{PERL_LIB}", "-e", fixture,
             str(self.directory), str(ROOT), str(ROOT / "bin" / "vigilia")],
            capture_output=True, text=True, cwd=ROOT, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        record = json.loads(self.run_json.read_text())
        self.assertEqual(record["source"]["status"], "recorded")
        self.assertEqual(record["source"]["revision"], subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip())
        import hashlib
        self.assertEqual(record["executor"]["status"], "recorded")
        self.assertEqual(record["executor"]["script"]["sha256"], hashlib.sha256(
            (ROOT / "bin" / "vigilia").read_bytes()).hexdigest())
        self.assert_valid()

    def test_unavailable_source_is_explicit(self):
        # A standalone, non-Git installation is legitimate for development.
        self.generate()
        run = json.loads(self.run_json.read_text())
        self.assertEqual(run["source"]["status"], "unavailable")
        self.assertIn("reason", run["source"])
        self.assert_valid()

    def test_bad_executor_hash_is_rejected(self):
        self.test_git_source_and_actual_executor_digest()
        run = json.loads(self.run_json.read_text())
        run["executor"]["script"]["sha256"] = "not-a-sha256"
        self.run_json.write_text(json.dumps(run))
        self.assert_invalid("invalid SHA-256")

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
