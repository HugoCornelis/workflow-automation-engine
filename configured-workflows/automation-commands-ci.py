#!/usr/bin/python3
"""Thin workflow adapter; all API logic lives in ci/download-artifacts.py.

No API call occurs while parsing workflow configuration or while composing
commands for --dry-run. The engine executes the scheduled command later.
"""
import shlex


def _ci_artifacts_schedule(subcommand, argv):
    arguments = list(argv or [])
    if subcommand == 'download' and arguments and not arguments[0].startswith('--'):
        selection = arguments.pop(0)
        if selection in ('latest', 'latest-successful', 'latest-wait'):
            arguments = ['--mode', selection] + arguments
        elif selection in ('smoke', 'regression', 'docker', 'full'):
            arguments = ['--profile', selection] + arguments
        elif selection == 'all':
            arguments = ['--all'] + arguments
        elif len(selection) >= 7 and len(selection) <= 40 and all(c in '0123456789abcdef' for c in selection):
            arguments = ['--mode', 'revision', '--revision', selection] + arguments
        else:
            raise ValueError('First argument must be latest, latest-successful, latest-wait, a profile, all, or a Git revision')

    # Determine the source root when the command is executed, not while the
    # workflow configuration is loaded. This works from any subdirectory of
    # the source checkout and preserves --dry-run behaviour.
    program = '"$(git rev-parse --show-toplevel)/ci/download-artifacts.py"'
    command = 'python3 ' + program + ' ' + shlex.quote(subcommand)
    if arguments:
        command += ' ' + ' '.join(shlex.quote(str(a)) for a in arguments)
    # These are read-only CI probes. Nonzero codes are expected for failed
    # pipelines, absent runs and invalid selections: preserve the exit code
    # and Python diagnostic without an unrelated Perl backtrace.
    execute_command_array([command], {'propagate_exit_code': 1})


def ci_artifacts_list(argv):
    _ci_artifacts_schedule('list', argv)


def ci_artifacts_download(argv):
    _ci_artifacts_schedule('download', argv)


def ci_artifacts_inventory(argv):
    _ci_artifacts_schedule('inventory', argv)


def ci_artifacts_verify(argv):
    _ci_artifacts_schedule('verify', argv)


def ci_artifacts_report(argv):
    _ci_artifacts_schedule('report', argv)


# Candidate values for options with a constrained vocabulary. Never contact
# providers during completion: selection remains a normal REST operation.
_CI_OPTION_VALUES = {
    '--format': {'json': 'Structured JSON', 'text': 'Human-readable text'},
    '--provider': {'github': 'GitHub Actions', 'gitlab': 'GitLab CI'},
    '--mode': {'latest': 'Latest completed (including failures)',
               'latest-successful': 'Latest successful on both providers',
               'latest-wait': 'Wait for the checked-out revision',
               'revision': 'Select an explicit Git revision'},
    '--profile': {'smoke': 'Smoke suite', 'regression': 'Regression suite',
                  'docker': 'Docker pilot', 'full': 'Complete suite'},
    '--branch': {'master': 'Default branch',
                 'ci/regression-integration': 'Integration branch'},
}


def _ci_complete(operation_path, argv, analysis, options, positional=None):
    """Complete downstream options after workflow's `--` separator.

    The generic expander treats option names as keys. When a completed option
    requires a value, temporarily use its allowed values as the leaf choices.
    """
    words = list(argv or [])
    full_path = list(operation_path)
    if words[:len(full_path)] == full_path:
        words = words[len(full_path):]
    before = analysis.get('string_before_point', '') if isinstance(analysis, dict) else ''
    complete_word = not before or before.endswith((' ', '\t'))
    preceding = words if complete_word else words[:-1]
    values = _CI_OPTION_VALUES.get(preceding[-1]) if preceding else None
    if values is not None:
        options = values
    return _completor_generic_expander({
        'analysis': analysis,
        'complete_arguments_array': argv,
        'operation_path': operation_path,
        'option_descriptions': options,
        'positional_arguments': positional or [],
    })


