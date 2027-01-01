#!/usr/bin/env python3
"""Exercise the shared document processor and its automation-workflow adapter."""
import contextlib
import io
import json
import runpy
import re
import os
from pathlib import Path
import shutil
import shlex
import subprocess
import sys
import tempfile
import tarfile
import unittest
from unittest import mock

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


    def test_documentation_maintenance_adapters(self):
        scheduled = []
        ns = {'execute_command_array': lambda commands, options: scheduled.append((commands, options)),
              '_completor_generic_expander': lambda data: data}
        exec(compile(ADAPTER.read_text(), str(ADAPTER), 'exec'), ns)
        for op, native in [('validate', 'validate'), ('check_links', 'links'), ('check_manuals', 'manuals')]:
            prefix = 'documentation_' + op
            ns[prefix](['--root', 'directory; $(touch bad)'])
            commands, options = scheduled.pop()
            self.assertIn(native + " --root 'directory; $(touch bad)'", commands[0])
            self.assertTrue(options['literal_dry_run'])
            self.assertTrue(options['propagate_exit_code'])
            self.assertIn('--root', ns[prefix + '_help'](op, []))
            self.assertEqual(ns[prefix + '_completor'](op, [], {})['operation_path'],
                             ['documentation', op])


PUBLICATION_ADAPTER = ROOT / 'configured-workflows/automation-commands-publication.py'
PUBLICATION_PROCESSOR = ROOT / 'configured-workflows/publication-workflows.py'
PUBLICATION_MODES = ('selection', 'specifications', 'reference', 'verification', 'combined', 'dossier', 'sweep', 'validate', 'package', 'show')


class PublicationWorkflowTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix='wv-publication-workflow-')
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.namespace = runpy.run_path(str(PUBLICATION_PROCESSOR))
        self.calls = []
        self.status = 0

    def invoke(self, argv, workspace):
        argv = list(map(str, argv))
        self.calls.append((argv, workspace))
        if self.status:
            return self.status
        if '--show-domains' in argv:
            destination = Path(argv[argv.index('--reporting-directory') + 1])
            destination.mkdir(exist_ok=True)
            (destination / 'processing-selection.json').write_text('{"schema_version":1,"cases":[],"domains":[]}')
        if '--output-html' in argv:
            destination = Path(argv[argv.index('--html-output-directory') + 1])
            destination.mkdir()
            (destination / 'index.html').write_text('manual')
        if '--selection' in argv:
            self.assertTrue(Path(argv[argv.index('--selection') + 1]).is_file())
        if argv[0].endswith('/bin/vigilia-publish-processing'):
            destination = Path(argv[argv.index('--output-directory') + 1])
            destination.mkdir()
            (destination / 'index.html').write_text('processing')
        if argv[0].endswith('/bin/vigilia-validate-publication'):
            return subprocess.run(argv, cwd=workspace, capture_output=True).returncode
        return 0

    def call(self, operation, *args, expected=0, output='publication'):
        main = self.namespace['main']
        with mock.patch.dict(main.__globals__, {'invoke': self.invoke}), contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main([operation, '--workspace', str(self.root), '--output-directory', output, *args]), expected)

    def test_adapter_scheduling_help_completion_and_literal_dry_run(self):
        scheduled = []
        ns = {'execute_command_array': lambda commands, options: scheduled.append((commands, options)),
              '_completor_generic_expander': lambda data: data}
        exec(compile(PUBLICATION_ADAPTER.read_text(), str(PUBLICATION_ADAPTER), 'exec'), ns)
        for mode in PUBLICATION_MODES:
            name = 'documentation_publication_' + mode
            arguments = ['--output-directory', "a publication's $(touch bad); x"]
            ns[name](arguments)
            commands, options = scheduled.pop()
            self.assertEqual(options, {'propagate_exit_code': 1, 'quiet': 1, 'literal_dry_run': 1})
            self.assertEqual(shlex.split(commands[0].split('publication-workflows.py" ', 1)[1]), [mode, *arguments])
            self.assertIn('--output-directory', ns[name + '_help'](mode, []))
            if mode in ('reference', 'verification', 'combined', 'dossier'):
                self.assertIn('--presentation', ns[name + '_help'](mode, []))
                self.assertIn('--presentation', ns[name + '_completor'](mode, [], {})['option_descriptions'])
            self.assertEqual(ns[name + '_completor'](mode, [], {})['operation_path'], ['documentation', 'publication_' + mode])
        self.assertIn(PUBLICATION_ADAPTER.name, (PUBLICATION_ADAPTER.parent / 'automation-configuration-data/workflow_filenames.yml').read_text())
        source = (ROOT / 'bin/workflow').read_text()
        body = re.search(r'^sub execute_scheduled_command_option_dry_run\n\{.*?^\}', source, re.M | re.S).group()
        probe = r"""
            our $global_program_name = 'workflow';
            our $global_execution_context = {options => {}};
            sub _process_cd_command { return undef; }
            my $command = shift @ARGV;
            for my $literal (0, 1) {
                my $r = execute_scheduled_command_option_dry_run({command => $command,
                    executable_command => $command, options => {literal_dry_run => $literal}});
                print JSON::PP::encode_json($r), "\n";
            }
        """
        command = "python3 helper.py 'a b'"
        result = subprocess.run(['perl', '-MJSON::PP', '-e', body + probe, '--', command],
                                text=True, capture_output=True, check=True)
        legacy, literal = map(json.loads, result.stdout.splitlines())
        self.assertIn('Running in dry_run', legacy['console_output'])
        self.assertEqual(literal['console_output'], command + '\n')

    def test_combined_native_selection_is_temporary_and_read_only(self):
        self.call('combined', '--reference-base', 'reference', '--report', 'report',
                  '--tag-query', 'manual AND example', '--module', 'a.module.yml', '--require-snapshots', '--interactive',
                  '--presentation', "view's defaults.json")
        self.assertEqual(len(self.calls), 2)
        inspection, publisher = (entry[0] for entry in self.calls)
        self.assertIn('--tag-query=manual AND example', inspection)
        self.assertIn('--module=a.module.yml', inspection)
        self.assertIn('--show-domains', inspection)
        self.assertTrue(inspection[0].endswith('/bin/vigilia'))
        self.assertTrue(publisher[0].endswith('/bin/vigilia-publish-processing'))
        self.assertIn(str(self.root / 'report'), publisher)
        self.assertIn(str(self.root / 'reference'), publisher)
        self.assertIn('--require-snapshots', publisher)
        self.assertIn('--interactive', publisher)
        self.assertEqual(publisher[publisher.index('--presentation') + 1], str(self.root / "view's defaults.json"))
        self.assertFalse(Path(publisher[publisher.index('--selection') + 1]).exists())
        self.assertTrue(all(cwd == self.root for _, cwd in self.calls))

    def test_selection_and_manual_have_distinct_destinations(self):
        self.call('selection', '--tag-query', 'example', output='inspection')
        self.assertTrue((self.root / 'inspection/processing-selection.json').is_file())
        self.call('specifications', '--tag-query', 'example', output='manual')
        manual = self.calls[-1][0]
        self.assertIn(str(self.root / 'manual'), manual)
        self.assertIn('--output-html', manual)
        self.assertEqual(manual[manual.index('--output-content-line-limit') + 1], '0')
        self.assertNotIn('--output-figures', manual)
        self.assertFalse(Path(manual[manual.index('--reporting-directory') + 1]).exists())
        self.assertTrue((self.root / 'manual/index.html').is_file())
        self.call('show', output='manual')
        self.assertEqual(self.calls[-1][0], ['xdg-open', str(self.root / 'manual/index.html')])

    def test_invalid_requests_do_not_invoke_native_tools(self):
        (self.root / 'report').mkdir()
        (self.root / 'exists').mkdir()
        (self.root / 'report/evidence-manifest.json').write_text('{}')
        (self.root / 'link').symlink_to(self.root / 'missing')
        self.call('verification', '--report', 'report', '--case', 'a', '--tag-query', 'manual', expected=1)
        self.call('selection', '--tags', 'a', '--tag-query', 'manual', expected=1)
        self.call('specifications', '--content-line-limit', '-1', expected=1)
        self.call('verification', '--report', 'report', output='report/page', expected=1)
        self.call('specifications', output='report/manual', expected=1)
        self.call('selection', output='report/inspection', expected=1)
        self.call('reference', '--reference-base', '.', output='exists', expected=1)
        self.call('selection', output='link', expected=1)
        self.call('show', output='absent', expected=1)
        self.call('verification', '--report', 'report', '--presentation', 'profile.json', expected=1)
        self.call('dossier', '--report', 'report', '--presentation', 'profile.json', expected=1)
        self.assertEqual(self.calls, [])

    def test_inspection_failure_stops_publication_and_preserves_status(self):
        self.status = 3
        self.call('verification', '--report', 'report', '--tag-query', 'example', expected=3)
        self.assertEqual(len(self.calls), 1)
        self.assertIn('--show-domains', self.calls[0][0])


    def test_dossier_shared_selection_manifest_and_packaging(self):
        self.call('dossier', '--report', 'report', '--tag-query', 'example', '--media-assets', '--interactive',
                  '--presentation', 'views.json')
        self.assertEqual(len(self.calls), 4)
        selection, manual, processing, validation = [argv for argv, _ in self.calls]
        self.assertIn('--tag-query=example', selection)
        self.assertIn('--tag-query=example', manual)
        self.assertIn('--media-assets', processing)
        self.assertIn('--interactive', processing)
        self.assertEqual(processing[processing.index('--presentation') + 1], str(self.root / 'views.json'))
        self.assertFalse(Path(processing[processing.index('--selection') + 1]).exists())
        self.assertIn('--create-manifest', validation)
        publication = self.root / 'publication'
        page = (publication / 'index.html').read_text()
        self.assertIn('specifications/index.html', page)
        self.assertIn('processing/index.html', page)
        self.call('validate')
        self.call('package', '--archive', 'portable.zip')
        self.assertTrue((self.root / 'portable.zip').is_file())

    def test_sweep_publication_delegates_only_retained_input(self):
        source = "existing sweep's results"
        self.call('sweep', '--sweep', source, '--interactive', '--media-assets')
        self.assertEqual(self.calls, [([str(ROOT / 'bin/vigilia-sweep'), 'publish', str(self.root / source),
                                       '--output-directory', str(self.root / 'publication'),
                                       '--interactive', '--media-assets'], self.root)])
        self.calls.clear()
        self.status = 7
        self.call('sweep', '--sweep', source, expected=7)
        self.assertEqual(len(self.calls), 1)
        self.calls.clear()
        # A retained publication must not expose selectors that load
        # specifications or an option to authorize new execution.
        for option in ('--trusted', '--module=other.yml', '--config-filename=config'):
            with self.assertRaisesRegex(SystemExit, '2'):
                self.call('sweep', '--sweep', source, option)
        self.assertEqual(self.calls, [])
        sweep = self.root / 'retained'
        sweep.mkdir()
        (sweep / 'sweep-manifest.json').write_text('{}')
        self.call('sweep', '--sweep', source, output='retained/page', expected=1)
        self.call('specifications', output='retained/manual', expected=1)
        self.assertFalse((sweep / 'page').exists())
        self.assertFalse((sweep / 'manual').exists())
        self.assertEqual(self.calls, [])

    def test_dossier_failure_removes_only_new_output(self):
        self.status = 3
        self.call('dossier', '--report', 'report', expected=3)
        self.assertFalse((self.root / 'publication').exists())
        self.assertEqual(len(self.calls), 1)
        self.call('dossier', expected=1)
        self.assertEqual(len(self.calls), 1)


