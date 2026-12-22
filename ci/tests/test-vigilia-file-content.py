#!/usr/bin/env python3
"""Offline regression tests for reading files produced in Docker harnesses.

Exercise the actual Perl reader with a fake Docker executable.  The mock
rejects a pseudo-terminal request, as Docker does on headless CI runners.
"""

import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "bin/vigilia"
SPEC = ROOT / ("vigilia/specifications/40_workflow-automator/25_smoke/"
               "command_definitions/460_adding-more-targets-and-workflow-templates.yml")

DOCKER = r'''#!/usr/bin/env python3
import json
import os
from pathlib import Path
import sys
args = sys.argv[1:]
Path(os.environ['FAKE_DOCKER_ARGS']).write_text(json.dumps(args))
if '-it' in args or '-t' in args or '-i' in args or 'bash' in args:
    print('the input device is not a TTY', file=sys.stderr)
    sys.exit(1)
if args[:1] != ['exec'] or len(args) < 6 or args[-3] != 'cat' or args[-2] != '--':
    print('unexpected Docker read command', file=sys.stderr)
    sys.exit(2)
filename = Path(os.environ['FAKE_DOCKER_ROOT']) / args[-1]
try:
    sys.stdout.buffer.write(filename.read_bytes())
except FileNotFoundError:
    sys.exit(3)
'''


def reader_source():
    """Use the production method without loading Vigilia's unrelated modules."""
    source = SOURCE.read_text()
    start = source.index("\nsub hs_file_content_read\n")
    end = source.index("\n\nsub _docker_snapshot\n", start)
    return source[start:end]


class DockerFileReadTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        docker = self.directory / "docker"
        docker.write_text(DOCKER)
        docker.chmod(0o755)
        self.environment = dict(os.environ,
                                PATH=str(self.directory) + os.pathsep + os.environ.get("PATH", ""),
                                FAKE_DOCKER_ROOT=str(self.directory),
                                FAKE_DOCKER_ARGS=str(self.directory / "args.json"))

    def invoke_reader(self, filename, user="neurospaces"):
        driver = """
use strict;
use warnings;
package Heterarch::Test::ExecutionContext::Harness::Docker;
our $docker_command_no_redirect = 'docker';
""" + reader_source() + """
package main;
my ($path, $user) = @ARGV;
my $harness = bless {
    class => { docker => {name_container => 'test-container', default_user => 'neurospaces'} }
}, 'Heterarch::Test::ExecutionContext::Harness::Docker';
my $result = $harness->hs_file_content_read($path, {command_user => $user}, undef);
if (!defined $result) { exit 3; }
binmode(STDOUT);
print STDOUT $result;
"""
        return subprocess.run(["perl", "-e", driver, filename, user],
                              cwd=ROOT, env=self.environment, input=b"",
                              capture_output=True, check=False)

    def test_reads_raw_lf_bytes_without_tty(self):
        pathname = "./workflow-test/workflow-tests-configuration-data/targets.yml"
        path = self.directory / pathname
        path.parent.mkdir(parents=True)
        content = b"first: value\nsecond: another\n"
        path.write_bytes(content)
        result = self.invoke_reader(pathname)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, content)
        self.assertEqual(json.loads((self.directory / "args.json").read_text()),
                         ["exec", "--user", "neurospaces", "test-container", "cat", "--", pathname])

    def test_empty_file_is_not_read_failure(self):
        (self.directory / "empty.txt").write_bytes(b"")
        result = self.invoke_reader("empty.txt")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, b"")

    def test_missing_file_does_not_report_success(self):
        result = self.invoke_reader("missing-file.txt")
        self.assertEqual(result.returncode, 3)

    def test_filenames_are_not_interpreted_by_a_shell(self):
        pathname = "a file with 'quotes' and spaces.txt"
        (self.directory / pathname).write_bytes(b"data\x00more\n")
        result = self.invoke_reader(pathname, user="a-user")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, b"data\x00more\n")
        self.assertEqual(json.loads((self.directory / "args.json").read_text())[2], "a-user")

    def test_file_comparison_spec_does_not_request_terminal_crlf(self):
        content = SPEC.read_text()
        self.assertIn("application_output_file:", content)
        self.assertIn("expected_output_file:", content)
        self.assertNotIn("convert seen 0a to 0d 0a newlines", content)


