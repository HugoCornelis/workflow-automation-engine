#!/usr/bin/env python3
"""Exercise the configured Markdown viewer at its native scheduling boundary."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
PLUGIN = ROOT / 'configured-workflows/automation-commands-documentation'
ENGINE = (ROOT / 'bin/workflow').read_text()
# Use the actual engine's dependency-free helpers, as in other offline tests.
QUOTE = ENGINE[ENGINE.index('sub _shell_quote\n'):
               ENGINE.index('sub _subroutine_name_2_implementation_location\n')]
COMPLETION = ENGINE[ENGINE.index('sub _completor_directory_is_relevant\n'):
                    ENGINE.index('sub _completor_pdf_filename_completions\n')]
HARNESS = r'''
use strict;
use warnings;
use JSON::PP;
our $global_field_project_configuration = {sources_configuration_directory => '.'};
package Command;
sub execute_shell_command_array { print JSON::PP::encode_json($_[0]); return ''; }
''' + QUOTE + COMPLETION + r'''
package main;
require shift @ARGV;
my $mode = shift @ARGV;
my $args = decode_json(do { local $/; <STDIN> });
if ($mode eq 'help') { print Command::markdown_view_help('automation-workflow markdown view'); }
elsif ($mode eq 'complete') { print encode_json(Command::markdown_view_completions(@$args)); }
else { Command::markdown_view($args); }
'''


class MarkdownViewTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix='wv-markdown-test-')
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.bin = self.root / 'bin'
        self.bin.mkdir()
        self.log = self.root / 'calls.jsonl'
        self.env = dict(os.environ, PATH=str(self.bin) + os.pathsep + os.environ['PATH'],
                        TMPDIR=str(self.root), CALL_LOG=str(self.log))
        # Fake the renderer and viewer to inspect real shell argv and failures.
        for name in ('pandoc', 'okular'):
            path = self.bin / name
            path.write_text(f'#!{sys.executable}\n' + '''import json, os, sys
from pathlib import Path
name = Path(sys.argv[0]).name
args = sys.argv[1:]
with open(os.environ['CALL_LOG'], 'a') as log:
    print(json.dumps([name, *args]), file=log)
if name == 'pandoc':
    if os.environ.get('PANDOC_FAIL'):
        sys.exit(7)
    Path(args[args.index('--output') + 1]).write_bytes(b'%PDF-fixture')
''')
            path.chmod(0o755)

    def call(self, args=(), mode='schedule'):
        return subprocess.run(['perl', '-e', HARNESS, str(PLUGIN), mode],
                              input=json.dumps(args), text=True, capture_output=True,
                              cwd=self.root, timeout=10)

    def schedule(self, *args):
        before = set(self.root.iterdir())
        result = self.call(args)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, '')
        self.assertEqual(set(self.root.iterdir()), before, 'planning must not create files')
        commands = json.loads(result.stdout)
        self.assertEqual(len(commands), 1)
        return commands[0]

    def execute(self, command, expected=0, env=None):
        result = subprocess.run(['sh', '-c', command], cwd=self.root,
                                env=env or self.env, text=True, capture_output=True,
                                timeout=45)
        self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
        return result

    def calls(self):
        return [json.loads(line) for line in self.log.read_text().splitlines()]

    def test_legacy_view_uses_unique_private_output(self):
        command = self.schedule('document.md')
        one = self.execute(command)
        two = self.execute(command)
        calls = self.calls()
        paths = [Path(calls[i][2]) for i in (0, 2)]
        self.assertNotEqual(*paths)
        for i, path, result in zip((0, 2), paths, (one, two)):
            self.assertEqual(calls[i], ['pandoc', '--output', str(path), '--', 'document.md'])
            self.assertEqual(calls[i+1], ['okular', str(path)])
            self.assertEqual(path.parent.stat().st_mode & 0o777, 0o700)
            self.assertTrue(path.is_file())
            self.assertIn(f'PDF: {path}', result.stdout)

    def test_layout_and_output_argv_roundtrip(self):
        filename = "a document's $HOME; touch injected.md"
        output = "a document's $HOME; touch injected.pdf"
        command = self.schedule(filename, '--margin', '1.5cm', '--paper-size', 'a4',
                                '--font-size', '10pt', '--line-spacing', '1.0',
                                '--pdf-engine', 'xelatex', '--toc', '--number-sections',
                                '--output', output, '--no-view')
        self.execute(command)
        self.assertEqual(self.calls(), [['pandoc', '-V', 'geometry:margin=1.5cm',
                         '-V', 'papersize:a4', '-V', 'fontsize:10pt', '-V', 'linestretch:1.0',
                         '--pdf-engine=xelatex', '--toc', '--number-sections',
                         '--output', output, '--', filename]])
        self.assertTrue((self.root / output).is_file())
        self.assertFalse((self.root / 'injected.pdf').exists())

    def test_options_first_repeatable_geometry_and_view(self):
        self.execute(self.schedule('--geometry', 'top=1cm', '--geometry=bottom=2cm',
                                   '--geometry', 'left=1.5cm', '-o', 'out.pdf', 'doc.md'))
        self.assertEqual(self.calls(), [['pandoc', '-V', 'geometry:top=1cm', '-V',
                         'geometry:bottom=2cm', '-V', 'geometry:left=1.5cm',
                         '--output', 'out.pdf', '--', 'doc.md'], ['okular', 'out.pdf']])

    def test_literal_dash_paths(self):
        self.execute(self.schedule('--output=-out.pdf', '--', '-doc.md'))
        self.assertEqual(self.calls(), [['pandoc', '--output', './-out.pdf', '--', './-doc.md'],
                                       ['okular', './-out.pdf']])

    def test_failure_does_not_open_viewer(self):
        command = self.schedule('doc.md', '--output', 'out.pdf')
        self.execute(command, expected=7, env=dict(self.env, PANDOC_FAIL='1'))
        self.assertEqual(self.calls(), [['pandoc', '--output', 'out.pdf', '--', 'doc.md']])
        self.assertFalse((self.root / 'out.pdf').exists())

    def test_invalid_options_are_rejected_before_scheduling(self):
        cases = [[], [''], ['a.md', 'b.md'], ['a.md', '--mar', '1cm'],
                 ['a.md', '--margin'], ['a.md', '--margin', '1.5'],
                 ['a.md', '--margin=-1cm'], ['a.md', '--geometry='],
                 ['a.md', '--paper-size='], ['a.md', '--font-size=0pt'],
                 ['a.md', '--font-size=large'], ['a.md', '--line-spacing=0'],
                 ['a.md', '--line-spacing=nan'], ['a.md', '--pdf-engine=other'],
                 ['a.md', '--output=output.html'], ['a.md', '--no-view'],
                 ['a.md', '--margin=1cm', '--geometry=top=2cm']]
        for args in cases:
            with self.subTest(args=args):
                result = self.call(args)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(result.stdout, '')
                self.assertIn('markdown view:', result.stderr)
        self.assertFalse(self.log.exists())

    def test_help_and_completion(self):
        help_result = self.call(mode='help')
        self.assertEqual(help_result.returncode, 0, help_result.stderr)
        options = ('--margin', '--geometry', '--paper-size', '--font-size', '--line-spacing',
                   '--pdf-engine', '--toc', '--number-sections', '--output', '--no-view')
        for option in options:
            self.assertIn(option, help_result.stdout)
        (self.root / 'document.md').touch()
        result = self.call(['markdown view', ['markdown', 'view', 'doc'],
                            {'string_before_point': 'markdown view doc'}], mode='complete')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('document.md', json.loads(result.stdout))
        result = self.call(['markdown view', ['markdown', 'view', 'document.md', '--'],
                            {'string_before_point': 'markdown view document.md -- '}], mode='complete')
        self.assertEqual(result.returncode, 0, result.stderr)
        leaf = json.loads(result.stdout)['document.md']['--']
        self.assertTrue(set(options) <= set(leaf))

    @unittest.skipUnless(os.environ.get('WV_MARKDOWN_REAL_PDF') == '1',
                         'set WV_MARKDOWN_REAL_PDF=1 for the real Pandoc/LaTeX test')
    def test_real_pdf_layout(self):
        for program in ('pandoc', 'pdflatex', 'pdfinfo', 'pdftotext'):
            self.assertIsNotNone(shutil.which(program), f'{program} required')
        (self.root / 'doc.md').write_text('---\ngeometry: margin=3cm\npapersize: letter\n---\n'
                                          '# Layout\n\n' + '\n\n'.join(['A test paragraph.'] * 75))
        for name, options in [('default', []), ('compact', ['--margin=1.5cm', '--paper-size=a4',
                                                          '--font-size=10pt', '--line-spacing=1.0'])]:
            self.execute(self.schedule('doc.md', *options, '--output', name + '.pdf', '--no-view'),
                         env=dict(os.environ, TMPDIR=str(self.root)))
        def info(name):
            text = subprocess.check_output(['pdfinfo', str(self.root / (name + '.pdf'))], text=True)
            return dict(line.split(':', 1) for line in text.splitlines() if ':' in line)
        default, compact = info('default'), info('compact')
        self.assertIn('letter', default['Page size'].lower())
        self.assertIn('a4', compact['Page size'].lower())
        self.assertLess(int(compact['Pages']), int(default['Pages']))
        for name in ('default', 'compact'):
            text = subprocess.check_output(['pdftotext', str(self.root / (name + '.pdf')), '-'], text=True)
            self.assertEqual(text.count('A test paragraph.'), 75)


if __name__ == '__main__':
    unittest.main(verbosity=2)