def _ci_artifacts_completor(operation, argv, analysis):
    options = {
        '--mode': 'Choose latest/latest-successful/latest-wait/revision',
        '--wait-timeout': 'Maximum CI wait time in seconds',
        '--poll-interval': 'Seconds between provider polls',
        '--revision': 'Select a specific Git revision',
        '--branch': 'Query a different branch',
        '--provider': 'Choose github or gitlab (repeatable)',
        '--profile': 'Choose smoke/regression/docker/full (repeatable)',
        '--run-id': 'Specific GitHub run or GitLab pipeline ID',
        '--id': 'Specific artifact or job ID',
        '--name': 'Glob matching artifact or job name',
        '--all': 'Download every available artifact archive',
        '--output': 'Local output directory',
    }
    selector = {
        'latest': 'Most recent completed run including failures',
        'latest-successful': 'Most recent common successful revision',
        'latest-wait': 'Wait for the checked-out revision',
        'smoke': 'Smoke suite',
        'regression': 'Regression suite',
        'docker': 'Docker pilot',
        'full': 'Complete suite',
        'all': 'Every artifact',
    }
    return _ci_complete(['ci', 'artifacts_' + operation], argv, analysis,
                        options, [{'completions': selector}])


def ci_artifacts_list_completor(command, argv, analysis):
    return _ci_artifacts_completor('list', argv, analysis)


def ci_artifacts_download_completor(command, argv, analysis):
    return _ci_artifacts_completor('download', argv, analysis)


def ci_artifacts_inventory_completor(command, argv, analysis):
    return _ci_artifacts_completor('inventory', argv, analysis)


def ci_artifacts_verify_completor(command, argv, analysis):
    return _ci_artifacts_completor('verify', argv, analysis)


def ci_artifacts_report_completor(command, argv, analysis):
    return _ci_artifacts_completor('report', argv, analysis)


def ci_artifacts_list_help(command, argv):
    return f'{command}: List recent completed GitHub/GitLab pipeline runs from REST APIs.\n'


def ci_artifacts_inventory_help(command, argv):
    return (f'{command}: Discover available artifact IDs and GitLab job IDs.\n'
            '  Options: --provider github|gitlab, --mode latest|latest-successful|latest-wait,\n'
            '  --run-id ID (one provider), --revision SHA. Does not download archives.\n')


def ci_artifacts_download_help(command, argv):
    return (f'{command}: Download selected GitHub and GitLab job artifacts.\n'
            '  First argument: latest, latest-successful, latest-wait, Git SHA, smoke, regression, docker, full, or all.\n'
            '  Selection: --profile smoke|regression|docker|full, --name GLOB, --all, or --id ID.\n'
            '  Targeting: --provider github|gitlab, --run-id ID, --revision SHA,\n'
            '  --mode latest|latest-successful|latest-wait|revision, --output DIR.\n'
            '  latest-wait targets the local HEAD (or --revision FULL_SHA); waits for all providers.\n'
            '  --wait-timeout SECONDS (default 1800), --poll-interval SECONDS (default 15).\n'
            '  --id requires exactly one provider and an explicit --run-id.\n'
            '  Failed Docker pilots: use --mode latest or --run-id; default selects successful runs.\n'
            '  Credentials: GITHUB_TOKEN/GH_TOKEN and GITLAB_TOKEN environment variables.\n')


def ci_artifacts_verify_help(command, argv):
    return f'{command}: Verify ZIP integrity, embedded revisions, and checksums of latest downloads.\n'


def ci_artifacts_report_help(command, argv):
    return f'{command}: Summarize the latest downloaded verification manifest.\n'


# The complete CI lifecycle can be started from a working workflow engine,
# but providers and clean checkouts keep the engine-independent bootstrap.
# Both paths use the same configured plan and recorder, not two pipelines.
def _ci_local_schedule(program, arguments):
    command = program
    if arguments:
        command += ' ' + ' '.join(shlex.quote(str(arg)) for arg in arguments)
    execute_command_array([command], {'propagate_exit_code': 1})


def ci_run(argv):
    arguments = list(argv or [])
    prefix = ''
    if arguments and not arguments[0].startswith('-'):
        profile = arguments.pop(0)
        if profile not in ('smoke', 'regression', 'full'):
            raise ValueError('CI profile must be smoke, regression or full')
        prefix = 'env VIGILIA_TEST_PROFILE=' + profile + ' '
    # test.sh owns environment validation, the non-root/full-run guards,
    # exit sidecars and traps. Never enable VIGILIA_ALLOW_FULL implicitly.
    _ci_local_schedule(prefix + 'bash "$(git rev-parse --show-toplevel)/ci/test.sh"', arguments)


