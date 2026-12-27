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


def _documentation_check(operation, argv):
    program = '"$(git rev-parse --show-toplevel)/ci/check-documentation.py"'
    command = 'python3 ' + program + ' ' + operation
    if argv:
        command += ' ' + ' '.join(shlex.quote(str(arg)) for arg in argv)
    execute_command_array([command], {'propagate_exit_code': 1, 'quiet': 1, 'literal_dry_run': 1})


def documentation_validate(argv):
    _documentation_check('validate', argv)


def documentation_check_links(argv):
    _documentation_check('links', argv)


def documentation_check_manuals(argv):
    _documentation_check('manuals', argv)


def documentation_validate_help(command, argv):
    return (f'{command}: Check local documentation links, distribution entries, '
            'marked Bash syntax and builtin help synchronization without execution.\n'
            '  --source-only: Skip PDF extraction; default checks the PDF (Poppler).\n'
            '  --root: Check another extracted source root.\n')


def documentation_check_links_help(command, argv):
    return (f'{command}: Check local inline Markdown links, ordinary heading anchors '
            'and reachability from README; no external URLs are fetched.\n'
            '  --root: Check another extracted source root.\n')


def documentation_check_manuals_help(command, argv):
    return (f'{command}: Compare the builtin RST with current source help and check '
            'the PDF help inventory and content pin (Poppler).\n'
            '  --source-only: Check RST only.\n'
            '  --root: Check another extracted source root.\n')


def _documentation_check_complete(operation, argv, analysis):
    options = {'--root': 'Source root'}
    if operation != 'check_links':
        options['--source-only'] = 'Check RST without PDF extraction'
    return _completor_generic_expander({
        'analysis': analysis, 'complete_arguments_array': argv,
        'operation_path': ['documentation', operation],
        'option_descriptions': options, 'positional_arguments': [],
    })


def documentation_validate_completor(command, argv, analysis):
    return _documentation_check_complete('validate', argv, analysis)


def documentation_check_links_completor(command, argv, analysis):
    return _documentation_check_complete('check_links', argv, analysis)


def documentation_check_manuals_completor(command, argv, analysis):
    return _documentation_check_complete('check_manuals', argv, analysis)