class LocalFileReadTests(unittest.TestCase):
    """Use the production dispatcher with real local files and mock harnesses."""

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)

    def invoke_reader(self, filename, kind="application_output", harness="none"):
        source = SOURCE.read_text()
        start = source.index("\nsub file_content_read\n")
        end = source.index("\n\npackage ", start)
        driver = r'''
use strict;
use warnings;
package FileReader;
''' + source[start:end] + r'''
package FakeContext;
sub harness_current { $_[0]->{harness} }
sub get_command_definition { {} }
package FailedHarness;
sub hs_file_content_read { undef }
package WorkingHarness;
sub hs_file_content_read { "remote\n" }
package main;
my ($path, $kind, $mode) = @ARGV;
my $harness = $mode eq 'none' ? undef : bless {}, $mode;
my $context = bless { harness => $harness }, 'FakeContext';
my ($data, $error) = FileReader::file_content_read(undef, $kind, $context, 'test', $path);
if (defined $error) { print STDERR $error; exit 3; }
binmode(STDOUT);
print STDOUT $data;
'''
        return subprocess.run(['perl', '-e', driver, filename, kind, harness],
                              cwd=self.directory, capture_output=True, check=False)

    def test_local_application_output_preserves_literal_path_and_bytes(self):
        filename = "a file with 'quotes' and spaces.txt"
        data = b"first\nsecond\x00\xff\r\n"
        (self.directory / filename).write_bytes(data)
        result = self.invoke_reader(filename)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, data)

    def test_empty_local_file_is_valid_for_both_roles(self):
        (self.directory / 'empty').touch()
        for kind in ('application_output', 'expected_output'):
            with self.subTest(kind=kind):
                result = self.invoke_reader('empty', kind)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout, b'')

    def test_missing_local_file_is_error(self):
        result = self.invoke_reader('absent')
        self.assertEqual(result.returncode, 3)
        self.assertIn(b'cannot open file absent', result.stderr)

    def test_harness_failure_never_falls_back_to_host(self):
        (self.directory / 'observed').write_bytes(b'host')
        for harness in ('FailedHarness', 'UnsupportedHarness'):
            with self.subTest(harness=harness):
                result = self.invoke_reader('observed', harness=harness)
                self.assertEqual(result.returncode, 3)
                self.assertEqual(result.stdout, b'')

    def test_harness_application_and_local_reference_are_distinct(self):
        (self.directory / 'observed').write_bytes(b'host')
        result = self.invoke_reader('observed', harness='WorkingHarness')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, b'remote\n')
        result = self.invoke_reader('observed', 'expected_output', 'WorkingHarness')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, b'host')


# The file-comparison test obtains an error from file_content_read() and must
# not report that error separately from ct_run_complete(). Exercise the actual
# methods with a small harness and in-memory result recorder, without Docker.