def ci_plan(argv):
    _ci_local_schedule('python3 "$(git rev-parse --show-toplevel)/configured-workflows/ci_stage_plan.py"', argv)


def ci_run_help(command, argv):
    return (f'{command}: Execute the shared CI lifecycle and retain its evidence.\n'
            '  Optional profile: smoke|regression|full; otherwise use the existing selection environment.\n'
            '  --test-only, --focused, --continue-independent (after --).\n'
            '  Full requires VIGILIA_ALLOW_FULL=1 and an isolated Docker runner; never run as root.\n'
            '  Focused requires explicit selection and no profile. Use ci plan to inspect stages.\n')


def ci_plan_help(command, argv):
    return (f'{command}: Inspect the prospective CI stage plan as JSON; execute nothing.\n'
            '  --test-only, --focused, --continue-independent, --require-satisfied,\n'
            '  --report-directory PATH (after --); flags describe the prospective plan.\n'
            '  The plan is not execution evidence. Test selection within make check belongs to Vigilia.\n')


def _ci_local_completor(operation, argv, analysis):
    options = {
        '--test-only': 'Do not build or install',
        '--focused': 'Exclude preliminary and selection checks',
        '--continue-independent': 'Continue independent preliminary checks',
    }
    positional = []
    if operation == 'plan':
        options.update({'--require-satisfied': 'Require satisfied assurance policy',
                        '--report-directory': 'Prospective report directory'})
    else:
        positional = [{'completions': {'smoke': 'Smoke suite', 'regression': 'Regression suite',
                                      'full': 'Complete suite (requires isolated runner)'}}]
    return _ci_complete(['ci', operation], argv, analysis, options, positional)


def ci_run_completor(command, argv, analysis):
    return _ci_local_completor('run', argv, analysis)


def ci_plan_completor(command, argv, analysis):
    return _ci_local_completor('plan', argv, analysis)


# Test knowledge-base operations. Vigilia alone owns the selection rules;
# these thin adapters perform no regex matching and execute no test at load
# time. The standalone focused suite is reserved for explicit isolation.
def _test_options(argv, inspect=False):
    arguments = list(argv or [])
    isolated = False
    all_modules = False
    selected = []
    result = []
    i = 0
    while i < len(arguments):
        token = arguments[i]
        if token in ('--module', '--tag-query', '--tags'):
            if i + 1 >= len(arguments) or not arguments[i + 1]:
                raise ValueError(token + ' requires an argument')
            value = arguments[i + 1]
            result.extend((token, value))
            if token == '--module':
                selected.append(value)
            i += 2
        elif token == '--isolate-modules' and not inspect:
            isolated = True
            i += 1
        elif token == '--all':
            all_modules = True
            i += 1
        else:
            raise ValueError('Unexpected test option: ' + token)
    if isolated and (not selected or len(result) != 2 * len(selected)):
        raise ValueError('--isolate-modules requires only one or more --module PATH selections')
    if all_modules and result:
        raise ValueError('--all cannot be combined with selection options')
    if not (selected or result or all_modules):
        raise ValueError('Select --module, --tags, --tag-query, or explicitly --all')
    return isolated, selected, result


def _test_schedule(program, arguments):
    # Commands are composed for workflow's scheduled execution. Source root
    # discovery happens at execution, not when loading the configuration.
    command = 'cd "$(git rev-parse --show-toplevel)" && ' + program
    if arguments:
        command += ' ' + ' '.join(shlex.quote(str(arg)) for arg in arguments)
    execute_command_array([command])


def test_modules(argv):
    if argv:
        raise ValueError('test modules takes no arguments')
    _test_schedule('bin/vigilia', ['--show-modules'])


def test_inspect(argv):
    _, _, args = _test_options(argv, inspect=True)
    _test_schedule('bin/vigilia', ['--show-command-descriptions'] + args)


def test_run(argv):
    isolated, modules, args = _test_options(argv)
    if isolated:
        options = [v for m in modules for v in ('--module', m)]
        _test_schedule('./ci/docker-suite.sh', options)
    else:
        _test_schedule('bin/vigilia', args)


