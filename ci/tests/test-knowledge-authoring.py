#!/usr/bin/env python3
"""Exercise production authoring helpers without executing project procedures."""
import json
from pathlib import Path
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[2]


def perl(code, value):
    return subprocess.run(['perl', '-MJSON::PP', '-e', code], input=json.dumps(value),
                          text=True, capture_output=True, check=True, cwd=ROOT).stdout


class GeneratorTests(unittest.TestCase):
    def test_command_round_trip(self):
        source = (ROOT / 'bin/workflow').read_text()
        renderer = source[source.index('sub _workflow_commands_2_implementation\n'):
                          source.index('# given a workflow name in one word')]
        commands = ['printf "hello"', "printf '%s' '\\path'", 'echo $HOME', 'echo a\nb']
        for count in (0, 1, 2, 3, 4):
            for language in ('python', 'perl'):
                with self.subTest(count=count, language=language):
                    generated = perl('our $global_field_project_configuration; ' + renderer +
                                     'my $a=decode_json(do { local $/; <STDIN> }); '
                                     'print _workflow_commands_2_implementation($a->[0],"none",$a->[1],"demo","run");',
                                     [language, commands[:count]])
                    if language == 'python':
                        seen = []
                        env = dict(execute_command=seen.append, execute_command_array=seen.extend)
                        exec(compile(generated, '<generated>', 'exec'), env)
                        env['demo_run']([])
                    else:
                        seen = json.loads(perl(generated + '\npackage Command; '
                            'our @seen; sub execute_shell_command {push @seen, $_[0]} '
                            'sub execute_shell_command_array {push @seen, @{$_[0]}} '
                            'demo_run([]); print JSON::PP::encode_json(\\@seen);', None))
                    self.assertEqual(seen, commands[:count])


if __name__ == '__main__':
    unittest.main(verbosity=2)
