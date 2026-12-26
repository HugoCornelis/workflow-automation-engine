#!/usr/bin/env python3
"""Launch reviewed local demonstrations in independent retained workspaces."""
import argparse
import os
from pathlib import Path
import runpy
import shlex
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
TUTORIALS = ('cpu_scheduling', 'signal_processing', 'statistical_verification')
MODES = (*TUTORIALS, 'integrated_engineering', 'signal_sweep', 'approved_execution', 'retained_collection')
# Reuse the tutorial workspace and native evidence guards. Loading these
# helpers does not execute project configuration or any demo.
TUTORIAL = runpy.run_path(str(ROOT / 'configured-workflows/tutorial-workflows.py'))
SWEEP = runpy.run_path(str(ROOT / 'bin/vigilia-sweep'))


def invoke(argv, env=None):
    result = subprocess.run([str(arg) for arg in argv], cwd=ROOT, env=env)
    return result.returncode if result.returncode >= 0 else 128 - result.returncode


def fresh_workspace(path, name):
    candidate = (path if path is not None else Path.home()).resolve()
    for parent in (candidate, *candidate.parents):
        if (SWEEP['protected_evidence_directory'](parent)
                or SWEEP['present'](parent / 'publication-manifest.json')):
            raise ValueError(f'workspace must be outside retained evidence or publication: {parent}')
    return TUTORIAL['fresh_workspace'](path, 'demo-' + name.replace('_', '-'))


def required_file(path):
    if not path.is_file() or path.is_symlink():
        raise ValueError(f'demo did not produce expected regular file: {path}')
    return path


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    operations = parser.add_subparsers(dest='demo', required=True)
    for name in MODES:
        operation = operations.add_parser(name, allow_abbrev=False)
        operation.add_argument('--trusted', action='store_true', help='authorize reviewed local code (required)')
        operation.add_argument('--workspace', type=Path, help='new or empty directory (default: fresh under HOME)')
        if name != 'integrated_engineering':
            operation.add_argument('--show', action='store_true', help='open the validated publication after success')
        if name in TUTORIALS:
            operation.add_argument('--through', choices=TUTORIAL['STAGES'], default='publication',
                                   help='execute tutorial prefix, starting with inspection')
        if name == 'approved_execution':
            operation.add_argument('--point', choices=('unit', 'half'), default='unit',
                                   help='exact reviewed point to request (default: unit)')
    args = parser.parse_args(argv)
    if not args.trusted:
        parser.error('review the corresponding demo/documentation before using --trusted')
    if args.demo in TUTORIALS and args.show and args.through != 'publication':
        parser.error('--show requires --through publication')
    try:
        # Keep names/configuration fixed and retain the workspace even on failure.
        workspace = fresh_workspace(args.workspace, args.demo)
        print(f'Demo: {args.demo}\nWorkspace (retained): {workspace}', flush=True)
        if args.demo in TUTORIALS:
            command = [sys.executable, ROOT / 'configured-workflows/tutorial-workflows.py',
                       args.demo, '--trusted', '--workspace', workspace, '--through', args.through]
            if args.show:
                command.append('--show')
            code = invoke(command)
            if code:
                print(f'Demo exited with status {code}; workspace retained: {workspace}', file=sys.stderr)
            return code
        if args.demo == 'integrated_engineering':
            document = ROOT / 'docs/tutorials/integrated-engineering-example.md'
            stages = ('build', 'specification', 'regression', 'recovery')
            tag = 'tutorial'
        elif args.demo == 'retained_collection':
            document = ROOT / 'docs/demos/retained-collection.md'
            stages, tag = ('prepare', 'collect', 'compare', 'epoch'), 'demo'
        else:
            document = ROOT / 'docs/demos/signal-parameter-sweep.md'
            stages = ('prepare', 'sweeps', 'publish') if args.demo == 'signal_sweep' else ('prepare', 'request')
            tag = 'demo'
        command = [sys.executable, ROOT / 'configured-workflows/document-workflows.py',
                   'execute', document, '--tags', tag, '--trusted', '--cwd', workspace]
        for stage in stages:
            command.extend(('--id', stage))
        # Pass only the fixed approved catalog point, not user shell text.
        env = os.environ.copy()
        env.pop('WV_DEMO_POINT', None)
        if args.demo == 'approved_execution':
            env['WV_DEMO_POINT'] = args.point
        code = invoke(command, env)
        if code:
            print(f'Demo exited with status {code}; workspace retained: {workspace}', file=sys.stderr)
            return code
        if args.demo == 'integrated_engineering':
            required_file(workspace / 'report-recovered/evidence-manifest.json')
            print('Separate reports: report-pass, report-fail (intentional defect), report-recovered')
            return 0
        names = {
            'signal_sweep': ('sweep-publication', 'sweep-fault-publication'),
            'approved_execution': ('request-publication',),
            'retained_collection': ('collection-publication', 'waveform-comparison', 'spectrum-comparison',
                                    'epoch-publication', 'epoch-comparison'),
        }[args.demo]
        indexes = []
        for name in names:
            index = required_file(workspace / name / 'index.html')
            archive = required_file(workspace / (name + '.zip'))
            indexes.append(index)
            print(f'Publication archive: {archive}\nxdg-open {shlex.quote(str(index))}', flush=True)
        print(f'Demo completed successfully: {args.demo}', flush=True)
        # Only the main publication opens by default when explicitly requested.
        return invoke(['xdg-open', indexes[0]]) if args.show else 0
    except (OSError, ValueError) as error:
        print(f'Demo workflow: {error}', file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