def _test_module_candidates():
    # Best-effort local completions; they are not another selection engine.
    # Vigilia validates each requested path at execution time.
    from pathlib import Path
    import subprocess
    try:
        root = Path(subprocess.run(['git', 'rev-parse', '--show-toplevel'],
                                   check=True, capture_output=True, text=True).stdout.strip())
        base = root / 'vigilia/specifications'
        paths = (p.relative_to(base).as_posix() for p in base.rglob('*') if p.is_file())
        return {p: 'Vigilia module' for p in paths
                if p.endswith(('.t', '.module.yml')) or p.endswith('/summary.yml')}
    except (OSError, subprocess.SubprocessError, ValueError):
        return {}


def _test_completor(operation, argv, analysis):
    return _completor_generic_expander({
        'analysis': analysis,
        'complete_arguments_array': argv,
        'operation_path': ['test', operation],
        'positional_arguments': [
            {'completions': {
                '--module': 'Exact specification path; may be repeated',
                '--tags': 'Select by tag (OR)',
                '--tag-query': 'Select by Boolean tag expression',
                '--all': 'Explicitly select the entire knowledge base',
                **({'--isolate-modules': 'Separate reports per selected module'} if operation == 'run' else {}),
                **_test_module_candidates(),
            }},
        ],
    })


def test_modules_completor(command, argv, analysis):
    return _completor_generic_expander({
        'analysis': analysis, 'complete_arguments_array': argv,
        'operation_path': ['test', 'modules'], 'positional_arguments': [],
    })


def test_inspect_completor(command, argv, analysis):
    return _test_completor('inspect', argv, analysis)


def test_run_completor(command, argv, analysis):
    return _test_completor('run', argv, analysis)


def test_modules_help(command, argv):
    return (f'{command}: List discovered Vigilia test modules and descriptions.\n'
            '  No command tests are executed.\n')


def test_inspect_help(command, argv):
    return (f'{command}: Inspect selected Vigilia specifications without executing commands.\n'
            '  --module PATH (repeatable), --tags TAG, --tag-query EXPR, or --all.\n'
            '  Module paths are relative to vigilia/specifications/.\n')


def test_run_help(command, argv):
    return (f'{command}: Execute selected Vigilia specifications locally.\n'
            '  --module PATH (repeatable), --tags TAG, --tag-query EXPR, or --all.\n'
            '  --isolate-modules: one report per module through ci/docker-suite.sh;\n'
            '  requires explicit --module paths, Docker and installed dependencies.\n'
            '  By default one Vigilia process executes all selected modules together.\n'
            '  Use the -- separator before these options in workflow commands.\n')


# Read-only CI run monitoring. Run status does not retrieve artifacts and
# waiting does not change the remote pipeline state.
def ci_runs(argv):
    _ci_artifacts_schedule('list', argv)


def ci_status(argv):
    _ci_artifacts_schedule('status', argv)


def ci_wait(argv):
    _ci_artifacts_schedule('wait', argv)


def _ci_run_completor(operation, argv, analysis):
    options = {
        '--revision': 'Full Git SHA (defaults to checked-out HEAD)',
        '--provider': 'github or gitlab (repeatable)',
        '--branch': 'CI branch (defaults to current checkout)',
        '--run-id': 'Specific provider run ID',
    }
    if operation == 'wait':
        options.update({'--wait-timeout': 'Maximum seconds to wait',
                        '--poll-interval': 'Seconds between API polls'})
    return _ci_complete(['ci', operation], argv, analysis, options)


def ci_runs_completor(command, argv, analysis):
    return _ci_run_completor('runs', argv, analysis)


def ci_status_completor(command, argv, analysis):
    return _ci_run_completor('status', argv, analysis)


def ci_wait_completor(command, argv, analysis):
    return _ci_run_completor('wait', argv, analysis)


def ci_runs_help(command, argv):
    return f'{command}: List recent provider runs; see ci artifacts_list for options.\n'


def ci_status_help(command, argv):
    return (f'{command}: Query both providers for checked-out HEAD (or --revision SHA).\n'
            '  --provider github|gitlab, --branch NAME, --run-id ID.\n'
            '  Exit code 0 only when all selected runs succeeded; does not download artifacts.\n')


def ci_wait_help(command, argv):
    return (f'{command}: Wait for CI runs matching HEAD (or --revision SHA).\n'
            '  --provider github|gitlab, --branch NAME, --run-id ID,\n'
            '  --wait-timeout SECONDS, --poll-interval SECONDS.\n'
            '  Exit nonzero for failed runs and timeouts; no artifacts downloaded.\n')


