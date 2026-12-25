#!/usr/bin/env python3
"""Run the checked-in processing tutorials and retain their results."""
import argparse
import os
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
STAGES = ('inspect', 'reference', 'verification', 'publication')
# These are named, reviewed documentation pages, not arbitrary supplied code.
TUTORIALS = {
    'cpu_scheduling': ('cpu-scheduling-verification', 'cpu-scheduling', 'publication'),
    'signal_processing': ('signal-processing-verification', 'signal-processing', 'dossier'),
    'statistical_verification': ('statistical-verification', 'statistical-processing', 'publication'),
}


def fresh_workspace(path, tutorial):
    automatic = path is None
    path = Path.home() if automatic else path
    if not automatic and path.is_symlink():
        raise ValueError(f'workspace must not be a symbolic link: {path}')
    path = path.resolve()
    # Do not add a tutorial to retained evidence or an existing publication.
    for parent in (path, *path.parents):
        if ((parent / 'evidence-manifest.json').is_file()
                or (parent / 'publication-manifest.json').is_file()
                or ((parent / 'run.json').is_file() and (parent / 'results.jsonl').is_file())):
            raise ValueError(f'workspace must be outside retained evidence or publication: {parent}')
    if automatic:
        return Path(tempfile.mkdtemp(prefix=f'vigilia-{tutorial}.', dir=path)).resolve()
    if path.exists():
        if not path.is_dir() or any(path.iterdir()):
            raise ValueError(f'workspace must be an empty directory: {path}')
    else:
        path.mkdir(mode=0o700)
    return path


def invoke(argv):
    result = subprocess.run([str(arg) for arg in argv], cwd=ROOT)
    return result.returncode if result.returncode >= 0 else 128 - result.returncode


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('tutorial', choices=TUTORIALS)
    parser.add_argument('--trusted', action='store_true', help='authorize reviewed tutorial code (required to execute)')
    parser.add_argument('--workspace', type=Path, help='new or empty directory (default: fresh directory under HOME)')
    parser.add_argument('--through', choices=STAGES, default='publication',
                        help='execute from inspection through this stage, in order (default: publication)')
    parser.add_argument('--show', action='store_true', help='open the validated publication after successful completion')
    args = parser.parse_args(argv)
    document_name, example, publication = TUTORIALS[args.tutorial]
    document = ROOT / 'docs/tutorials' / (document_name + '.md')
    if not args.trusted:
        parser.error(f'review {document} first; execution requires --trusted')
    if args.show and args.through != 'publication':
        parser.error('--show requires --through publication')
    try:
        if not document.is_file():
            raise ValueError(f'missing tutorial: {document}')
        workspace = fresh_workspace(args.workspace, document_name)
        project = workspace / example
        stages = STAGES[:STAGES.index(args.through) + 1]
        print(f'Tutorial: {document}\nWorkspace (retained): {workspace}\n'
              f'Stages: {", ".join(stages)}', flush=True)
        command = [sys.executable, ROOT / 'configured-workflows/document-workflows.py',
                   'execute', document, '--tags', 'tutorial', '--trusted', '--cwd', workspace]
        for stage in stages:
            command.extend(('--id', stage))
        code = invoke(command)
        if code:
            print(f'Tutorial failed (exit {code}); workspace retained: {workspace}', file=sys.stderr)
            return code
        print(f'Tutorial stages completed successfully: {", ".join(stages)}')
        print(f'Example files: {project}')
        if args.through != 'publication':
            following = STAGES[STAGES.index(args.through) + 1]
            print('To proceed, start a fresh workspace and execute the prefix through the next stage:')
            print(f'automation-workflow documentation tutorial_{args.tutorial} -- --trusted --through {following}')
            return 0
        index = project / publication / 'index.html'
        if not index.is_file() or index.is_symlink():
            raise ValueError(f'tutorial did not produce its publication: {index}')
        print('Reports: report-pass, report-fail (intentional defect), report-recovered')
        archive = project / (publication + '.zip')
        if not archive.is_file() or archive.is_symlink():
            raise ValueError(f'tutorial did not produce its archive: {archive}')
        print(f'Publication archive: {archive}')
        # Browser access is optional and happens outside the isolated document HOME.
        print('xdg-open ' + shlex.quote(str(index)), flush=True)
        return invoke(['xdg-open', index]) if args.show else 0
    except (OSError, ValueError) as error:
        print(f'tutorial workflow: {error}', file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
