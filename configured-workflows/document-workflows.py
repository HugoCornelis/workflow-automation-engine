#!/usr/bin/env python3
"""Discover and operate on explicitly marked Bash workflows in Markdown."""

import argparse
from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile


TOKEN = r'[A-Za-z0-9][A-Za-z0-9_.:-]*'
MARKER = re.compile(r'<!-- workflow: id=(' + TOKEN + r') tags=(' + TOKEN + r'(?:,' + TOKEN + r')*) -->')
END = '<!-- workflow: end -->'
RESERVED = re.compile(r'^\s*<!--\s*workflow\s*:')
FENCE = re.compile(r'^ {0,3}(`{3,}|~{3,})(.*)$')


class DocumentError(ValueError):
    pass


@dataclass(frozen=True)
class Block:
    id: str
    tags: tuple
    interpreter: str
    line: int
    end_line: int
    body: str

    def metadata(self):
        return {'id': self.id, 'tags': list(self.tags),
                'interpreter': self.interpreter, 'line': self.line,
                'end_line': self.end_line}


def parse_markdown(text, filename='<document>'):
    """Recognize top-level markers, not illustrative markers inside fences.

    Both fences must delimit one complete Bash block; malformed reserved
    markers and duplicate IDs are errors, never silently skipped selections.
    """
    lines = text.split('\n')
    blocks = []
    ids = set()
    i = 0

    def fail(index, message):
        raise DocumentError(f'{filename}:{index + 1}: {message}')

    def close_fence(index, delimiter):
        closing = re.compile(r'^ {0,3}' + re.escape(delimiter[0]) +
                             '{' + str(len(delimiter)) + r',}[ \t]*$')
        for j in range(index + 1, len(lines)):
            if closing.fullmatch(lines[j]):
                return j
        return None

    while i < len(lines):
        line = lines[i]
        if RESERVED.match(line):
            marker = MARKER.fullmatch(line)
            if not marker:
                fail(i, 'malformed or unexpected workflow marker')
            name, tag_text = marker.groups()
            tags = tuple(tag_text.split(','))
            if name in ids:
                fail(i, f'duplicate workflow ID: {name}')
            if len(set(tags)) != len(tags):
                fail(i, 'duplicate workflow tag')
            fence = FENCE.fullmatch(lines[i + 1]) if i + 1 < len(lines) else None
            if not fence or fence[2].strip() != 'bash':
                fail(i, 'workflow marker must immediately precede a bash fence')
            end = close_fence(i + 1, fence[1])
            if end is None:
                fail(i, 'unclosed workflow fence')
            if end + 1 >= len(lines) or lines[end + 1] != END:
                fail(end, 'expected workflow end marker immediately after fence')
            body = '\n'.join(lines[i + 2:end]) + '\n'
            if not body.strip():
                fail(i, 'empty workflow block')
            blocks.append(Block(name, tags, 'bash', i + 3, end, body))
            ids.add(name)
            i = end + 2
            continue
        fence = FENCE.fullmatch(line)
        if fence:
            # Backticks are not permitted in a backtick fence's info string.
            if fence[1][0] == '`' and '`' in fence[2]:
                i += 1
                continue
            end = close_fence(i, fence[1])
            # An unclosed ordinary fence extends to EOF in Markdown.
            i = len(lines) if end is None else end + 1
            continue
        i += 1
    return blocks


def select(blocks, tags=(), ids=()):
    available = {block.id for block in blocks}
    unknown = set(ids) - available
    if unknown:
        raise DocumentError('unknown workflow ID(s): ' + ', '.join(sorted(unknown)))
    result = [block for block in blocks if set(tags) <= set(block.tags)
              and (not ids or block.id in ids)]
    if not result:
        raise DocumentError('no matching marked workflows')
    return result


def extract(blocks):
    return '\n'.join(block.body for block in blocks)


def mapped_script(blocks, diagnostic=False):
    """Keep document line numbers in the generated script, including gaps."""
    lines = []
    if diagnostic:
        lines.append('trap \'rc=$?; printf "%s:%s: workflow failed (exit %s)\\n" "$WV_DOCUMENT" "$LINENO" "$rc" >&2; exit "$rc"\' ERR\n')
    for block in blocks:
        lines.extend('\n' for _ in range(block.line - 1 - len(lines)))
        lines.extend(line + '\n' for line in block.body.split('\n')[:-1])
    return ''.join(lines)