# Native report analysis is local and read-only: verify already downloaded
# artifacts before interpreting report.yml. It does not contact CI APIs.
def _ci_analysis_schedule(action, argv):
    program = '"$(git rev-parse --show-toplevel)/ci/report-analysis.py"'
    command = 'python3 ' + program + ' ' + shlex.quote(action)
    if argv:
        command += ' ' + ' '.join(shlex.quote(str(arg)) for arg in argv)
    execute_command_array([command], {'propagate_exit_code': 1})


def ci_results(argv):
    _ci_analysis_schedule('results', argv)


def ci_failures(argv):
    _ci_analysis_schedule('failures', argv)


def ci_compare(argv):
    _ci_analysis_schedule('compare', argv)


def ci_timings(argv):
    _ci_analysis_schedule('timings', argv)


def _ci_analysis_completor(operation, argv, analysis):
    options = {
            '--directory': 'Downloaded artifact root',
            '--manifest': 'Previously downloaded manifest JSON; overrides latest.json',
            '--profile': 'full, docker, smoke, or regression',
            '--provider': 'github or gitlab',
            '--output': 'New output file outside artifact directory',
            **({'github': 'GitHub logs', 'gitlab': 'GitLab logs'} if operation == 'logs' else {}),
            **({'--tail': 'Maximum returned log fragments (1..2000)',
                '--contains': 'Literal text filter', '--context': 'Adjacent matching log context (0..100)',
                '--format': 'json or text', '--summary': 'Omit verbose diagnostic details',
                '--require-ci-seal': 'Require outer CI evidence seal',
                '--ci-public-key': 'Trusted CI public key'} if operation in ('logs', 'failure_logs', 'diagnose') else {}),
            **({'--baseline-manifest': 'Verified successful historical manifest',
                '--no-baseline': 'Disable baseline lookup'} if operation == 'diagnose' else {}),
            **({'--last': 'Number of recent revisions (1..50)',
                '--top': 'Number of slowest modules and stages (1..100)'} if operation == 'timings' else {}),
    }
    positional = [{'completions': options}]
    return _ci_complete(['ci', operation], argv, analysis, options, positional)


def ci_results_completor(command, argv, analysis):
    return _ci_analysis_completor('results', argv, analysis)


def ci_failures_completor(command, argv, analysis):
    return _ci_analysis_completor('failures', argv, analysis)


def ci_compare_completor(command, argv, analysis):
    return _ci_analysis_completor('compare', argv, analysis)


def ci_timings_completor(command, argv, analysis):
    return _ci_analysis_completor('timings', argv, analysis)


def ci_results_help(command, argv):
    return (f'{command}: Summarize native Vigilia counters and stage outcomes from verified downloaded artifacts.\n'
            '  Option: --manifest PATH selects a stored manifest without changing latest.json.\n'
            '  --output FILE writes JSON to a new file outside the artifact directory.\n')


def ci_failures_help(command, argv):
    return (f'{command}: Show failed stages, archived log paths and native assertion failures from verified artifacts.\n'
            '  Option: --manifest PATH selects a stored manifest without changing latest.json.\n'
            '  --output FILE writes JSON to a new file outside the artifact directory.\n')


def ci_compare_help(command, argv):
    return (f'{command}: Compare GitHub and GitLab counts, failed stages and durations at one revision.\n'
            '  Option: --manifest PATH selects a stored manifest without changing latest.json.\n'
            '  --output FILE writes JSON to a new file outside the artifact directory.\n')


def ci_timings_help(command, argv):
    return (f'{command}: Show elapsed test duration, slowest assertion groups and measured shared harness stages.\n'
            '  Options: --last N (up to 50 distinct revisions), --top N (up to 100);\n'
            '  --manifest PATH selects one stored manifest instead of --last.\n'
            '  --output FILE writes JSON to a new file outside the artifact directory.\n')


def ci_logs(argv):
    _ci_analysis_schedule('logs', argv)


def ci_logs_completor(command, argv, analysis):
    return _ci_analysis_completor('logs', argv, analysis)


