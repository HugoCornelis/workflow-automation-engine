#!/usr/bin/python3
"""Native documentation target operations for the processing tutorials."""
import shlex


_tutorial_topics = {
    'cpu_scheduling': ('CPU scheduling verification', 'Synthetic gap logs, timeline normalization, '
                       'quantization versus tolerance, failure detection and timeline figures.'),
    'signal_processing': ('Signal-processing verification', 'Waveform, FFT spectrum, statistics, '
                          'histogram, residuals and an interactive specification/evidence dossier.'),
    'statistical_verification': ('Statistical verification', 'Metadata filtering, quantization, '
                                 'latency statistics, binning, residuals and interactive tables.'),
}
_tutorial_options = {
    '--trusted': 'Authorize reviewed tutorial code; required for execution',
    '--workspace': 'New or empty workspace; default: retained directory under HOME',
    '--through': 'inspect, reference, verification or publication (default); always start at inspect',
    '--show': 'Open the final publication; requires the publication stage',
}


def _tutorial_schedule(name, argv):
    command = ('python3 "$(git rev-parse --show-toplevel)/configured-workflows/'
               'tutorial-workflows.py" ' + name)
    if argv:
        command += ' ' + shlex.join(str(arg) for arg in argv)
    execute_command_array([command], {'propagate_exit_code': 1, 'quiet': 1, 'literal_dry_run': 1})


def _tutorial_help(name, command):
    title, topics = _tutorial_topics[name]
    return (f'{command}: {title}\n{topics}\n'
            'Run from the source checkout. Review docs/tutorials/ before execution.\n'
            'The verification stage intentionally detects a defect before recovery; '
            'the tutorial succeeds only if all expectations are verified.\n'
            'Arguments after --; every invocation uses a fresh workspace, not a resume.\n'
            + ''.join(f'  {key}: {value}\n' for key, value in _tutorial_options.items())
            + f'Example: automation-workflow documentation tutorial_{name} -- --trusted --show\n')


def _tutorial_complete(name, argv, analysis):
    return _completor_generic_expander({
        'analysis': analysis, 'complete_arguments_array': argv,
        'operation_path': ['documentation', 'tutorial_' + name],
        'option_descriptions': _tutorial_options, 'positional_arguments': [],
    })


def documentation_tutorial_cpu_scheduling(argv):
    _tutorial_schedule('cpu_scheduling', argv)


def documentation_tutorial_cpu_scheduling_help(command, argv):
    return _tutorial_help('cpu_scheduling', command)


def documentation_tutorial_cpu_scheduling_completor(command, argv, analysis):
    return _tutorial_complete('cpu_scheduling', argv, analysis)


def documentation_tutorial_signal_processing(argv):
    _tutorial_schedule('signal_processing', argv)


def documentation_tutorial_signal_processing_help(command, argv):
    return _tutorial_help('signal_processing', command)


def documentation_tutorial_signal_processing_completor(command, argv, analysis):
    return _tutorial_complete('signal_processing', argv, analysis)


def documentation_tutorial_statistical_verification(argv):
    _tutorial_schedule('statistical_verification', argv)


def documentation_tutorial_statistical_verification_help(command, argv):
    return _tutorial_help('statistical_verification', command)


def documentation_tutorial_statistical_verification_completor(command, argv, analysis):
    return _tutorial_complete('statistical_verification', argv, analysis)
