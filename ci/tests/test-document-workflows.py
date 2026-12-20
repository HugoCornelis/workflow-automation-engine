#!/usr/bin/env python3
"""Exercise the shared document processor and its automation-workflow adapter."""
import contextlib
import io
import json
import runpy
import os
from pathlib import Path
import shutil
import shlex
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
PROCESSOR = ROOT / 'configured-workflows/document-workflows.py'
ADAPTER = ROOT / 'configured-workflows/automation-commands-document-workflows.py'
OPERATIONS = ('list', 'tags', 'extract', 'validate', 'execute')


def block(name, tags, body, fence='```bash'):
    return (f'<!-- workflow: id={name} tags={tags} -->\n{fence}\n{body}\n'
            f'{fence[:-4]}\n<!-- workflow: end -->\n')


class DocumentTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='wv-document-test-')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.document = self.root / "a document's workflows.md"
        self.first = block('setup', 'tutorial,local', 'value=hello\nmkdir nested\ncd nested')
        self.second = block('verify', 'tutorial,local,ci:smoke', 'printf "%s" "$value" > result')
        self.unmarked = '```bash\ntouch unmarked\n```\n'
        self.illustration = '````markdown\n' + block('fake', 'tutorial', 'touch fake') + '````\n'
        self.document.write_text('# Tutorial\n' + self.first + self.unmarked + self.illustration + self.second)

    def call(self, operation, *args, expected=0, env=None):
        result = subprocess.run([sys.executable, str(PROCESSOR), operation, str(self.document), *args],
                                cwd=self.root, text=True, capture_output=True, timeout=15, env=env)
        self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
        return result

    def test_inventory_and_locations(self):
        records = json.loads(self.call('list', '--format', 'json').stdout)
        self.assertEqual([r['id'] for r in records], ['setup', 'verify'])
        lines = self.document.read_text().splitlines()
        for record in records:
            self.assertEqual(record['document'], str(self.document))
            self.assertEqual(record['interpreter'], 'bash')
            self.assertNotIn('```', lines[record['line'] - 1])
            self.assertNotIn('```', lines[record['end_line'] - 1])
        self.assertEqual(json.loads(self.call('tags', '--format', 'json').stdout),
                         ['ci:smoke', 'local', 'tutorial'])

    def test_selection_and_order(self):
        result = self.call('extract', '--id', 'verify', '--id', 'setup', '--tags', 'local,tutorial')
        self.assertEqual(result.stdout, 'value=hello\nmkdir nested\ncd nested\n\nprintf "%s" "$value" > result\n')
        self.assertEqual(self.call('extract', '--tags', 'local', '--tags', 'ci:smoke').stdout,
                         'printf "%s" "$value" > result\n')
        self.call('extract', '--id', 'missing', expected=2)
        self.call('list', '--tags', 'missing', expected=2)
        self.call('list', '--tags', 'local,', expected=2)

    def test_explicit_execution_and_shared_context(self):
        self.call('execute', '--cwd', str(self.root), expected=2)
        self.assertFalse((self.root / 'nested').exists())
        self.call('validate')
        self.assertFalse((self.root / 'nested').exists())
        self.call('execute', '--trusted', '--cwd', str(self.root))
        self.assertEqual((self.root / 'nested/result').read_text(), 'hello')
        self.assertFalse((self.root / 'nested/unmarked').exists())
        self.assertFalse((self.root / 'nested/fake').exists())

    def test_default_workspace_and_home_are_temporary(self):
        self.document.write_text(block('probe', 'local', 'printf "%s\\n%s\\n" "$PWD" "$HOME"'))
        paths = self.call('execute', '--trusted').stdout.splitlines()
        self.assertEqual(len(paths), 2)
        self.assertNotEqual(paths[0], str(self.root))
        self.assertNotEqual(paths[1], os.environ.get('HOME'))
        self.assertTrue(all(not Path(path).exists() for path in paths))

    def test_failure_line_and_exit_status(self):
        self.document.write_text('# Title\n' + block('fail', 'local', 'bash -c "exit 7"\ntouch after') + self.second)
        result = self.call('execute', '--trusted', '--cwd', str(self.root), expected=7)
        self.assertIn(f'{self.document}:4: workflow failed (exit 7)', result.stderr)
        self.assertFalse((self.root / 'after').exists())
        self.assertFalse((self.root / 'result').exists())
        self.document.write_text(block('explicit', 'local', 'exit 9'))
        self.call('execute', '--trusted', expected=9)

    def test_syntax_and_startup_hooks(self):
        startup = self.root / 'startup'
        startup.write_text(f'touch "{self.root / "hook-ran"}"\n')
        env = dict(os.environ, BASH_ENV=str(startup))
        self.call('validate', env=env)
        self.assertFalse((self.root / 'hook-ran').exists())
        self.document.write_text(block('bad', 'local', 'if true; then'))
        self.call('validate', expected=2, env=env)
        self.call('execute', '--trusted', expected=2, env=env)
        self.assertFalse((self.root / 'hook-ran').exists())

    def test_malformed_documents_fail_closed(self):
        main = runpy.run_path(str(PROCESSOR))['main']
        for text in (self.first + self.first,
                     self.first.replace('tutorial,local', 'local,local'),
                     self.first.replace('```bash', '```python'),
                     self.first.replace('<!-- workflow: end -->', ''),
                     '<!-- workflow: end -->\n',
                     self.first.replace('id=setup', 'name=setup'),
                     block('empty', 'local', ''),
                     '<!-- workflow: id=bad tags=local -->\n```bash\ntrue\n',
                     self.unmarked):
            with self.subTest(text=text):
                self.document.write_text(text)
                with contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(main(['list', str(self.document)]), 2)
                    self.assertEqual(main(['execute', str(self.document), '--trusted']), 2)

    def test_tilde_fences_crlf(self):
        self.document.write_bytes(block('probe', 'local', 'echo OK', '~~~bash').replace('\n', '\r\n').encode())
        self.assertEqual(self.call('extract').stdout, 'echo OK\n')

    def test_document_workflow_guide(self):
        self.document = ROOT / 'docs/document-workflows.md'
        self.assertEqual(self.call('execute', '--tags', 'tutorial', '--trusted').stdout,
                         'document workflow verified\n')

    def test_non_markdown_refused(self):
        self.document = self.root / 'document.rst'
        self.document.write_text(self.first)
        self.call('list', expected=2)


