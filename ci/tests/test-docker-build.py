#!/usr/bin/env python3
"""Offline tests of the real Docker build engine and preparation boundary."""
import hashlib
import json
import os
import errno
import fcntl
import pty
import select
from pathlib import Path
import signal
import subprocess
import tempfile
import time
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
import time
args = sys.argv[1:]
log = Path(os.environ["CALL_LOG"])
with log.open("a") as out:
    out.write(json.dumps(args) + "\n")
mode = os.environ.get("FAKE_MODE", "success")
if args[0] == "build":
    if mode in ("stream", "stream-apt"):
        if mode == "stream-apt" and "--no-cache" not in args:
            os.write(2, b"E: Failed to fetch http://mirror.example/p.deb  ")
        else:
            os.write(1, b"early-stdout\n")
            os.write(2, b"early-stderr\rpart")
        gate = Path(os.environ["STREAM_GATE"])
        deadline = time.monotonic() + 20
        while not gate.exists():
            if time.monotonic() >= deadline:
                sys.exit(98)
            time.sleep(0.02)
        if mode == "stream-apt" and "--no-cache" not in args:
            os.write(2, b"404 Not Found\n")
            sys.exit(100)
        os.write(1, b"ial-end\n\x1b[31mred\x1b[0m\n")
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
    recovery => $recovery, pull => $pull, reuse => $reuse, evidence_directory => $report);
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
        recovery => $recovery, pull => $pull, reuse => $reuse, evidence_directory => $report);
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

    def test_live_logs_inside_nonignored_context_are_rejected(self):
        self.report = self.context / "custom-report"
        self.report.mkdir()
        # The build must fail before invoking Docker, including an inspect.
        result = subprocess.run(PERL + ["-e", DRIVER, str(self.report), "normal",
                                "apt", "0", "1", "once"],
                                cwd=self.context, env=self.env, capture_output=True,
                                text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)
        record = json.loads(result.stdout)[0]
        self.assertFalse(record["ok"])
        self.assertIn("exclusion cannot be proven", record["error"])
        self.assertFalse(self.log.exists())

    def test_live_logs_inside_ignored_context_preserve_reuse(self):
        self.report = self.context / "report_live"
        self.report.mkdir()
        records, calls = self.invoke(action="twice")
        self.assertEqual(len(calls), 1)
        self.assertTrue(records[1]["reused"])
        self.validate()

    def test_dockerfile_specific_ignore_overrides_root_ignore(self):
        self.report = self.context / "report_live"
        self.report.mkdir()
        (self.context / "Dockerfile.dockerignore").write_text("nothing-ignored\n")
        result = subprocess.run(PERL + ["-e", DRIVER, str(self.report), "normal",
                                "apt", "0", "1", "once"],
                                cwd=self.context, env=self.env, capture_output=True,
                                text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(json.loads(result.stdout)[0]["ok"])
        self.assertFalse(self.log.exists())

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

    def test_dockerfiles_provision_bundled_cpan_test_dependencies(self):
        apt = ("libxml-parser-perl", "libtest-number-delta-perl", "libtest-deep-perl",
               "libproc-processtable-perl", "libparse-recdescent-perl")
        rpm = ("'perl(XML::Parser)'", "'perl(Test::Number::Delta)'", "'perl(Test::Deep)'",
               "'perl(Proc::ProcessTable)'", "'perl(Parse::RecDescent)'")
        dockerfiles = tracked_dockerfiles(ROOT)
        self.assertTrue(dockerfiles)
        for path in dockerfiles:
            with self.subTest(file=path):
                content = path.read_text()
                packages = apt if "FROM debian:" in content or "FROM ubuntu:" in content else rpm
                for package in packages:
                    self.assertIn(package, content)
        for package in apt:
            self.assertIn(package, (ROOT / "ci/install-dependencies.sh").read_text())

    def test_all_apt_dockerfiles_use_atomic_refresh(self):
        dockerfiles = tracked_dockerfiles(ROOT)
        self.assertTrue(dockerfiles, "No tracked Dockerfile specifications found")
        for path in dockerfiles:
            self.assertTrue(path.is_file(), f"Missing tracked Dockerfile: {path}")
            content = path.read_text()
            if "FROM debian:" not in content and "FROM ubuntu:" not in content:
                continue
            with self.subTest(file=path):
                # Check the whole shell instruction, not just its first
                # physical line: the last package must not absorb the cleanup
                # command as additional apt-get arguments.
                logical_lines = content.replace("\\\n", " ").splitlines()
                instructions = [line for line in logical_lines
                                if line.startswith("RUN ") and "apt-get" in line]
                for line in instructions:
                    self.assertIn("APT::Update::Error-Mode=any update &&", line)
                    self.assertRegex(line, r"\s&&\s+rm -rf /var/lib/apt/lists/\*\s*$")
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
sub report_tests_blocked { $_[0]->{blocked} += $_[1] }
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
die "blocked count not reported" unless $ctx->{reporter}->{blocked} == 1;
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


# Exercise actual reporter classes and the Docker integration without
# loading the unrelated YAML, Expect and workflow application dependencies.
# Keep the real dispatcher in its original package, too, so package
# integration regressions are caught even without the full application.
# Full CLI tests below additionally cover discovery when installed.
def reporter_driver():
    source = (ROOT / "bin/vigilia").read_text()
    def section(start, end):
        a = source.index(start)
        return source[a:source.index(end, a)]
    base = section("package Heterarch::Test::Reporting;\n", "sub _differences_report\n")
    classes = section("package Heterarch::Test::Reporting::ConsoleWindow;\n", "package Utilities;\n")
    directory_create = section("sub _reporting_directory_create\n", "sub _report_error_summary\n")
    dispatch = section("package CommandLineDispatcher;\n", "sub command_line_application_initialize\n")
    library_configuration = section("my $global_console_window_library_configuration\n",
                                    "my $global_configuration_initialized")
    image_configuration = section("sub images_build_console_configuration\n",
                                  "sub harness_command_images_build\n")
    build = section("sub _docker_build_image\n", "sub _docker_preparer\n")
    return r'''
use strict;
use warnings;
use IO::File;
use JSON::PP;
use Neurospaces::Tester::DockerBuild;
my ($dir, $mode, $tty, $twice) = @ARGV;
my $option_console_type = $mode;
# Match the dispatcher default: no invocation-time parameter overrides.
my $option_parameters = [];
my $global_fd_output;
my $global_console_width = 120;
my $global_test_report = { description => { package => { name => 'fixture' } } };
my $global_non_success_count = 0;
my $global_config = { reporting_directory => $dir };
my $global_reporter_classes = {
    linear => {class => 'Heterarch::Test::Reporting::Linear'},
    multiplexer => {class => 'Heterarch::Test::Reporting::Multiplexer'},
    status => {class => 'Heterarch::Test::Reporting::Status'},
};
my $option_docker_build_cache = 'normal';
my $option_docker_build_recovery = 'apt';
my $option_docker_build_pull = 0;
my $option_docker_build_reuse = 1;
my $docker_command_no_redirect = 'docker';
my @records;
sub docker_build_evidence_directory { return $dir }
sub record_docker_build_result {
    my ($result, %scope) = @_;
    push @records, Neurospaces::Tester::DockerBuild::evidence_record($result, $dir, %scope);
}
''' + library_configuration + image_configuration + dispatch + base + directory_create + classes + r'''
package Heterarch::Test::ExecutionContext::Harness::Docker;
''' + build + r'''
package main;
sub run_fixture {
    my ($definition, $command, $arguments, $reporter) = @_;
    $reporter->report_terminal_output("Live log: $dir/linear_log.txt\n");
    $reporter->set_progress_total($twice ? 2 : 1);
    images_build_report_progress($reporter, 0, $twice ? 2 : 1);
    my $h = bless {class => {identifier => 'fixture', docker => {
        dockerfile => 'Dockerfile', name_image => 'mock:latest'}}},
        'Heterarch::Test::ExecutionContext::Harness::Docker';
    for my $i (1 .. ($twice ? 2 : 1)) {
        $h->_docker_build_image(reporter => $reporter, scope => 'module',
                               module => "fixture-$i");
        images_build_report_progress($reporter, $i, $twice ? 2 : 1);
    }
    $reporter->end();
    $reporter->report_terminal_output("Completed fixture\n");
}
if ($tty) {
    # Exercise the cursor-control renderer using a forced terminal
    # configuration; the other cases use the production dispatcher.
    open my $console, '>&', \*STDOUT or die $!;
    my $config = images_build_console_configuration();
    $config->{plain_output} = 0;
    my $reporter = Heterarch::Test::Reporting->new_with_transcript($mode, {
        configuration => $config, fd_output => $console, image_preparation => 1,
    });
    $reporter->run_with_stdout_captured(sub { run_fixture({}, 'images-build', [], $reporter) });
}
else {
    my $help = 0;
    my $dispatcher = bless {command_configuration => {known_commands => {
        'images-build' => {executor => 'main::run_fixture', options => {'help!' => \$help}},
    }}}, 'CommandLineDispatcher';
    $dispatcher->command_line_dispatch('images-build', []);
}
open my $json, '>', "$dir/builds.json" or die $!;
print {$json} JSON::PP->new->canonical->encode(\@records);
close $json or die $!;
exit((grep { !$_->{ok} } @records) ? 1 : 0);
'''


def wait_for(predicate, process, timeout=8):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return
        if process.poll() is not None:
            raise AssertionError(f"Process exited prematurely: {process.returncode}")
        time.sleep(0.02)
    raise AssertionError("Timed out waiting for live output before releasing Docker")


def file_bytes(path):
    try:
        return path.read_bytes()
    except FileNotFoundError:
        return b""



# The test layout is distinct from image preparation. Exercise the actual
# dispatcher, status/linear/multiplexer classes and test layout without
# requiring the full engine or a Docker daemon.
def test_console_driver():
    source = (ROOT / "bin/vigilia").read_text()

    def section(start, end):
        a = source.index(start)
        return source[a:source.index(end, a)]

    return r'''
use strict;
use warnings;
use IO::File;
use IO::Handle;
my ($dir, $option_console_type, $pause, $scenario, $pending_case) = @ARGV;
$scenario //= "fixture";
$pending_case //= "normal";
# Match the dispatcher default: no invocation-time parameter overrides.
my $option_parameters = [];
# Exercise default SIGINT handling even when the test launcher inherited
# SIG_IGN (for example from a non-interactive background shell).
$SIG{'INT'} = 'DEFAULT';
my $global_fd_output;
my $global_console_width = 120;
my $global_test_report = { description => { package => { name => 'fixture' } } };
my $global_non_success_count = 0;
my $global_config = { reporting_directory => $dir };
my $global_reporter_classes = {
    linear => {class => 'Heterarch::Test::Reporting::Linear'},
    multiplexer => {class => 'Heterarch::Test::Reporting::Multiplexer'},
    status => {class => 'Heterarch::Test::Reporting::Status'},
};
''' + section("my $global_console_window_configuration\n", "my $global_configuration_initialized") + section(
        "package CommandLineDispatcher;\n", "sub command_line_application_initialize\n") + section(
        "package Heterarch::Test::Reporting;\n", "sub _differences_report\n") + section(
        "sub _global_error_add\n", "sub _report_error_add\n") + section(
        "sub _reporting_directory_create\n", "sub _report_error_summary\n") + r'''
# Stub only filesystem error-report creation. The real reporters count and
# display the resulting error using the normal error-reporting dispatch.
sub _report_error_add {
    my ($self, $arguments) = @_;
    $self->_global_error_add($arguments);
    return {};
}
''' + section("sub start\n{\n    my $self = shift;\n}", "package Heterarch::Test::Reporting::ConsoleWindow;\n") + section("package Heterarch::Test::Reporting::ConsoleWindow;\n", "package Utilities;\n") + r'''
package main;
sub run_fixture {
    my ($definition, $command, $arguments, $reporter) = @_;
    # Retain discovery output and captured stdout across the transition.
    $reporter->report_message('message_info', 'Discovery sentinel') if $scenario eq 'run-tests';
    print "Captured discovery sentinel\n" if $scenario eq 'run-tests';
    $global_console_window_configuration->{plain_output} = ! -t $global_fd_output;
    my %totals = (normal => 3, blocked => 4, context => -1, empty => 0,
                  inspection => undef, residual => 5);
    $reporter->configure_execution($global_console_window_configuration, 6, $totals{$pending_case});
    $reporter->start();
    if ($pending_case eq 'empty' || $pending_case eq 'inspection') {
        $reporter->report_run_summary(0, 'start', 'finish');
        $reporter->end();
        return;
    }
    $reporter->report_message('message_info', 'Starting Docker build attempt 1');
    $reporter->report_progress('progress_bar', 1); # processed, before completion notification
    $reporter->report_test_completed();
    $reporter->report_message_info('message_info', 'Recording Docker build provenance');
    $reporter->report_error_add({description => 'fixture', error => 'deliberate error',
                                 module_name => 'fixture', context_path => '1'});
    $reporter->report_test_completed();
    $reporter->report_error_add({description => 'mismatch', error => 'deliberate mismatch',
                                 module_name => 'fixture', context_path => '2', outcome => 'failed'});
    $reporter->report_test_completed();
    $reporter->report_tests_blocked(1) if $pending_case eq 'blocked';
    $reporter->report_message_end('message_command', 'End of fixture');
    if ($pause) { sleep 30; }
    print "Captured execution sentinel\n" if $scenario eq 'run-tests';
    $reporter->report_run_summary(3, '2026-12-23 21:28:42', '2026-12-23 21:35:34');
    $reporter->end();
    Heterarch::Test::Reporting::ConsoleWindow::cw_leave_active();
}
sub reportless_fixture { print "Reportless command completed\n"; }
my $help = 0;
my $dispatcher = bless {command_configuration => {known_commands => {
    fixture => {executor => 'main::run_fixture', options => {'help!' => \$help}},
    'run-tests' => {executor => 'main::run_fixture', options => {'help!' => \$help}},
    'reportless' => {executor => 'main::reportless_fixture', options => {'help!' => \$help}, reportless => 1},
}}}, 'CommandLineDispatcher';
$dispatcher->command_line_dispatch($scenario, []);
'''


class TestConsoleLayoutTests(unittest.TestCase):
    def test_transcript_single_owner_and_reportless_dispatch(self):
        with tempfile.TemporaryDirectory() as directory:
            report = Path(directory) / 'report'
            report.mkdir()
            transcript = report / 'linear_log.txt'
            def invoke(scenario, pause='0'):
                return PERL + ['-e', test_console_driver(), str(report),
                               'multiplexer', pause, scenario]
            # Sequential execution preserves discovery and runtime messages in order.
            result = subprocess.run(invoke('run-tests'), capture_output=True, timeout=15)
            self.assertEqual(result.returncode, 0, result.stderr)
            data = transcript.read_bytes()
            markers = [b'Discovery sentinel', b'Captured discovery sentinel',
                       b'Starting Docker build attempt 1', b'Captured execution sentinel']
            self.assertEqual([data.count(marker) for marker in markers], [1] * len(markers))
            self.assertEqual([data.index(marker) for marker in markers],
                             sorted(data.index(marker) for marker in markers))
            self.assertNotIn(b'\0', data)
            inode = transcript.stat().st_ino
            child = subprocess.run(invoke('reportless'), capture_output=True, timeout=10)
            self.assertEqual(child.returncode, 0, child.stderr)
            self.assertIn(b'Reportless command completed', child.stdout)
            self.assertEqual(transcript.read_bytes(), data)
            self.assertEqual(transcript.stat().st_ino, inode)
            # A real competing dispatcher cannot reset an active report tree.
            with (Path(directory) / 'out').open('wb') as out, (Path(directory) / 'err').open('wb') as err:
                owner = subprocess.Popen(invoke('run-tests', '1'), stdout=out, stderr=err)
                try:
                    wait_for(lambda: b'End of fixture' in file_bytes(transcript)
                             and b'Captured execution sentinel' not in file_bytes(transcript), owner)
                    before = transcript.read_bytes()
                    inode = transcript.stat().st_ino
                    refused = subprocess.run(invoke('run-tests'), capture_output=True, timeout=10)
                    self.assertNotEqual(refused.returncode, 0)
                    self.assertIn(b'reporting directory is already in use', refused.stderr)
                    child = subprocess.run(invoke('reportless'), capture_output=True, timeout=10)
                    self.assertEqual(child.returncode, 0, child.stderr)
                    self.assertEqual(transcript.read_bytes(), before)
                    self.assertEqual(transcript.stat().st_ino, inode)
                finally:
                    owner.terminate()
                    owner.wait(timeout=10)
            # Lock is released even after termination; sequential reuse still works.
            result = subprocess.run(invoke('run-tests'), capture_output=True, timeout=15)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertNotIn(b'\0', transcript.read_bytes())

    def test_information_is_reserved_for_completed_tests_and_errors(self):
        for mode in ('status', 'multiplexer'):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as directory:
                result = subprocess.run(PERL + ['-e', test_console_driver(), directory, mode, '0'],
                                        capture_output=True, timeout=15, check=False)
                self.assertEqual(result.returncode, 0, result.stderr)
                lines = result.stdout.decode().splitlines()
                counts = [line.strip() for line in lines if line.startswith('Information:')]
                self.assertEqual(counts, [
                    'Information: 0 test(s) executed, 3 pending; 0 failure(s), 0 error(s) encountered',
                    'Information: 1 test(s) executed, 2 pending; 0 failure(s), 0 error(s) encountered',
                    'Information: 1 test(s) executed, 2 pending; 0 failure(s), 1 error(s) encountered',
                    'Information: 2 test(s) executed, 1 pending; 0 failure(s), 1 error(s) encountered',
                    'Information: 2 test(s) executed, 1 pending; 1 failure(s), 1 error(s) encountered',
                    'Information: 3 test(s) executed, 0 pending; 1 failure(s), 1 error(s) encountered',
                ])
                self.assertIn('Activity: Starting Docker build attempt 1', [line.strip() for line in lines])
                self.assertIn('Activity: Recording Docker build provenance', [line.strip() for line in lines])
                self.assertIn('Activity: End of fixture', [line.strip() for line in lines])
                summary = [line.strip() for line in lines]
                activity = summary.index('Activity: Total of 3 test(s) (encountered 1 failure(s), 1 error(s) in total)')
                self.assertEqual(summary[activity + 1:activity + 3], [
                    'Started at: 2026-12-23 21:28:42',
                    'Finished at: 2026-12-23 21:35:34',
                ])
                if mode == 'multiplexer':
                    transcript = (Path(directory) / 'linear_log.txt').read_text()
                    self.assertIn('Starting Docker build attempt 1', transcript)
                    self.assertIn('Recording Docker build provenance', transcript)
                    self.assertNotIn('test(s) executed', transcript)
                    self.assertIn('Total of 3 test(s) (encountered 1 failure(s), 1 error(s) in total)\n'
                                  ' Started at: 2026-12-23 21:28:42,\n'
                                  'Finished at: 2026-12-23 21:35:34.\n', transcript)

    def test_pending_counts_for_blocked_unknown_empty_and_inspection(self):
        for mode in ('status', 'multiplexer'):
            for case, initial, final in (
                ('blocked', '0 test(s) executed, 4 pending;', '3 test(s) executed, 0 pending, 1 blocked;'),
                ('context', '0 test(s) executed, unknown pending;', '3 test(s) executed, 0 pending;'),
                ('empty', '0 test(s) executed, 0 pending;', '0 test(s) executed, 0 pending;'),
                ('inspection', '0 test(s) executed;', '0 test(s) executed;'),
                ('residual', '0 test(s) executed, 5 pending;', '3 test(s) executed, 0 pending, 2 not executed;'),
            ):
                with self.subTest(mode=mode, case=case), tempfile.TemporaryDirectory() as directory:
                    result = subprocess.run(PERL + ['-e', test_console_driver(), directory,
                                                     mode, '0', 'fixture', case],
                                            capture_output=True, timeout=15, check=False)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    counts = [line for line in result.stdout.decode().splitlines()
                              if line.startswith('Information:')]
                    self.assertTrue(counts[0].startswith('Information: ' + initial), counts)
                    self.assertTrue(counts[-1].startswith('Information: ' + final), counts)
                    if case == 'blocked':
                        self.assertIn('Information: 3 test(s) executed, 1 pending; 1 failure(s), 1 error(s) encountered', counts)
                    if case == 'context':
                        self.assertTrue(all('unknown pending;' in line for line in counts[:-1]), counts)

    def test_linear_output_is_unchanged(self):
        with tempfile.TemporaryDirectory() as directory:
            result = subprocess.run(PERL + ['-e', test_console_driver(), directory, 'linear', '0'],
                                    capture_output=True, timeout=15, check=False)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn(b'Starting Docker build attempt 1', result.stdout)
            self.assertIn(b'Recording Docker build provenance', result.stdout)
            self.assertIn(b'*** Failure 2: deliberate mismatch', result.stdout)
            self.assertIn(b'*** Error 1: deliberate error', result.stdout)
            self.assertNotIn(b'Information:', result.stdout)
            self.assertNotIn(b'Activity:', result.stdout)
            self.assertIn(b'Total of 3 test(s) (encountered 1 failure(s), 1 error(s) in total)\n'
                          b' Started at: 2026-12-23 21:28:42,\n'
                          b'Finished at: 2026-12-23 21:35:34.\n', result.stdout)


    def terminal_output(self, mode, interrupt):
        with tempfile.TemporaryDirectory() as directory:
            master, slave = pty.openpty()
            process = None
            output = bytearray()
            try:
                process = subprocess.Popen(
                    PERL + ['-e', test_console_driver(), directory, mode, str(int(interrupt))],
                    stdin=slave, stdout=slave, stderr=slave, start_new_session=True)
                os.close(slave)
                slave = None
                deadline = time.monotonic() + 10
                sent = False
                while time.monotonic() < deadline:
                    if not select.select([master], [], [], 0.1)[0]:
                        continue
                    try:
                        chunk = os.read(master, 65536)
                    except OSError as error:
                        if error.errno == errno.EIO:  # Linux PTY after slave closes
                            break
                        raise
                    if not chunk:
                        break
                    output.extend(chunk)
                    # Wait until the Activity row has been printed and the
                    # renderer has returned the cursor to its origin.
                    if interrupt and not sent and b'End of fixture\r' + b'\x1b[A' * 9 in output:
                        # Give the fixture time to leave its flushed output
                        # operation and enter the deliberate idle period.
                        time.sleep(0.05)
                        process.send_signal(signal.SIGINT)
                        sent = True
                else:
                    self.fail(f'PTY did not close: {bytes(output)!r}')
                rc = process.wait(timeout=5)
                if interrupt:
                    self.assertTrue(sent, bytes(output))
                    self.assertIn(rc, (-signal.SIGINT, 130), bytes(output))
                else:
                    self.assertEqual(rc, 0, bytes(output))
                return bytes(output)
            finally:
                if process is not None and process.poll() is None:
                    process.kill()
                    process.wait(timeout=5)
                if slave is not None:
                    os.close(slave)
                os.close(master)

    def test_sigint_moves_cursor_below_deepest_displayed_row(self):
        for mode in ('status', 'multiplexer'):
            with self.subTest(mode=mode):
                output = self.terminal_output(mode, interrupt=True)
                # Last Issue is row 13, and the cursor is back on row zero.
                # Move to row 14 without clearing the recorded diagnostics.
                self.assertTrue(output.endswith(b'\r' + b'\r\n' * 14), output)
                self.assertIn(b'Last Issue:', output)
                self.assertNotIn(b'Finished: Done', output)

    def test_normal_completion_does_not_move_cursor_twice(self):
        for mode in ('status', 'multiplexer'):
            with self.subTest(mode=mode):
                output = self.terminal_output(mode, interrupt=False)
                self.assertTrue(output.endswith(b'Finished: Done\r\n'), output)
                # Each summary field occupies a distinct physical row and
                # returns the cursor to the origin before the next update.
                for row, message in (
                    (9, b'   Activity: Total of 3 test(s) (encountered 1 failure(s), 1 error(s) in total)'),
                    (10, b' Started at: 2026-12-23 21:28:42'),
                    (11, b'Finished at: 2026-12-23 21:35:34'),
                ):
                    self.assertIn(b'\r\n' * row + b'\x1b[2K\r' + message
                                  + b'\r' + b'\x1b[A' * row, output)

class LiveReportingTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.context = self.root / "source"
        self.context.mkdir()
        (self.context / "Dockerfile").write_text("FROM scratch\n")
        self.report = self.root / "report"
        self.report.mkdir()
        self.gate = self.root / "release-docker"
        self.console = self.root / "console.txt"
        self.stderr = self.root / "stderr.txt"
        docker = self.root / "docker"
        docker.write_text(FAKE_DOCKER)
        docker.chmod(0o755)
        self.env = dict(os.environ, PATH=f"{self.root}:{os.environ['PATH']}",
                        CALL_LOG=str(self.root / "calls.jsonl"),
                        TAG_CHANGED=str(self.root / "tag-changed"),
                        STREAM_GATE=str(self.gate))

    def start(self, console, mode="stream", tty=False, twice=False):
        with self.console.open("wb") as out, self.stderr.open("wb") as err:
            process = subprocess.Popen(PERL + ["-e", reporter_driver(), str(self.report),
                console, str(int(tty)), str(int(twice))], cwd=self.context,
                env=dict(self.env, FAKE_MODE=mode), stdout=out, stderr=err,
                start_new_session=True)
        self.addCleanup(self.stop, process)
        return process

    @staticmethod
    def stop(process):
        if process.poll() is None:
            os.killpg(process.pid, signal.SIGKILL)
            process.wait(timeout=5)

    def verify_logs(self, record, expected):
        self.assertEqual(len(record["attempts"]), len(expected))
        for attempt, data in zip(record["attempts"], expected):
            log = attempt["log"]
            content = (self.report / log["path"]).read_bytes()
            self.assertEqual(content, data)
            self.assertEqual(log["sha256"], hashlib.sha256(data).hexdigest())
            self.assertEqual(log["size"], len(data))
        self.assertEqual(list(self.report.glob("docker-builds/*.partial")), [])

    def check_live_mode(self, console, tty=False):
        process = self.start(console, tty=tty)
        transcript = self.report / "linear_log.txt"
        partial = self.report / "docker-builds/build-000001-attempt-01.log.partial"
        early = b"early-stdout\nearly-stderr\rpart"
        try:
            wait_for(lambda: early in file_bytes(transcript)
                     and early == file_bytes(partial)
                     and (b"early-" if console == "linear" else b"Status:") in
                         file_bytes(self.console), process)
        except AssertionError as error:
            self.fail(f"{error}\n{file_bytes(self.stderr)!r}\n{file_bytes(self.console)!r}")
        self.assertIsNone(process.poll())
        self.gate.touch()
        self.assertEqual(process.wait(timeout=10), 0, file_bytes(self.stderr))
        self.assertEqual(file_bytes(transcript).count(early), 1)
        self.assertIn(b"1/1 image preparation requests completed", file_bytes(transcript))
        self.assertIn(b"Verifying immutable Docker image ID", file_bytes(transcript))
        self.assertIn(b"Completed fixture", file_bytes(transcript))
        raw = early + b"ial-end\n\x1b[31mred\x1b[0m\nimage built\n"
        records = json.loads((self.report / "builds.json").read_text())
        self.verify_logs(records[0], [raw])
        screen = file_bytes(self.console)
        if console == "linear":
            self.assertIn(raw, screen)
            self.assertEqual(screen.count(early), 1)
        else:
            self.assertIn(b"Status:", screen)
            self.assertNotIn(b"\x1b[31m", screen)
            if tty:
                self.assertIn(b"\x1b[2K", screen)
            else:
                self.assertNotIn(b"\x1b", screen)

    def test_live_linear(self):
        self.check_live_mode("linear")

    def test_live_multiplexer(self):
        self.check_live_mode("multiplexer")

    def test_live_status(self):
        self.check_live_mode("status")

    def test_terminal_status_renderer(self):
        self.check_live_mode("multiplexer", tty=True)

    def test_recovery_and_reuse_do_not_duplicate_attempt_logs(self):
        process = self.start("linear", mode="stream-apt", twice=True)
        partial = self.report / "docker-builds/build-000001-attempt-01.log.partial"
        try:
            wait_for(lambda: b"Failed to fetch" in file_bytes(partial), process)
        except AssertionError as error:
            self.fail(f"{error}: {file_bytes(self.stderr)!r}")
        self.gate.touch()
        self.assertEqual(process.wait(timeout=10), 0, file_bytes(self.stderr))
        records = json.loads((self.report / "builds.json").read_text())
        failed = b"E: Failed to fetch http://mirror.example/p.deb  404 Not Found\n"
        success = b"early-stdout\nearly-stderr\rpartial-end\n\x1b[31mred\x1b[0m\nimage built\n"
        self.verify_logs(records[0], [failed, success])
        self.assertTrue(records[1]["reused"])
        self.assertEqual(records[1]["attempts"], [])
        transcript = (self.report / "linear_log.txt").read_bytes()
        self.assertEqual(transcript.count(failed), 1)
        self.assertEqual(transcript.count(success), 1)
        self.assertIn(b"Retrying Docker build once with --no-cache", transcript)
        self.assertIn(b"Reusing Docker build", transcript)

    def test_interruption_preserves_only_partial_evidence(self):
        process = self.start("status")
        partial = self.report / "docker-builds/build-000001-attempt-01.log.partial"
        try:
            wait_for(lambda: b"early-stderr" in file_bytes(partial), process)
        except AssertionError as error:
            self.fail(f"{error}: {file_bytes(self.stderr)!r}")
        os.killpg(process.pid, signal.SIGTERM)
        self.assertNotEqual(process.wait(timeout=5), 0)
        self.assertIn(b"early-stdout", file_bytes(partial))
        self.assertIn(b"early-stdout", file_bytes(self.report / "linear_log.txt"))
        self.assertFalse(partial.with_suffix("").exists())
        self.assertFalse((self.report / "builds.json").exists())

    def test_modified_partial_log_is_not_published(self):
        driver = r'''
use Neurospaces::Tester::DockerBuild;
my $dir = shift;
my $result = Neurospaces::Tester::DockerBuild->build(
    dockerfile => 'Dockerfile', image => 'mock:latest', evidence_directory => $dir);
open my $f, '>>', "$dir/docker-builds/build-000001-attempt-01.log.partial" or die $!;
print {$f} 'tampered'; close $f;
Neurospaces::Tester::DockerBuild::evidence_record($result, $dir);
'''
        process = subprocess.run(PERL + ["-e", driver, str(self.report)],
                    cwd=self.context, env=dict(self.env, FAKE_MODE="success"),
                    capture_output=True, timeout=10)
        self.assertNotEqual(process.returncode, 0)
        self.assertIn(b"differs from captured output", process.stderr)
        self.assertFalse((self.report / "docker-builds/build-000001-attempt-01.log").exists())
        self.assertTrue((self.report / "docker-builds/build-000001-attempt-01.log.partial").exists())

    def test_idle_heartbeat_and_split_apt_marker(self):
        # Small test interval only; the user-facing default is 30 seconds.
        driver = r'''
use Neurospaces::Tester::DockerBuild;
$| = 1;
my $r = Neurospaces::Tester::DockerBuild->build(
    dockerfile => 'Dockerfile', image => 'mock:latest', reuse => 0,
    idle_interval => 0.1, on_event => sub { print $_[0]->{kind}, "\n" });
exit($r->{ok} ? 0 : 1);
'''
        with self.console.open("wb") as out, self.stderr.open("wb") as err:
            process = subprocess.Popen(PERL + ["-e", driver], cwd=self.context,
                env=dict(self.env, FAKE_MODE="stream-apt"), stdout=out, stderr=err,
                start_new_session=True)
        self.addCleanup(self.stop, process)
        wait_for(lambda: b"idle\n" in file_bytes(self.console), process)
        self.assertIsNone(process.poll())
        self.gate.touch()
        self.assertEqual(process.wait(timeout=10), 0, file_bytes(self.stderr))
        self.assertIn(b"retry\n", file_bytes(self.console))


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

    def test_nested_reportless_commands_preserve_active_transcript(self):
        gate = self.root / 'transcript-gate'
        probe = self.context / 'transcript-probe.py'
        probe.write_text('import pathlib, sys, time\n'
                         'print("nested-test-prefix", flush=True)\n'
                         'deadline = time.monotonic() + 120\n'
                         'while not pathlib.Path(sys.argv[1]).exists():\n'
                         '    if time.monotonic() >= deadline: sys.exit(98)\n'
                         '    time.sleep(0.05)\n'
                         'print("nested-test-suffix", flush=True)\n')
        module = '04_transcript.module.yml'
        (self.context / 'vigilia/specifications' / module).write_text('---\n' + json.dumps({
            'name': module, 'description': 'Transcript ownership fixture',
            'command_definitions': [{'command': 'python3', 'arguments': [str(probe), str(gate)],
                'description': 'Wait for competing report operations', 'command_tests': [
                    {'description': 'Observe prefix', 'read': 'nested-test-prefix', 'timeout': 15},
                    {'description': 'Observe suffix', 'read': 'nested-test-suffix', 'timeout': 135},
                    {'description': 'Probe succeeds', 'exit_code': 0, 'timeout': 10}]}]}))
        engine = str(ROOT / 'bin/vigilia')
        args = [engine, '--console-type', 'multiplexer', '--reporting-directory', str(self.report)]
        screen, errors = self.root / 'screen', self.root / 'errors'
        transcript = self.report / 'linear_log.txt'
        with screen.open('wb') as out, errors.open('wb') as err:
            owner = subprocess.Popen(args + ['--module', module, '--output-xml-junit'],
                cwd=self.context, env=dict(self.env, FAKE_MODE='success'), stdout=out, stderr=err)
            try:
                wait_for(lambda: b'nested-test-prefix' in file_bytes(transcript), owner, timeout=30)
                before = transcript.read_bytes()
                inode = transcript.stat().st_ino
                for command in (['template-selftest'], ['report-summaries']):
                    nested = subprocess.run(args + command, cwd=self.context,
                        env=self.env, capture_output=True, timeout=25)
                    self.assertEqual(nested.returncode, 0, nested.stderr)
                    self.assertEqual(transcript.stat().st_ino, inode)
                    self.assertTrue(transcript.read_bytes().startswith(before))
                refused = subprocess.run(args + ['--show-command-tests', '--module', module],
                    cwd=self.context, env=self.env, capture_output=True, timeout=25)
                self.assertNotEqual(refused.returncode, 0, refused.stdout)
                self.assertIn(b'reporting directory is already in use', refused.stderr)
                self.assertEqual(transcript.stat().st_ino, inode)
                self.assertTrue(transcript.read_bytes().startswith(before))
                gate.touch()
                self.assertEqual(owner.wait(timeout=30), 0, file_bytes(errors) + file_bytes(screen)[-4000:])
            finally:
                if owner.poll() is None:
                    owner.kill()
                    owner.wait(timeout=10)
        data = transcript.read_bytes()
        self.assertTrue(data.startswith(before))
        self.assertNotIn(b'\0', data)
        self.assertIn(b'nested-test-suffix', data)
        for marker in (b'Live execution log:', b'Linear execution log:', b'Assertion results:',
                       b'Run metadata:', b'JUnit results:'):
            self.assertIn(marker, data)
            self.assertIn(marker, screen.read_bytes())
        metadata = json.loads((self.report / 'run.json').read_text())
        self.assertEqual(metadata['exit_code'], 0)
        # Ordinary linear runs advertise structured reports but no transcript or
        # JUnit artifact unless produced by the invocation.
        linear = self.run_vigilia('--console-type', 'linear', '--module', '03_local.module.yml',
                                  '--reporting-directory', str(self.root / 'linear'), mode='success')
        self.assertEqual(linear.returncode, 0, linear.stderr)
        self.assertNotIn('Linear execution log:', linear.stdout)
        self.assertNotIn('JUnit results:', linear.stdout)
        self.assertIn('Run metadata:', linear.stdout)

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

    def test_images_build_live_console_modes(self):
        for console in ("linear", "multiplexer", "status"):
            with self.subTest(console=console):
                base = self.root / ("report-" + console)
                gate = self.root / ("gate-" + console)
                screen = self.root / ("screen-" + console)
                errors = self.root / ("errors-" + console)
                with screen.open("wb") as out, errors.open("wb") as err:
                    process = subprocess.Popen([str(ROOT / "bin/vigilia"), "images-build",
                        "--module", "01_module.module.yml",
                        "--console" if console == "status" else "--console-type", console,
                        "--reporting-directory", str(base)],
                        cwd=self.context, env=dict(self.env, FAKE_MODE="stream",
                                                  STREAM_GATE=str(gate)),
                        stdout=out, stderr=err, start_new_session=True)
                self.addCleanup(LiveReportingTest.stop, process)
                try:
                    wait_for(lambda: any(b"early-stdout" in file_bytes(p)
                        for p in base.glob("images-build.*/linear_log.txt")) and (
                        b"early-" if console == "linear" else b"Status:") in
                        file_bytes(screen), process)
                except AssertionError as error:
                    self.fail(f"{error}: {file_bytes(errors)!r} {file_bytes(screen)!r}")
                self.assertIsNone(process.poll())
                self.assertIn(b"Live build log:", file_bytes(screen))
                self.assertTrue(list(base.glob("images-build.*/docker-builds/*.partial")))
                gate.touch()
                self.assertEqual(process.wait(timeout=15), 0, file_bytes(errors))
                runs = [path for path in base.glob("images-build.*") if path.is_dir()]
                self.assertEqual(len(runs), 1)
                run = runs[0]
                lock = run.with_name(run.name + ".vigilia.lock")
                self.assertTrue(lock.is_file())
                with lock.open("rb") as handle:
                    fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    fcntl.flock(handle, fcntl.LOCK_UN)
                self.assertIn(b"1/1 image preparation requests completed",
                              (run / "linear_log.txt").read_bytes())
                self.assertIn(b"console_type: " + console.encode(),
                              (run / "report.yml").read_bytes())
                self.assertFalse((run / "results.jsonl").exists())
                self.assertEqual(len(list((run / "docker-builds").glob("*.log"))), 1)
                self.assertEqual(list((run / "docker-builds").glob("*.partial")), [])

    def test_normal_multiplexer_docker_failure_is_logged_once(self):
        result = self.run_vigilia("--console-type", "multiplexer",
                                  "--module", "01_module.module.yml",
                                  "--reporting-directory", str(self.report), mode="compiler")
        self.assertEqual(result.returncode, 1, result.stdout[-4000:] + result.stderr)
        transcript = (self.report / "linear_log.txt").read_text()
        self.assertEqual(transcript.count("compiler returned 1; unrelated HTTP 404 Not Found"), 1)
        self.assertIn("Recording Docker build provenance", transcript)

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