def ci_logs_help(command, argv):
    return (f'{command}: List verified archived logs or read a selected log as JSON.\n'
            '  Usage: ci logs [github|gitlab [stage-or-log-path]] -- [options]\n'
            '  --manifest PATH, --profile PROFILE, --tail N, --contains TEXT, --context N,\n'
            '  --require-ci-seal, --ci-public-key PATH, --format json|text, --summary, --output FILE.\n')


def ci_failure_logs(argv):
    _ci_analysis_schedule('failure_logs', argv)


def ci_failure_logs_completor(command, argv, analysis):
    return _ci_analysis_completor('failure_logs', argv, analysis)


def ci_failure_logs_help(command, argv):
    return (f'{command}: Read failed stage logs and native harness diagnostics from verified artifacts.\n'
            '  --manifest PATH, --provider github|gitlab, --profile PROFILE,\n'
            '  --tail N, --contains TEXT, --context N, --require-ci-seal, --ci-public-key PATH,\n'
            '  --format json|text, --summary, --output FILE.\n')


def ci_diagnose(argv):
    _ci_analysis_schedule('diagnose', argv)


def ci_diagnose_completor(command, argv, analysis):
    return _ci_analysis_completor('diagnose', argv, analysis)


def ci_diagnose_help(command, argv):
    return (f'{command}: Combine verified CI stage outcomes, report failures, logs and historical comparison.\n'
            '  --manifest PATH, --provider github|gitlab, --profile PROFILE, --tail N,\n'
            '  --contains TEXT, --context N,\n'
            '  --baseline-manifest PATH or --no-baseline, --require-ci-seal, --ci-public-key PATH.\n'
            '  --format json|text, --summary, --output FILE.\n'
            '  Offline analysis; exit zero means diagnosis succeeded, not that tests passed.\n')

# Evidence assurance commands. These adapters schedule a *single* CLI
# invocation, retaining the underlying command's exit status. Private keys
# are never generated or accessed while workflow configurations are loaded,
# expanded, or inspected; generation requires explicit --directory.
def _ci_evidence_schedule(script, operation, argv):
    arguments = list(argv or [])
    if script == 'evidence-keys.py' and operation == 'generate':
        if '--directory' not in arguments and not any(
                str(arg).startswith('--directory=') for arg in arguments):
            raise ValueError('evidence_keys_generate requires --directory outside the checkout')
    command = 'python3 "$(git rev-parse --show-toplevel)/ci/' + script + '" ' + operation
    if arguments:
        command += ' ' + ' '.join(shlex.quote(str(arg)) for arg in arguments)
    execute_command_array([command], {'propagate_exit_code': 1})


def ci_evidence_keys_generate(argv):
    _ci_evidence_schedule('evidence-keys.py', 'generate', argv)


def ci_evidence_keys_check(argv):
    _ci_evidence_schedule('evidence-keys.py', 'check', argv)


def ci_evidence_keys_fingerprint(argv):
    _ci_evidence_schedule('evidence-keys.py', 'fingerprint', argv)


def ci_evidence_report_seal(argv):
    _ci_evidence_schedule('evidence.py', 'seal', argv)


def ci_evidence_report_sign(argv):
    _ci_evidence_schedule('evidence.py', 'sign', argv)


def ci_evidence_report_verify(argv):
    _ci_evidence_schedule('evidence.py', 'verify', argv)


def ci_evidence_artifact_seal(argv):
    _ci_evidence_schedule('ci-artifact-evidence.py', 'seal', argv)


def ci_evidence_artifact_sign(argv):
    _ci_evidence_schedule('ci-artifact-evidence.py', 'sign', argv)


def ci_evidence_artifact_verify(argv):
    _ci_evidence_schedule('ci-artifact-evidence.py', 'verify', argv)


def ci_evidence_artifact_verify_zip(argv):
    _ci_evidence_schedule('ci-artifact-evidence.py', 'verify-zip', argv)


def _ci_evidence_completor(name, argv, analysis):
    options = {
        '--directory': 'Explicit owner-only key directory (outside source/evidence)',
        '--label': 'Keypair filename label (default assurance)',
        '--private-key': 'Local private Ed25519 PEM key (never commit)',
        '--public-key': 'Trusted public Ed25519 PEM key',
        '--require-signature': 'Fail if no trusted signed evidence is available',
    }
    if name == 'evidence_keys_generate':
        options = {k: v for k, v in options.items() if k in ('--directory', '--label')}
    elif name == 'evidence_keys_check':
        options = {k: v for k, v in options.items() if k in ('--private-key', '--public-key')}
    elif name == 'evidence_keys_fingerprint':
        options = {'--public-key': options['--public-key']}
    elif name.endswith('_seal'):
        options = {}
    elif name.endswith('_sign'):
        options.pop('--directory')
        options.pop('--label')
        options.pop('--require-signature')
    else:
        options = {k: v for k, v in options.items()
                   if k in ('--public-key', '--require-signature')}
    return _ci_complete(['ci', name], argv, analysis, options)