class AdapterTests(unittest.TestCase):
    def test_scheduling_help_and_completion(self):
        scheduled = []
        ns = {'execute_command_array': lambda commands, options: scheduled.append((commands, options)),
              '_completor_generic_expander': lambda data: data}
        exec(compile(ADAPTER.read_text(), str(ADAPTER), 'exec'), ns)
        for op in OPERATIONS:
            prefix = 'documentation_workflow_' + op
            ns[prefix](["file name; $(touch bad).md", '--tags', 'local'])
            commands, options = scheduled.pop()
            self.assertIn(op + " 'file name; $(touch bad).md' --tags local", commands[0])
            self.assertEqual(options, {'propagate_exit_code': 1, 'quiet': 1})
            self.assertIn('DOCUMENT.md', ns[prefix + '_help'](op, []))
            completion = ns[prefix + '_completor'](op, [], {})
            self.assertEqual(completion['operation_path'], ['documentation', 'workflow_' + op])
            self.assertIn('--tags', completion['option_descriptions'])
            self.assertEqual('--trusted' in completion['option_descriptions'], op == 'execute')
        self.assertIn(ADAPTER.name, (ADAPTER.parent / 'automation-configuration-data/workflow_filenames.yml').read_text())


@unittest.skipUnless(os.environ.get('WV_DOCUMENT_REAL_ENGINE') == '1',
                     'set WV_DOCUMENT_REAL_ENGINE=1 to exercise installed workflow')
