#!/usr/bin/python3
"""Expose the native sweep operations through the automation configuration."""
import shlex


_sweep_options = {
    'plan': {},
    'run': {'--trusted': 'Authorize reviewed project configuration and execution',
            '--workspace': 'Trusted project working directory',
            '--output-directory': 'New retained sweep directory'},
    'validate': {'--require-pass': 'Also require every planned point to pass'},
}
_sweep_descriptions = {
    'plan': 'Expand a bounded JSON parameter sweep without loading project configuration.',
    'run': 'Inspect all points and execute trusted indexed verification runs in sequence.',
    'validate': 'Independently validate a retained sweep, including linked native evidence.',
}


def _sweep_schedule(operation, argv):
    command = 'python3 "$(git rev-parse --show-toplevel)/bin/vigilia-sweep" ' + operation
    if argv:
        command += ' ' + shlex.join(str(arg) for arg in argv)
    execute_command_array([command], {'propagate_exit_code': 1, 'quiet': 1, 'literal_dry_run': 1})


def _sweep_help(operation, command):
    positional = 'SWEEP_DIRECTORY' if operation == 'validate' else 'PLAN.json'
    return (f'{command}: {_sweep_descriptions[operation]}\n'
            f'  {positional} -- [options]\n'
            'Run from the source checkout; outputs are relative to the invocation directory.\n'
            + ''.join(f'  {key}: {value}\n' for key, value in _sweep_options[operation].items()))


def _sweep_complete(operation, argv, analysis):
    return _completor_generic_expander({
        'analysis': analysis, 'complete_arguments_array': argv,
        'operation_path': ['test', 'parameter_sweep_' + operation],
        'option_descriptions': _sweep_options[operation], 'positional_arguments': [],
    })


def test_parameter_sweep_plan(argv):
    _sweep_schedule('plan', argv)


def test_parameter_sweep_plan_help(command, argv):
    return _sweep_help('plan', command)


def test_parameter_sweep_plan_completor(command, argv, analysis):
    return _sweep_complete('plan', argv, analysis)


def test_parameter_sweep_run(argv):
    _sweep_schedule('run', argv)


def test_parameter_sweep_run_help(command, argv):
    return _sweep_help('run', command)


def test_parameter_sweep_run_completor(command, argv, analysis):
    return _sweep_complete('run', argv, analysis)


def test_parameter_sweep_validate(argv):
    _sweep_schedule('validate', argv)


def test_parameter_sweep_validate_help(command, argv):
    return _sweep_help('validate', command)


def test_parameter_sweep_validate_completor(command, argv, analysis):
    return _sweep_complete('validate', argv, analysis)