def _file_test_driver():
    source = SOURCE.read_text()
    file_package = source.index('\npackage Heterarch::Test::CommandTest::Interactive::File;')
    next_package = source.index('\npackage ', file_package + 3)
    file_methods = source[file_package:next_package]
    start = source.index('\nsub ct_run_complete\n')
    end = source.index('\n\n#\n# rebless', start)
    completion = source[start:end]
    start = source.index('\nsub after_testing\n')
    end = source.index('\nsub _before_run\n', start)
    after_testing = source[start:end]
    return r'''
use strict;
use warnings;
use JSON::PP;
use Time::HiRes ();
my $global_result_recorder;
my $global_test_report = {global => {test_counters => {current => {command_test => 0}}}};
my $global_previous_command_side_effects = 0;
my $option_timings = 0;
my $option_numerical_compare = 0;
our $option_verbose = 0;
package FakeReporter;
sub report_message { }
sub report_progress { }
sub report_test_completed { $_[0]->{completed}++ }
sub report_error_add { my ($self, $record) = @_; push @{$self->{errors}}, $record; }
package FakeModule;
sub check_name { $_[0]->{name} }
package FakeHarness;
sub hs_file_content_read { my ($self, $file) = @_; return $self->{contents}{$file}; }
package FakeContext;
sub get_module_definition { $_[0]->{module} }
sub get_command_definition { $_[0]->{command} }
sub get_command_definition_path { 'command_definitions/100.yml' }
sub get_context_path { '1.1.1' }
sub harness_current { $_[0]->{harness} }
sub ec_examine { 0 }
sub ec_end { }
package FakeRecorder;
sub record_test { my ($self, $test, $properties) = @_; push @{$self->{records}}, $properties; }
package Neurospaces::Tester::Comparators;
sub numerical { die 'unexpected numerical comparison of a read error' }
package FakeExecutor;
sub ex_supports_runtime_assertions { 1 }
sub ex_ct_run { $_[1]->ct_run_command($_[0]->{context}, $_[0]) }
package Heterarch::Test::CommandTest;
''' + after_testing + completion + r'''
package Heterarch::Test::CommandTest::Interactive;
our @ISA = ('Heterarch::Test::CommandTest');
''' + file_methods + r'''
sub before_testing { }
sub check_exit_code { return $_[2] }
package main;
my ($kind, $expected_path, $observed_path) = @ARGV;
my $reporter = bless { errors => [] }, 'FakeReporter';
my $module = bless { name => 'module/summary.yml' }, 'FakeModule';
my $command = { command => 'cat file', description => 'read file' };
my $harness = bless { contents => { "$observed_path" =>
    ($kind eq 'observed-missing' || $kind eq 'both-missing' ? undef :
     ($kind eq 'mismatch' ? "wrong\n" : ($kind eq 'empty' ? '' : "expected\n"))) } }, 'FakeHarness';
my $context = bless { module => $module, command => $command,
    harness => $harness, reporter => $reporter,
    last_command_line => { command_prefix => [] } }, 'FakeContext';
my $test = bless { description => 'a file comparison', white_space => '',
    numerical_compare => ($kind eq 'observed-missing' ? 1 : 0),
    read => { application_output_file => $observed_path,
              expected_output_file => $expected_path } },
    'Heterarch::Test::CommandTest::Interactive::File';
my $executor = bless { context => $context }, 'FakeExecutor';
$global_result_recorder = bless { records => [] }, 'FakeRecorder';
$test->Heterarch::Test::CommandTest::ct_run_complete($context, $executor);
print JSON::PP->new->canonical->encode({ native_errors => $reporter->{errors},
    records => $global_result_recorder->{records},
    completed => $reporter->{completed},
    executed => $global_test_report->{global}{test_counters}{current}{command_test} });
'''


class FileOutcomeTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.expected = self.directory / 'expected.txt'
        self.expected.write_bytes(b'expected\n')

    def run_file_test(self, kind):
        if kind == 'empty':
            self.expected.write_bytes(b'')
        expected = str(self.expected if kind not in ('expected-missing', 'both-missing')
                       else self.directory / 'missing-expected.txt')
        completed = subprocess.run(
            ['perl', '-e', _file_test_driver(), kind, expected, 'observed.txt'],
            capture_output=True, text=True, cwd=ROOT, check=False)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        result = json.loads(completed.stdout)
        self.assertEqual(result['completed'], 1)
        return result

    def test_missing_observed_file_is_one_execution_error(self):
        data = self.run_file_test('observed-missing')
        self.assertEqual(data['executed'], 1)
        self.assertEqual(len(data['native_errors']), 1)
        self.assertEqual(len(data['records']), 1)
        self.assertEqual(data['records'][0]['status'], 'error')
        self.assertIn('cannot open file observed.txt', data['native_errors'][0]['error'])
        self.assertNotIn('does not match', data['native_errors'][0]['error'])

    def test_missing_expected_file_is_one_execution_error(self):
        data = self.run_file_test('expected-missing')
        self.assertEqual(len(data['native_errors']), 1)
        self.assertEqual(data['records'][0]['status'], 'error')
        self.assertIn('cannot open file', data['records'][0]['error'])

    def test_both_missing_files_report_one_test_error(self):
        data = self.run_file_test('both-missing')
        self.assertEqual(len(data['native_errors']), 1)
        self.assertEqual(data['records'][0]['status'], 'error')
        self.assertEqual(data['records'][0]['error'].count('cannot open file'), 2)

    def test_mismatch_remains_assertion_failure(self):
        data = self.run_file_test('mismatch')
        self.assertEqual(len(data['native_errors']), 1)
        self.assertEqual(data['records'][0]['status'], 'failed')
        self.assertIn('does not match', data['native_errors'][0]['error'])

    def test_matching_files_pass(self):
        data = self.run_file_test('matching')
        self.assertEqual(data['native_errors'], [])
        self.assertEqual(data['records'][0]['status'], 'passed')

    def test_empty_files_pass(self):
        data = self.run_file_test('empty')
        self.assertEqual(data['native_errors'], [])
        self.assertEqual(data['records'][0]['status'], 'passed')

if __name__ == "__main__":
    unittest.main(verbosity=2)
