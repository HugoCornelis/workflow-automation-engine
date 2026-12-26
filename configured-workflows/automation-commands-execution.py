#!/usr/bin/python3
"""Expose the local approved execution request lifecycle through automation-workflow."""
import shlex


_execution_pin = 'Independently retained SHA-256 approval digest'
_execution_workspace = 'Reviewed dedicated project directory'
_execution_options = {
    'approve': {'--trusted': 'Acknowledge reviewed project and catalog',
                '--workspace': _execution_workspace, '--output': 'New approval JSON outside workspace'},
    'list': {'--approval-sha256': _execution_pin},
    'prepare': {'--approval-sha256': _execution_pin, '--point': 'Exact approved point ID',
                '--workspace': _execution_workspace},
    'request': {'--trusted': 'Explicitly authorize local execution',
                '--approval-sha256': _execution_pin, '--point': 'Exact approved point ID',
                '--workspace': _execution_workspace, '--output-directory': 'New request evidence directory'},
    'submit': {'--trusted': 'Explicitly authorize this reviewed local proposal',
               '--approval-sha256': _execution_pin, '--proposal': 'Canonical reviewed proposal JSON',
               '--proposal-sha256': 'Independently retained proposal digest', '--workspace': _execution_workspace,
               '--output-directory': 'New request evidence directory'},
    'validate': {'--proposal-sha256': 'Also match the independently retained proposal pin', '--approval-sha256': 'Also match the independently retained operator pin',
                 '--require-pass': 'Also require a verified passing point'},
}
_execution_descriptions = {
    'approve': 'Inventory a reviewed sweep catalog and dedicated project without executing it.',
    'list': 'List the exact approved point IDs without execution.',
    'prepare': 'Recheck the approval and workspace; emit an unauthorized proposal for one exact point. No project loading or execution.',
    'request': 'Execute one approved point locally in a fresh private workspace copy.',
    'submit': 'Authorize and execute one independently pinned reviewed proposal in a fresh private workspace copy.',
    'validate': 'Independently validate a retained request and its linked native sweep.',
}
_execution_positionals = {
    'approve': 'PLAN.json', 'list': 'APPROVAL.json', 'prepare': 'APPROVAL.json',
    'request': 'APPROVAL.json', 'submit': 'APPROVAL.json', 'validate': 'REQUEST_DIRECTORY',
}


def _execution_schedule(operation, argv):
    command = 'python3 "$(git rev-parse --show-toplevel)/bin/vigilia-execute" ' + operation
    if argv:
        command += ' ' + shlex.join(str(arg) for arg in argv)
    execute_command_array([command], {'propagate_exit_code': 1, 'quiet': 1, 'literal_dry_run': 1})


def _execution_help(operation, command):
    return (f'{command}: {_execution_descriptions[operation]}\n'
            f'  {_execution_positionals[operation]} -- [options]\n'
            'Run from the source checkout. This is a local trusted operator interface, not a sandbox.\n'
            + ''.join(f'  {key}: {value}\n' for key, value in _execution_options[operation].items()))


def _execution_complete(operation, argv, analysis):
    return _completor_generic_expander({
        'analysis': analysis, 'complete_arguments_array': argv,
        'operation_path': ['test', 'execution_' + operation],
        'option_descriptions': _execution_options[operation], 'positional_arguments': [],
    })


def test_execution_approve(argv):
    _execution_schedule('approve', argv)


def test_execution_approve_help(command, argv):
    return _execution_help('approve', command)


def test_execution_approve_completor(command, argv, analysis):
    return _execution_complete('approve', argv, analysis)


def test_execution_list(argv):
    _execution_schedule('list', argv)


def test_execution_list_help(command, argv):
    return _execution_help('list', command)


def test_execution_list_completor(command, argv, analysis):
    return _execution_complete('list', argv, analysis)


def test_execution_prepare(argv):
    _execution_schedule('prepare', argv)


def test_execution_prepare_help(command, argv):
    return _execution_help('prepare', command)


def test_execution_prepare_completor(command, argv, analysis):
    return _execution_complete('prepare', argv, analysis)


def test_execution_request(argv):
    _execution_schedule('request', argv)


def test_execution_request_help(command, argv):
    return _execution_help('request', command)


def test_execution_request_completor(command, argv, analysis):
    return _execution_complete('request', argv, analysis)


def test_execution_submit(argv):
    _execution_schedule('submit', argv)


def test_execution_submit_help(command, argv):
    return _execution_help('submit', command)


def test_execution_submit_completor(command, argv, analysis):
    return _execution_complete('submit', argv, analysis)


def test_execution_validate(argv):
    _execution_schedule('validate', argv)


def test_execution_validate_help(command, argv):
    return _execution_help('validate', command)


def test_execution_validate_completor(command, argv, analysis):
    return _execution_complete('validate', argv, analysis)
