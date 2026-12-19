#!/usr/bin/env python3
"""Native workflow colour regression: production package and real CLI."""
import json
import os
from pathlib import Path
import pty
import re
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
WORKFLOW = ROOT / 'bin/workflow'
SOURCE = WORKFLOW.read_text(encoding='utf-8')
SGR = re.compile(rb'\x1b\[[0-9;]*m')


def clean_env(**changes):
    env = os.environ.copy()
    for key in ('NO_COLOR', 'WORKFLOW_NO_COLOR', 'WORKFLOW_CONFIGURATION_BROWSER_RAW'):
        env.pop(key, None)
    env['TERM'] = 'xterm'
    env.update(changes)
    return env


class ColourTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix='workflow-colour-')
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.package = Path(cls.tmp.name) / 'Colour.pm'
        code = SOURCE.split('# BEGIN NATIVE COLOUR PACKAGE', 1)[1].split('\n', 1)[1]
        code = code.split('# END NATIVE COLOUR PACKAGE', 1)[0]
        cls.package.write_text(code + '\n1;\n', encoding='utf-8')

    def perl(self, code, *args, data=b'', env=None, **kwargs):
        return subprocess.run(['perl', '-e', 'require shift @ARGV; ' + code,
                               str(self.package), *map(str, args)], input=data,
                              capture_output=True, check=True, timeout=10,
                              env=env or clean_env(), **kwargs)

    def config(self, text):
        with tempfile.NamedTemporaryFile(dir=self.tmp.name, delete=False) as file:
            file.write(text.encode('utf-8'))
            return Path(file.name)

    def render(self, rules, text):
        filename = self.config(rules)
        code = ('my $c=Engine::Colour::configuration_load(shift @ARGV); '
                'die join("\\n", @{$c->{errors}}) if @{$c->{errors}}; '
                'local $/; print Engine::Colour::colourise_text($c, scalar <STDIN>);')
        return self.perl(code, filename, data=text).stdout

    def test_existing_rules(self):
        # Check the shipped fixtures, not arbitrary local conf.* files (for
        # example, editor backups or project-generated configurations).
        expected = {
            'bin/workflow-files/conf.neurospaces-configuration': 13,
            'bin/workflow-files/conf.neurospaces-workflow': 16,
            'bin/workflow-files/conf.workflow': 11,
            'configured-workflows/conf.automation-configuration': 13,
            'configured-workflows/conf.automation-workflow': 16,
            'vigilia/specifications/workflow-configurations/feature-testing/conf.feature-testing-configuration': 13,
            'vigilia/specifications/workflow-configurations/feature-testing/conf.feature-testing-workflow': 17,
        }
        result = self.perl('for (@ARGV) { my $c=Engine::Colour::configuration_load($_); '
                           'die join("\\n", @{$c->{errors}}) if @{$c->{errors}}; '
                           'print scalar(@{$c->{rules}}), "\\n"; }',
                           *(ROOT / filename for filename in expected))
        self.assertEqual(list(map(int, result.stdout.split())), list(expected.values()))

    def test_order_count_and_capture_groups(self):
        rules = 'regexp=(foo)(bar)\ncolours=green bold,red,blue\n-\nregexp=bar\ncolours=yellow\ncount=once\n'
        text = b'foobar foobar\n'
        output = self.render(rules, text)
        self.assertEqual(output, b'\x1b[31mfoo\x1b[0m\x1b[33mbar\x1b[0m \x1b[31mfoo\x1b[0m\x1b[34mbar\x1b[0m\n')
        self.assertEqual(SGR.sub(b'', output), text)
        output = self.render('regexp=x\ncolours=red\ncount=once\n', b'x x\n')
        self.assertEqual(output.count(b'\x1b[31m'), 1)
        output = self.render('regexp=x\ncolours=red\ncount=more\n', b'x x\n')
        self.assertEqual(output.count(b'\x1b[31m'), 2)

    def test_text_invariance_unicode_and_control_sequences(self):
        rules = 'regexp=.\ncolours=magenta bold underline\n'
        for original in (b'line\n\nunterminated', 'é café 雪\n'.encode(), b'\xff\xfe',
                         b'\x1b[31mred\ncontinued\x1b[0m\n', b'progress\rnext', b'\0binary'):
            with self.subTest(original=original):
                output = self.render(rules, original)
                if b'\x1b' in original or b'\r' in original or b'\0' in original or b'\xff' in original:
                    self.assertEqual(output, original)
                else:
                    self.assertEqual(SGR.sub(b'', output), original)
                    output.decode('utf-8')
        self.assertIn(b'\x1b[31m', self.render('regexp=é\ncolours=red\n', 'é'.encode()))
        self.assertEqual(self.render('regexp=^\ncolours=red\n', b'abc\n'), b'abc\n')

    def test_invalid_rules_are_skipped_and_never_execute(self):
        marker = Path(self.tmp.name) / 'forbidden'
        filename = self.config(f'regexp=ok\ncolours=red\n-\nregexp=x\ncolours=\n-\nregexp=(\ncolours=red\n-\nregexp=x\ncolours=unknown\n-\nregexp=x\ncolours=red\ncommand=touch {marker}\n-\nregexp=(?{{system("touch {marker}")}})\ncolours=red\n')
        result = self.perl('my $c=Engine::Colour::configuration_load($ARGV[0]); '
                           'print scalar(@{$c->{rules}}), " ", scalar(@{$c->{errors}});', filename)
        self.assertEqual(result.stdout, b'1 5')
        self.assertFalse(marker.exists())

    def test_missing_and_discovery(self):
        result = self.perl('my $f={field_project_name=>"abc",sources_configuration_directory=>$ARGV[0]}; '
                           'my $p=Engine::Colour::configuration_filename($f,"workflow"); '
                           'my $c=Engine::Colour::configuration_load($p); '
                           'print "$p\\n", scalar(@{$c->{rules}}), scalar(@{$c->{errors}});', self.tmp.name)
        self.assertEqual(result.stdout, f'{self.tmp.name}/conf.abc-workflow\n00'.encode())

    def test_policy_pipe_and_terminal(self):
        code = 'print Engine::Colour::enabled($ARGV[0], \\*STDOUT), "\\n";'
        for mode, env, expected in [('auto', clean_env(), b'0\n'), ('always', clean_env(WORKFLOW_NO_COLOR='1'), b'1\n'),
                                    ('never', clean_env(), b'0\n')]:
            self.assertEqual(self.perl(code, mode, env=env).stdout, expected)
        for env, expected in [(clean_env(), b'1'), (clean_env(NO_COLOR='1'), b'0'),
                              (clean_env(WORKFLOW_NO_COLOR='1'), b'0'), (clean_env(TERM='dumb'), b'0')]:
            master, slave = pty.openpty()
            try:
                proc = subprocess.Popen(['perl', '-e', 'require shift @ARGV; ' + code, str(self.package), 'auto'],
                                        stdout=slave, stderr=subprocess.PIPE, env=env)
                os.close(slave)
                slave = None
                proc.communicate(timeout=5)
                self.assertEqual(proc.returncode, 0)
                self.assertTrue(os.read(master, 100).startswith(expected))
            finally:
                os.close(master)
                if slave is not None:
                    os.close(slave)

    def test_streams_capture_separately_and_preserve_wait_status(self):
        filename = self.config('regexp=ROLE:.*\ncolours=red\n')
        code = ('my $c={options=>{option_colour=>"always"},colour_presentation=>Engine::Colour::configuration_load(shift @ARGV)}; '
                'my $r=Engine::Colour::run_streams($c,@ARGV); print "status=$r\\n";')
        result = self.perl(code, filename, 'sh', '-c',
                           'printf RO; printf "LE: stdout\\n"; printf "ROLE: stderr\\n" >&2; exit 7')
        self.assertIn(b'\x1b[31mROLE: stdout\x1b[0m', result.stdout)
        self.assertIn(b'\x1b[31mROLE: stderr\x1b[0m', result.stderr)
        self.assertIn(b'status=1792', result.stdout)
        result = self.perl(code, filename, 'sh', '-c', 'kill -TERM $$')
        self.assertIn(b'status=15', result.stdout)
        result = self.perl(code, filename, '/no/such/workflow-colour-command')
        self.assertIn(b'status=-1', result.stdout)

    def test_stream_partial_prompt_and_existing_ansi(self):
        filename = self.config('regexp=ROLE:.*\ncolours=red\n')
        code = ('my $c={options=>{option_colour=>"always"},colour_presentation=>Engine::Colour::configuration_load(shift @ARGV)}; '
                'Engine::Colour::run_streams($c,@ARGV);')
        result = self.perl(code, filename, 'sh', '-c',
                           'printf "ROLE: prompt"; sleep 0.3; printf " continues\\n"; printf "\\033[32mROLE: own\\nROLE: style\\033[0m\\n"')
        self.assertEqual(result.stdout, b'ROLE: prompt continues\n\x1b[32mROLE: own\nROLE: style\x1b[0m\n')

    def test_browser_uses_its_own_rules(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            browser = root / 'demo-configuration'
            browser.write_text('print "ROLE: browser\\n"; exit 3;\n')
            (root / 'conf.demo-configuration').write_text('regexp=ROLE:.*\ncolours=cyan\n')
            result = self.perl('my $status=Engine::Colour::browser_run("always", @ARGV); print "status=$status\\n";', browser)
            self.assertEqual(result.stdout, b'\x1b[36mROLE: browser\x1b[0m\nstatus=3\n')


class RealWorkflowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        result = subprocess.run(['perl', '-c', str(WORKFLOW)], capture_output=True, timeout=20)
        if result.returncode and b"Can't locate " in result.stderr:
            if os.environ.get('WORKFLOW_COLOUR_REQUIRE_INTEGRATION') == '1':
                raise AssertionError(result.stderr.decode(errors='replace'))
            raise unittest.SkipTest('workflow Perl dependencies unavailable: ' + result.stderr.decode(errors='replace').splitlines()[0])
        if result.returncode:
            raise AssertionError(result.stderr.decode(errors='replace'))

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='workflow-colour-cli-')
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.project = self.root / 'project'
        self.project.mkdir()
        self.bin = self.root / 'bin'
        self.bin.mkdir()
        self.engine = self.bin / 'colourtest-workflow'
        self.engine.symlink_to(WORKFLOW)
        config = self.project / 'colourtest-configuration'
        config.write_text('if (!caller) { print "BROWSER colourtest\\n"; exit 0; }\n'
                          'return { workflow_filenames => [], targets => {}, roles => {} };\n')
        (self.bin / 'colourtest-configuration').symlink_to(config)
        (self.project / 'workflow-project.pl').write_text("return { field_project_name => 'colourtest' };\n")
        (self.project / 'conf.colourtest-workflow').write_text('regexp=colourtest-workflow\ncolours=red\n-\nregexp=git fetch\ncolours=green\n')
        (self.project / 'conf.colourtest-configuration').write_text('regexp=BROWSER.*\ncolours=cyan\n')

    def cli(self, *args, env=None, cwd=None, executable=None):
        return subprocess.run([str(executable or self.engine), *args], cwd=cwd or self.root,
                              capture_output=True, env=env or clean_env(), timeout=20)

    def test_policy_and_symlink_discovery(self):
        plain = self.cli('--help')
        forced = self.cli('--color=always', '--help', env=clean_env(WORKFLOW_NO_COLOR='1'))
        for result in (plain, forced):
            self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn(b'\x1b', plain.stdout)
        self.assertIn(b'\x1b[31mcolourtest-workflow', forced.stdout)
        self.assertEqual(SGR.sub(b'', forced.stdout), plain.stdout)
        self.assertEqual(self.cli('--color=always', '--no-color', '--help').stdout, plain.stdout)
        self.assertNotEqual(self.cli('--color=invalid', '--help').returncode, 0)

    def test_plain_exports_completion_and_structured_data(self):
        for options in [('--help-workflows',), ('--help-targets',), ('--help-options',),
                        ('--bash-completion', 'colourtest-workflow ', '1', '20')]:
            result = self.cli('--color=always', *options)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertNotIn(b'\x1b', result.stdout)
        directory = self.root / 'export_directory'
        directory.mkdir()
        output = directory / 'script_name.sh'
        result = self.cli('--color=always', '--export-sh=' + str(output), 'builtin', 'configuration_fetch')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn(b'\x1b', output.read_bytes())
        self.assertEqual(list(directory.iterdir()), [output])

        # Preserve the historical normalization for automatically generated names.
        # Put the optional string option last so it cannot consume the target.
        result = self.cli('builtin', 'configuration_fetch', '--export-sh')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue((self.root / 'builtin-configuration-fetch.sh').is_file())

    def test_target_lookup_preserves_configuration_load_error(self):
        valid = self.cli('ci', 'evidence_keys_generate')
        self.assertNotEqual(valid.returncode, 0)
        self.assertIn(b"target 'ci' does not exist", valid.stderr)
        (self.project / 'colourtest-configuration').write_text(
            'die "fixture configuration dependency unavailable\\n";\n')
        broken = self.cli('ci', 'evidence_keys_generate')
        self.assertNotEqual(broken.returncode, 0)
        self.assertIn(b'fixture configuration dependency unavailable', broken.stderr)
        self.assertNotIn(b"target 'ci' does not exist", broken.stderr)

    def test_help_options_values(self):
        for args, mode, disabled in [(('--color=always',), 'always', 0),
                                     (('--no-color',), 'never', 1)]:
            result = self.cli(*args, '-dd', '-vv', '--help-options')
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertNotIn(b'\x1b', result.stdout)
            # Use the engine's own YAML dependency to verify portable data,
            # including scalar bindings and the values behind callbacks.
            decoded = subprocess.run(['perl', '-MYAML::PP', '-MJSON::PP', '-e',
                                      'local $/; print JSON::PP::encode_json(YAML::PP::Load(<STDIN>));'],
                                     input=result.stdout, capture_output=True, check=True, timeout=10)
            options = json.loads(decoded.stdout)['global_options']
            self.assertEqual(options['color=s'], mode)
            self.assertEqual(options['no-color'], disabled)
            self.assertEqual(options['d|details+'], 2)
            self.assertEqual(options['dd'], 2)
            self.assertEqual(options['v|verbose+'], 2)
            self.assertEqual(options['vv'], 2)

    def test_new_builtin_completions(self):
        def complete(suffix):
            line = 'colourtest-workflow builtin ' + suffix
            result = self.cli('--color=always', '--bash-completion', line,
                              str(len(line.split()) if line.endswith(' ') else len(line.split()) - 1),
                              str(len(line)))
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertNotIn(b'please_implement', result.stdout)
            self.assertNotIn(b'\x1b', result.stdout)
            return set(result.stdout.decode().split())

        self.assertIn('targets', complete('configuration_browse '))
        self.assertTrue({'--', '-1', '-2', '-3', 'targets'} <= complete('configuration_browse -- '))
        self.assertIn('builtin', complete('configuration_browse -- targets '))
        self.assertEqual(complete('configuration_browse -- -- '), set())
        self.assertEqual(complete('colour_configuration_validate '), {'workflow', 'configuration'})
        self.assertEqual(complete('colour_configuration_validate -- '), {'workflow', 'configuration'})
        self.assertEqual(complete('colour_configuration_validate configuration '), set())

    def test_dry_run_and_browser(self):
        plain = self.cli('--no-color', '--dry-run', 'builtin', 'configuration_fetch')
        coloured = self.cli('--color=always', '--dry-run', 'builtin', 'configuration_fetch')
        self.assertEqual(plain.returncode, 0, plain.stderr)
        self.assertEqual(coloured.returncode, 0, coloured.stderr)
        self.assertIn(b'\x1b[32mgit fetch', coloured.stdout)
        self.assertEqual(SGR.sub(b'', coloured.stdout), plain.stdout)
        result = self.cli('--color=always', 'builtin', 'configuration_browse')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(b'\x1b[36mBROWSER colourtest', result.stdout)
        result = self.cli('--configuration-browser', str(self.project / 'colourtest-configuration'), '--no-color')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, b'BROWSER colourtest\n')


if __name__ == '__main__':
    unittest.main(verbosity=2)