# Explicit function declarations are needed by workflow's Python plugin
# binding (and by the isolated workflow adapter regression harness).

def ci_evidence_keys_generate_completor(command, argv, analysis):
    return _ci_evidence_completor('evidence_keys_generate', argv, analysis)


def ci_evidence_keys_generate_help(command, argv):
    return (f'{command}: Evidence assurance workflow (evidence_keys_generate).\n'
            '  Pass tool options after --; source and signing keys are explicit.\n'
            '  Key generation must use --directory outside source and CI artifacts.\n'
            '  No key material or evidence is changed by --dry-run.\n')

def ci_evidence_keys_check_completor(command, argv, analysis):
    return _ci_evidence_completor('evidence_keys_check', argv, analysis)


def ci_evidence_keys_check_help(command, argv):
    return (f'{command}: Evidence assurance workflow (evidence_keys_check).\n'
            '  Pass tool options after --; source and signing keys are explicit.\n'
            '  Key generation must use --directory outside source and CI artifacts.\n'
            '  No key material or evidence is changed by --dry-run.\n')

def ci_evidence_keys_fingerprint_completor(command, argv, analysis):
    return _ci_evidence_completor('evidence_keys_fingerprint', argv, analysis)


def ci_evidence_keys_fingerprint_help(command, argv):
    return (f'{command}: Evidence assurance workflow (evidence_keys_fingerprint).\n'
            '  Pass tool options after --; source and signing keys are explicit.\n'
            '  Key generation must use --directory outside source and CI artifacts.\n'
            '  No key material or evidence is changed by --dry-run.\n')

def ci_evidence_report_seal_completor(command, argv, analysis):
    return _ci_evidence_completor('evidence_report_seal', argv, analysis)


def ci_evidence_report_seal_help(command, argv):
    return (f'{command}: Evidence assurance workflow (evidence_report_seal).\n'
            '  Pass tool options after --; source and signing keys are explicit.\n'
            '  Key generation must use --directory outside source and CI artifacts.\n'
            '  No key material or evidence is changed by --dry-run.\n')

def ci_evidence_report_sign_completor(command, argv, analysis):
    return _ci_evidence_completor('evidence_report_sign', argv, analysis)


def ci_evidence_report_sign_help(command, argv):
    return (f'{command}: Evidence assurance workflow (evidence_report_sign).\n'
            '  Pass tool options after --; source and signing keys are explicit.\n'
            '  Key generation must use --directory outside source and CI artifacts.\n'
            '  No key material or evidence is changed by --dry-run.\n')

def ci_evidence_report_verify_completor(command, argv, analysis):
    return _ci_evidence_completor('evidence_report_verify', argv, analysis)


def ci_evidence_report_verify_help(command, argv):
    return (f'{command}: Evidence assurance workflow (evidence_report_verify).\n'
            '  Pass tool options after --; source and signing keys are explicit.\n'
            '  Key generation must use --directory outside source and CI artifacts.\n'
            '  No key material or evidence is changed by --dry-run.\n')

def ci_evidence_artifact_seal_completor(command, argv, analysis):
    return _ci_evidence_completor('evidence_artifact_seal', argv, analysis)


def ci_evidence_artifact_seal_help(command, argv):
    return (f'{command}: Evidence assurance workflow (evidence_artifact_seal).\n'
            '  Pass tool options after --; source and signing keys are explicit.\n'
            '  Key generation must use --directory outside source and CI artifacts.\n'
            '  No key material or evidence is changed by --dry-run.\n')

def ci_evidence_artifact_sign_completor(command, argv, analysis):
    return _ci_evidence_completor('evidence_artifact_sign', argv, analysis)


def ci_evidence_artifact_sign_help(command, argv):
    return (f'{command}: Evidence assurance workflow (evidence_artifact_sign).\n'
            '  Pass tool options after --; source and signing keys are explicit.\n'
            '  Key generation must use --directory outside source and CI artifacts.\n'
            '  No key material or evidence is changed by --dry-run.\n')

