#!/usr/bin/python3
"""Discoverable, manual-ready demonstration workflows."""
import shlex


_demo_topics = {
    'integrated_engineering': (
        'Executable process and product knowledge',
        'Build a small C greeting program through a Python workflow; define its '
        'independent product specification, detect a deliberate regression, '
        'recover and validate the native verification evidence. This demo needs '
        'a C compiler and installed report tools. Inspect the retained build '
        'configuration, specification and three separate reports. See '
        'docs/tutorials/integrated-engineering-example.md.'),
    'cpu_scheduling': (
        'CPU scheduling verification and timeline publication',
        'Normalize deterministic synthetic scheduler gap logs, distinguish '
        'time quantization from comparison tolerance, detect an injected defect, '
        'recover and inspect the expected and observed timeline figures. '
        'No real-time kernel or hardware trace is required. See '
        'docs/tutorials/cpu-scheduling-verification.md.'),
    'signal_processing': (
        'Signal characterization and specification/evidence dossier',
        'Inspect typed application and processing parameters. Follow an eight-sample '
        'signal through quantization, a Fourier spectrum, statistical and histogram '
        'derivations, comparison and residual diagnostics. Discover how the same '
        'specification can produce a manual and interactive evidence dossier, '
        'including a deliberately failed run and recovery. See '
        'docs/tutorials/signal-processing-verification.md.'),
    'statistical_verification': (
        'Statistical verification and interactive results',
        'Filter volatile metadata, characterize latency observations with statistics '
        'and histograms, distinguish numerical mismatches from execution errors '
        'and inspect read-only interactive tables. See '
        'docs/tutorials/statistical-verification.md.'),
    'signal_sweep': (
        'Independent parameter sweeps and interactive comparative publications',
        '''Prepare independently derived, parameter-indexed reference artifacts for
two named configurations. Execute and validate distinct native reports for a
passing sweep and a deliberately faulty sweep. Publish and package both
without modifying the evidence. The fault sweep must fail the quality gate,
not the demo. Explore the resulting publications as follows:

1. Open the passing sweep and inspect the two original passing outcomes and
   their distinct native run and parameter-set identities.
2. Select recorded amplitude 1 and four histogram bins. Follow Processing
   evidence and inspect waveform, spectrum, statistics, consumed benchmarks
   and comparison verdicts.
3. Return to the overview and select amplitude 1 and eight bins. No such
   retained point exists. The page shows no result rather than running the
   application, interpolating, or borrowing another point's verdict.
4. Reset the filters and select half amplitude (0.5) and eight bins. Compare
   its independent details with the unit-amplitude point.
5. Open the fault publication. Both points have verified mismatches.
   Filtering does not alter source totals, verdicts or the quality gate.

Reset the filters and choose Explore outcome matrix. Select application.amplitude
and processing.histogram-bins as the axes: two cells contain recorded
points and two have no accepted point. Search, exact facets with counts,
inclusive numeric ranges, sorting and pagination restrict the retained view.
Filtered-out points and mixed outcomes remain distinct from absent
coordinates. No new application execution takes place.

See docs/demos/signal-parameter-sweep.md for the executable procedure.
The two completed publications and ZIP archives are retained in the
workspace. With --show, only the passing publication opens automatically;
the command prints paths to both.'''),
    'retained_collection': (
        'Independent verification experiments in a retained collection',
        '''Prepare a passing sweep, a deliberately faulty sweep and a separate
approved half-amplitude request. Declare their paths in a catalog, retain
a canonical reconciled index and query exact typed values. The portable
collection overview links to independently published source details.

1. Inspect each source's original counts, manifest digest and request pin.
2. Filter by source and outcome; follow the matching native detail links.
3. Compare the half-amplitude points: the same parameter-set identity,
   but different native run IDs and independently recorded verdicts.
4. Inspect the JSON query results and validated ZIP package. The pinned
   query snapshot supports repeated exact point searches and pagination
   without rereading native evidence. It describes preparation-time metadata,
   not a new verification or live integrity check.
5. Inspect the on-demand fault-half detail receipt and its reuse receipt.
   The same publication is reused only with an independent manifest pin,
   after revalidating its selected source. Other sources are not checked.
6. Open waveform-comparison and spectrum-comparison. Overlay the three
   half-amplitude runs using consumed expected and observed input values.
   Inspect descriptive residuals and toggle individual series. The
   waveform uses row ordinals; the spectrum uses exact frequency coordinates.
   Neither view computes a new verification verdict.
7. Start the optional local explorer using documentation collection_serve
   with the demo's query snapshot and independently retained index and
   snapshot pins. Open the printed private loopback URL. Filter exact
   typed parameters, open a retained point, and compare selected rows
   using explicit checkpoint and coordinate fields. Stop with Ctrl-C.
   In its default mode the service has no application execution endpoint.
8. Optionally restart with the approved demo catalog, independent approval
   pin and reviewed workspace. Choose an exact point, review the one-point
   proposal and optionally download its JSON and retain the digest.
   Preparation never authorizes or executes an application. See the
   optional approved experiment preparation in the demonstration document.
9. For trusted local execution only, restart with --execution-trusted,
   a new separate --execution-output-directory and an optional bounded
   --max-executions limit. Review one exact point, explicitly confirm
   execution, then inspect the independent request ID, proposal digest,
   native outcome and evidence path. A new review is required for another
   admission. The five historical observations are unchanged. This
   is not a sandbox; review the local project and environment first.
10. The demo also submits a fresh reviewed half-amplitude proposal, validates
    its request and creates a separate six-observation epoch. Open
    epoch-publication and epoch-comparison to compare four half-amplitude
    observations. Retain the epoch receipt digest; the parent index and
    snapshot remain unchanged. In a trusted browser session, optionally
    provision --epoch-output-directory, select validated retained requests
    on Execution requests, and create an epoch. Use its printed command
    to start a fresh read-only explorer of the new and historical points.

The overview never combines independent assertions into a new native report
or starts an application. Only explicitly included sources have overview detail
links; a separate on-demand cache can materialize one selected completed point. See docs/demos/retained-collection.md.'''),
    'approved_execution': (
        'Approved fresh execution of a reviewed parameter configuration',
        'Prepare the independent signal references, fingerprint the reviewed project '
        'and catalog, select an exact approved point, request a fresh verification '
        'in a private copy, retain and validate its linked request evidence, '
        'then publish the nested sweep. Compare the approval digest before and '
        'afterwards. The digest is not a signature or user authentication, and '
        'the private copy is not an OS sandbox. The existing read-only HTML '
        'cannot execute code. See docs/demos/signal-parameter-sweep.md.'),
}

