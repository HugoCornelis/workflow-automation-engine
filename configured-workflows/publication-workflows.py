#!/usr/bin/env python3
"""Project publication orchestration; delegate rendering and validation to Vigilia."""
import argparse
import os
from pathlib import Path
import shlex
import runpy
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
SELECTION_OPTIONS = ('module', 'tags', 'tag-query', 'regex-selector', 'select-context-path')
MODES = ('selection', 'specifications', 'reference', 'verification', 'combined', 'dossier', 'sweep', 'validate', 'package', 'show')


def parser_for():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='operation', required=True)
    for mode in MODES:
        p = sub.add_parser(mode, allow_abbrev=False)
        p.add_argument('--workspace', type=Path, default=Path.cwd(),
                       help='trusted project working directory (default: current directory)')
        p.add_argument('--output-directory', required=True, type=Path,
                       help='new output directory (show/validate/package: existing publication directory)')
        if mode in ('show', 'validate', 'package'):
            if mode == 'package':
                p.add_argument('--archive', required=True, type=Path, help='new ZIP archive')
            continue
        if mode == 'sweep':
            p.add_argument('--sweep', required=True, type=Path, help='finalized retained parameter sweep')
            p.add_argument('--interactive', action='store_true', help='filter exact retained configurations')
            p.add_argument('--media-assets', action='store_true', help='include retained media assets')
            continue
        p.add_argument('--config-filename', type=Path, help='trusted Vigilia configuration for native inspection')
        for name in SELECTION_OPTIONS:
            p.add_argument('--' + name, action='append' if name in ('module', 'tags') else 'store')
        if mode in ('specifications', 'dossier'):
            p.add_argument('--concise', choices=('manual', 'extended'), default='extended')
            p.add_argument('--content-line-limit', type=int, default=0)
        if mode in ('reference', 'combined', 'dossier'):
            p.add_argument('--reference-base', required=mode != 'dossier', type=Path)
        if mode in ('verification', 'combined', 'dossier'):
            p.add_argument('--report', required=mode != 'dossier', type=Path)
        if mode in ('reference', 'verification', 'combined'):
            group = p.add_mutually_exclusive_group()
            group.add_argument('--selection', type=Path)
            group.add_argument('--case', action='append')
        if mode in ('reference', 'verification', 'combined', 'dossier'):
            p.add_argument('--require-snapshots', action='store_true')
            p.add_argument('--media-assets', action='store_true')
            p.add_argument('--interactive', action='store_true')
            p.add_argument('--presentation', type=Path, help='typed presentation defaults (requires --interactive)')
    return parser


def under(path, parent):
    return path == parent or path.is_relative_to(parent)


def fresh_output(path):
    if path.exists() or path.is_symlink():
        raise ValueError(f'output directory must not exist: {path}')
    if not path.parent.is_dir():
        raise ValueError(f'output parent must exist: {path.parent}')
    resolved = path.resolve()
    # Protect archived native and sweep evidence, even when it was not
    # supplied explicitly (for example during a selection-only publication).
    runpy.run_path(str(ROOT / 'bin/vigilia-validate-publication'))['outside_evidence'](resolved)
    return resolved


def invoke(argv, workspace):
    # Do not evaluate user-provided arguments as shell fragments. In particular,
    # tag queries, case identities, and paths are passed as single arguments.
    result = subprocess.run([str(x) for x in argv], cwd=workspace,
                            env=dict(os.environ, NEUROSPACES_HARNESS_OPTION_EMAIL='0'))
    return result.returncode if result.returncode >= 0 else 128 - result.returncode


