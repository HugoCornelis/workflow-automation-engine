#!/usr/bin/env python3
"""Focused tests of the exact native Perl shell exporter, without engine setup."""
import json
import os
import re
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
                          env=env, capture_output=True, text=True, check=False, timeout=30)


class ExportShellTests(unittest.TestCase):
    def test_scheduler_uses_batch_export_without_native_execution(self):
        # Exercise the actual dispatch boundary as well as the renderer. The
        # old per-command writer must not be needed to publish a schedule.
        source = (ROOT / 'bin/workflow').read_text(encoding='utf-8')
        dispatcher = re.search(r'^sub execute_all_scheduled_commands\n\{.*?^\}',
                               source, re.M | re.S).group()
        code = ('package Engine; use strict; use warnings;\n'
                'our ($global_execution_context, $global_technical_project_configuration, '
                '$global_program_name);\n' + exporter_source() + dispatcher + r'''
use JSON::PP;
sub execute_scheduled_command { die "native execution during export\n"; }
local $/;
my $request = decode_json(<STDIN>);
$global_execution_context = {
    options => {option_export_sh => $request->{filename}},
    variables => {global_execute_scheduled_commands => 1},
};
$global_technical_project_configuration = {export_sh_variables => []};
$global_program_name = 'workflow';
my $schedule = [map { {export_sh_plan => $_} } @{$request->{records}}];
my $results = execute_all_scheduled_commands($schedule, $request->{roles});
my $published = $global_execution_context->{variables}{'Engine::global_exported_sh_filename'};
my $second = eval { execute_all_scheduled_commands($schedule, $request->{roles}); 1 };
my $refusal = $@;
print encode_json({results => $results, schedule => $schedule, published => $published,
                   second => $second, refusal => $refusal});
''')
        records = [record('mkdir -p output'), record("printf '%s' ready > output/status")]
        roles = {'local': {'name': 'local', 'number': 1}}
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            target = base / 'export.sh'
            request = dict(filename=str(target), records=records, roles=roles)
            result = subprocess.run(['perl', '-e', code], input=json.dumps(request),
                                    cwd=tmp, text=True, capture_output=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stderr)
            data = json.loads(result.stdout)
            self.assertEqual(data['published'], str(target))
            self.assertEqual(len(data['results']), 2)
            self.assertEqual([r['exit_status'] for r in data['results']], [0, 0])
            self.assertEqual([r['operation_result'] for r in data['schedule']], data['results'])
            self.assertIsNone(data['second'])
            self.assertIn('multiple schedule batches are unsupported', data['refusal'])
            self.assertFalse((base / 'output').exists())
            self.assertEqual(target.read_text(), render(records, roles=roles))
            self.assertEqual(target.stat().st_mode & 0o777, 0o700)
            replayed = subprocess.run(['bash', str(target)], cwd=tmp,
                                      capture_output=True, text=True, timeout=30)
            self.assertEqual(replayed.returncode, 0, replayed.stderr)
            self.assertEqual((base / 'output/status').read_text(), 'ready')

    def test_sensitive_names_require_runtime_values(self):
        for name in ('PASSWORD', 'DB_PASSWD', 'CLIENT_SECRET', 'ACCESS_TOKEN',
                     'SERVICE_CREDENTIAL', 'SSH_PRIVATE_KEY', 'APP_API_KEY'):
            with self.subTest(name=name):
                value = 'fixture-sensitive-value'
                result = invoke([record('printf \'%s\' "${' + name + '}"')],
                                variables=[{name: value}])
                self.assertEqual(result.returncode, 0, result.stderr)
                data = json.loads(result.stdout)
                self.assertNotIn(value, data['script'])
                self.assertEqual(data['manifest']['parameters'],
                                 [{'name': name, 'required_environment': 1}])
                env = dict(os.environ)
                env.pop(name, None)
                with tempfile.TemporaryDirectory() as tmp:
                    missing = replay(data['script'], tmp, env=env)
                    self.assertNotEqual(missing.returncode, 0)
                    supplied = replay(data['script'], tmp, env=dict(env, **{name: 'runtime'}))
                    self.assertEqual(supplied.returncode, 0, supplied.stderr)
                    self.assertEqual(supplied.stdout, 'runtime')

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

    def test_literal_help_and_annotation(self):
        help_text = "$(touch HELP_EXECUTED)\n`touch BACKTICK`\nEOF\nO'Brien"
        annotation = "a quote ' and a newline\ntouch ANNOTATION_EXECUTED"
        script = render([record('true', options={'annotation': annotation})],
                        help_text=help_text, options={'option_export_verbose': True})
        with tempfile.TemporaryDirectory() as tmp:
            result = replay(script, tmp, '--help')
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn(help_text, result.stdout)
            self.assertEqual(replay(script, tmp).returncode, 0)
            self.assertEqual(sorted(p.name for p in Path(tmp).iterdir()), ['procedure.sh'])

    def test_parameter_default_and_override_are_literal(self):
        value = "O'Brien $(touch DEFAULT_EXECUTED) [a.b]"
        script = render([record('printf \'%s\\n\' "${VALUE}" > value')],
                        variables=[{'VALUE': {'value': value, 'description': 'one\ntouch DESC_EXECUTED'}}])
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(replay(script, tmp, '--dry-run').returncode, 0)
            self.assertEqual(sorted(p.name for p in Path(tmp).iterdir()), ['procedure.sh'])
            self.assertEqual(replay(script, tmp).returncode, 0)
            self.assertEqual((Path(tmp) / 'value').read_text(), value + '\n')
            env = dict(os.environ, VALUE='new value *')
            self.assertEqual(replay(script, tmp, env=env).returncode, 0)
            self.assertEqual((Path(tmp) / 'value').read_text(), 'new value *\n')
            self.assertFalse((Path(tmp) / 'DEFAULT_EXECUTED').exists())

    def test_literal_parameter_and_ambiguous_context(self):
        script = render([record("printf '%s' a.b axb")], variables=[{'VALUE': 'a.b'}])
        with tempfile.TemporaryDirectory() as tmp:
            result = replay(script, tmp, env=dict(os.environ, VALUE='with space'))
            self.assertEqual(result.stdout, 'with spaceaxb')
        result = invoke([record('echo a.b | cat')], variables=[{'VALUE': 'a.b'}])
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('ambiguous literal parameter', result.stderr)

    def test_role_selection_excludes_source_and_transport(self):
        roles = {'local': {'name': 'workstation', 'number': 1}, 'remote': {'name': 'target', 'number': 2}}
        records = [record('touch EXCLUDED\ntouch EXCLUDED_AGAIN'),
                   record('printf ok', role='remote', remote_prefix='ssh host', sudo_prefix='sudo')]
        for selector in ('2', 'target'):
            script = render(records, roles=roles, options={'option_export_role': selector})
            self.assertNotIn('EXCLUDED', script)
            self.assertNotIn('ssh host', script)
            self.assertNotIn('sudo ', script)
            with tempfile.TemporaryDirectory() as tmp:
                self.assertEqual(replay(script, tmp).stdout, 'ok')
        self.assertNotEqual(invoke(records, roles=roles, options={'option_export_role': 'invalid'}).returncode, 0)

    def test_policy_composition_and_refusals(self):
        roles = {'remote': {'name': 'target', 'number': 2}}
        r = record('printf ok', role='remote', remote_prefix='ssh host', sudo_prefix='sudo',
                   timeout_prefix='timeout 3', background=True)
        for selector in ('0', '2'):
            for sudo in (False, True):
                script = render([r], roles=roles, options={'option_export_role': selector, 'option_export_sudo': sudo})
                with tempfile.TemporaryDirectory() as tmp:
                    result = replay(script, tmp, '--dry-run')
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertIn('setsid ', result.stdout)
                    self.assertIn('timeout 3 ', result.stdout)
                    self.assertEqual('ssh host ' in result.stdout, selector == '0')
                    self.assertEqual('sudo bash ' in result.stdout, sudo)
        for flag in ('option_dry_run', 'option_dump_schedule', 'option_export_times', 'option_interactions'):
            self.assertNotEqual(invoke([record('true')], options={flag: True}).returncode, 0)
        self.assertNotEqual(invoke([record('true', options={'allow_fail': True})]).returncode, 0)

    def test_stateless_role_directory_and_transport_quoting(self):
        roles = {'local': {'number': 1}, 'remote': {'number': 2}}
        records = [record('mkdir -p local'), record('cd local'),
                   record("cd 'a b'", role='remote', remote_prefix='ssh host'),
                   record("printf '%s' \"O'Brien\" > result", role='remote', remote_prefix='ssh host'),
                   record('pwd > local-result')]
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            (base / 'remote/a b').mkdir(parents=True)
            (base / 'bin').mkdir()
            ssh = base / 'bin/ssh'
            ssh.write_text('#!/bin/bash\ncd "$MOCK_REMOTE_ROOT"\nshift\nexec bash -c "$1"\n')
            ssh.chmod(0o755)
            env = dict(os.environ, PATH=str(base / 'bin') + ':' + os.environ['PATH'], MOCK_REMOTE_ROOT=str(base / 'remote'))
            script = render(records, roles=roles, options={'option_export_role': '0'})
            result = replay(script, tmp, env=env)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual((base / 'remote/a b/result').read_text(), "O'Brien")
            self.assertEqual((base / 'local/local-result').read_text().strip(), str(base / 'local'))
        result = invoke([record('cd "$HOME"', role='remote', remote_prefix='ssh host')],
                        roles=roles, options={'option_export_role': '0'})
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('literal standalone cd', result.stderr)

    def test_secret_defaults_and_ssh_credentials(self):
        secret = "not a public credential ' with spaces"
        script = render([record('printf \'%s\' "${API_TOKEN}" > token')],
                        variables=[{'API_TOKEN': {'value': secret, 'sensitive': True}}])
        self.assertNotIn(secret, script)
        with tempfile.TemporaryDirectory() as tmp:
            env = dict(os.environ)
            env.pop('API_TOKEN', None)
            self.assertEqual(replay(script, tmp, '--dry-run', env=env).returncode, 0)
            self.assertNotEqual(replay(script, tmp, env=env).returncode, 0)
            self.assertEqual(replay(script, tmp, env=dict(env, API_TOKEN='supplied')).returncode, 0)
            self.assertEqual((Path(tmp) / 'token').read_text(), 'supplied')
        r = record('printf ok', role='remote', remote_prefix=f'sshpass -p {secret} ssh host',
                   ssh_password=secret, role_number=2)
        script = render([r], roles={'remote': {'number': 2}}, options={'option_export_role': '0'})
        self.assertNotIn(secret, script)
        with tempfile.TemporaryDirectory() as tmp:
            result = replay(script, tmp, '--dry-run')
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn('WORKFLOW_SSH_PASSWORD_2', result.stdout)
            self.assertIn('sshpass -e ssh host', result.stdout)
        self.assertNotEqual(invoke([record('echo secret-value')], variables=[{'PASSWORD': 'secret-value'}]).returncode, 0)

    def test_atomic_private_publication_and_syntax_refusal(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / 'export.sh'
            target.write_text('old')
            result = invoke([record('if true; then')], filename=str(target))
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(target.read_text(), 'old')
            result = invoke([record('printf ok')], filename=str(target))
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(target.stat().st_mode & 0o777, 0o700)
            self.assertEqual(subprocess.check_output([str(target)], text=True), 'ok')
            link = Path(tmp) / 'link.sh'
            link.symlink_to(target)
            self.assertNotEqual(invoke([record('true')], filename=str(link)).returncode, 0)
            self.assertTrue(link.is_symlink())

    def test_differential_shell_execution(self):
        cases = [
            ['mkdir "a b"', 'cd "a b"', "printf \"%s\\n\" \"O'Brien\" '' > result",
             'cat result | tr a-z A-Z', 'printf "%s" error >&2'],
            ['printf before > result', 'false | true', 'touch later'],
            ['VALUE="hello world"', 'printf "%s" "$VALUE" > result', 'cat result'],
        ]
        for commands in cases:
            with self.subTest(commands=commands), tempfile.TemporaryDirectory() as left, tempfile.TemporaryDirectory() as right:
                direct = subprocess.run(['bash', '-euo', 'pipefail', '-c', '\n'.join(commands)],
                                        cwd=left, capture_output=True, text=True)
                exported = replay(render([record(s) for s in commands]), right)
                self.assertEqual((direct.returncode, direct.stdout, direct.stderr),
                                 (exported.returncode, exported.stdout, exported.stderr))
                def contents(directory):
                    root = Path(directory)
                    return {str(p.relative_to(root)): p.read_bytes() for p in root.rglob('*')
                            if p.is_file() and p.name != 'procedure.sh'}
                self.assertEqual(contents(left), contents(right))

    def test_provenance_digest_is_stable_and_identifies_payload(self):
        import hashlib
        first = render([record('printf ok')])
        self.assertEqual(first, render([record('printf ok')]))
        marker = '# Replay payload SHA-256: '
        digest, payload = first.split(marker, 1)[1].split('\n', 1)
        self.assertEqual(digest, hashlib.sha256(payload.encode('utf-8')).hexdigest())
        self.assertNotEqual(digest, render([record('printf different')]).split(marker, 1)[1].split('\n', 1)[0])

    def test_manifest_reports_projection_prerequisites_without_source(self):
        result = invoke([record('printf ok'), record('printf remote', role='target', remote_prefix='ssh host')],
                        roles={'local': {'number': 1}, 'target': {'number': 2}},
                        options={'option_export_role': '0'})
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(result.stdout)
        manifest = data['manifest']
        self.assertEqual(manifest['selected_operations'], 2)
        self.assertEqual(manifest['transports'], {'local': 1, 'ssh': 1})
        self.assertEqual(manifest['renderer_tools'], ['bash', 'ssh'])
        self.assertEqual(manifest['external_dependencies'], 'not analyzed')
        self.assertNotIn('host', json.dumps(manifest))
        self.assertEqual(json.loads(data['script'].split('# Export manifest: ', 1)[1].splitlines()[0]), manifest)

    def test_explicit_shell_exit_status_and_failure_boundary(self):
        # A shell builtin is not necessarily an executable in native system
        # mode. Use the same explicit Bash invocation as the native tutorial.
        commands = ['printf before > before.txt', "bash -c 'exit 7'", 'touch after.txt']
        with tempfile.TemporaryDirectory() as tmp:
            result = replay(render([record(s, options={'propagate_exit_code': True})
                                    for s in commands]), tmp)
            self.assertEqual(result.returncode, 7, result.stderr)
            self.assertEqual((Path(tmp) / 'before.txt').read_text(), 'before')
            self.assertFalse((Path(tmp) / 'after.txt').exists())

    def test_failure_status(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = replay(render([record('false | true'), record('touch later')]), tmp)
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse((Path(tmp) / 'later').exists())


if __name__ == '__main__':
    unittest.main(verbosity=2)