_demo_tutorials = ('cpu_scheduling', 'signal_processing', 'statistical_verification')


def _demo_options(name):
    options = {
        '--trusted': 'Required. Authorize the reviewed local code; not a sandbox.',
        '--workspace': 'New or empty workspace with existing parent; default: fresh directory under HOME.',
    }
    if name != 'integrated_engineering':
        options['--show'] = 'Open the main validated publication after successful completion.'
    if name in _demo_tutorials:
        options['--through'] = 'inspect, reference, verification or publication (default); always start at inspection.'
    if name == 'approved_execution':
        options['--point'] = 'Choose the exact reviewed point: unit (default) or half.'
    return options


def _demo_schedule(name, argv):
    command = 'python3 "$(git rev-parse --show-toplevel)/configured-workflows/demo-workflows.py" ' + name
    if argv:
        command += ' ' + shlex.join(str(arg) for arg in argv)
    execute_command_array([command], {'propagate_exit_code': 1, 'quiet': 1, 'literal_dry_run': 1})


def _demo_help(name, command):
    title, explanation = _demo_topics[name]
    return (f'{title}\n\n{explanation}\n\n'
            'Run from the source checkout. Every invocation uses a fresh retained '
            'workspace. Review the procedure before authorizing it.\n\n'
            'Synopsis (use --dry-run before the separator to preview without execution):\n\n'
            '.. code-block:: bash\n\n'
            f'    automation-workflow demo {name} -- --trusted\n\n'
            'Options after the separator:\n\n'
            + '\n'.join(f'* ``{key}``: {value}' for key, value in _demo_options(name).items()) + '\n')


def _demo_complete(name, argv, analysis):
    return _completor_generic_expander({
        'analysis': analysis, 'complete_arguments_array': argv,
        'operation_path': ['demo', name],
        'option_descriptions': _demo_options(name), 'positional_arguments': [],
    })


def demo_integrated_engineering(argv):
    _demo_schedule('integrated_engineering', argv)


def demo_integrated_engineering_help(command, argv):
    return _demo_help('integrated_engineering', command)


def demo_integrated_engineering_completor(command, argv, analysis):
    return _demo_complete('integrated_engineering', argv, analysis)


def demo_cpu_scheduling(argv):
    _demo_schedule('cpu_scheduling', argv)


def demo_cpu_scheduling_help(command, argv):
    return _demo_help('cpu_scheduling', command)


def demo_cpu_scheduling_completor(command, argv, analysis):
    return _demo_complete('cpu_scheduling', argv, analysis)


def demo_signal_processing(argv):
    _demo_schedule('signal_processing', argv)


def demo_signal_processing_help(command, argv):
    return _demo_help('signal_processing', command)


def demo_signal_processing_completor(command, argv, analysis):
    return _demo_complete('signal_processing', argv, analysis)


def demo_statistical_verification(argv):
    _demo_schedule('statistical_verification', argv)


def demo_statistical_verification_help(command, argv):
    return _demo_help('statistical_verification', command)


def demo_statistical_verification_completor(command, argv, analysis):
    return _demo_complete('statistical_verification', argv, analysis)


def demo_signal_sweep(argv):
    _demo_schedule('signal_sweep', argv)


def demo_signal_sweep_help(command, argv):
    return _demo_help('signal_sweep', command)


def demo_signal_sweep_completor(command, argv, analysis):
    return _demo_complete('signal_sweep', argv, analysis)


def demo_approved_execution(argv):
    _demo_schedule('approved_execution', argv)


def demo_approved_execution_help(command, argv):
    return _demo_help('approved_execution', command)


def demo_approved_execution_completor(command, argv, analysis):
    return _demo_complete('approved_execution', argv, analysis)


def demo_retained_collection(argv):
    _demo_schedule('retained_collection', argv)


def demo_retained_collection_help(command, argv):
    return _demo_help('retained_collection', command)


def demo_retained_collection_completor(command, argv, analysis):
    return _demo_complete('retained_collection', argv, analysis)