def bash_environment():
    env = os.environ.copy()
    # Do not execute Bash startup hooks as a side effect of syntax checking.
    for key in ('BASH_ENV', 'ENV', 'SHELLOPTS', 'BASHOPTS'):
        env.pop(key, None)
    return env


def validate(blocks, filename):
    # Validate each block in isolation as well as the selected sequence, so
    # selection cannot split a shell compound statement or heredoc.
    for selection in ([block] for block in blocks):
        result = subprocess.run(['bash', '--noprofile', '--norc', '-n'],
                                input=mapped_script(selection), text=True,
                                env=bash_environment(), capture_output=True)
        if result.returncode:
            raise DocumentError(f'{filename}: {selection[0].id}: {result.stderr.strip()}')
    result = subprocess.run(['bash', '--noprofile', '--norc', '-n'],
                            input=mapped_script(blocks), text=True,
                            env=bash_environment(), capture_output=True)
    if result.returncode:
        raise DocumentError(f'{filename}: {result.stderr.strip()}')


def execute(blocks, filename, cwd=None):
    validate(blocks, filename)
    with tempfile.TemporaryDirectory(prefix='wv-document-') as directory:
        root = Path(directory)
        home = root / 'home'
        home.mkdir()
        (home / '.local/bin').mkdir(parents=True)
        workspace = root / 'workspace'
        workspace.mkdir()
        env = bash_environment()
        env.update(HOME=str(home), TMPDIR=directory, WV_DOCUMENT=str(filename))
        script = root / 'workflow.bash'
        script.write_text(mapped_script(blocks, diagnostic=True), encoding='utf-8')
        result = subprocess.run(['bash', '--noprofile', '--norc', '-e', '-u',
                                 '-o', 'pipefail', str(script)],
                                cwd=cwd or workspace, env=env)
        if result.returncode:
            code = result.returncode if result.returncode > 0 else 128 - result.returncode
            print(f'{filename}: workflow execution exited with status {code}', file=sys.stderr)
            return code
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    operations = parser.add_subparsers(dest='operation', required=True)
    for operation in ('list', 'tags', 'extract', 'validate', 'execute'):
        sub = operations.add_parser(operation)
        sub.add_argument('document', type=Path)
        sub.add_argument('--tags', action='append', default=[], metavar='TAG[,TAG]',
                         help='require all selected tags (repeatable)')
        sub.add_argument('--id', action='append', default=[], help='select IDs (repeatable)')
        if operation in ('list', 'tags'):
            sub.add_argument('--format', choices=('text', 'json'), default='text')
        if operation == 'execute':
            sub.add_argument('--trusted', action='store_true', help='explicitly authorize executing trusted code')
            sub.add_argument('--cwd', type=Path, help='existing workspace; default is temporary')
    args = parser.parse_args(argv)
    try:
        filename = args.document.resolve(strict=True)
        if filename.suffix.lower() not in ('.md', '.markdown'):
            raise DocumentError('only Markdown documents (.md, .markdown) are supported')
        tags = [tag for group in args.tags for tag in group.split(',')]
        if any(not re.fullmatch(TOKEN, item) for item in tags + args.id):
            raise DocumentError('invalid tag or workflow ID')
        blocks = select(parse_markdown(filename.read_text(encoding='utf-8'), filename), tags, args.id)
        if args.operation == 'list':
            if args.format == 'json':
                print(json.dumps([{'document': str(filename), **block.metadata()} for block in blocks], indent=2))
            else:
                for block in blocks:
                    print(f'{filename}:{block.line}-{block.end_line}\t{block.id}\t{block.interpreter}\t{",".join(block.tags)}')
        elif args.operation == 'tags':
            names = sorted({tag for block in blocks for tag in block.tags})
            print(json.dumps(names) if args.format == 'json' else '\n'.join(names))
        elif args.operation == 'extract':
            sys.stdout.write(extract(blocks))
        elif args.operation == 'validate':
            validate(blocks, filename)
            print(f'{filename}: {len(blocks)} marked workflow(s) passed bash -n')
        elif args.operation == 'execute':
            if not args.trusted:
                raise DocumentError('execution requires --trusted; inspect the document first')
            cwd = args.cwd.resolve(strict=True) if args.cwd else None
            if cwd is not None and not cwd.is_dir():
                raise DocumentError('--cwd must be an existing directory')
            return execute(blocks, filename, cwd)
    except (DocumentError, OSError, UnicodeError) as error:
        print(f'document workflow: {error}', file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    sys.exit(main())
