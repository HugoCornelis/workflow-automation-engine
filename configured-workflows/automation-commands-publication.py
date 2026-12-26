#!/usr/bin/python3
"""Native documentation target operations for publication orchestration."""
import shlex


_publication_operations = {
    'selection': 'Inspect selected processing cases and write a selection manifest.',
    'specifications': 'Render an HTML specification manual without running tests.',
    'reference': 'Publish existing reference derivations.',
    'verification': 'Publish existing native verification evidence.',
    'combined': 'Publish existing reference and verification artifacts together.',
    'dossier': 'Publish a specification manual and retained processing artifacts with shared navigation.',
    'sweep': 'Publish independently validated retained parameter sweep results; no application execution.',
    'validate': 'Validate a portable publication inventory and local links.',
    'package': 'Validate and package a portable publication as a new ZIP archive.',
    'show': 'Open an existing publication index in the browser.',
}


def _publication_schedule(operation, argv):
    command = ('python3 "$(git rev-parse --show-toplevel)/configured-workflows/'
               'publication-workflows.py" ' + operation)
    if argv:
        command += ' ' + shlex.join(str(arg) for arg in argv)
    execute_command_array([command], {'propagate_exit_code': 1, 'quiet': 1, 'literal_dry_run': 1})


def _publication_options(operation):
    options = {'--workspace': 'Trusted project working directory; default current directory',
               '--output-directory': 'New output directory (show/validate/package: existing directory)'}
    if operation in ('show', 'validate', 'package'):
        if operation == 'package':
            options['--archive'] = 'New ZIP archive outside the publication'
        return options
    if operation == 'sweep':
        options.update({'--sweep': 'Existing finalized sweep evidence directory (required)',
                        '--interactive': 'Filter exact retained typed values and outcomes',
                        '--media-assets': 'Include retained media assets for local playback'})
        return options
    options.update({'--config-filename': 'Trusted Vigilia configuration for inspection',
                    '--module': 'Exact module path (repeatable)', '--tags': 'Tag filter (repeatable)',
                    '--tag-query': 'Boolean tag expression', '--regex-selector': 'Regular expression',
                    '--select-context-path': 'Context path selector'})
    if operation in ('specifications', 'dossier'):
        options.update({'--concise': 'manual or extended', '--content-line-limit': '0 for complete content'})
    if operation in ('reference', 'combined', 'dossier'):
        options['--reference-base'] = 'Existing reference derivation base' if operation == 'dossier' else 'Existing reference derivation base (required)'
    if operation in ('verification', 'combined', 'dossier'):
        options['--report'] = 'Existing native report' if operation == 'dossier' else 'Existing native report (required)'
    if operation in ('reference', 'verification', 'combined'):
        options.update({'--selection': 'Existing processing-selection.json',
                        '--case': 'Exact case identity (repeatable)'})
    if operation in ('reference', 'verification', 'combined', 'dossier'):
        options.update({'--require-snapshots': 'Refuse digest-only external input records',
                        '--media-assets': 'Copy supported media assets for local playback',
                        '--interactive': 'Enable read-only browser presentation controls',
                        '--presentation': 'JSON presentation profile (requires --interactive)'})
    return options


def _publication_help(operation, command):
    return (f'{command}: {_publication_operations[operation]}\n'
            'Arguments after --; run from the source checkout.\n'
            + ''.join(f'  {key}: {value}\n' for key, value in _publication_options(operation).items()))


def _publication_complete(operation, argv, analysis):
    return _completor_generic_expander({
        'analysis': analysis, 'complete_arguments_array': argv,
        'operation_path': ['documentation', 'publication_' + operation],
        'option_descriptions': _publication_options(operation), 'positional_arguments': [],
    })


def documentation_publication_selection(argv):
    _publication_schedule('selection', argv)


def documentation_publication_selection_help(command, argv):
    return _publication_help('selection', command)


def documentation_publication_selection_completor(command, argv, analysis):
    return _publication_complete('selection', argv, analysis)


def documentation_publication_specifications(argv):
    _publication_schedule('specifications', argv)


def documentation_publication_specifications_help(command, argv):
    return _publication_help('specifications', command)


def documentation_publication_specifications_completor(command, argv, analysis):
    return _publication_complete('specifications', argv, analysis)


def documentation_publication_reference(argv):
    _publication_schedule('reference', argv)


def documentation_publication_reference_help(command, argv):
    return _publication_help('reference', command)


def documentation_publication_reference_completor(command, argv, analysis):
    return _publication_complete('reference', argv, analysis)


def documentation_publication_verification(argv):
    _publication_schedule('verification', argv)


def documentation_publication_verification_help(command, argv):
    return _publication_help('verification', command)


def documentation_publication_verification_completor(command, argv, analysis):
    return _publication_complete('verification', argv, analysis)


def documentation_publication_combined(argv):
    _publication_schedule('combined', argv)


def documentation_publication_combined_help(command, argv):
    return _publication_help('combined', command)


def documentation_publication_combined_completor(command, argv, analysis):
    return _publication_complete('combined', argv, analysis)


def documentation_publication_show(argv):
    _publication_schedule('show', argv)


def documentation_publication_show_help(command, argv):
    return _publication_help('show', command)


def documentation_publication_show_completor(command, argv, analysis):
    return _publication_complete('show', argv, analysis)


def documentation_publication_dossier(argv):
    _publication_schedule('dossier', argv)


def documentation_publication_dossier_help(command, argv):
    return _publication_help('dossier', command)


def documentation_publication_dossier_completor(command, argv, analysis):
    return _publication_complete('dossier', argv, analysis)


def documentation_publication_validate(argv):
    _publication_schedule('validate', argv)


def documentation_publication_validate_help(command, argv):
    return _publication_help('validate', command)


def documentation_publication_validate_completor(command, argv, analysis):
    return _publication_complete('validate', argv, analysis)


def documentation_publication_package(argv):
    _publication_schedule('package', argv)


def documentation_publication_package_help(command, argv):
    return _publication_help('package', command)


def documentation_publication_package_completor(command, argv, analysis):
    return _publication_complete('package', argv, analysis)



def documentation_publication_sweep(argv):
    _publication_schedule('sweep', argv)


def documentation_publication_sweep_help(command, argv):
    return _publication_help('sweep', command)


def documentation_publication_sweep_completor(command, argv, analysis):
    return _publication_complete('sweep', argv, analysis)