def execute(args):
    workspace = args.workspace.resolve(strict=True)
    if not workspace.is_dir():
        raise ValueError('workspace must be a directory')

    def path(value):
        return workspace / value if value is not None else None

    output = path(args.output_directory)
    if args.operation == 'show':
        index = output / 'index.html'
        if not index.is_file() or index.is_symlink():
            raise ValueError(f'no regular publication index: {index}')
        return invoke(['xdg-open', index.resolve()], workspace)

    if args.operation in ('validate', 'package'):
        command = [ROOT / 'bin/vigilia-validate-publication', output]
        if args.operation == 'package':
            command += ['--package', path(args.archive)]
        return invoke(command, workspace)

    output = fresh_output(output)
    if args.operation == 'sweep':
        command = [ROOT / 'bin/vigilia-sweep', 'publish', path(args.sweep), '--output-directory', output]
        if args.interactive:
            command += ['--interactive']
        if args.media_assets:
            command += ['--media-assets']
        return invoke(command, workspace)
    selectors = []
    if args.tags and args.tag_query is not None:
        raise ValueError('--tags and --tag-query cannot be combined')
    for name in SELECTION_OPTIONS:
        value = getattr(args, name.replace('-', '_'))
        if value is not None:
            for item in value if isinstance(value, list) else [value]:
                if not item:
                    raise ValueError(f'--{name} requires a nonempty value')
                # The equals form also protects values beginning with a dash.
                selectors.append(f'--{name}={item}')
    native = [ROOT / 'bin/vigilia']
    if args.config_filename:
        native += ['--config-filename', path(args.config_filename).resolve(strict=True)]
    native += selectors
    if args.operation == 'selection':
        code = invoke([*native, '--show-domains', '--reporting-directory', output], workspace)
        if code:
            return code
        manifest = output / 'processing-selection.json'
        if not manifest.is_file():
            raise ValueError('native inspection did not produce a selection manifest')
        print(f'Processing selection: {manifest}')
        return 0
    if args.operation == 'specifications':
        if args.content_line_limit < 0:
            raise ValueError('content line limit must be nonnegative')
        # The inspection report is not publication content. Isolate it from
        # both the output tree and any existing runtime report.
        with tempfile.TemporaryDirectory(prefix='wv-publication-inspection-') as report:
            code = invoke([*native, '--output-html', '--output-concise', args.concise,
                           '--output-content-line-limit', str(args.content_line_limit),
                           '--html-output-directory', output, '--reporting-directory', report], workspace)
        if code:
            return code
        index = output / 'index.html'
        if not index.is_file():
            raise ValueError('native renderer did not produce an HTML index')
        print('xdg-open ' + shlex.quote(str(index)))
        return 0

    # The publisher owns evidence checks, exact benchmark resolution, media
    # rendering, and its own output guard. No derive/run-tests invocation here.
    if args.presentation and not args.interactive:
        raise ValueError('--presentation requires --interactive')
    reference = path(getattr(args, 'reference_base', None))
    report = path(getattr(args, 'report', None))
    if report and under(output, report.resolve()):
        raise ValueError('publication must be outside native evidence directory')
    if reference and any(under(output, reference.resolve() / child)
                         for child in ('derived-and-generated', 'benchmarks')):
        raise ValueError('publication must be outside managed reference artifact trees')
    if args.operation == 'dossier':
        if not (reference or report):
            raise ValueError('dossier requires --reference-base, --report, or both')
        if args.content_line_limit < 0:
            raise ValueError('content line limit must be nonnegative')
        return dossier(args, workspace, output, native, reference, report)
    if (args.selection or args.case) and (selectors or args.config_filename):
        raise ValueError('native selectors/configuration cannot be combined with --selection or --case')
    if args.config_filename and not selectors:
        raise ValueError('--config-filename requires native selection options for this operation')
    command = [ROOT / 'bin/vigilia-publish-processing', '--output-directory', output]
    if reference:
        command += ['--reference-base', reference]
    if report:
        command += ['--report', report]
    if args.require_snapshots:
        command += ['--require-snapshots']
    if args.media_assets:
        command += ['--media-assets']
    if args.interactive:
        command += ['--interactive']
    if args.presentation:
        command += ['--presentation', path(args.presentation)]
    if args.selection:
        command += ['--selection', path(args.selection)]
    for case in args.case or []:
        command += ['--case=' + case]
    if selectors:
        with tempfile.TemporaryDirectory(prefix='wv-publication-selection-') as inspection:
            code = invoke([*native, '--show-domains', '--reporting-directory', inspection], workspace)
            if code:
                return code
            manifest = Path(inspection) / 'processing-selection.json'
            if not manifest.is_file():
                raise ValueError('native inspection did not produce a selection manifest')
            return invoke([*command, '--selection', manifest], workspace)
    return invoke(command, workspace)


def dossier(args, workspace, output, native, reference, report):
    """Use exactly the same native selectors for the manual and artifact manifest."""
    output.mkdir()
    completed = False
    try:
        with tempfile.TemporaryDirectory(prefix='wv-dossier-inspection-') as temporary:
            temporary = Path(temporary)
            selection = temporary / 'selection'
            code = invoke([*native, '--show-domains', '--reporting-directory', selection], workspace)
            if code:
                return code
            manifest = selection / 'processing-selection.json'
            if not manifest.is_file():
                raise ValueError('native inspection did not produce a selection manifest')
            code = invoke([*native, '--output-html', '--output-concise', args.concise,
                           '--output-content-line-limit', str(args.content_line_limit),
                           '--html-output-directory', output / 'specifications',
                           '--reporting-directory', temporary / 'manual'], workspace)
            if code:
                return code
            command = [ROOT / 'bin/vigilia-publish-processing', '--output-directory', output / 'processing',
                       '--selection', manifest]
            if reference:
                command += ['--reference-base', reference]
            if report:
                command += ['--report', report]
            if args.require_snapshots:
                command += ['--require-snapshots']
            if args.media_assets:
                command += ['--media-assets']
            if args.interactive:
                command += ['--interactive']
            if args.presentation:
                command += ['--presentation', workspace / args.presentation]
            code = invoke(command, workspace)
            if code:
                return code
        for section in ('specifications', 'processing'):
            if not (output / section / 'index.html').is_file():
                raise ValueError(f'publication did not produce {section}/index.html')
        (output / 'index.html').write_text("""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Vigilia publication dossier</title></head><body>
<h1>Vigilia publication dossier</h1>
<p>Specification inspection and retained processing evidence are distinct views.
A common selection does not establish that the specifications and evidence came from the same revision.</p>
<nav><ul><li><a href="specifications/index.html">Specification manual</a></li>
<li><a href="processing/index.html">Processing artifacts and verification outcomes</a></li></ul></nav>
<p>Review the complete publication before sharing. Integrity checking is not signature authentication.</p>
</body></html>
""", encoding='utf-8')
        code = invoke([ROOT / 'bin/vigilia-validate-publication', output, '--create-manifest'], workspace)
        if code:
            return code
        completed = True
        print('xdg-open ' + shlex.quote(str(output / 'index.html')))
        return 0
    finally:
        if not completed:
            shutil.rmtree(output)


def main(argv=None):
    args = parser_for().parse_args(argv)
    try:
        return execute(args)
    except (OSError, ValueError) as error:
        print(f'Publication workflow: {error}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
