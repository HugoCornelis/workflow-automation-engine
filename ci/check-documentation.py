#!/usr/bin/env python3
"""Offline documentation consistency checks; never execute marked code or fetch URLs."""
import argparse
from pathlib import Path
import re
import subprocess
import sys
import urllib.parse

ROOT = Path(__file__).resolve().parents[1]
# Ordinary inline Markdown links and images. Reference-style links, HTML links
# and external URLs are deliberately not interpreted.
LINK = re.compile(r'!?\[[^\]\n]+\]\(\s*(<[^>]+>|[^\s()]+)(?:\s+["\'][^"\']*["\'])?\s*\)')
FENCE = re.compile(r'^\s{0,3}(`{3,}|~{3,})')
HEADING = re.compile(r'^\s{0,3}#{1,6}\s+(.+?)\s*#*\s*$')


def documents(root):
    paths = [root / name for name in ('README.md', 'CONTRIBUTING.md', 'SECURITY.md', 'CONVERSIONS.md')]
    for directory in ('docs', 'ci'):
        paths.extend(sorted((root / directory).rglob('*.md')))
    paths.append(root / 'vigilia/specifications/workflow-configurations/feature-testing/README.md')
    return sorted(set(paths))


def ordinary_lines(path):
    fence = None
    for number, line in enumerate(path.read_text().splitlines(), 1):
        m = FENCE.match(line)
        if m:
            token = m[1]
            if not fence:
                fence = token
            elif token[0] == fence[0] and len(token) >= len(fence):
                fence = None
            continue
        if not fence:
            yield number, line


def anchors(path):
    used = set()
    for _, line in ordinary_lines(path):
        match = HEADING.match(line)
        if match:
            name = re.sub(r'[^\w\- ]', '', match[1].lower()).replace(' ', '-')
            slug, suffix = name, 1
            while slug in used:
                slug = f'{name}-{suffix}'
                suffix += 1
            used.add(slug)
        used.update(re.findall(r'<(?:a|span)\s+(?:id|name)=["\']([^"\']+)["\']', line))
    return used


def check_links(root, paths=None):
    root = root.resolve()
    paths = documents(root) if paths is None else paths
    edges, targets, errors, count = {}, set(), [], 0
    anchor_cache = {}
    for path in paths:
        path = path.resolve()
        if not path.is_file() or not path.is_relative_to(root):
            errors.append(f'missing or unsafe document: {path}')
            continue
        edges[path] = set()
        for number, line in ordinary_lines(path):
            for m in LINK.finditer(line):
                link = m[1].strip('<>')
                parts = urllib.parse.urlsplit(link)
                if parts.scheme or parts.netloc:
                    continue
                count += 1
                relative = urllib.parse.unquote(parts.path)
                target = (path.parent / relative).resolve() if relative else path
                if not target.is_relative_to(root) or not target.exists():
                    errors.append(f'{path.relative_to(root)}:{number}: missing or unsafe link {link}')
                    continue
                targets.add(target)
                if target.is_file() and target.suffix.lower() == '.md':
                    edges[path].add(target)
                    fragment = urllib.parse.unquote(parts.fragment)
                    if fragment:
                        if target not in anchor_cache:
                            anchor_cache[target] = anchors(target)
                        if fragment not in anchor_cache[target]:
                            errors.append(f'{path.relative_to(root)}:{number}: missing anchor {link}')
    return edges, targets, errors, count


def reachable(edges, root):
    seen, pending = set(), [root]
    while pending:
        path = pending.pop()
        if path not in seen:
            seen.add(path)
            pending.extend(edges.get(path, ()))
    return seen


def distribution_errors(root, paths):
    # Static coverage: explicit Makefile.am distribution entries. The actual
    # archive should additionally be extracted and passed to the links check.
    contents = (root / 'Makefile.am').read_text()
    entries = set()
    for line in contents.replace('\\\n', ' ').splitlines():
        if re.match(r'^(EXTRA_DIST|\w*dist_\w+)\s*=', line):
            entries.update(line.split('=', 1)[1].split())
    missing = []
    for path in sorted(paths):
        relative = path.relative_to(root)
        if not any(str(part) in entries for part in (relative, *relative.parents)):
            missing.append(f'not explicitly distributed: {relative}')
    return missing


def validate_marked(root, paths):
    processor = root / 'configured-workflows/document-workflows.py'
    for path in paths:
        if re.search(r'^\s*<!--\s*workflow:\s*id=', path.read_text(), re.M):
            subprocess.run([sys.executable, str(processor), 'validate', str(path)],
                           check=True, cwd=root)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('operation', choices=('links', 'manuals', 'validate', 'distribution'))
    parser.add_argument('--root', type=Path, default=ROOT)
    parser.add_argument('--source-only', action='store_true', help='check RST but skip PDF extraction')
    args = parser.parse_args()
    root = args.root.resolve()
    paths = documents(root)
    if args.operation in ('links', 'distribution', 'validate'):
        edges, targets, errors, count = check_links(root, paths)
        if args.operation != 'distribution':
            unseen = set(paths) - reachable(edges, root / 'README.md')
            errors.extend(f'not reachable from README: {p.relative_to(root)}' for p in sorted(unseen))
        if args.operation in ('distribution', 'validate'):
            # Include the builtin artifacts, maintenance tools, and all linked
            # regular files (not generated directories or external resources).
            required = set(paths) | {p for p in targets if p.is_file()}
            required.update(root / name for name in (
                'workflow-engine-manual-builtin.rst', 'workflow-engine-manual-builtin.pdf',
                'ci/check-documentation.py', 'ci/documentation-manual.py',
                'ci/tests/test-documentation.py', 'ci/tests/test-technical-tutorials.py'))
            errors.extend(distribution_errors(root, required))
        if errors:
            parser.exit(1, '\n'.join(errors) + '\n')
        print(f'{len(paths)} Markdown documents; {count} local inline links checked.')
    if args.operation == 'validate':
        validate_marked(root, paths)
    if args.operation in ('manuals', 'validate'):
        cmd = [sys.executable, str(root / 'ci/documentation-manual.py'), '--root', str(root)]
        if args.source_only:
            cmd.append('--source-only')
        subprocess.run(cmd, check=True)


if __name__ == '__main__':
    main()
