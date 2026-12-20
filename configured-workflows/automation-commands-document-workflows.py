#!/usr/bin/python3
"""Schedule document operations without parsing or executing at load time."""
import shlex


def _document_workflow_schedule(operation, argv):
    program = '"$(git rev-parse --show-toplevel)/configured-workflows/document-workflows.py"'
    command = 'python3 ' + program + ' ' + operation
    if argv:
        command += ' ' + ' '.join(shlex.quote(str(arg)) for arg in argv)
    execute_command_array([command], {'propagate_exit_code': 1, 'quiet': 1})


def documentation_workflow_list(argv):
    _document_workflow_schedule('list', argv)


def documentation_workflow_tags(argv):
    _document_workflow_schedule('tags', argv)


def documentation_workflow_extract(argv):
    _document_workflow_schedule('extract', argv)


def documentation_workflow_validate(argv):
    _document_workflow_schedule('validate', argv)


def documentation_workflow_execute(argv):
    _document_workflow_schedule('execute', argv)


def _document_workflow_help(command, description, extra=''):
    return (f'{command}: {description}\n'
            '  DOCUMENT.md -- [--tags TAG[,TAG]] [--id ID] (repeatable)\n'
            '  Tags use AND selection; IDs use OR selection. Document order is preserved.\n'
            + extra)


def documentation_workflow_list_help(command, argv):
    return _document_workflow_help(command, 'List marked workflows and source locations.',
                                   '  --format text|json\n')


def documentation_workflow_tags_help(command, argv):
    return _document_workflow_help(command, 'Enumerate tags on selected workflows.',
                                   '  --format text|json\n')


def documentation_workflow_extract_help(command, argv):
    return _document_workflow_help(command, 'Extract selected Bash bodies to stdout.')


def documentation_workflow_validate_help(command, argv):
    return _document_workflow_help(command, 'Validate markers and Bash syntax without execution.')


def documentation_workflow_execute_help(command, argv):
    return _document_workflow_help(command, 'Execute trusted marked workflows in one Bash process.',
                                   '  --trusted (required), --cwd DIRECTORY (optional).\n'
                                   '  Temporary HOME and workspace by default; not a security sandbox.\n')


def _document_workflow_complete(operation, argv, analysis):
    options = {'--tags': 'Require tags (comma-separated or repeated)',
               '--id': 'Select workflow ID (repeatable)'}
    if operation in ('list', 'tags'):
        options['--format'] = 'text or json'
    if operation == 'execute':
        options.update({'--trusted': 'Authorize execution of reviewed code',
                        '--cwd': 'Existing working directory'})
    return _completor_generic_expander({
        'analysis': analysis,
        'complete_arguments_array': argv,
        'operation_path': ['documentation', 'workflow_' + operation],
        'option_descriptions': options,
        'positional_arguments': [],
    })


def documentation_workflow_list_completor(command, argv, analysis):
    return _document_workflow_complete('list', argv, analysis)


def documentation_workflow_tags_completor(command, argv, analysis):
    return _document_workflow_complete('tags', argv, analysis)


def documentation_workflow_extract_completor(command, argv, analysis):
    return _document_workflow_complete('extract', argv, analysis)


def documentation_workflow_validate_completor(command, argv, analysis):
    return _document_workflow_complete('validate', argv, analysis)


def documentation_workflow_execute_completor(command, argv, analysis):
    return _document_workflow_complete('execute', argv, analysis)
