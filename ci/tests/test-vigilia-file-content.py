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


if __name__ == "__main__":
    unittest.main(verbosity=2)
