#!/usr/bin/env python3
"""Offline regression coverage for Vigilia's dependency-light result modules."""

import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
PERL_LIB = ROOT / "perl"

FIXTURE = r'''
use strict;
use warnings;
use utf8;
use Neurospaces::Tester::ResultRecorder;
use Neurospaces::Tester::JUnit;
my ($directory, $success, $finish_status) = @ARGV;
my $recorder = Neurospaces::Tester::ResultRecorder->new(
    directory => $directory, success_directories => $success,
);
my $passed = { description => 'a successful test' };
my $failed = { description => 'a failed test' };
my $skipped = { description => 'a disabled test' };
my $flagged = { description => 'a test with an error flag' };
my $other = { description => 'another success' };
my $module = {
    name => '20_vigilia/summary.yml',
    command_definitions => [{
        command_definition_path => 'command_definitions/100-help&<.yml',
        command_tests => [$passed, $failed, $skipped, $flagged],
    }],
};
my $second_module = {
    name => '30_other/summary.yml',
    command_definitions => [{ command_tests => [$other] }],
};
$recorder->register_definitions([$module, $second_module]);
$recorder->record_test($passed, {
    status => 'passed', description => $passed->{description}, duration => 0.125,
    actual_exit_code => 0, expected_exit_code => 0,
}, { expected => 'Café & tea', seen => 'Café & tea', before_match => 'prompt: ' });
$recorder->record_test($failed, {
    status => 'failed', description => $failed->{description}, duration => 0.25,
    error => "wrong <exit> & \"status\"\x01", expected => '<0&', seen => '>1&',
});
$recorder->record_test($skipped, {
    status => 'skipped', reason => 'disabled by specification',
});
$recorder->record_test($flagged, {
    status => 'error', error => 'error flag on this test',
});
$recorder->record_test($other, {
    status => 'passed', description => $other->{description}, duration => 0.0,
});
$recorder->record_infrastructure_error({
    module_name => '20_vigilia/summary.yml',
    description => 'docker cleanup', error => 'container could not be removed',
});
$recorder->close();
Neurospaces::Tester::JUnit->generate(
    journal => $recorder->filename,
    output => "$directory/junit.xml",
    run_status => $finish_status,
);
$recorder->finish(
    status => $finish_status,
    exit_code => ($finish_status eq 'Finished' ? 1 : 2),
);
'''


def perl(*arguments, success=True):
    process = subprocess.run(
        ["perl", f"-I{PERL_LIB}", *arguments],
        cwd=ROOT, capture_output=True, text=True, check=False,
    )
    if success and process.returncode:
        raise AssertionError(f"Perl failed ({process.returncode}): {process.stderr}")
    return process


class JUnitReportTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.directory = Path(self.temporary.name)

    def generate(self, success_dirs=False, status="Finished"):
        perl("-e", FIXTURE, str(self.directory), "1" if success_dirs else "0", status)
        journal = self.directory / "results.jsonl"
        records = [json.loads(line) for line in journal.read_text().splitlines()]
        root = ET.parse(self.directory / "junit.xml").getroot()
        return records, root

    def test_completed_run_counts_and_diagnostics(self):
        records, root = self.generate()
        self.assertEqual(root.tag, "testsuites")
        self.assertEqual(
            {key: int(root.get(key)) for key in ("tests", "failures", "errors", "skipped")},
            {"tests": 6, "failures": 1, "errors": 2, "skipped": 1},
        )
        self.assertEqual(len(root.findall("testsuite")), 2)
        self.assertEqual(len(root.findall(".//testcase")), 6)
        self.assertEqual(len({record["id"] for record in records}), len(records))
        self.assertEqual(len({record["run_id"] for record in records}), 1)
        self.assertEqual(sum(r["kind"] == "infrastructure_error" for r in records), 1)
        self.assertEqual([r["status"] for r in records],
                         ["passed", "failed", "skipped", "error", "passed", "error"])
        failure = root.find(".//failure")
        self.assertIn('wrong <exit> & "status"', failure.attrib["message"])
        self.assertIn("Expected:\n<0&", failure.text)
        self.assertIn("Observed:\n>1&", failure.text)
        self.assertNotIn("\x01", failure.text)
        self.assertEqual(len(root.findall(".//skipped")), 1)
        self.assertEqual(len(root.findall(".//error")), 2)
        self.assertEqual(len(root.findall(".//testcase[@time='0.125000']")), 1)
        self.assertFalse((self.directory / "successes").exists())
        run = json.loads((self.directory / "run.json").read_text())
        self.assertEqual(run["schema_version"], 1)
        self.assertEqual(run["producer"], {"name": "vigilia"})
        self.assertEqual(run["run_id"], records[0]["run_id"])
        self.assertEqual(run["status"], "Finished")
        self.assertEqual(run["exit_code"], 1)
        self.assertTrue(run["started_at"].endswith("Z"))
        self.assertTrue(run["finished_at"].endswith("Z"))
        self.assertEqual(run["result_counts"], {
            "journal_records": 6,
            "passed": 2,
            "failed": 1,
            "skipped": 1,
            "error": 2,
            "infrastructure_errors": 1,
        })
        self.assertEqual(run["artifacts"], {
            "results_jsonl": "results.jsonl", "junit_xml": "junit.xml",
            "requirements_index": "requirements-index.json",
        })

    def test_success_directories_contain_hashed_evidence(self):
        records, _ = self.generate(success_dirs=True)
        passing = [record for record in records if record["status"] == "passed"]
        self.assertEqual(len(passing), 2)
        paths = list((self.directory / "successes").glob("*/000_summary.json"))
        self.assertEqual(len(paths), 2)
        for record in passing:
            folder = self.directory / record["success_directory"]
            self.assertTrue(folder.is_dir())
            summary = json.loads((folder / "000_summary.json").read_text())
            self.assertEqual(summary["id"], record["id"])
            self.assertEqual(summary["status"], "passed")
            for field, info in record["evidence"].items():
                evidence_bytes = (folder / info["path"]).read_bytes()
                self.assertEqual(hashlib.sha256(evidence_bytes).hexdigest(), info["sha256"])
            self.assertFalse((folder / "030_expected-minus-seen.diff").exists())
        self.assertEqual((self.directory / passing[0]["success_directory"] / "010_expected.txt")
                         .read_text(), "Café & tea")
        self.assertEqual((self.directory / passing[0]["success_directory"] / "025_before_match.txt")
                         .read_text(), "prompt: ")

    def test_ci_validator_checks_counts_and_unique_identities(self):
        _, root = self.generate()
        report = self.directory / "junit.xml"
        validator = ROOT / "ci" / "validate-junit.py"
        ok = subprocess.run(["python3", str(validator), str(report)],
                            capture_output=True, text=True)
        self.assertEqual(ok.returncode, 0, ok.stderr)
        root.set("tests", "999")
        ET.ElementTree(root).write(report, encoding="UTF-8")
        bad = subprocess.run(["python3", str(validator), str(report)],
                             capture_output=True, text=True)
        self.assertNotEqual(bad.returncode, 0)
        self.assertIn("declared", bad.stderr)

    def test_incomplete_run_cannot_report_success(self):
        records, root = self.generate(status="Interrupted")
        self.assertEqual(len(records), 6)
        self.assertEqual(root.get("tests"), "7")
        self.assertEqual(root.get("errors"), "3")
        self.assertIn("did not finish", root.find(".//testsuite[@name='<vigilia-run>']/testcase/error").text)
        run = json.loads((self.directory / "run.json").read_text())
        self.assertEqual(run["status"], "Interrupted")
        self.assertEqual(run["exit_code"], 2)

    def test_unfinalized_process_leaves_running_metadata(self):
        script = r"""
use strict;
use warnings;
use Neurospaces::Tester::ResultRecorder;
my $recorder = Neurospaces::Tester::ResultRecorder->new(directory => $ARGV[0]);
my $test = {description => 'completed before signal'};
$recorder->register_definitions([{name => 'one', command_definitions => [{
    command_tests => [$test],
}]}]);
$recorder->record_test($test, {status => 'passed'});
# Model an abrupt termination, without calling report_exit() or finish().
"""
        perl("-e", script, str(self.directory))
        metadata = json.loads((self.directory / "run.json").read_text())
        records = [json.loads(row) for row in
                   (self.directory / "results.jsonl").read_text().splitlines()]
        self.assertEqual(metadata["status"], "Running")
        self.assertIsNone(metadata["finished_at"])
        self.assertIsNone(metadata["exit_code"])
        self.assertIsNone(metadata["result_counts"])
        self.assertEqual(metadata["run_id"], records[0]["run_id"])

    def test_duplicate_identity_refused_without_clobbering_xml(self):
        records, _ = self.generate()
        xml_path = self.directory / "junit.xml"
        previous = xml_path.read_bytes()
        with (self.directory / "results.jsonl").open("a") as journal:
            journal.write(json.dumps(records[0]) + "\n")
        code = "use Neurospaces::Tester::JUnit; Neurospaces::Tester::JUnit->generate(journal=>$ARGV[0],output=>$ARGV[1]);"
        result = perl("-e", code, str(self.directory / "results.jsonl"), str(xml_path), success=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("duplicate test identifier", result.stderr)
        self.assertEqual(xml_path.read_bytes(), previous)

    def test_corrupt_and_mixed_run_journals_are_rejected(self):
        _, _ = self.generate()
        journal_path = self.directory / "results.jsonl"
        xml_path = self.directory / "new-junit.xml"
        code = "use Neurospaces::Tester::JUnit; Neurospaces::Tester::JUnit->generate(journal=>$ARGV[0],output=>$ARGV[1]);"
        records = [json.loads(line) for line in journal_path.read_text().splitlines()]
        records[1]["run_id"] = "different-run"
        journal_path.write_text("\n".join(json.dumps(r) for r in records) + "\n")
        failure = perl("-e", code, str(journal_path), str(xml_path), success=False)
        self.assertNotEqual(failure.returncode, 0)
        self.assertIn("multiple runs", failure.stderr)
        self.assertFalse(xml_path.exists())
        journal_path.write_text("{invalid JSON\n")
        failure = perl("-e", code, str(journal_path), str(xml_path), success=False)
        self.assertNotEqual(failure.returncode, 0)
        self.assertIn("malformed journal record", failure.stderr)
        self.assertFalse(xml_path.exists())


if __name__ == "__main__":
    unittest.main()
