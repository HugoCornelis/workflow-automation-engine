#!/usr/bin/env python3
"""Build/check the portable builtin help reference from this trusted checkout.

The extraction runs only the named help subroutines from bin/workflow, with an
explicit placeholder for configured tmux sessions. It does not initialize
Workflow, load project configuration, execute operations, or make API requests.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tempfile
import textwrap

ROOT = Path(__file__).resolve().parents[1]
NAME = 'workflow-engine-manual-builtin'
HELP = re.compile(r'^sub (builtin_(\w+)_help)\s*\n\{\n(.*?)^\}', re.M | re.S)
PACKAGE = re.compile(r'^package ([\w:]+);', re.M)


def help_records(root):
    source = (root / 'bin/workflow').read_text()
    packages = list(PACKAGE.finditer(source))
    declarations = re.findall(r'^sub (builtin_\w+_help)\b', source, re.M)
    handlers = list(HELP.finditer(source))
    if declarations != [m[1] for m in handlers]:
        raise ValueError('unsupported builtin help declaration; update extractor')
    program = ['use strict; use warnings; use utf8; use JSON::PP;',
               'package Command; sub _builtin_tmux_sessions { return ["<project-specific>"]; }']
    rows = []
    for handler in handlers:
        package = next(p[1] for p in reversed(packages) if p.start() < handler.start())
        name = handler[2]
        command = ('workflow builtin ' if package == 'Command'
                   else '<project>-workflow <imported-target> ') + name
        program.append('package ' + package + ';\n' + handler[0])
        rows.append((package, name, handler[1], command))
    program.append('package main; my @records;')
    for package, name, handler, command in rows:
        program.append(f'push @records, ["{package}", "{name}", {package}::{handler}("{command}", [])];')
    program.append('print JSON::PP->new->utf8->encode(\\@records);')
    result = subprocess.run(['perl'], input='\n'.join(program).encode(), check=True,
                            stdout=subprocess.PIPE)
    records = sorted(json.loads(result.stdout), key=lambda r: (r[0] != 'Command', r[0], r[1]))
    if not records or len({tuple(r[:2]) for r in records}) != len(records):
        raise ValueError('empty or duplicate help inventory')
    return records


def render(root):
    records = help_records(root)
    digest = hashlib.sha256(json.dumps(records, ensure_ascii=False, separators=(',', ':')).encode()).hexdigest()
    title = '``workflow`` builtin command reference'
    lines = [title, '=' * len(title),
             '', 'Source-derived portable help snapshot', '-------------------------------------', '',
             'This reference includes all explicitly named builtin help handlers from',
             'the trusted source tree. It is not a generated project manual: no',
             'project configuration was loaded and no operation was executed.',
             'The installed engine and its live ``--help`` output are authoritative.',
             'Configured tmux session names are placeholders. Package help is listed',
             'separately; imported operation names depend on project configuration.',
             'The Buildroot package-list/dependency implementations are incomplete.',
             '', 'Content SHA-256::', '', '    ' + digest, '',
             'Getting started', '---------------', '',
             'Create a project in an empty directory and install its launcher::', '',
             '    workflow builtin project_start my-project',
             '    workflow builtin configuration_install -- --commands --no-bash-completion',
             '    export PATH="$HOME/.local/bin:$HOME/bin:$PATH"',
             '    my-project-workflow --help-workflows', '',
             'For the native live manual, use ``workflow builtin manual builtin``;',
             'for project documentation, use ``my-project-workflow builtin manual``.',
             'Inspect the current command help before running a destructive operation.',
             'AI queries may upload documents; review sensitive content first.', '']
    current = None
    for package, name, help_text in records:
        if current != package:
            current = package
            heading = 'Core builtin operations' if package == 'Command' else 'Package: ' + package
            lines += [heading, '-' * len(heading), '']
        heading = 'Operation: ' + name
        lines += [heading, '~' * len(heading), '', '::', '']
        for line in help_text.strip().expandtabs(4).splitlines():
            if not line.strip():
                lines.append('')
                continue
            indent = len(line) - len(line.lstrip())
            lines.extend('    ' + part for part in textwrap.wrap(
                line.strip(), width=84, initial_indent=' ' * min(indent, 12),
                subsequent_indent=' ' * min(indent + 4, 16),
                break_long_words=True, break_on_hyphens=False))
        lines.append('')
    return '\n'.join(lines) + '\n', digest, records


def write_pdf(rst, path):
    """Render the same literal help paragraphs in a portable PDF."""
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Preformatted, Spacer
    from xml.sax.saxutils import escape

    styles = {
        '=': ParagraphStyle('title', fontName='Helvetica-Bold', fontSize=20, leading=24,
                            spaceAfter=12, textColor=colors.HexColor('#17354e')),
        '-': ParagraphStyle('section', fontName='Helvetica-Bold', fontSize=15, leading=19,
                            spaceBefore=14, spaceAfter=8, keepWithNext=True),
        '~': ParagraphStyle('operation', fontName='Helvetica-Bold', fontSize=11, leading=15,
                            spaceBefore=10, spaceAfter=5, keepWithNext=True),
        'text': ParagraphStyle('text', fontName='Helvetica', fontSize=10, leading=14,
                               spaceAfter=7),
        'literal': ParagraphStyle('literal', fontName='Courier', fontSize=8.5, leading=11,
                                  leftIndent=6, spaceAfter=3),
    }
    def inline_literals(text):
        # Only the authored RST prose uses inline literals. Native help blocks
        # remain verbatim and are rendered by Preformatted below.
        parts = re.split(r'(``[^`]+``)', text)
        return ''.join(
            '<font name="Courier">' + escape(part[2:-2]) + '</font>'
            if part.startswith('``') and part.endswith('``') else escape(part)
            for part in parts
        )

    story = []
    lines = rst.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i]
        if i + 1 < len(lines) and re.fullmatch(r'([=~-])\1+', lines[i+1]):
            kind = lines[i+1][0]
            story.append(Paragraph(inline_literals(line), styles[kind]))
            i += 2
        elif line.startswith('    '):
            story.append(Preformatted(line[4:], styles['literal']))
            i += 1
        elif not line.strip() or line.strip() == '::':
            story.append(Spacer(1, 3))
            i += 1
        else:
            body = []
            while i < len(lines) and lines[i].strip() and not lines[i].startswith('    '):
                if i+1 < len(lines) and re.fullmatch(r'([=~-])\1+', lines[i+1]):
                    break
                body.append(lines[i].removesuffix('::'))
                i += 1
            if body:
                story.append(Paragraph(inline_literals(' '.join(body)), styles['text']))
    def footer(canvas, doc):
        canvas.setFont('Helvetica', 8)
        canvas.setFillColor(colors.HexColor('#526476'))
        canvas.setFont('Courier', 8)
        canvas.drawString(40, 25, 'workflow')
        label_end = 40 + canvas.stringWidth('workflow', 'Courier', 8)
        canvas.setFont('Helvetica', 8)
        canvas.drawString(label_end, 25, ' | Builtin help reference')
        canvas.drawRightString(A4[0] - 40, 25, str(doc.page))
    document = SimpleDocTemplate(str(path), pagesize=A4, leftMargin=40, rightMargin=40,
                                 topMargin=36, bottomMargin=40,
                                 title='workflow builtin command reference')
    document.build(story, onFirstPage=footer, onLaterPages=footer)


def check_pdf(path, digest, records):
    result = subprocess.run(['pdftotext', str(path), '-'], check=True, capture_output=True, text=True)
    if digest not in ''.join(result.stdout.split()):
        raise ValueError('PDF content pin is absent or outdated')
    normalized = ' '.join(result.stdout.split())
    for _, name, _ in records:
        if 'Operation: ' + name not in normalized:
            raise ValueError('PDF missing help entry: ' + name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=ROOT)
    parser.add_argument('--write', action='store_true', help='regenerate RST and PDF with Python ReportLab and Poppler')
    parser.add_argument('--source-only', action='store_true', help='check RST only (no Poppler needed)')
    args = parser.parse_args()
    if args.write and args.source_only:
        parser.error('--write and --source-only are mutually exclusive')
    root = args.root.resolve()
    rst, digest, records = render(root)
    rst_path, pdf_path = (root / (NAME + ext) for ext in ('.rst', '.pdf'))
    if args.write:
        with tempfile.TemporaryDirectory(dir=root) as temporary:
            tmp = Path(temporary)
            (tmp / rst_path.name).write_text(rst)
            write_pdf(rst, tmp / pdf_path.name)
            check_pdf(tmp / pdf_path.name, digest, records)
            (tmp / rst_path.name).replace(rst_path)
            (tmp / pdf_path.name).replace(pdf_path)
    else:
        if rst_path.read_text() != rst:
            raise ValueError('RST help snapshot differs; regenerate with --write')
        if not args.source_only:
            check_pdf(pdf_path, digest, records)
    print(f'Builtin help snapshot: {sum(r[0] == "Command" for r in records)} core, '
          f'{sum(r[0] != "Command" for r in records)} package handlers; SHA-256 {digest}')


if __name__ == '__main__':
    main()