TUTORIAL_ADAPTER = ROOT / 'configured-workflows/automation-commands-tutorials.py'
TUTORIAL_PROCESSOR = ROOT / 'configured-workflows/tutorial-workflows.py'
TUTORIAL_NAMES = ('cpu_scheduling', 'signal_processing', 'statistical_verification')


class TutorialWorkflowTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="wv tutorial's ")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.main = runpy.run_path(str(TUTORIAL_PROCESSOR))['main']
        self.repo = self.root / 'repository'
        self.docs = self.repo / 'docs/tutorials'
        self.docs.mkdir(parents=True)
        (self.repo / 'configured-workflows').mkdir()
        shutil.copyfile(PROCESSOR, self.repo / 'configured-workflows/document-workflows.py')
        self.document = self.docs / 'cpu-scheduling-verification.md'
        self.document.write_text(
            block('inspect', 'tutorial', 'mkdir cpu-scheduling\ncd cpu-scheduling\ntouch inspected')
            + block('reference', 'tutorial', 'test -f inspected\ntouch reference')
            + block('verification', 'tutorial', 'test -f reference\ntouch verified')
            + block('publication', 'tutorial', 'test -f verified\nmkdir publication\ntouch publication/index.html publication.zip'))

    def call(self, *args, expected=0, invoke=None):
        globals_ = {'ROOT': self.repo}
        if invoke is not None:
            globals_['invoke'] = invoke
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.dict(self.main.__globals__, globals_), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = self.main(['cpu_scheduling', *args])
            except SystemExit as error:
                code = error.code
        self.assertEqual(code, expected, out.getvalue() + err.getvalue())
        return out.getvalue(), err.getvalue()

    def test_loose_native_report_markers_protect_ancestor_until_relocated(self):
        # Simulate copied diagnostics in a temporary root without writing to
        # the real /tmp or weakening protection of a genuine evidence tree.
        temporary = self.root / 'temporary'
        temporary.mkdir()
        copies = self.root / 'diagnostic-copies'
        copies.mkdir()
        for name in ('run.json', 'results.jsonl'):
            (temporary / name).write_text('{}\n')
        workspace = temporary / 'workspace'
        publication = runpy.run_path(str(ROOT / 'bin/vigilia-validate-publication'))
        sweep = runpy.run_path(str(ROOT / 'bin/vigilia-sweep'))
        self.assertTrue(sweep['protected_evidence_directory'](temporary))
        with self.assertRaisesRegex(ValueError, 'outside native evidence'):
            publication['outside_evidence'](workspace)
        _, err = self.call('--trusted', '--workspace', str(workspace), '--through', 'inspect', expected=2)
        self.assertIn(str(temporary), err)
        self.assertFalse(workspace.exists())
        for name in ('run.json', 'results.jsonl'):
            (temporary / name).rename(copies / name)
        self.assertTrue(sweep['protected_evidence_directory'](copies))
        self.assertFalse(sweep['protected_evidence_directory'](temporary))
        publication['outside_evidence'](workspace)
        self.call('--trusted', '--workspace', str(workspace), '--through', 'inspect')
        self.assertTrue((workspace / 'cpu-scheduling/inspected').is_file())

    def test_adapter_scheduling_help_completion_and_literal_dry_run(self):
        scheduled = []
        ns = {'execute_command_array': lambda commands, options: scheduled.append((commands, options)),
              '_completor_generic_expander': lambda data: data}
        exec(compile(TUTORIAL_ADAPTER.read_text(), str(TUTORIAL_ADAPTER), 'exec'), ns)
        for name in TUTORIAL_NAMES:
            operation = 'documentation_tutorial_' + name
            args = ['--trusted', '--workspace', "a workspace's $(touch bad); x", '--through', 'reference']
            ns[operation](args)
            commands, options = scheduled.pop()
            self.assertEqual(options, {'propagate_exit_code': 1, 'quiet': 1, 'literal_dry_run': 1})
            self.assertEqual(shlex.split(commands[0].split('tutorial-workflows.py" ', 1)[1]), [name, *args])
            help_text = ns[operation + '_help'](operation, [])
            self.assertIn('--through', help_text)
            self.assertIn('intentionally', help_text)
            self.assertEqual(ns[operation + '_completor'](operation, [], {})['operation_path'],
                             ['documentation', 'tutorial_' + name])
        registry = TUTORIAL_ADAPTER.parent / 'automation-configuration-data/workflow_filenames.yml'
        self.assertIn(TUTORIAL_ADAPTER.name, registry.read_text())
        self.assertEqual(set(self.main.__globals__['TUTORIALS']), set(TUTORIAL_NAMES))

    def test_prefix_retains_shared_workspace_and_refuses_resume(self):
        workspace = self.root / 'workspace'
        out, _ = self.call('--trusted', '--workspace', str(workspace), '--through', 'reference')
        project = workspace / 'cpu-scheduling'
        self.assertTrue((project / 'inspected').is_file())
        self.assertTrue((project / 'reference').is_file())
        self.assertFalse((project / 'verified').exists())
        self.assertIn('--through verification', out)
        self.call('--trusted', '--workspace', str(workspace), expected=2)
        self.assertTrue((project / 'reference').is_file())

    def test_full_default_workspace_and_optional_browser(self):
        home = self.root / 'home'
        home.mkdir()
        calls = []
        actual = self.main.__globals__['invoke']
        def invoke(argv):
            calls.append(argv)
            if argv[0] == 'xdg-open':
                self.assertTrue(Path(argv[1]).is_file())
                return 0
            return actual(argv)
        with mock.patch.dict(os.environ, {'HOME': str(home)}):
            out, _ = self.call('--trusted', '--show', invoke=invoke)
        workspace, = home.iterdir()
        project = workspace / 'cpu-scheduling'
        index = project / 'publication/index.html'
        self.assertTrue((project / 'publication.zip').is_file())
        self.assertEqual(calls[-1], ['xdg-open', index])
        self.assertIn('xdg-open ' + shlex.quote(str(index)), out)
        self.assertIn('intentional defect', out)

    def test_invalid_requests_and_native_failure_do_not_open_browser(self):
        workspace = self.root / 'workspace'
        self.call('--workspace', str(workspace), expected=2)
        self.call('--trusted', '--workspace', str(workspace), '--through', 'inspect', '--show', expected=2)
        self.assertFalse(workspace.exists())
        report = self.root / 'sealed'
        report.mkdir()
        (report / 'evidence-manifest.json').write_text('{}')
        self.call('--trusted', '--workspace', str(report / 'refused'), expected=2)
        self.assertFalse((report / 'refused').exists())
        self.document.write_text(block('inspect', 'tutorial', 'touch partial\nexit 7')
                                 + block('reference', 'tutorial', 'touch after')
                                 + block('verification', 'tutorial', 'true')
                                 + block('publication', 'tutorial', 'true'))
        _, err = self.call('--trusted', '--workspace', str(workspace), '--show', expected=7)
        self.assertTrue((workspace / 'partial').is_file())
        self.assertFalse((workspace / 'after').exists())
        self.assertIn('workspace retained', err)


