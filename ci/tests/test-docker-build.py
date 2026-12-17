#!/usr/bin/env python3
"""Offline tests of the real Docker build engine and preparation boundary."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
PERL = ["perl", f"-I{ROOT / 'perl'}"]
IMAGE_ID = "sha256:" + "1" * 64
FAKE_DOCKER = r'''#!/usr/bin/env python3
import json
import os
from pathlib import Path
import sys
args = sys.argv[1:]
log = Path(os.environ["CALL_LOG"])
with log.open("a") as out:
    out.write(json.dumps(args) + "\n")
mode = os.environ.get("FAKE_MODE", "success")
if args[0] == "build":
    if mode == "compiler":
        print("compiler returned 1; unrelated HTTP 404 Not Found", file=sys.stderr)
        sys.exit(5)
    if mode in ("apt", "apt-always") and ("--no-cache" not in args or mode == "apt-always"):
        print("E: Failed to fetch http://mirror.example/p.deb  404 Not Found", file=sys.stderr)
        sys.exit(100)
    if mode == "no-iid":
        sys.exit(0)
    Path(args[args.index("--iidfile") + 1]).write_text("sha256:" + "1" * 64 + "\n")
    print("image built")
elif args[:2] == ["image", "inspect"]:
    if args[-1].startswith("sha256:"):
        print(args[-1])
    elif mode == "stale" or Path(os.environ["TAG_CHANGED"]).exists():
        print("sha256:" + "2" * 64)
    else:
        print("sha256:" + "1" * 64)
else:
    print("unexpected Docker command: " + repr(args), file=sys.stderr)
    sys.exit(9)
'''
DRIVER = r'''
use strict;
use warnings;
use JSON::PP;
use Neurospaces::Tester::DockerBuild;
use Neurospaces::Tester::ResultRecorder;
use Neurospaces::Tester::JUnit;
my ($report, $cache, $recovery, $pull, $reuse, $action) = @ARGV;
my $rec = Neurospaces::Tester::ResultRecorder->new(directory => $report);
my @results;
my $first = Neurospaces::Tester::DockerBuild->build(
    dockerfile => 'Dockerfile', image => 'mock:latest', cache => $cache,
    recovery => $recovery, pull => $pull, reuse => $reuse);
push @results, $first;
$rec->record_docker_build(Neurospaces::Tester::DockerBuild::evidence_record(
    $first, $report, module => 'example.module.yml', scope => 'module', harness_id => 'mock'));
if ($action ne 'once') {
    if ($action eq 'change-context') {
        open my $fh, '>>', 'input.txt' or die $!;
        print {$fh} 'changed';
        close $fh;
    }
    if ($action eq 'change-tag') {
        open my $fh, '>', $ENV{TAG_CHANGED} or die $!; close $fh;
    }
    if ($action eq 'ignored') {
        open my $fh, '>>', 'report_existing/report.yml' or die $!;
        print {$fh} 'changed'; close $fh;
    }
    my $next = Neurospaces::Tester::DockerBuild->build(
        dockerfile => 'Dockerfile', image => 'mock:latest', cache => $cache,
        recovery => $recovery, pull => $pull, reuse => $reuse);
    push @results, $next;
    $rec->record_docker_build(Neurospaces::Tester::DockerBuild::evidence_record(
        $next, $report, module => 'another.module.yml', scope => 'module', harness_id => 'other'));
}
$rec->close();
$rec->finish(status => 'Finished', exit_code => (grep { !$_->{ok} } @results) ? 1 : 0);
print JSON::PP->new->canonical->encode(\@results);
'''


class DockerBuildTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.context = self.root / "source"
        self.context.mkdir()
        (self.context / "Dockerfile").write_text("FROM scratch\n")
        (self.context / "input.txt").write_text("input\n")
        (self.context / ".dockerignore").write_text("report_*/\n")
        (self.context / "report_existing").mkdir()
        (self.context / "report_existing/report.yml").write_text("old\n")
        self.report = self.root / "report"
        self.report.mkdir()
        docker = self.root / "docker"
        docker.write_text(FAKE_DOCKER)
        docker.chmod(0o755)
        self.log = self.root / "calls.jsonl"
        self.env = dict(os.environ, PATH=f"{self.root}:{os.environ['PATH']}",
                        CALL_LOG=str(self.log), TAG_CHANGED=str(self.root / "tag-changed"))

    def invoke(self, mode="success", cache="normal", recovery="apt",
               pull=0, reuse=1, action="once"):
        process = subprocess.run(PERL + ["-e", DRIVER, str(self.report), cache,
                                 recovery, str(pull), str(reuse), action],
                                 cwd=self.context, env=dict(self.env, FAKE_MODE=mode),
                                 capture_output=True, text=True, timeout=30)
        self.assertEqual(process.returncode, 0, process.stderr)
        records = json.loads(process.stdout)
        calls = [json.loads(line) for line in self.log.read_text().splitlines()]
        build_calls = [call for call in calls if call[0] == "build"]
        self.assertFalse(any(c[:2] == ["image", "prune"] for c in calls))
        return records, build_calls

    def validate(self, expected=True):
        result = subprocess.run(["python3", str(ROOT / "ci/validate-run-metadata.py"),
                                 str(self.report / "run.json")], capture_output=True, text=True)
        self.assertEqual(result.returncode == 0, expected, result.stdout + result.stderr)
        return result

    def test_normal_success_and_immutable_id(self):
        records, calls = self.invoke()
        self.assertEqual(records[0]["image_id"], IMAGE_ID)
        self.assertEqual(len(calls), 1)
        self.assertNotIn("--no-cache", calls[0])
        self.assertNotIn("--pull", calls[0])
        self.validate()

    def test_apt_failure_recovers_once_and_preserves_original_log(self):
        records, calls = self.invoke(mode="apt")
        self.assertEqual(len(calls), 2)
        self.assertNotIn("--no-cache", calls[0])
        self.assertIn("--no-cache", calls[1])
        self.assertTrue(records[0]["ok"])
        self.assertIn("404 Not Found", records[0]["attempts"][0]["output"])
        self.validate()
        run = json.loads((self.report / "run.json").read_text())
        attempts = run["environment"]["docker"]["builds"][0]["attempts"]
        self.assertEqual([a["raw_status"] for a in attempts], [100 << 8, 0])
        failed_log = self.report / attempts[0]["log"]["path"]
        self.assertIn("404 Not Found", failed_log.read_text())
        failed_log.write_text("changed")
        self.assertIn("digest/size mismatch", self.validate(False).stderr)

    def test_permanent_apt_failure_is_bounded(self):
        records, calls = self.invoke(mode="apt-always", action="twice")
        self.assertEqual(len(calls), 2)
        self.assertFalse(records[0]["ok"])
        self.assertEqual(records[1]["build_id"], records[0]["build_id"])
        self.assertTrue(records[1]["reused"])
        self.assertEqual(records[1]["attempts"], [])
        self.validate()

    def test_unrelated_failure_not_retried(self):
        records, calls = self.invoke(mode="compiler")
        self.assertFalse(records[0]["ok"])
        self.assertEqual(len(calls), 1)

    def test_recovery_disabled(self):
        records, calls = self.invoke(mode="apt", recovery="none")
        self.assertFalse(records[0]["ok"])
        self.assertEqual(len(calls), 1)

    def test_no_cache_and_pull(self):
        records, calls = self.invoke(mode="apt-always", cache="no-cache", pull=1)
        self.assertFalse(records[0]["ok"])
        self.assertEqual(len(calls), 1)
        self.assertIn("--no-cache", calls[0])
        self.assertIn("--pull", calls[0])

    def test_existing_tag_not_accepted_without_matching_iid(self):
        for mode in ("no-iid", "stale"):
            with self.subTest(mode=mode):
                # Run in a new report directory for each independent run.
                self.report = self.root / mode
                self.report.mkdir()
                if self.log.exists():
                    self.log.unlink()
                records, calls = self.invoke(mode=mode)
                self.assertFalse(records[0]["ok"])
                self.assertEqual(len(calls), 1)
                self.assertNotIn("image_id", records[0])
                self.validate()

    def test_equivalent_success_reused(self):
        records, calls = self.invoke(action="twice")
        self.assertEqual(len(calls), 1)
        self.assertTrue(records[1]["reused"])
        self.assertEqual(records[1]["build_id"], records[0]["build_id"])
        self.validate()

    def test_ignored_report_does_not_invalidate_build(self):
        records, calls = self.invoke(action="ignored")
        self.assertEqual(len(calls), 1)
        self.assertTrue(records[1]["reused"])

    def test_changed_context_not_reused(self):
        records, calls = self.invoke(action="change-context")
        self.assertEqual(len(calls), 2)
        self.assertFalse(records[1]["reused"])
        self.validate()

    def test_changed_tag_not_reused(self):
        records, calls = self.invoke(action="change-tag")
        self.assertEqual(len(calls), 2)
        self.assertFalse(records[1]["reused"])
        self.assertFalse(records[1]["ok"])
        self.validate()

    def test_reuse_disabled(self):
        records, calls = self.invoke(action="twice", reuse=0)
        self.assertEqual(len(calls), 2)
        self.assertFalse(records[1]["reused"])


def tracked_dockerfiles(root):
    """Select repository specifications, not unrelated working-tree files."""
    result = subprocess.run(
        ["git", "ls-files", "-z", "--cached", "--",
         ":(glob)vigilia/specifications/**/Dockerfile*"],
        cwd=root, check=True, stdout=subprocess.PIPE,
    )
    return [root / os.fsdecode(name)
            for name in result.stdout.split(b"\0") if name]


class AptLayerTest(unittest.TestCase):
    def test_dockerfile_inventory_excludes_editor_backups(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            specs = root / "vigilia/specifications/dockerfiles"
            specs.mkdir(parents=True)
            dockerfile = specs / "Dockerfile.example"
            dockerfile.write_text("FROM debian:bookworm\n")
            subprocess.run(["git", "init", "-q", str(root)], check=True)
            subprocess.run(["git", "add", "--", str(dockerfile)],
                           cwd=root, check=True)
            for suffix in ("~", ".orig", ".bak", ".old"):
                (specs / (dockerfile.name + suffix)).write_text("RUN apt-get update\n")
            self.assertEqual(tracked_dockerfiles(root), [dockerfile])

    def test_helper_refuses_to_install_after_index_update_failure(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            fake = path / "apt-get"
            fake.write_text('#!/bin/sh\nprintf "%s\\n" "$*" >> "$APT_LOG"\nexit 100\n')
            fake.chmod(0o755)
            log = path / "apt.log"
            helper = ROOT / "vigilia/specifications/dockerfiles/apt-install.sh"
            run = subprocess.run(["sh", str(helper), "install", "test-package"],
                                 env=dict(os.environ, PATH=f"{path}:{os.environ['PATH']}",
                                          APT_LOG=str(log)), capture_output=True)
            self.assertEqual(run.returncode, 100)
            self.assertEqual(log.read_text().splitlines(),
                             ["-o Acquire::Retries=3 -o APT::Update::Error-Mode=any update"])

    def test_all_apt_dockerfiles_use_atomic_refresh(self):
        dockerfiles = tracked_dockerfiles(ROOT)
        self.assertTrue(dockerfiles, "No tracked Dockerfile specifications found")
        for path in dockerfiles:
            self.assertTrue(path.is_file(), f"Missing tracked Dockerfile: {path}")
            content = path.read_text()
            if "FROM debian:" not in content and "FROM ubuntu:" not in content:
                continue
            with self.subTest(file=path):
                instructions = [line for line in content.splitlines()
                                if line.startswith("RUN ") and "apt-get" in line]
                for line in instructions:
                    self.assertIn("APT::Update::Error-Mode=any update &&", line)
                if "/usr/local/bin/vigilia-apt-install" not in content:
                    self.assertTrue(instructions)


# Exercise the exact production failure gate, without requiring the whole
# application's Perl dependency set. Mock the reporter and path operations,
# but use the real Docker hs_preparer, ec_examine, blocked traversal, and
# ResultRecorder/ JUnit classes. No fake success is possible for a failed scope.
class HarnessBoundaryTest(unittest.TestCase):
    def test_failed_scope_never_activates_and_records_blocked_assertions(self):
        source = (ROOT / "bin/vigilia").read_text()
        start = source.index("\nsub hs_preparer\n",
                             source.index("\npackage Heterarch::Test::ExecutionContext::Harness::Docker;"))
        end = source.index("\nsub hs_reparer\n", start)
        hs_preparer = source[start:end]
        start = source.index("\nsub ec_record_blocked\n")
        end = source.index("\nsub ec_terminate\n", start)
        examine = source[start:end]
        driver = r'''
use strict;
use warnings;
use JSON::PP;
use Neurospaces::Tester::ResultRecorder;
use Neurospaces::Tester::JUnit;
my $dir = shift;
my $global_result_recorder = Neurospaces::Tester::ResultRecorder->new(directory => $dir);
my $global_test_report = {output_format => 'executor', global => {test_counters => {
    blocked_totals => {module_definition => 0, command_definition => 0, command_test => 0}}}};
my $option_tags = [];
my $option_tag_query;
sub main::record_docker_harness_provenance {
    my %args = @_;
    die "lost preparation error" unless $args{preparation_error} eq 'failed build';
}
package Heterarch::Test::ExecutionContext::Harness::Docker;
my $docker_command_no_redirect = 'docker';
sub _docker_preparer { return \ 'failed build' }
''' + hs_preparer + r'''
package MockReporter;
sub report_message { }
sub report_message_start { }
sub report_message_info { }
package Heterarch::Test::CommandDefinition::Interactive;
sub close_pending { }
package MockExecution;
sub ec_is_selected { return 1 }
sub is_disabled { return 0 }
sub has_error_flag { return 0 }
sub get_context_path { return '1/_-1/_-1' }
sub _path_push_current { push @{$_[0]->{path}}, $_[1] }
sub _path_pop_current { pop @{$_[0]->{path}} }
sub _push_preparation_result { push @{$_[0]->{results}}, $_[1] }
sub ec_end {
    pop @{$_[0]->{path}};
    pop @{$_[0]->{results}};
}
sub ec_variable_actions_push { die "activated variables after failure" }
sub harness_identifier_push { die "activated failed harness" }
sub _preparation {
    my $self = shift;
    my $h = bless {class => {identifier => 'mock', docker => {
        name_image => 'mock', name_container => 'stale'}}, preparation => {description => 'build'}},
        'Heterarch::Test::ExecutionContext::Harness::Docker';
    my $result = $h->hs_preparer($self, 'module fixture');
    die "lost scalar reference" unless ref($result) eq 'SCALAR';
    $global_result_recorder->record_infrastructure_error({module_name => 'fixture.module.yml',
        description => 'preparation', error => $$result});
    return $result;
}
''' + examine + r'''
package main;
my $module = {name => 'fixture.module.yml', description => 'fixture', command_definitions => [
    {description => 'blocked', command_tests => [{description => 'one'}, {description => 'disabled', disabled => 1}]},
    {description => 'disabled command', disabled => 1, command_tests => [{description => 'two'}]},
]};
$global_result_recorder->register_definitions([$module]);
my $ctx = bless {path => [], results => [], reporter => bless({}, 'MockReporter')}, 'MockExecution';
die "failed scope allowed" unless $ctx->ec_examine($module) eq 'preparation failed';
die "unbalanced scope" if @{$ctx->{path}} || @{$ctx->{results}};
$global_result_recorder->close();
Neurospaces::Tester::JUnit->generate(journal => $global_result_recorder->filename,
    output => "$dir/junit.xml");
$global_result_recorder->finish(status => 'Finished', exit_code => 1);
print JSON::PP->new->encode($global_test_report);
'''
        with tempfile.TemporaryDirectory() as temp:
            process = subprocess.run(PERL + ["-e", driver, temp], capture_output=True,
                                     text=True, timeout=30)
            self.assertEqual(process.returncode, 0, process.stderr)
            rows = [json.loads(line) for line in (Path(temp) / "results.jsonl").read_text().splitlines()]
            self.assertEqual(len(rows), 2)
            self.assertEqual(rows[0]["kind"], "infrastructure_error")
            self.assertEqual(rows[1]["status"], "skipped")
            self.assertEqual(rows[1]["blocked"], 1)
            junit = ET.parse(Path(temp) / "junit.xml").getroot()
            self.assertEqual((junit.get("errors"), junit.get("skipped"), junit.get("failures")),
                             ("1", "1", "0"))


class VigiliaCliIntegrationTest(unittest.TestCase):
    """Run the actual entry point when its normal application deps are installed."""

    @classmethod
    def setUpClass(cls):
        probe = subprocess.run(["perl", "-MData::Transformator", "-MYAML::PP",
                                "-MExpect", "-e", "1"], capture_output=True)
        if probe.returncode:
            raise unittest.SkipTest("full Vigilia Perl application dependencies are not installed")

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.context = self.root / "source"
        self.context.mkdir()
        (self.context / "Dockerfile").write_text("FROM scratch\n")
        specs = self.context / "vigilia/specifications"
        specs.mkdir(parents=True)
        harness = {
            "class": {
                "identifier": "mock-harness",
                "type": "Heterarch::Test::ExecutionContext::Harness::Docker",
                "docker": {"dockerfile": "Dockerfile", "name_image": "mock:latest",
                           "name_container": "stale-container", "default_user": "test",
                           "shared_volumes": []},
            },
        }
        def write_module(name, **properties):
            # JSON is a valid YAML 1.2 mapping; no Python YAML dependency.
            (specs / name).write_text("---\n" + json.dumps(
                {"name": name, "description": name, **properties}))
        command = {"command": "/bin/echo blocked-command", "description": "must not run",
                   "command_tests": [{"description": "would be blocked", "exit_code": 0},
                                     {"description": "disabled", "disabled": 1, "exit_code": 0}]}
        write_module("01_module.module.yml", harnessing=harness, tags=["docker"],
                     command_definitions=[command])
        write_module("02_command.module.yml", tags=["docker"],
                     command_definitions=[dict(command, harnessing=harness)])
        write_module("03_local.module.yml", tags=["local"],
                     command_definitions=[{"command": "/bin/echo local-ok",
                         "description": "independent command",
                         "command_tests": [{"description": "local passes", "exit_code": 0}]}])
        (self.context / "vigilia.config").write_text(
            'return { core_directory => "./", package => {name => "mock", version => "0"} };\n')
        docker = self.root / "docker"
        docker.write_text(FAKE_DOCKER)
        docker.chmod(0o755)
        self.log = self.root / "calls.jsonl"
        self.report = self.root / "report"
        self.env = dict(os.environ, PATH=f"{self.root}:{os.environ['PATH']}",
                        CALL_LOG=str(self.log), TAG_CHANGED=str(self.root / "tag-changed"),
                        VIGILIA_DOCKER_BUILD_CACHE="normal", VIGILIA_DOCKER_BUILD_RECOVERY="apt",
                        VIGILIA_DOCKER_BUILD_PULL="0", VIGILIA_DOCKER_BUILD_REUSE="1",
                        NEUROSPACES_HARNESS_OPTION_EMAIL="0")

    def run_vigilia(self, *args, mode):
        return subprocess.run([str(ROOT / "bin/vigilia"), *args],
                              cwd=self.context, env=dict(self.env, FAKE_MODE=mode),
                              capture_output=True, text=True, timeout=90)

    def test_module_and_command_failure_block_only_affected_assertions(self):
        result = self.run_vigilia("--console-type", "linear", "--output-xml-junit",
                                  "--reporting-directory", str(self.report), mode="compiler")
        self.assertEqual(result.returncode, 1, result.stdout[-4000:] + result.stderr)
        rows = [json.loads(line) for line in (self.report / "results.jsonl").read_text().splitlines()]
        self.assertEqual(sum(r["kind"] == "infrastructure_error" for r in rows), 2)
        self.assertEqual(sum(r.get("blocked", 0) for r in rows), 2)
        self.assertEqual(sum(r["status"] == "passed" for r in rows), 1)
        self.assertEqual(len(rows), 5)
        calls = [json.loads(line) for line in self.log.read_text().splitlines()]
        self.assertEqual([call[0] for call in calls], ["build"])
        report = json.loads((self.report / "run.json").read_text())
        self.assertEqual(report["result_counts"]["skipped"], 2)
        self.assertEqual(len(report["environment"]["docker"]["builds"]), 2)
        self.assertTrue(report["environment"]["docker"]["builds"][1]["reused"])

    def test_images_build_selects_module_and_command_harness_without_running_tests(self):
        self.report.mkdir()
        sentinel = self.report / "run.json"
        sentinel.write_text("previous test evidence")
        result = self.run_vigilia("images-build", "--tags", "docker",
                                  "--reporting-directory", str(self.report), mode="success")
        self.assertEqual(result.returncode, 0, result.stdout[-4000:] + result.stderr)
        self.assertEqual(sentinel.read_text(), "previous test evidence")
        calls = [json.loads(line) for line in self.log.read_text().splitlines()]
        self.assertEqual(sum(c[0] == "build" for c in calls), 1)
        self.assertTrue(all(c[0] == "build" or c[:2] == ["image", "inspect"] for c in calls))
        builds = list(self.report.glob("images-build.*/docker-builds/*.log"))
        self.assertEqual(len(builds), 1)
        report = builds[0].parent.parent
        self.assertFalse((report / "results.jsonl").exists())
        self.assertIn("image built", builds[0].read_text())
        self.assertIn("docker_builds", (report / "report.yml").read_text())


if __name__ == "__main__":
    unittest.main(verbosity=2)
