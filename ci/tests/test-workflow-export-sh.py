#!/usr/bin/env python3
"""Focused tests of the exact native Perl shell exporter, without engine setup."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
START = '# BEGIN WORKFLOW SHELL EXPORT'
END = '# END WORKFLOW SHELL EXPORT'


def exporter_source():
    source = (ROOT / 'bin/workflow').read_text(encoding='utf-8')
    return source.split(START, 1)[1].split(END, 1)[0]


def invoke(records, roles=None, options=None, variables=None, help_text='', filename=None):
    request = dict(records=records, roles=roles or {'local': {'name': 'local', 'number': 1}},
                   options=options or {}, variables=variables or [], help=help_text,
                   filename=filename)
    code = 'package Engine; use strict; use warnings;\n' + exporter_source() + r'''
use JSON::PP;
local $/;
my $request = decode_json(<STDIN>);
my $result = export_sh_render($request->{records}, $request->{roles},
    $request->{options}, $request->{variables}, $request->{help});
export_sh_publish($request->{filename}, $result->{script}) if defined $request->{filename};
print encode_json($result);
'''
    return subprocess.run(['perl', '-e', code], input=json.dumps(request), text=True,
                          capture_output=True, check=False)


def record(source, role='local', **kwargs):
    return dict(dict(source=source, role=role, remote_prefix='', sudo_prefix='',
                     timeout_prefix='', background=False, options={}), **kwargs)


def render(records, **kwargs):
    result = invoke(records, **kwargs)
    if result.returncode:
        raise AssertionError(result.stderr)
    return json.loads(result.stdout)['script']


def replay(script, directory, *args, env=None):
    path = Path(directory) / 'procedure.sh'
    path.write_text(script, encoding='utf-8')
    return subprocess.run(['bash', str(path), *args], cwd=directory,
                          env=env, capture_output=True, text=True, check=False)


class ExportShellTests(unittest.TestCase):
    def test_dry_run_never_evaluates_shell_source(self):
        operations = ["printf x > redirected", "printf x; touch after_semicolon",
                      "true && touch after_and", "printf x | tee piped",
                      'printf "%s" "$(touch substitution)"',
                      'if true; then touch conditional; fi',
                      'for i in 1 2; do touch "loop-$i"; done']
        script = render([record(s) for s in operations])
        with tempfile.TemporaryDirectory() as tmp:
            result = replay(script, tmp, '--dry-run')
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout, ''.join('+ ' + s + '\n' for s in operations))
            self.assertEqual(sorted(p.name for p in Path(tmp).iterdir()), ['procedure.sh'])

    def test_shell_syntax_and_state(self):
        commands = ['mkdir -p "a b"', 'cd "a b"',
                    "printf '%s\\n' \"O'Brien\" '' '$HOME' '*.txt' > result",
                    'VALUE=works; printf "%s" "$VALUE" >> result',
                    'if true; then printf yes >> result; fi']
        with tempfile.TemporaryDirectory() as tmp:
            result = replay(render([record(s) for s in commands]), tmp)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual((Path(tmp) / 'a b/result').read_text(), "O'Brien\n\n$HOME\n*.txt\nworksyes")

    def test_failure_status(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = replay(render([record('false | true'), record('touch later')]), tmp)
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse((Path(tmp) / 'later').exists())


if __name__ == '__main__':
    unittest.main(verbosity=2)