def ci_evidence_artifact_verify_completor(command, argv, analysis):
    return _ci_evidence_completor('evidence_artifact_verify', argv, analysis)


def ci_evidence_artifact_verify_help(command, argv):
    return (f'{command}: Evidence assurance workflow (evidence_artifact_verify).\n'
            '  Pass tool options after --; source and signing keys are explicit.\n'
            '  Key generation must use --directory outside source and CI artifacts.\n'
            '  No key material or evidence is changed by --dry-run.\n')

def ci_evidence_artifact_verify_zip_completor(command, argv, analysis):
    return _ci_evidence_completor('evidence_artifact_verify_zip', argv, analysis)


def ci_evidence_artifact_verify_zip_help(command, argv):
    return (f'{command}: Evidence assurance workflow (evidence_artifact_verify_zip).\n'
            '  Pass tool options after --; source and signing keys are explicit.\n'
            '  Key generation must use --directory outside source and CI artifacts.\n'
            '  No key material or evidence is changed by --dry-run.\n')


# Three explicitly separated assurance operations. The Python orchestrator
# performs independent validation at each boundary; workflow only schedules
# one process and preserves its exit status. No key is opened at load time.
def _ci_assurance_schedule(operation, argv):
    arguments = list(argv or [])
    if not arguments or arguments[0].startswith('--'):
        raise ValueError(f'assurance_{operation} requires an explicit report directory')
    _ci_evidence_schedule('assurance-workflow.py', operation, arguments)


def ci_assurance_prepare(argv):
    _ci_assurance_schedule('prepare', argv)


def ci_assurance_sign(argv):
    _ci_assurance_schedule('sign', argv)


def ci_assurance_approve(argv):
    _ci_assurance_schedule('approve', argv)


def _ci_assurance_completor(name, argv, analysis):
    common = {
        '--catalog': 'Independent requirements catalog baseline',
        '--policy': 'Independent assurance policy baseline',
        '--require-satisfied': 'Require satisfied mandatory assurance policy',
    }
    if name == 'assurance_sign':
        common.update({'--private-key': 'Evidence-signing private key outside report',
                       '--public-key': 'Independently trusted evidence public key'})
    elif name == 'assurance_approve':
        common = {
            '--trusted-catalog': 'Independently trusted requirements catalog',
            '--trusted-policy': 'Independently trusted assurance policy',
            '--evidence-public-key': 'Trusted evidence-signing public key',
            '--approver-private-key': 'Separate reviewer private key',
            '--approver-public-key': 'Independently trusted reviewer public key',
            '--approver-id': 'Explicit reviewer identifier',
            '--scope': 'Exact statement of approval scope',
            '--confirm-approval': 'Explicit approval authorization (required)',
        }
    return _ci_complete(['ci', name], argv, analysis, common)


def ci_assurance_prepare_completor(command, argv, analysis):
    return _ci_assurance_completor('assurance_prepare', argv, analysis)


def ci_assurance_sign_completor(command, argv, analysis):
    return _ci_assurance_completor('assurance_sign', argv, analysis)


def ci_assurance_approve_completor(command, argv, analysis):
    return _ci_assurance_completor('assurance_approve', argv, analysis)


def ci_assurance_prepare_help(command, argv):
    return (f'{command}: Generate and verify trace and policy, seal and verify report.\n'
            '  Requires REPORT, --catalog PATH and --policy PATH after --.\n'
            '  Optional --require-satisfied; does not sign or approve evidence.\n'
            '  Existing or partially prepared report output is never overwritten.\n')


def ci_assurance_sign_help(command, argv):
    return (f'{command}: Validate and Ed25519-sign an already sealed report.\n'
            '  Requires REPORT, --catalog, --policy, --private-key and --public-key.\n'
            '  Does not approve a claim; requires external trusted baselines.\n')


def ci_assurance_approve_help(command, argv):
    return (f'{command}: Issue detached independent assurance approval.\n'
            '  Requires REPORT APPROVAL_DIR, trusted policy/catalog, separate keys,\n'
            '  --approver-id, --scope and explicit --confirm-approval after --.\n'
            '  Never invoked automatically by CI or by evidence signing.\n')
