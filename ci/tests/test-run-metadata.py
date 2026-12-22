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
        # Provenance is independent of the application's evolving help pages.
        # Execute a real native assertion from a disposable specification
        # library, retaining the source checkout as the working directory.
        specifications = self.directory / "specifications"
        specifications.mkdir()
        (specifications / "recorder.module.yml").write_text("""---
name: recorder.module.yml
description: Recorder provenance fixture
command_definitions:
  - command: /bin/printf
    arguments: ['%s', 'recorder-probe']
    command_tests:
      - description: Verify the native recorder probe
        read: {exact: recorder-probe}
        exit_code: 0
        timeout: 5
""")
        env["VIGILIA_RECORDER_FIXTURE_ROOT"] = str(self.directory)
        env["NEUROSPACES_HARNESS_OPTION_EMAIL"] = "0"
        config = self.directory / "vigilia.config"
        config.write_text('''return {
    core_directory => './',
    tests_directory => "$ENV{VIGILIA_RECORDER_FIXTURE_ROOT}/specifications",
    package => {name => 'recorder-provenance-fixture', version => 'test'},
};
''')
        report = self.directory / "real-vigilia-report"
        report.mkdir()
        result = subprocess.run(
            [str(ROOT / "bin" / "vigilia"),
             "--config-filename", str(config),
             "--module", "recorder.module.yml",
             "--reporting-directory", str(report),
             "--console-type", "linear", "--output-xml-junit"],
            capture_output=True, text=True, cwd=ROOT, env=env, check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout[-3000:])
        self.assertNotIn("STALE RESULT RECORDER LOADED", result.stderr)
        self.assertEqual(json.loads((report / "run.json").read_text())["exit_code"], 0)
        records = [json.loads(line) for line in (report / "results.jsonl").read_text().splitlines()]
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["status"], "passed")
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

    def test_git_clean_modified_and_untracked_states(self):
        repository = self.directory / "git-fixture"
        repository.mkdir()
        subprocess.run(["git", "init", "-q", str(repository)], check=True)
        subprocess.run(["git", "-C", str(repository), "config", "user.name", "CI Test"], check=True)
        subprocess.run(["git", "-C", str(repository), "config", "user.email", "ci@example.invalid"], check=True)
        (repository / "tracked.txt").write_text("original\n")
        subprocess.run(["git", "-C", str(repository), "add", "tracked.txt"], check=True)
        subprocess.run(["git", "-C", str(repository), "commit", "-qm", "initial"], check=True)
        probe = """use JSON::PP;
use Neurospaces::Tester::Provenance;
print JSON::PP->new->canonical->encode(Neurospaces::Tester::Provenance::source($ARGV[0]));
"""

        def state():
            result = subprocess.run(["perl", f"-I{PERL_LIB}", "-e", probe, str(repository)],
                                    cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            return json.loads(result.stdout)

        clean = state()
        self.assertEqual(clean["status"], "recorded")
        self.assertFalse(clean["dirty"])
        (repository / "untracked.txt").write_text("new\n")
        untracked = state()
        self.assertTrue(untracked["dirty"])
        self.assertFalse(untracked["tracked_dirty"])
        self.assertTrue(untracked["untracked"])
        (repository / "tracked.txt").write_text("updated\n")
        modified = state()
        self.assertTrue(modified["tracked_dirty"])
        self.assertTrue(modified["untracked"])

    def _docker_fixture(self, script, missing=False, snapshot=False):
        fake = self.directory / "fake-docker"
        fake.write_text(script)
        fake.chmod(0o755)
        fixture = r'''
use strict;
use warnings;
use Neurospaces::Tester::ResultRecorder;
use Neurospaces::Tester::DockerProvenance;
my ($report, $docker, $snap) = @ARGV;
my $rec = Neurospaces::Tester::ResultRecorder->new(directory => $report);
my %options = (harness_id => 'harness-1', docker_executable => $docker,
               container_name => 'fixture-container', image_name => 'test-image:latest');
my $result = $snap
    ? Neurospaces::Tester::DockerProvenance::inspect_snapshot(%options)
    : Neurospaces::Tester::DockerProvenance::inspect_container(%options);
$rec->record_docker_resource($result);
$rec->close();
$rec->finish(status => 'Finished', exit_code => 0);
'''
        result = subprocess.run(
            ["perl", f"-I{PERL_LIB}", "-e", fixture,
             str(self.directory), str(fake), "1" if snapshot else "0"],
            capture_output=True, text=True, cwd=ROOT, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(self.run_json.read_text())

    def test_docker_container_provenance_uses_immutable_inspected_ids(self):
        script = """#!/usr/bin/env python3
import json, sys
args = sys.argv[1:]
if args[:2] == ['container', 'inspect']:
    print(json.dumps({'Id': 'a' * 64, 'Image': 'sha256:' + 'b' * 64,
                      'Name': '/fixture-container',
                      'Config': {'Env': ['SECRET=do-not-record']}}))
elif args[:2] == ['image', 'inspect'] and '.RepoDigests' in args[3]:
    print(json.dumps(['example.org/project@sha256:' + 'c' * 64]))
else:
    sys.exit(1)
"""
        run = self._docker_fixture(script)
        entry = run["environment"]["docker"]["resources"][0]
        self.assertEqual(entry["status"], "recorded")
        self.assertEqual(entry["container"]["id"], "a" * 64)
        self.assertEqual(entry["image"]["id"], "sha256:" + "b" * 64)
        self.assertNotIn("SECRET", json.dumps(run))
        self.assert_valid()
        checked = subprocess.run(["python3", str(VALIDATOR),
                                  "--require-docker-provenance", str(self.run_json)],
                                 capture_output=True, text=True)
        self.assertEqual(checked.returncode, 0, checked.stderr)

    def test_docker_snapshot_image_id_is_inspected(self):
        script = """#!/usr/bin/env python3
import json, sys
args = sys.argv[1:]
if args[:2] == ['image', 'inspect'] and '.RepoDigests' not in args[3]:
    print(json.dumps({'Id': 'sha256:' + 'd' * 64}))
elif args[:2] == ['image', 'inspect']:
    print('null')
else:
    sys.exit(1)
"""
        run = self._docker_fixture(script, snapshot=True)
        entry = run["environment"]["docker"]["resources"][0]
        self.assertEqual(entry["type"], "image_snapshot")
        self.assertEqual(entry["image"]["id"], "sha256:" + "d" * 64)
        self.assert_valid()

    def test_unavailable_docker_inspection_is_explicit(self):
        run = self._docker_fixture("#!/bin/sh\nexit 1\n")
        entry = run["environment"]["docker"]["resources"][0]
        self.assertEqual(entry["status"], "unavailable")
        self.assertIn("reason", entry)
        self.assert_valid()
        checked = subprocess.run(["python3", str(VALIDATOR),
                                  "--require-docker-provenance", str(self.run_json)],
                                 capture_output=True, text=True)
        self.assertNotEqual(checked.returncode, 0)
        self.assertIn("unavailable", checked.stderr)

    def test_strict_docker_requires_nonempty_resources(self):
        self.generate()
        checked = subprocess.run(["python3", str(VALIDATOR),
                                  "--require-docker-provenance", str(self.run_json)],
                                 capture_output=True, text=True)
        self.assertNotEqual(checked.returncode, 0)
        self.assertIn("no Docker resources", checked.stderr)

    def test_modified_docker_image_id_is_rejected(self):
        script = """#!/usr/bin/env python3
import json, sys
args = sys.argv[1:]
if args[:2] == ['container', 'inspect']:
    print(json.dumps({'Id': 'a'*64, 'Image': 'sha256:' + 'b'*64}))
elif args[:2] == ['image', 'inspect']:
    print('null')
"""
        run = self._docker_fixture(script)
        run["environment"]["docker"]["resources"][0]["image"]["id"] = "tag:latest"
        self.run_json.write_text(json.dumps(run))
        self.assert_invalid("immutable image ID")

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