class ImplementationLinkPolicyTests(unittest.TestCase):
    """Exercise production policy helpers without loading non-core Perl dependencies."""

    def perl(self, names, program, *args):
        source = (ROOT / 'bin/workflow').read_text()
        functions = []
        for name in names:
            match = re.search(r'^sub ' + re.escape(name) + r'\n\{.*?^\}', source, re.M | re.S)
            self.assertIsNotNone(match, name)
            functions.append(match.group())
        result = subprocess.run(['perl', '-MJSON::PP', '-e', '\n'.join(functions) + '\n' + program,
                                 '--', *map(str, args)], text=True, capture_output=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return json.loads(result.stdout)

    def test_registered_source_paths_do_not_depend_on_installed_links(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / 'source'
            source.mkdir()
            bindir = root / 'bin'
            bindir.mkdir()
            names = ['probe-commands', 'probe-commands-python.py']
            for name in names:
                (source / name).write_text('implementation')
            # Even a same-named foreign implementation in the user bin
            # directory must not influence the configured source paths.
            (bindir / names[0]).write_text('foreign implementation')
            program = r"""
                our $global_field_project_configuration = {
                    field_project_name => 'probe', sources_configuration_directory => shift @ARGV,
                    search_path_workflow_executable_directory => shift @ARGV,
                };
                our $global_technical_project_configuration = { (shift @ARGV) => [@ARGV] };
                our $global_execution_context = { options => {} };
                print JSON::PP::encode_json(_init_workflow_filenames_configured('true-paths'));
            """
            for key in ('workflow_filenames', 'command_filenames'):
                with self.subTest(key=key):
                    self.assertEqual(self.perl(['_init_workflow_filenames_configured'], program,
                                               source, bindir, key, *names),
                                     [str(source / name) for name in names])

    def test_installation_policy_keeps_locator_and_defaults_to_source_based_loading(self):
        program = r"""
            our $global_execution_context = { options => {}, variables => { global_execute_scheduled_commands => 1 } };
            our $global_program_name = 'workflow';
            our @calls;
            sub FieldProject::_init_get_field_project_configuration { { field_project_name => 'probe' } }
            sub Utilities::bin_path_choice { 'bin' }
            sub execute_shell_command { }
            sub execute_shell_command_array { }
            sub _install_script_symbolic_link_to_engine { push @calls, 'engine' }
            sub _install_script_symbolic_link_to_configuration { push @calls, 'locator' }
            sub _install_script_symbolic_link_to_commands_configured { push @calls, 'implementation' }
            sub _warn_legacy_colour_aliases { }
            builtin_configuration_install([@ARGV]);
            print JSON::PP::encode_json(\@calls);
        """
        for options, expected in (
            ([], ['engine', 'locator']),
            (['--implementation-links'], ['engine', 'locator', 'implementation']),
            (['--no-implementation-links'], ['engine', 'locator']),
            (['--no-implementation-links', '--implementation-links'], ['engine', 'locator', 'implementation']),
        ):
            with self.subTest(options=options):
                self.assertEqual(self.perl(['builtin_configuration_install'], program,
                                           '--commands', '--no-bash-completion', *options), expected)

    def test_rename_layout_preserves_foreign_entries_and_link_free_engine(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source, bindir = root / 'source', root / 'bin'
            source.mkdir()
            bindir.mkdir()
            engine = root / 'engine'
            engine.write_text('#!/bin/sh\nexit 0\n')
            engine.chmod(0o755)
            locator = source / 'probe-configuration'
            locator.touch()
            (bindir / 'probe-workflow').symlink_to(engine)
            (bindir / locator.name).symlink_to(locator)
            names = ['probe-commands', 'probe-commands-python.py', 'probe-commands-other']
            for name in names:
                (source / name).touch()
            program = r"""
                my ($bin, $source, @names) = @ARGV;
                my @files = map { { filename => $_ } } @names;
                print JSON::PP::encode_json(_project_rename_implementation_layout($bin, $source, 'probe', \@files));
            """
            def inspect():
                return self.perl(['_project_rename_implementation_layout'], program, bindir, source, *names)
            self.assertEqual(inspect(), {'link_free_engine': str(engine), 'implementation_links': []})
            (bindir / names[0]).symlink_to(source / names[0])
            (bindir / names[1]).write_text('unrelated regular file')
            (bindir / names[2]).symlink_to(engine)
            self.assertEqual(inspect(), {'link_free_engine': None, 'implementation_links': [
                {'directory': str(bindir), 'filename': names[0]}]})
            (bindir / names[0]).unlink()
            (bindir / names[1]).unlink()
            (bindir / names[2]).unlink()
            (bindir / names[2]).symlink_to(root / 'missing')
            # A dangling legacy entry must not be mistaken for a fresh,
            # link-free installation, or be removed without ownership proof.
            self.assertEqual(inspect(), {'link_free_engine': None, 'implementation_links': []})


    cleanup_helpers = ['_implementation_link_points_to', '_implementation_link_cleanup_candidate',
                       '_implementation_links_cleanup_inventory', '_implementation_link_cleanup_remove']

    def test_cleanup_inventory_requires_registry_and_matching_locator(self):
        with tempfile.TemporaryDirectory(prefix="wv cleanup's ") as tmp:
            root = Path(tmp).resolve()
            home, source, other = (root / name for name in ('home', 'source', 'other'))
            for path in (home, source, other):
                path.mkdir()
            directories = (home / 'bin', home / '.local/bin')
            for directory in directories:
                directory.mkdir(parents=True)
            locator = 'probe-configuration'
            for path in (source, other):
                (path / locator).write_text('configuration')
            names = ['probe-commands', 'probe-commands-python.py', 'probe-commands-foreign',
                     'probe-commands-regular', 'probe-commands-dangling', 'probe-commands-chain',
                     'probe-commands-directory', 'probe-commands-source-link']
            for name in names[:4] + [names[5]]:
                (source / name).write_text('implementation')
            (source / names[6]).mkdir()
            (source / names[7]).symlink_to(source / names[0])
            (other / names[2]).write_text('foreign implementation')
            (other / 'probe-commands-unregistered').write_text('unregistered')
            (source / 'probe-commands-unregistered').write_text('unregistered')
            first, second = directories
            (first / locator).symlink_to(source / locator)
            (second / locator).symlink_to(other / locator)
            (first / names[0]).symlink_to(source / names[0])
            (first / names[1]).symlink_to(os.path.relpath(source / names[1], first))
            (first / names[2]).symlink_to(other / names[2])
            (first / names[3]).write_text('ordinary file')
            (first / names[4]).symlink_to(source / names[4])
            (first / 'intermediate').symlink_to(source / names[5])
            (first / names[5]).symlink_to(first / 'intermediate')
            (first / names[6]).symlink_to(source / names[6])
            (first / names[7]).symlink_to(source / names[0])
            (first / 'probe-commands-unregistered').symlink_to(source / 'probe-commands-unregistered')
            (first / 'probe-workflow').symlink_to(source / names[0])
            (second / names[0]).symlink_to(source / names[0])
            def inventory():
                return self.perl(self.cleanup_helpers, r'''
                    my ($home, $source, @names) = @ARGV;
                    print JSON::PP::encode_json(_implementation_links_cleanup_inventory(
                        $home, $source, 'probe', \@names));
                ''', home, source, *names, names[0], '../probe-commands', 'other-commands')
            self.assertEqual([entry['path'] for entry in inventory()],
                             [str(first / name) for name in names[:2]])
            (second / locator).unlink()
            (second / locator).symlink_to(source / locator)
            self.assertEqual([entry['path'] for entry in inventory()],
                             [str(first / name) for name in names[:2]] + [str(second / names[0])])
            # A redirected directory must not be traversed, even if it
            # contains a matching locator and registered implementation.
            redirected = home / 'redirected'
            second.rename(redirected)
            second.symlink_to(redirected, target_is_directory=True)
            self.assertEqual([entry['path'] for entry in inventory()],
                             [str(first / name) for name in names[:2]])
            for name in names[:2]:
                self.assertTrue((first / name).is_symlink())

    def test_cleanup_rechecks_link_identity_and_locator_before_unlink(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            home, source = root / 'home', root / 'source'
            bindir = home / 'bin'
            bindir.mkdir(parents=True)
            source.mkdir()
            name = 'probe-commands'
            (source / name).write_text('source content')
            locator = 'probe-configuration'
            (source / locator).write_text('configuration')
            (bindir / locator).symlink_to(source / locator)
            link = bindir / name
            link.symlink_to(source / name)
            program = r'''
                my ($home, $source, $name, $action) = @ARGV;
                my $entries = _implementation_links_cleanup_inventory($home, $source, 'probe', [$name]);
                die 'expected one candidate' unless @$entries == 1;
                my $candidate = $entries->[0];
                if ($action eq 'replace') {
                    rename($candidate->{path}, "$candidate->{path}.old") or die $!;
                    symlink($candidate->{target}, $candidate->{path}) or die $!;
                } elsif ($action eq 'regular') {
                    unlink($candidate->{path}) or die $!;
                    open(my $fh, '>', $candidate->{path}) or die $!;
                    print $fh 'preserve'; close($fh);
                } elsif ($action eq 'locator') {
                    unlink("$home/bin/probe-configuration") or die $!;
                }
                my $success = eval { _implementation_link_cleanup_remove($candidate, $source, 'probe'); 1 };
                print JSON::PP::encode_json({success => !!$success, error => "$@"});
            '''
            def remove(action):
                return self.perl(self.cleanup_helpers, program, home, source, name, action)
            self.assertFalse(remove('replace')['success'])
            self.assertTrue(link.is_symlink())
            self.assertTrue((bindir / (name + '.old')).is_symlink())
            self.assertFalse(remove('regular')['success'])
            self.assertEqual(link.read_text(), 'preserve')
            link.unlink()
            link.symlink_to(source / name)
            self.assertFalse(remove('locator')['success'])
            self.assertTrue(link.is_symlink())
            (bindir / locator).symlink_to(source / locator)
            self.assertTrue(remove('normal')['success'])
            self.assertFalse(link.is_symlink())
            self.assertEqual((source / name).read_text(), 'source content')
            self.assertTrue((bindir / locator).is_symlink())

    def test_cleanup_builtin_requires_explicit_apply_and_execution(self):
        with tempfile.TemporaryDirectory(prefix="wv dry run's ") as tmp:
            root = Path(tmp).resolve()
            home, source = root / 'home', root / 'source'
            bindir = home / 'bin'
            bindir.mkdir(parents=True)
            source.mkdir()
            name = 'probe-commands'
            (source / name).write_text('implementation')
            (source / 'probe-configuration').write_text('configuration')
            (bindir / 'probe-configuration').symlink_to(source / 'probe-configuration')
            link = bindir / name
            link.symlink_to(source / name)
            program = r'''
                my ($home, $source, $name, $operation, $execute, $dry_run, @options) = @ARGV;
                local $ENV{HOME} = $home;
                our $global_target = 'builtin';
                our $global_operation = $operation;
                our $global_execution_context = { options => { option_dry_run => $dry_run },
                    variables => { global_execute_scheduled_commands => $execute } };
                our $global_program_name = 'workflow';
                our $global_field_project_configuration = {
                    field_project_name => 'probe', sources_configuration_directory => $source };
                our $global_technical_project_configuration = { workflow_filenames => [$name] };
                my $output = '';
                my $success;
                { local *STDOUT; open(STDOUT, '>', \$output) or die $!;
                  $success = eval { builtin_configuration_implementation_links_cleanup(\@options); 1 }; }
                print JSON::PP::encode_json({success => !!$success, output => $output, error => "$@"});
            '''
            def cleanup(execute, dry_run, *options, operation='configuration_implementation_links_cleanup'):
                return self.perl(self.cleanup_helpers + ['_init_workflow_filenames_configured',
                                 '_shell_quote', 'builtin_configuration_implementation_links_cleanup'], program,
                                 home, source, name, operation, int(execute), int(dry_run), *options)
            self.assertIn('Would remove:', cleanup(True, False)['output'])
            for execute in (False, True):
                command = cleanup(execute, True, '--apply')['output']
                self.assertEqual(shlex.split(command), ['unlink', '--', str(link)])
                self.assertTrue(link.is_symlink())
            self.assertEqual(cleanup(False, True)['output'], command)
            # Replay the literal command in this disposable fixture.
            subprocess.run(['bash', '-c', command], check=True)
            self.assertFalse(link.is_symlink())
            link.symlink_to(source / name)
            self.assertEqual(cleanup(False, False, '--apply')['output'], '')
            self.assertEqual(cleanup(True, False, '--apply', operation='.*')['output'], '')
            self.assertFalse(cleanup(True, False, '--apply', 'unexpected')['success'])
            self.assertTrue(link.is_symlink())
            self.assertIn('Removed:', cleanup(True, False, '--apply')['output'])
            self.assertFalse(link.is_symlink())
            self.assertIn('No verified implementation links found', cleanup(True, False, '--apply')['output'])

class SweepWorkflowTests(unittest.TestCase):
    def test_adapter_scheduling_help_completion_and_literal_dry_run(self):
        scheduled = []
        adapter = ROOT / 'configured-workflows/automation-commands-sweeps.py'
        ns = {'execute_command_array': lambda commands, options: scheduled.append((commands, options)),
              '_completor_generic_expander': lambda data: data}
        exec(compile(adapter.read_text(), str(adapter), 'exec'), ns)
        for mode, option in [('plan', None), ('run', '--trusted'), ('validate', '--require-pass')]:
            prefix = 'test_parameter_sweep_' + mode
            literal = "path with spaces; $(touch NEVER-CREATED).json"
            args = [literal] + ([option] if option else [])
            ns[prefix](args)
            commands, options = scheduled.pop()
            self.assertEqual(commands, ['python3 "$(git rev-parse --show-toplevel)/bin/vigilia-sweep" '
                                        + mode + ' ' + shlex.join(args)])
            self.assertEqual(options, {'propagate_exit_code': 1, 'quiet': 1, 'literal_dry_run': 1})
            help_text = ns[prefix + '_help'](prefix, [])
            completion = ns[prefix + '_completor'](prefix, [], {})
            self.assertEqual(completion['operation_path'], ['test', 'parameter_sweep_' + mode])
            if option:
                self.assertIn(option, help_text)
                self.assertIn(option, completion['option_descriptions'])


class ExecutionWorkflowTests(unittest.TestCase):
    def test_adapter_scheduling_help_completion_and_literal_dry_run(self):
        scheduled = []
        adapter = ROOT / 'configured-workflows/automation-commands-execution.py'
        ns = {'execute_command_array': lambda commands, options: scheduled.append((commands, options)),
              '_completor_generic_expander': lambda data: data}
        exec(compile(adapter.read_text(), str(adapter), 'exec'), ns)
        for mode, option in [('approve', '--trusted'), ('list', '--approval-sha256'),
                             ('prepare', '--point'), ('request', '--point'), ('submit', '--proposal-sha256'), ('validate', '--require-pass')]:
            prefix = 'test_execution_' + mode
            args = ["path with spaces; $(touch NEVER-CREATED).json", option]
            ns[prefix](args)
            commands, options = scheduled.pop()
            self.assertEqual(commands, ['python3 "$(git rev-parse --show-toplevel)/bin/vigilia-execute" '
                                        + mode + ' ' + shlex.join(args)])
            self.assertEqual(options, {'propagate_exit_code': 1, 'quiet': 1, 'literal_dry_run': 1})
            help_text = ns[prefix + '_help'](prefix, [])
            completion = ns[prefix + '_completor'](prefix, [], {})
            self.assertEqual(completion['operation_path'], ['test', 'execution_' + mode])
            self.assertIn(option, help_text)
            self.assertIn(option, completion['option_descriptions'])



class CollectionWorkflowTests(unittest.TestCase):
    def test_adapter_scheduling_help_completion_and_literal_dry_run(self):
        scheduled = []
        adapter = ROOT / 'configured-workflows/automation-commands-collections.py'
        ns = {'execute_command_array': lambda commands, options: scheduled.append((commands, options)),
              '_completor_generic_expander': lambda data: data}
        exec(compile(adapter.read_text(), str(adapter), 'exec'), ns)
        for mode, option in [('build', '--output-directory'), ('validate', '--source-root'),
                             ('query', '--parameter'), ('publish', '--include-source'), ('compare', '--point'),
                             ('prepare_query', '--output-directory'), ('query_index', '--snapshot-sha256'),
                             ('detail', '--publication-sha256'), ('serve', '--query-snapshot'),
                             ('extend', '--request'), ('validate_epoch', '--receipt-sha256')]:
            prefix = 'documentation_collection_' + mode
            args = ["catalog path's; $(touch NEVER-CREATED)"]
            if mode != 'query_index':
                args += ['--source-root', "other path's"]
            args += [option, 'value' if mode != 'validate' else 'root']
            ns[prefix](args)
            commands, options = scheduled.pop()
            self.assertEqual(commands, ['python3 "$(git rev-parse --show-toplevel)/bin/vigilia-collection" '
                                        + mode.replace('_', '-') + ' ' + shlex.join(args)])
            self.assertEqual(options, {'propagate_exit_code': 1, 'quiet': 1, 'literal_dry_run': 1})
            help_text = ns[prefix + '_help'](prefix, [])
            completion = ns[prefix + '_completor'](prefix, [], {})
            self.assertEqual(completion['operation_path'], ['documentation', 'collection_' + mode])
            self.assertIn(option, help_text)
            self.assertIn(option, completion['option_descriptions'])
            if mode == 'serve':
                for key in ('--execution-approval', '--execution-approval-sha256', '--execution-workspace',
                            '--execution-trusted', '--execution-output-directory', '--max-executions',
                            '--epoch-output-directory'):
                    self.assertIn(key, help_text)
                    self.assertIn(key, completion['option_descriptions'])
            if mode == 'query_index':
                self.assertNotIn('--source-root', completion['option_descriptions'])
                self.assertIn('NOT live validation', help_text)
            else:
                self.assertIn('--source-root', completion['option_descriptions'])
        self.assertIn(adapter.name, (ROOT / 'configured-workflows/automation-configuration-data/workflow_filenames.yml').read_text())

DEMO_ADAPTER = ROOT / 'configured-workflows/automation-commands-demos.py'
DEMO_PROCESSOR = ROOT / 'configured-workflows/demo-workflows.py'
DEMO_NAMES = ('integrated_engineering', 'cpu_scheduling', 'signal_processing',
              'statistical_verification', 'signal_sweep', 'approved_execution', 'retained_collection')


class DemoWorkflowTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="wv demo's ")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.main = runpy.run_path(str(DEMO_PROCESSOR))['main']
        self.repo = self.root / 'repository'
        docs = self.repo / 'docs/demos'
        docs.mkdir(parents=True)
        (self.repo / 'configured-workflows').mkdir()
        shutil.copyfile(PROCESSOR, self.repo / 'configured-workflows/document-workflows.py')
        self.document = docs / 'signal-parameter-sweep.md'
        self.document.write_text(
            block('prepare', 'demo', 'touch prepared')
            + block('sweeps', 'demo', 'test -f prepared\ntouch swept')
            + block('publish', 'demo', 'test -f swept\nmkdir sweep-publication sweep-fault-publication\n'
                    'touch sweep-publication/index.html sweep-fault-publication/index.html '
                    'sweep-publication.zip sweep-fault-publication.zip')
            + block('request', 'demo', 'test -f prepared\nprintf "%s" "$WV_DEMO_POINT" > selected\n'
                    'mkdir request-publication\ntouch request-publication/index.html request-publication.zip'))

    def test_retained_collection_demo_delegation(self):
        document = self.repo / 'docs/demos/retained-collection.md'
        document.write_text(block('prepare', 'demo', 'touch independent-sources')
                            + block('collect', 'demo', 'test -f independent-sources\n'
                                    'mkdir collection-publication\n'
                                    'touch collection-publication/index.html collection-publication.zip')
                            + block('compare', 'demo', 'mkdir waveform-comparison spectrum-comparison\n'
                                    'touch waveform-comparison/index.html waveform-comparison.zip '
                                    'spectrum-comparison/index.html spectrum-comparison.zip')
                            + block('epoch', 'demo', 'mkdir epoch-publication epoch-comparison\n'
                                    'touch epoch-publication/index.html epoch-publication.zip '
                                    'epoch-comparison/index.html epoch-comparison.zip'))
        workspace = self.root / 'collection demo'
        out, _ = self.call('retained_collection', '--trusted', '--workspace', str(workspace))
        self.assertTrue((workspace / 'collection-publication/index.html').is_file())
        self.assertIn('collection-publication.zip', out)
        self.call('retained_collection', '--trusted', '--workspace', str(workspace), expected=2)

    def call(self, *args, expected=0, invoke=None):
        globals_ = {'ROOT': self.repo}
        if invoke is not None:
            globals_['invoke'] = invoke
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.dict(self.main.__globals__, globals_), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = self.main(list(args))
            except SystemExit as error:
                code = error.code
        self.assertEqual(code, expected, out.getvalue() + err.getvalue())
        return out.getvalue(), err.getvalue()

    def test_adapter_help_completion_and_literal_scheduling(self):
        scheduled = []
        ns = {'execute_command_array': lambda commands, options: scheduled.append((commands, options)),
              '_completor_generic_expander': lambda data: data}
        exec(compile(DEMO_ADAPTER.read_text(), str(DEMO_ADAPTER), 'exec'), ns)
        self.assertEqual(set(self.main.__globals__['MODES']), set(DEMO_NAMES))
        for name in DEMO_NAMES:
            op = 'demo_' + name
            args = ['--trusted', '--workspace', "demo path's; $(touch NEVER-CREATED)"]
            ns[op](args)
            commands, options = scheduled.pop()
            self.assertEqual(commands, ['python3 "$(git rev-parse --show-toplevel)/configured-workflows/'
                                        'demo-workflows.py" ' + name + ' ' + shlex.join(args)])
            self.assertEqual(options, {'propagate_exit_code': 1, 'quiet': 1, 'literal_dry_run': 1})
            help_text = ns[op + '_help']('demo ' + name, ['manual'])
            self.assertIn(f'automation-workflow demo {name} -- --trusted', help_text)
            completion = ns[op + '_completor'](op, [], {})
            self.assertEqual(completion['operation_path'], ['demo', name])
            self.assertIn('--trusted', help_text)
            self.assertIn('--trusted', completion['option_descriptions'])
            self.assertEqual('--show' in completion['option_descriptions'], name != 'integrated_engineering')
            self.assertEqual('--point' in completion['option_descriptions'], name == 'approved_execution')
            self.assertEqual('--through' in completion['option_descriptions'], name in TUTORIAL_NAMES)
        help_text = ns['demo_signal_sweep_help']('automation-workflow demo signal_sweep', ['manual'])
        for number in range(1, 6):
            self.assertIn(f'{number}. ', help_text)
        self.assertIn('No such', help_text)
        self.assertIn('quality gate', help_text)
        self.assertIn('Explore outcome matrix', help_text)

    def test_declared_document_inventory_and_syntax(self):
        document = ROOT / 'docs/demos/signal-parameter-sweep.md'
        result = subprocess.run([sys.executable, PROCESSOR, 'list', document, '--format', 'json'],
                                check=True, capture_output=True, text=True)
        blocks = json.loads(result.stdout)
        self.assertEqual([block['id'] for block in blocks], ['prepare', 'sweeps', 'publish', 'request'])
        self.assertTrue(all('demo' in block['tags'] for block in blocks))
        subprocess.run([sys.executable, PROCESSOR, 'validate', document, '--tags', 'demo'], check=True)
        document = ROOT / 'docs/demos/retained-collection.md'
        result = subprocess.run([sys.executable, PROCESSOR, 'list', document, '--format', 'json'],
                                check=True, capture_output=True, text=True)
        self.assertEqual([block['id'] for block in json.loads(result.stdout)], ['prepare', 'collect', 'compare', 'epoch'])
        subprocess.run([sys.executable, PROCESSOR, 'validate', document, '--tags', 'demo'], check=True)
        self.assertIn(DEMO_ADAPTER.name, (ROOT / 'configured-workflows/automation-configuration-data/workflow_filenames.yml').read_text())
        self.assertIn('  demo:\n', (ROOT / 'configured-workflows/automation-configuration-data/targets.yml').read_text())

    def test_fresh_sweep_and_approved_request_sequences(self):
        calls = []
        actual = self.main.__globals__['invoke']

        def invoke(argv, env=None):
            calls.append(argv)
            if argv[0] == 'xdg-open':
                self.assertTrue(Path(argv[1]).is_file())
                return 0
            return actual(argv, env)

        workspace = self.root / "sweep demo's"
        with mock.patch.dict(os.environ, {'WV_DEMO_POINT': 'invalid'}):
            out, _ = self.call('signal_sweep', '--trusted', '--workspace', str(workspace), '--show', invoke=invoke)
        self.assertTrue((workspace / 'swept').is_file())
        self.assertFalse((workspace / 'selected').exists())
        self.assertIn(shlex.quote(str(workspace / 'sweep-fault-publication/index.html')), out)
        self.assertEqual(calls[-1], ['xdg-open', workspace / 'sweep-publication/index.html'])
        self.call('signal_sweep', '--trusted', '--workspace', str(workspace), expected=2)
        workspace = self.root / 'request-demo'
        out, _ = self.call('approved_execution', '--trusted', '--workspace', str(workspace), '--point', 'half')
        self.assertEqual((workspace / 'selected').read_text(), 'half')
        self.assertFalse((workspace / 'swept').exists())
        self.assertIn('request-publication.zip', out)

    def test_tutorial_and_integrated_demo_delegation(self):
        calls = []
        def tutorial(argv, env=None):
            calls.append(argv)
            return 0
        workspace = self.root / 'cpu-demo'
        self.call('cpu_scheduling', '--trusted', '--workspace', str(workspace), '--through', 'reference', invoke=tutorial)
        self.assertEqual(calls[0], [sys.executable, self.repo / 'configured-workflows/tutorial-workflows.py',
                                    'cpu_scheduling', '--trusted', '--workspace', workspace, '--through', 'reference'])
        # The integrated example runs its existing marked document, not a second build script.
        docs = self.repo / 'docs/tutorials'
        docs.mkdir()
        (docs / 'integrated-engineering-example.md').write_text(
            block('build', 'tutorial', 'touch built')
            + block('specification', 'tutorial', 'test -f built')
            + block('regression', 'tutorial', 'true')
            + block('recovery', 'tutorial', 'mkdir report-recovered\ntouch report-recovered/evidence-manifest.json'))
        out, _ = self.call('integrated_engineering', '--trusted', '--workspace', str(self.root / 'integrated'))
        self.assertIn('intentional defect', out)

    def test_refusal_and_failure_retain_diagnostics_without_browser(self):
        workspace = self.root / 'refused'
        for args in (['signal_sweep'], ['approved_execution', '--trusted', '--point', 'unknown'],
                     ['integrated_engineering', '--trusted', '--show'],
                     ['signal_processing', '--trusted', '--through', 'inspect', '--show']):
            self.call(*args, '--workspace', str(workspace), expected=2)
            self.assertFalse(workspace.exists())
        for marker in ('sweep-manifest.json', 'execution-manifest.json', 'collection-index.json', 'publication-manifest.json', 'run.json'):
            protected = self.root / ('protected-' + marker)
            protected.mkdir()
            (protected / marker).write_text('{}')
            self.call('signal_sweep', '--trusted', '--workspace', str(protected / 'refused'), expected=2)
            self.assertFalse((protected / 'refused').exists())
        self.document.write_text(block('prepare', 'demo', 'touch partial\nexit 7')
                                 + block('sweeps', 'demo', 'touch after')
                                 + block('publish', 'demo', 'true'))
        _, err = self.call('signal_sweep', '--trusted', '--workspace', str(workspace), '--show', expected=7)
        self.assertTrue((workspace / 'partial').is_file())
        self.assertFalse((workspace / 'after').exists())
        self.assertIn('workspace retained', err)


@unittest.skipUnless(os.environ.get('WV_DEMO_REAL') == '1', 'set WV_DEMO_REAL=1 for the additional native demonstrations')
class DemoNativeTests(unittest.TestCase):
    def test_signal_sweep_and_approved_execution(self):
        # Opt-in: native demo execution is intentionally not repeated in each smoke run.
        with tempfile.TemporaryDirectory(prefix="wv-native-demo-") as tmp:
            root = Path(tmp)
            for name, options in [('signal_sweep', []), ('approved_execution', ['--point', 'half'])]:
                workspace = root / name
                result = subprocess.run([sys.executable, DEMO_PROCESSOR, name, '--trusted',
                                         '--workspace', workspace, *options], cwd=ROOT, timeout=180,
                                        text=True, capture_output=True)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                if name == 'signal_sweep':
                    for sweep, status in [('sweep', 'passed'), ('sweep-fault', 'failed')]:
                        record = json.loads((workspace / sweep / 'sweep.json').read_text())
                        self.assertEqual([p['status'] for p in record['points']], [status, status])
                        self.assertTrue((workspace / (sweep + '-publication.zip')).is_file())
                else:
                    self.assertEqual((workspace / 'approval.json').read_bytes(),
                                     (workspace / 'approval-after.json').read_bytes())
                    record = json.loads((workspace / 'request-half/request.json').read_text())
                    self.assertEqual(record['point'], 'half')
                    self.assertEqual(record['sweep_exit_code'], 0)
                    self.assertTrue((workspace / 'request-publication.zip').is_file())


    def test_retained_collection(self):
        with tempfile.TemporaryDirectory(prefix='wv-native-collection-demo-') as tmp:
            workspace = Path(tmp) / 'collection'
            result = subprocess.run([sys.executable, DEMO_PROCESSOR, 'retained_collection', '--trusted',
                                     '--workspace', workspace], cwd=ROOT, timeout=240,
                                    text=True, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            index = json.loads((workspace / 'collection/collection-index.json').read_text())
            self.assertEqual([source['id'] for source in index['sources']], ['passing', 'fault', 'approved-half'])
            self.assertEqual([source['exit_code'] for source in index['sources']], [0, 1, 0])
            self.assertTrue((workspace / 'collection-publication.zip').is_file())
            self.assertTrue((workspace / 'collection-publication/sources/approved-half/index.html').is_file())
            receipt = json.loads((workspace / 'query-snapshot-receipt.json').read_text())
            self.assertEqual(receipt['point_count'], 5)
            self.assertTrue((workspace / 'query-snapshot/collection-query.sqlite3').is_file())
            result = json.loads((workspace / 'snapshot-half-page.json').read_text())
            self.assertEqual(result['snapshot_sha256'], receipt['snapshot_sha256'])
            self.assertEqual(result['matched_points'], 3)
            self.assertEqual(len(result['points']), 1)
            self.assertEqual(result['source_validation'], 'collection-reconciled-at-preparation-only')
            detail = json.loads((workspace / 'detail-fault-half-receipt.json').read_text())
            reused = json.loads((workspace / 'detail-fault-half-reused.json').read_text())
            self.assertEqual(detail['native_outcome'], 'failed')
            self.assertEqual(detail['index_sha256'], receipt['index_sha256'])
            self.assertEqual(detail['source_validation'], 'selected-source-reconciled-only')
            self.assertFalse(detail['cache_hit'])
            self.assertTrue(reused['cache_hit'])
            self.assertEqual(detail['publication_manifest_sha256'], reused['publication_manifest_sha256'])
            self.assertTrue((workspace / 'detail-fault-half.zip').is_file())
            self.assertTrue((Path(detail['directory']) / 'index.html').is_file())
            for name in ('waveform-comparison', 'spectrum-comparison'):
                self.assertTrue((workspace / (name + '.zip')).is_file())
                data = json.loads((workspace / name / 'comparison.json').read_text())
                self.assertEqual([item['native_outcome'] for item in data['series']], ['passed', 'failed', 'passed'])
                self.assertEqual(len({item['run_id'] for item in data['series']}), 3)

            epoch = json.loads((workspace / 'extended-epoch-receipt.json').read_text())
            self.assertEqual(epoch['point_count'], 6)
            self.assertEqual(epoch['parent_index_sha256'], receipt['index_sha256'])
            self.assertEqual(epoch['added_requests'][0]['id'], 'fresh-half')
            self.assertTrue((workspace / 'epoch-publication.zip').is_file())
            data = json.loads((workspace / 'epoch-comparison/comparison.json').read_text())
            self.assertEqual([item['native_outcome'] for item in data['series']],
                             ['passed', 'failed', 'passed', 'passed'])
            self.assertEqual(len({item['run_id'] for item in data['series']}), 4)

            # Exercise the actual loopback service against the real native
            # signal demo (fixture-based HTTP tests use synthetic sweeps).
            import http.client
            import select
            import signal
            from urllib.parse import urlsplit, urlencode
            session = workspace / 'explorer-session'
            approval = workspace / 'approved/approval.json'
            approval_pin = (workspace / 'approved/approval.sha256').read_text().strip()
            reviewed = workspace / 'approved/signal'
            requests = workspace / 'explorer-requests'
            before_index = (workspace / 'collection/collection-index.json').read_bytes()
            proc = subprocess.Popen([sys.executable, ROOT / 'bin/vigilia-collection', 'serve',
                                     workspace / 'collection', '--source-root', workspace,
                                     '--index-sha256', receipt['index_sha256'],
                                     '--query-snapshot', workspace / 'query-snapshot',
                                     '--snapshot-sha256', receipt['snapshot_sha256'],
                                     '--output-directory', session, '--max-publications', '2',
                                     '--execution-approval', approval, '--execution-approval-sha256', approval_pin,
                                     '--execution-workspace', reviewed, '--execution-trusted',
                                     '--execution-output-directory', requests,
                                     '--epoch-output-directory', workspace / 'explorer-epoch'],
                                    cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            try:
                self.assertTrue(select.select([proc.stdout], [], [], 30)[0])
                line = proc.stdout.readline()
                self.assertTrue(line.startswith('Collection explorer: '), line)
                url = urlsplit(line.split(': ', 1)[1].strip())
                self.assertEqual(url.hostname, '127.0.0.1')
                def request(route='', form=None, absolute=False):
                    conn = http.client.HTTPConnection(url.hostname, url.port, timeout=60)
                    try:
                        headers = {} if form is None else {
                            'Content-Type': 'application/x-www-form-urlencoded',
                            'Origin': 'http://' + url.netloc}
                        conn.request('GET' if form is None else 'POST',
                                     route if absolute else url.path + route,
                                     None if form is None else urlencode(form, doseq=True), headers)
                        response = conn.getresponse()
                        body = response.read().decode()
                        self.assertEqual(response.status, 200, body[:1000])
                        return body
                    finally:
                        conn.close()
                page = request('?' + urlencode(dict(name1='application.amplitude', kind1='number',
                                                     argument1='0.5', unit1='')))
                self.assertIn('3 of 5 points match', page)
                self.assertIn('Prepare approved experiment', page)
                self.assertIn('half', request('prepare'))
                review = request('prepare', {'point': 'unit'})
                self.assertIn('Prepared, not authorized', review)
                proposal_path = re.search(r'href="([^"]+/proposal.json)"', review)[1]
                proposal = json.loads(request(proposal_path, absolute=True))
                self.assertEqual(proposal['point'], 'unit')
                self.assertEqual(proposal['approval_sha256'], approval_pin)
                self.assertFalse(proposal['execution_authorized'])
                self.assertFalse((reviewed / 'observed.csv').exists())
                self.assertEqual(list(session.iterdir()), [])
                confirmation = {key: re.search(r'name="' + key + r'" value="([^"]+)"', review)[1]
                                for key in ('proposal_sha256', 'review_token')}
                page = request('execute', dict(confirmation, confirm='yes'))
                self.assertIn('unit: retained', page)
                request_path = requests / 'request-0001'
                record = json.loads((request_path / 'request.json').read_text())
                self.assertEqual(record['authorization'], 'local-explorer-confirmation')
                self.assertEqual(record['proposal_sha256'], confirmation['proposal_sha256'])
                checked = subprocess.run([sys.executable, ROOT / 'bin/vigilia-execute', 'validate', request_path,
                                          '--approval-sha256', approval_pin, '--proposal-sha256',
                                          confirmation['proposal_sha256'], '--require-pass'],
                                         cwd=ROOT, text=True, capture_output=True, timeout=60)
                self.assertEqual(checked.returncode, 0, checked.stdout + checked.stderr)
                self.assertEqual((workspace / 'collection/collection-index.json').read_bytes(), before_index)
                self.assertFalse((reviewed / 'observed.csv').exists())
                self.assertIn('5 of 5 points match', request())
                page = request('epoch', {'request': record['request_id']})
                self.assertIn('New collection epoch', page)
                self.assertIn('5 of 5 points match', request())
                epoch_path = workspace / 'explorer-epoch'
                import hashlib
                epoch_pin = hashlib.sha256((epoch_path / 'collection-epoch-receipt.json').read_bytes()).hexdigest()
                checked = subprocess.run([sys.executable, ROOT / 'bin/vigilia-collection', 'validate-epoch',
                                          epoch_path, '--source-root', workspace, '--receipt-sha256', epoch_pin],
                                         cwd=ROOT, text=True, capture_output=True, timeout=60)
                self.assertEqual(checked.returncode, 0, checked.stdout + checked.stderr)
                new = json.loads(checked.stdout)
                self.assertEqual(new['parent_index_sha256'], receipt['index_sha256'])
                self.assertEqual(new['point_count'], 6)
                self.assertEqual(new['added_requests'][0]['request_id'], record['request_id'])
                self.assertEqual((workspace / 'collection/collection-index.json').read_bytes(), before_index)
                page = request('detail', {'observation': 'fault/half'})
                self.assertIn('Generated detail publication', page)
                path = re.search(r'href="([^"]+/index.html)"', page)[1]
                self.assertIn('Native assertion outcome: failed', request(path, absolute=True))
                self.assertIn('Reused pinned publication', request('detail', {'observation': 'fault/half'}))
                page = request('compare', dict(observation=['passing/half', 'fault/half', 'approved-half/half'],
                                               checkpoint='spectrum-check', domain='amplitude-spectrum',
                                               alignment='column', x_column='frequency_hz', y_column='amplitude',
                                               x_unit='Hz'))
                path = re.search(r'href="([^"]+/index.html)"', page)[1]
                compared = json.loads(request(path.replace('index.html', 'comparison.json'), absolute=True))
                self.assertEqual(compared['collection_sha256'], receipt['index_sha256'])
                self.assertEqual([item['native_outcome'] for item in compared['series']], ['passed', 'failed', 'passed'])
            finally:
                proc.send_signal(signal.SIGINT)
                try:
                    stdout, stderr = proc.communicate(timeout=10)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    stdout, stderr = proc.communicate()
                self.assertEqual(proc.returncode, 0, stdout + stderr)
            self.assertEqual(len(list(session.iterdir())), 2)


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
            self.assertEqual(list((home / '.local/bin').glob('automation-commands*')), [])
            workflows = run([launcher, '--help-workflows'])
            for op in OPERATIONS:
                self.assertIn('documentation workflow_' + op, workflows)
            for mode, native in [('validate', 'validate'), ('check_links', 'links'), ('check_manuals', 'manuals')]:
                self.assertIn('documentation ' + mode, workflows)
                operation = [launcher, 'documentation', mode]
                self.assertIn('--root', run([*operation, '--help']))
                preview = run([*operation, '--dry-run', '--', '--root', str(ROOT)])
                self.assertIn('ci/check-documentation.py" ' + native, preview)
                self.assertNotIn('Running in dry_run', preview)
            run([launcher, 'documentation', 'validate', '--', '--source-only'])
            # The native CI entry points schedule the same configured process.
            # Inspect and preview only: recursively running CI here would run this test again.
            self.assertIn('ci plan', workflows)
            self.assertIn('ci run', workflows)
            for mode in ('plan', 'run', 'validate'):
                self.assertIn('test parameter_sweep_' + mode, workflows)
            sweep_plan = ROOT / 'examples/signal-processing/sweep.json'
            sweep_command = [launcher, 'test', 'parameter_sweep_plan', str(sweep_plan)]
            preview = run(sweep_command[:3] + ['--dry-run'] + sweep_command[3:])
            self.assertIn('bin/vigilia-sweep" plan', preview)
            self.assertNotIn('Running in dry_run', preview)
            points = json.loads(run(sweep_command))['points']
            self.assertEqual([point['id'] for point in points], ['unit', 'half'])
            self.assertIn('--trusted', run([launcher, 'test', 'parameter_sweep_run', '--help']))
            for mode in ('build', 'validate', 'query', 'publish', 'compare', 'prepare_query', 'query_index', 'detail', 'serve', 'extend', 'validate_epoch'):
                self.assertIn('documentation collection_' + mode, workflows)
            collection_command = [launcher, 'documentation', 'collection_build']
            preview = run([*collection_command, '--dry-run', 'catalog.json', '--',
                           '--source-root', str(root), '--output-directory', str(root / 'not-created-collection')])
            self.assertIn('bin/vigilia-collection" build', preview)
            self.assertNotIn('Running in dry_run', preview)
            self.assertFalse((root / 'not-created-collection').exists())
            self.assertIn('--source-root', run([*collection_command, '--help']))
            prepare_command = [launcher, 'documentation', 'collection_prepare_query']
            query_command = [launcher, 'documentation', 'collection_query_index']
            preview = run([*prepare_command, '--dry-run', 'collection', '--',
                           '--source-root', str(root), '--output-directory', str(root / 'not-created-query')])
            self.assertIn('bin/vigilia-collection" prepare-query', preview)
            self.assertFalse((root / 'not-created-query').exists())
            preview = run([*query_command, '--dry-run', 'snapshot', '--',
                           '--snapshot-sha256', 'a' * 64, '--source', 'first', '--point', 'half'])
            self.assertIn('bin/vigilia-collection" query-index', preview)
            self.assertNotIn('Running in dry_run', preview)
            self.assertIn('NOT live validation', run([*query_command, '--help']))
            detail_command = [launcher, 'documentation', 'collection_detail']
            preview = run([*detail_command, '--dry-run', 'collection', '--',
                           '--source-root', str(root), '--index-sha256', 'a' * 64, '--source', 'first',
                           '--point', 'half', '--cache-directory', str(root / 'not-created-cache')])
            self.assertIn('bin/vigilia-collection" detail', preview)
            self.assertFalse((root / 'not-created-cache').exists())
            self.assertNotIn('Running in dry_run', preview)
            self.assertIn('--publication-sha256', run([*detail_command, '--help']))
            serve_command = [launcher, 'documentation', 'collection_serve']
            preview = run([*serve_command, '--dry-run', 'collection', '--',
                           '--source-root', str(root), '--index-sha256', 'a' * 64,
                           '--query-snapshot', 'snapshot', '--snapshot-sha256', 'b' * 64,
                           '--output-directory', str(root / 'not-created-session')])
            self.assertIn('bin/vigilia-collection" serve', preview)
            self.assertFalse((root / 'not-created-session').exists())
            self.assertNotIn('Running in dry_run', preview)
            self.assertIn('stop with Ctrl-C', run([*serve_command, '--help']))
            for name in DEMO_NAMES:
                self.assertIn('demo ' + name, workflows)
            demo_command = [launcher, 'demo', 'signal_sweep']
            demo_workspace = root / 'not-created-demo'
            preview = run([*demo_command, '--dry-run', '--', '--trusted', '--workspace', str(demo_workspace)])
            self.assertIn('demo-workflows.py" signal_sweep', preview)
            self.assertNotIn('Running in dry_run', preview)
            self.assertFalse(demo_workspace.exists())
            help_text = run([*demo_command, '--help'])
            self.assertIn('3. Return to the overview', help_text)
            self.assertIn('5. Open the fault publication', help_text)
            self.assertIn('--point', run([launcher, 'demo', 'approved_execution', '--help']))
            run([*demo_command, '--', '--workspace', str(demo_workspace)], expected=2)
            self.assertFalse(demo_workspace.exists())
            # Exercise the actual builtin manual generation without PDF/viewer dependencies.
            run([launcher, 'builtin', 'manual', 'demo', '--', '--no-output-pdf',
                 '--no-view', '--no-include-interactions'])
            manuals = list((root / 'configured-workflows').rglob('*-manual-demo.rst'))
            self.assertEqual(len(manuals), 1)
            manual = manuals[0].read_text()
            self.assertIn('The workflow engine captures process knowledge', manual)
            self.assertIn('3. Return to the overview', manual)
            self.assertIn('Approved fresh execution', manual)
            self.assertIn('Independent verification experiments in a retained collection', manual)
            self.assertIn('Executable process and product knowledge', manual)
            self.assertFalse(demo_workspace.exists())
            for mode in ('approve', 'list', 'prepare', 'request', 'submit', 'validate'):
                self.assertIn('test execution_' + mode, workflows)
            reviewed_project = root / 'reviewed project'
            reviewed_project.mkdir()
            (reviewed_project / 'sweep.json').write_bytes(sweep_plan.read_bytes())
            approval = root / 'approval.json'
            approve_command = [launcher, 'test', 'execution_approve', str(reviewed_project / 'sweep.json'),
                               '--', '--workspace', str(reviewed_project), '--output', str(approval), '--trusted']
            preview = run(approve_command[:3] + ['--dry-run'] + approve_command[3:])
            self.assertIn('bin/vigilia-execute" approve', preview)
            self.assertNotIn('Running in dry_run', preview)
            self.assertFalse(approval.exists())
            pin = run(approve_command).strip()
            self.assertRegex(pin, r'^[0-9a-f]{64}$')
            listing = [launcher, 'test', 'execution_list', str(approval), '--', '--approval-sha256']
            self.assertEqual([p['id'] for p in json.loads(run([*listing, pin]))['points']], ['unit', 'half'])
            run([*listing, '0' * 64], expected=1)
            self.assertIn('--point', run([launcher, 'test', 'execution_request', '--help']))
            proposal_command = [launcher, 'test', 'execution_prepare', str(approval), '--',
                                '--approval-sha256', pin, '--point', 'half',
                                '--workspace', str(reviewed_project)]
            preview = run(proposal_command[:3] + ['--dry-run'] + proposal_command[3:])
            self.assertIn('bin/vigilia-execute" prepare', preview)
            self.assertNotIn('Running in dry_run', preview)
            proposal = json.loads(run(proposal_command))
            self.assertEqual(proposal['point'], 'half')
            self.assertFalse(proposal['execution_authorized'])
            submit_command = [launcher, 'test', 'execution_submit', str(approval), '--',
                              '--approval-sha256', pin, '--proposal', 'proposal.json',
                              '--proposal-sha256', '0' * 64, '--workspace', str(reviewed_project),
                              '--output-directory', str(root / 'not-created-submission'), '--trusted']
            preview = run(submit_command[:3] + ['--dry-run'] + submit_command[3:])
            self.assertIn('bin/vigilia-execute" submit', preview)
            self.assertNotIn('Running in dry_run', preview)
            self.assertFalse((root / 'not-created-submission').exists())
            self.assertIn('--proposal-sha256', run([launcher, 'test', 'execution_submit', '--help']))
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

            sweep_publication = [launcher, 'documentation', 'publication_sweep']
            self.assertIn('--sweep', run([*sweep_publication, '--help']))
            self.assertIn('--interactive', run([*sweep_publication, '--help']))
            preview = run([*sweep_publication, '--dry-run', '--', '--sweep', 'missing-sweep',
                           '--output-directory', str(root / 'sweep-publication'), '--interactive'])
            self.assertIn('publication-workflows.py" sweep', preview)
            self.assertNotIn('Running in dry_run', preview)
            run([*sweep_publication, '--', '--sweep', 'missing-sweep',
                 '--output-directory', str(root / 'sweep-publication')], expected=1)
            self.assertFalse((root / 'sweep-publication').exists())

            # D7a: the installed configuration delegates publication to the
            # source engine and publisher, without a new application run.
            for mode in PUBLICATION_MODES:
                self.assertIn('documentation publication_' + mode, workflows)
            for name in TUTORIAL_NAMES:
                self.assertIn('documentation tutorial_' + name, workflows)
                self.assertIn('--through', run([launcher, 'documentation', 'tutorial_' + name, '--help']))
            tutorial_workspace = root / "retained tutorial's workspace"
            tutorial_command = [launcher, 'documentation', 'tutorial_cpu_scheduling']
            tutorial_args = ['--', '--trusted', '--through', 'inspect', '--workspace', str(tutorial_workspace)]
            tutorial_preview = run(tutorial_command + ['--dry-run'] + tutorial_args)
            self.assertIn('tutorial-workflows.py" cpu_scheduling', tutorial_preview)
            self.assertNotIn('Running in dry_run', tutorial_preview)
            self.assertFalse(tutorial_workspace.exists())
            self.assertIn('Tutorial stages completed successfully: inspect', run(tutorial_command + tutorial_args))
            project = tutorial_workspace / 'cpu-scheduling'
            self.assertTrue((project / 'inspection/processing-selection.json').is_file())
            self.assertFalse((project / 'observed.log').exists())
            self.assertFalse((project / 'report-pass').exists())
            example = root / 'graph-example'
            shutil.copytree(ROOT / 'examples/processing-graph', example)
            config = example / 'vigilia.config'
            config.write_text(config.read_text().replace('return {', "return {reporting_directory => './keep-report', html_output_directory => './keep-manual',"))
            for directory in ('keep-report', 'keep-manual'):
                (example / directory).mkdir()
                (example / directory / 'sentinel').write_text('keep')
            def publication(mode, output, *arguments, dry_run=False, expected=0):
                return run([launcher, 'documentation', 'publication_' + mode,
                            *(['--dry-run'] if dry_run else []), '--', '--workspace', str(example),
                            '--output-directory', output, *arguments], expected=expected)
            preview = publication('selection', 'inspection', '--tag-query', 'example', dry_run=True)
            self.assertFalse((example / 'inspection').exists())
            self.assertIn('python3 "$(git rev-parse --show-toplevel)/configured-workflows/publication-workflows.py" selection', preview)
            self.assertNotIn('Running in dry_run', preview)
            publication('selection', 'inspection', '--tag-query', 'example')
            manifest = example / 'inspection/processing-selection.json'
            self.assertEqual(len(json.loads(manifest.read_text())['cases']), 1)
            publication('specifications', 'manual', '--tag-query', 'example')
            self.assertTrue((example / 'manual/index.html').is_file())
            self.assertFalse((example / 'observed.txt').exists())
            for directory in ('keep-report', 'keep-manual'):
                self.assertEqual(list((example / directory).iterdir()), [example / directory / 'sentinel'])
            # Global options must precede the derive subcommand. Check the
            # generated benchmarks as well as the process exit status.
            derived = run([str(ROOT / 'bin/vigilia'), '--reporting-directory', 'derive-inspection',
                           'derive', '--output-directory', 'vigilia'], cwd=example)
            self.assertIn('derive: ran 1 conversion(s)', derived)
            benchmarks = example / 'vigilia/benchmarks/graph.module/sample-characterization'
            self.assertEqual((benchmarks / 'even-samples/reference.txt').read_text(), '1\n3\n')
            self.assertEqual((benchmarks / 'total/reference.txt').read_text(), '20\n')
            run([str(ROOT / 'bin/vigilia'), '--console-type', 'linear', '--reporting-directory',
                 'report', '--output-xml-junit'], cwd=example)
            run([str(ROOT / 'bin/vigilia-evidence'), 'seal', 'report'], cwd=example)
            publication('reference', 'published-reference', '--reference-base', 'vigilia', '--selection', str(manifest))
            publication('verification', 'published-verification', '--report', 'report')
            publication('combined', 'published-combined', '--reference-base', 'vigilia', '--report', 'report',
                        '--tag-query', 'example', '--require-snapshots')
            for directory in ('published-reference', 'published-verification', 'published-combined'):
                self.assertIn('sample-characterization', (example / directory / 'index.html').read_text())
            publication('dossier', 'dossier', '--reference-base', 'vigilia', '--report', 'report',
                        '--tag-query', 'example', '--media-assets', '--require-snapshots', '--interactive')
            self.assertIn('Specification manual', (example / 'dossier/index.html').read_text())
            interactive_page = (example / 'dossier/processing/index.html').read_text()
            self.assertIn('sample-characterization', interactive_page)
            self.assertIn('Interactive presentation only', interactive_page)
            self.assertIn("script-src 'sha256-", interactive_page)
            publication('validate', 'dossier')
            publication('package', 'dossier', '--archive', 'portable.zip')
            self.assertTrue((example / 'portable.zip').is_file())
            publication('verification', 'report/refused', '--report', 'report', expected=1)
            self.assertFalse((example / 'report/refused').exists())
            run([str(ROOT / 'bin/vigilia-evidence'), 'verify', 'report'], cwd=example)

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
            self.assertEqual(list(launcher.parent.glob('automation-commands*')), [])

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

            # Installation is still compatible with legacy links. Preview and
            # report modes must not create them; opting out does not delete
            # links which already exist.
            install('--no-engine', '--implementation-links', dry_run=True)
            install('--no-engine', '--implementation-links', '--report')
            self.assertEqual(list(launcher.parent.glob('automation-commands*')), [])
            install('--no-engine')
            self.assertEqual(list(launcher.parent.glob('automation-commands*')), [])
            install('--no-engine', '--implementation-links')
            links = {path.name: os.readlink(path) for path in launcher.parent.glob('automation-commands*')}
            self.assertIn('automation-commands-ci.py', links)
            self.assertIn('automation-commands-document-workflows.py', links)
            install('--no-engine')
            install('--no-engine', '--no-implementation-links')
            self.assertEqual({path.name: os.readlink(path)
                              for path in launcher.parent.glob('automation-commands*')}, links)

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


    def test_link_free_generated_project(self):
        # Exercise both bin directory conventions using generated Perl,
        # Python and shell operations, not just the automation adapter.
        for bin_name in ('bin', '.local/bin'):
            with self.subTest(bin_directory=bin_name), tempfile.TemporaryDirectory(prefix='wv-link-free-') as tmp:
                root = Path(tmp)
                home = root / 'home'
                bindir = home / bin_name
                bindir.mkdir(parents=True)
                source = root / 'configuration'
                source.mkdir()
                work = root / 'work'
                work.mkdir()
                engine = ROOT / 'bin/workflow'
                project = 'linktest'
                launcher = bindir / f'{project}-workflow'
                locator = bindir / f'{project}-configuration'
                env = dict(os.environ, HOME=str(home), TERM='dumb', WORKFLOW_NO_COLOR='1',
                           PATH=f'{bindir}:{engine.parent}:' + os.environ['PATH'])

                def run(args, cwd=work, extra_env=None):
                    result = subprocess.run([str(arg) for arg in args], cwd=cwd,
                                            env=dict(env, **(extra_env or {})), text=True,
                                            capture_output=True, timeout=60)
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    return result.stdout

                run([engine, 'builtin', 'project_start', project], cwd=source)
                install = [engine, 'builtin', 'configuration_install', '--', '--commands',
                           '--no-bash-completion', '--engine-path', engine]
                run(install, cwd=source)
                self.assertEqual(launcher.resolve(), engine.resolve())
                self.assertEqual(locator.resolve(), source / locator.name)
                self.assertEqual(sorted(path.name for path in bindir.iterdir()),
                                 [locator.name, launcher.name])

                # Explicit legacy installation and cleanup exercise the actual
                # builtin from an unrelated working directory under both layouts.
                run(install + ['--implementation-links'], cwd=source)
                legacy = sorted(bindir.glob(f'{project}-commands*'))
                self.assertGreaterEqual(len(legacy), 2)
                self.assertTrue(all(path.is_symlink() for path in legacy))
                run(install, cwd=source)
                self.assertEqual(sorted(bindir.glob(f'{project}-commands*')), legacy)
                stale = bindir / f'{project}-commands-stale.py'
                stale.symlink_to(source / stale.name)
                foreign = root / 'foreign'
                foreign.write_text('unrelated')
                preserved = legacy[-1]
                target = os.readlink(preserved)
                preserved.unlink()
                preserved.symlink_to(foreign)
                cleanup = [launcher, 'builtin', 'configuration_implementation_links_cleanup']
                self.assertIn('configuration_implementation_links_cleanup', run([launcher, '--help-workflows']))
                self.assertIn('--apply', run(cleanup + ['--help']))
                completion = f'{launcher.name} builtin configuration_implementation_links_cleanup -- --a'
                self.assertIn('--apply', run([launcher, '--bash-completion', completion, '4', str(len(completion))]))
                preview = run(cleanup)
                self.assertEqual(preview, run([engine, *cleanup[1:]], cwd=source))
                for path in legacy[:-1]:
                    self.assertIn(str(path), preview)
                self.assertNotIn(str(preserved), preview)
                self.assertNotIn(str(stale), preview)
                dry = run(cleanup + ['--dry-run', '--', '--apply'])
                self.assertEqual([shlex.split(line) for line in dry.splitlines() if line.startswith('unlink -- ')],
                                 [['unlink', '--', str(path)] for path in legacy[:-1]])
                self.assertTrue(all(path.is_symlink() for path in legacy))
                self.assertIn('Removed:', run(cleanup + ['--', '--apply']))
                self.assertTrue(all(not path.is_symlink() for path in legacy[:-1]))
                self.assertEqual(preserved.resolve(), foreign)
                self.assertTrue(stale.is_symlink())
                self.assertEqual(locator.resolve(), source / locator.name)
                self.assertEqual(launcher.resolve(), engine.resolve())
                self.assertIn('No verified implementation links found', run(cleanup + ['--', '--apply']))
                preserved.unlink()
                preserved.symlink_to(target)
                run(cleanup + ['--', '--apply'])
                stale.unlink()  # Deliberately unregistered; clean up only this test fixture.
                self.assertEqual(sorted(path.name for path in bindir.iterdir()),
                                 [locator.name, launcher.name])

                # The launcher must work from an unrelated working directory.
                expected_operations = ('perl_examples single_command', 'python_examples python_command',
                                       'examples_sh sh_single_command')
                for command, cwd in ((engine, source), (launcher, work)):
                    operations = run([command, '--help-workflows'], cwd=cwd)
                    for operation in expected_operations:
                        self.assertIn(operation, operations)
                self.assertIn(launcher.name, run([engine, '--help-projects']))
                self.assertIn('an example of the invocation of a single command',
                              run([launcher, 'perl_examples', 'single_command']))
                self.assertIn('command3', run([launcher, 'python_examples', 'python_command']))
                self.assertIn('an example of the invocation of a single command',
                              run([launcher, 'examples_sh', 'sh_single_command']))
                self.assertIn('an example of the invocation',
                              run([launcher, 'perl_examples', 'single_command', '--help']))
                completion = f'{launcher.name} perl_examples s'
                self.assertIn('single_command', run([launcher, '--bash-completion', completion,
                                                     '2', str(len(completion))]))
                known = run([launcher, 'builtin', 'workflow_filenames_known', 'full-paths'])
                self.assertIn(str(source / 'linktest-commands-python_examples.py'), known)

                # Editing, archive and per-file maintenance use the source
                # directory; no operation may create a legacy link implicitly.
                editor = root / 'editor'
                editor.write_text('#!/bin/sh\npwd\n')
                editor.chmod(0o755)
                self.assertIn(str(source), run([launcher, 'builtin', 'workflow_filenames_known',
                                               'linktest-commands-python_examples.py', 'edit'],
                                              extra_env={'WORKFLOW_EDITOR': str(editor)}))
                archive = root / 'project.tar.gz'
                run([launcher, 'builtin', 'configuration_archive', archive])
                with tarfile.open(archive, 'r:gz') as tar:
                    self.assertIn('configuration/linktest-commands-python_examples.py', tar.getnames())
                run([launcher, 'builtin', 'target_add', 'probe', 'Link-free extension', '--',
                     '--install-commands-py'])
                added = 'linktest-commands-probe.py'
                renamed = 'linktest-commands-probe-new.py'
                self.assertTrue((source / added).is_file())
                run([launcher, 'builtin', 'workflow_file_rename', added, renamed])
                self.assertTrue((source / renamed).is_file())
                self.assertFalse((source / added).exists())
                self.assertIn('command3', run([launcher, 'probe', 'python_command']))
                run([launcher, 'builtin', 'workflow_file_remove', renamed])
                self.assertFalse((source / renamed).exists())
                self.assertNotIn('probe python_command', run([launcher, '--help-workflows']))
                run(install, cwd=source)
                self.assertEqual(sorted(path.name for path in bindir.iterdir()),
                                 [locator.name, launcher.name])

                # Whole-project rename used to rm missing implementation
                # links and reinstall them. The link-free layout and selected
                # engine must survive the rename instead.
                run([launcher, 'builtin', 'project_rename', 'linkrenamed'])
                new_launcher = bindir / 'linkrenamed-workflow'
                new_locator = bindir / 'linkrenamed-configuration'
                self.assertEqual(new_launcher.resolve(), engine.resolve())
                self.assertEqual(new_locator.resolve(), source / new_locator.name)
                self.assertEqual(sorted(path.name for path in bindir.iterdir()),
                                 [new_locator.name, new_launcher.name])
                self.assertIn('command3', run([new_launcher, 'python_examples', 'python_command']))


if __name__ == '__main__':
    unittest.main(verbosity=2)