class InstalledAdapterTests(unittest.TestCase):
    def test_installed_automation_configuration(self):
        with tempfile.TemporaryDirectory(prefix='wv-document-adapter-') as tmp:
            root = Path(tmp)
            home = root / 'home'
            env = dict(os.environ, HOME=str(home), WORKFLOW_NO_COLOR='1', TERM='dumb',
                       PATH=f'{home}/.local/bin:{home}/bin:/usr/local/bin:' + os.environ['PATH'])
            def run(args, cwd=ROOT, expected=0):
                result = subprocess.run(args, cwd=cwd, env=env, text=True,
                                        capture_output=True, timeout=60)
                self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
                return result.stdout
            run(['bash', str(ROOT / 'ci/tests/install-automation-configuration.sh'), str(root)])
            launcher = shutil.which('automation-workflow', path=env['PATH'])
            self.assertIsNotNone(launcher)
            self.assertEqual(Path(launcher), home / '.local/bin/automation-workflow')
            self.assertEqual(Path(launcher).resolve(), (ROOT / 'bin/workflow').resolve())
            workflows = run([launcher, '--help-workflows'])
            for op in OPERATIONS:
                self.assertIn('documentation workflow_' + op, workflows)
            # The native CI entry points schedule the same configured process.
            # Inspect and preview only: recursively running CI here would run this test again.
            self.assertIn('ci plan', workflows)
            self.assertIn('ci run', workflows)
            plan = run([launcher, 'ci', 'plan', '--', '--test-only', '--focused'])
            self.assertIn('"kind": "ci-stage-plan"', plan)
            self.assertIn('"stage": "make-check"', plan)
            run([launcher, 'ci', 'run', 'smoke', '--dry-run', '--', '--test-only'])
            # Rejected bootstrap arguments must preserve the actual status.
            run([launcher, 'ci', 'run', 'smoke', '--', '--invalid-option'], expected=2)
            document = root / "trusted example's.md"
            document.write_text(block('probe', 'local', 'printf "OK" > result'))
            command = [launcher, 'documentation', 'workflow_list', str(document), '--', '--format', 'json']
            self.assertEqual(json.loads(run(command))[0]['id'], 'probe')
            command = [launcher, 'documentation', 'workflow_execute', str(document), '--',
                       '--trusted', '--cwd', str(root)]
            run(command[:3] + ['--dry-run'] + command[3:])
            self.assertFalse((root / 'result').exists())
            run(command)
            self.assertEqual((root / 'result').read_text(), 'OK')
            document.write_text(block('fail', 'local', 'exit 7'))
            run(command, expected=7)

            # The local lifecycle runtime is callable from ordinary workflow
            # plugins, including executable documents. No recursive CI run.
            runtime = shlex.quote(str(ROOT / 'bin/workflow-files/local-stage-execution.bash'))
            document.write_text(block('stages', 'local', f'source {runtime}\n' + r"""mkdir stage-output
index=0
next_stage() {
    local -n reply=$1
    case $index in
        0) reply=(first bash -c 'echo failed; exit 7') ;;
        1) reply=(second printf '%s\n' 'independent stage') ;;
    esac
    index=$((index + 1))
}
start_stage() { :; }
finish_stage() { :; }
workflow_run_local_stages stage-output next_stage start_stage finish_stage"""))
            run(command[:3] + ['--dry-run'] + command[3:])
            self.assertFalse((root / 'stage-output').exists())
            run(command, expected=7)
            output = root / 'stage-output'
            self.assertEqual((output / 'first.exit-code.txt').read_text(), '7\n')
            self.assertEqual((output / 'second.exit-code.txt').read_text(), '0\n')
            self.assertEqual((output / 'second.log').read_text(), 'independent stage\n')


    def test_explicit_engine_selection(self):
        with tempfile.TemporaryDirectory(prefix='wv-engine-selection-') as tmp:
            root = Path(tmp)
            home = root / 'home'
            configuration = root / 'configured-workflows'
            engine = ROOT / 'bin/workflow'
            env = dict(os.environ, HOME=str(home), WORKFLOW_NO_COLOR='1', TERM='dumb',
                       PATH=f'{home}/.local/bin:{home}/bin:' + os.environ['PATH'])
            subprocess.run(['bash', str(ROOT / 'ci/tests/install-automation-configuration.sh'), str(root)],
                           cwd=ROOT, env=env, check=True, capture_output=True, timeout=60)
            launcher = home / '.local/bin/automation-workflow'
            self.assertEqual(launcher.resolve(), engine.resolve())

            def install(*options, ok=True, diagnostic=None, dry_run=False):
                args = [str(engine), 'builtin', 'configuration_install']
                if dry_run:
                    args.append('--dry-run')
                result = subprocess.run(args + ['--', '--commands', '--no-bash-completion', *options],
                                        cwd=configuration, env=env, capture_output=True, text=True, timeout=60)
                output = result.stdout + result.stderr
                self.assertEqual(result.returncode == 0, ok, output)
                if diagnostic:
                    self.assertIn(diagnostic, output)

            # Use a relative path with shell metacharacters, resolved by the installer.
            alternate = root / "alternate engine's copy"
            shutil.copy2(engine, alternate)
            relative = '../' + alternate.name
            install('--engine-path', relative, dry_run=True)
            self.assertEqual(launcher.resolve(), engine.resolve())
            install('--engine-path', relative, '--report')
            self.assertEqual(launcher.resolve(), engine.resolve())
            install('--engine-path', relative)
            self.assertEqual(launcher.resolve(), alternate)
            install('--engine-path', str(engine))
            self.assertEqual(launcher.resolve(), engine.resolve())

            non_executable = root / 'not-executable'
            non_executable.write_text('not an executable')
            for invalid in (root / 'absent', non_executable, root):
                install('--engine-path', str(invalid), ok=False, diagnostic='must name an executable file')
                self.assertEqual(launcher.resolve(), engine.resolve())
            install('--engine-path', str(engine), '--no-engine', ok=False,
                    diagnostic='cannot be combined with --no-engine')
            self.assertEqual(launcher.resolve(), engine.resolve())

            launcher.unlink()
            launcher.write_text('preserve ordinary file')
            install('--engine-path', str(engine), ok=False, diagnostic='refuses to replace non-symlink launcher')
            self.assertFalse(launcher.is_symlink())
            self.assertEqual(launcher.read_text(), 'preserve ordinary file')
            launcher.unlink()
            install('--no-engine')
            self.assertFalse(launcher.is_symlink())
            install()
            self.assertEqual(os.readlink(launcher), '/usr/local/bin/workflow')
            install('--engine-path', str(engine))
            self.assertEqual(launcher.resolve(), engine.resolve())


if __name__ == '__main__':
    unittest.main(verbosity=2)
