#!/usr/bin/python3
"""Read-only retained experiment collection operations."""
import shlex


_collection_root = 'Root of the relative retained source paths (required)'
_collection_output = 'New directory outside all retained evidence, indexes and publications'
_collection_options = {
    'build': {'--source-root': _collection_root, '--output-directory': _collection_output},
    'validate': {'--source-root': _collection_root},
    'extend': {'--source-root': _collection_root, '--output-directory': _collection_output,
               '--index-sha256': 'Independently retained parent index SHA-256 pin',
               '--request': 'ID PATH APPROVAL_PIN PROPOSAL_PIN MANIFEST_PIN; source-root-relative request path; repeat'},
    'validate_epoch': {'--source-root': _collection_root,
                       '--receipt-sha256': 'Independently retained epoch receipt SHA-256 pin'},
    'query': {'--source-root': _collection_root, '--source': 'Exact source ID',
              '--outcome': 'Exact recorded verification outcome',
              '--parameter': 'NAME TYPE ARGUMENT UNIT; exact typed value, repeat for AND; empty unit if absent',
              '--search': 'Case-insensitive point record search', '--offset': 'Nonnegative offset',
              '--limit': 'Maximum rows 1..256 (default 50)'},
    'prepare_query': {'--source-root': _collection_root, '--output-directory': _collection_output},
    'query_index': {'--snapshot-sha256': 'Independently retained query snapshot SHA-256 pin (required)',
                    '--source': 'Exact source ID', '--point': 'Exact point ID (requires --source)',
                    '--run-id': 'Exact native run ID', '--parameter-set-id': 'Exact effective parameter-set identity',
                    '--outcome': 'Exact recorded verification outcome',
                    '--parameter': 'NAME TYPE ARGUMENT UNIT; exact typed value, repeat for AND; empty unit if absent',
                    '--search': 'Case-insensitive point record search', '--offset': 'Nonnegative offset',
                    '--limit': 'Maximum rows 1..256 (default 50)'},
    'detail': {'--source-root': _collection_root,
               '--index-sha256': 'Independently retained collection index SHA-256 pin (required)',
               '--source': 'Exact source ID (required)', '--point': 'Exact completed retained point ID (required)',
               '--cache-directory': 'Existing dedicated cache root outside retained evidence, snapshots and publications',
               '--publication-sha256': 'Independently retained publication manifest SHA-256 pin (required for reuse)',
               '--interactive': 'Browser-local retained preview controls',
               '--media-assets': 'Include retained raster, video and audio assets'},
    'serve': {'--source-root': _collection_root, '--output-directory': _collection_output,
              '--index-sha256': 'Independently retained collection index SHA-256 pin (required)',
              '--query-snapshot': 'Prepared SQLite query snapshot directory (required)',
              '--snapshot-sha256': 'Independently retained snapshot SHA-256 pin (required)',
              '--port': 'IPv4 loopback port (0 selects a free port; default 0)',
              '--max-publications': 'Maximum retained session publications (1..64; default 16)',
              '--execution-approval': 'Optional reviewed approval JSON',
              '--execution-approval-sha256': 'Independently retained approval SHA-256 pin',
              '--execution-workspace': 'Reviewed dedicated project directory; all three preparation options required together',
              '--execution-trusted': 'Explicitly enable browser authorization of reviewed local code, not a sandbox',
              '--execution-output-directory': 'New separate request evidence directory, required with --execution-trusted',
              '--max-executions': 'Maximum one-shot execution admissions (1..8; default 1 when enabled)',
              '--epoch-output-directory': 'Optional new epoch destination; session request output must be within source root'},
    'compare': {'--source-root': _collection_root, '--output-directory': _collection_output,
                '--point': 'SOURCE POINT; repeat for 2..8 distinct exact retained points',
                '--checkpoint': 'Exact completed comparison checkpoint name',
                '--domain': 'Exact recorded subject domain',
                '--y-column': 'Numerical value column',
                '--x-column': 'Strictly increasing numerical coordinate column',
                '--row-index': 'Explicit zero-based row ordinal alignment instead of a coordinate column',
                '--match-column': 'Additional exact aligned numerical column (repeat)',
                '--vary-parameter': 'Allow argument variation for this typed parameter (repeat)',
                '--x-unit': 'Analyst coordinate unit label (not dimensional validation)',
                '--y-unit': 'Analyst value unit label (not dimensional validation)',
                '--interactive': 'Browser-local series visibility and reset'},
    'publish': {'--source-root': _collection_root, '--output-directory': _collection_output,
                '--include-source': 'Include an exact source ID with its existing sweep detail pages (repeat, max 8)',
                '--interactive': 'Browser-local search, filters and pagination',
                '--media-assets': 'Include retained media of selected sources'},
}
_collection_descriptions = {
    'build': 'Validate explicitly declared sweeps and approved requests and create a new canonical collection index.',
    'validate': 'Reconcile the entire index against independently validated original evidence and approval pins.',
    'extend': 'Reconcile the pinned parent and independently pinned proposal-bound requests; create a separate collection epoch, query snapshot and ancestry receipt. No execution or modification of earlier evidence.',
    'validate_epoch': 'Reconcile the independently pinned epoch receipt, reconstructed parent prefix, new index, original evidence and query snapshot.',
    'query': 'Read a bounded selection of exact retained point records; no application execution.',
    'prepare_query': 'Reconcile the collection against original evidence and materialize a new pinned SQLite metadata snapshot. Retain the printed JSON pin independently.',
    'query_index': 'Read a bounded page of pinned metadata without reading source evidence. Results describe the reconciled snapshot at preparation time, NOT live validation or execution authorization.',
    'detail': 'Reconcile only the selected source against a pinned collection and create one retained point publication. Revalidate cached packages against their independently retained manifest pins; retain the emitted JSON receipt.',
    'serve': 'Start a loopback explorer of pinned metadata and retained publications. Read-only by default; optional approved proposal preparation. Only explicit trusted execution provisioning enables one-shot browser confirmation and execution. Open the private session URL printed by the command; stop with Ctrl-C. Optionally create a separate collection epoch from selected validated session requests. New separate destinations per session. No sandbox.',
    'compare': 'Compare exact consumed benchmark and observed numerical inputs across retained points; display descriptive residuals without computing a verdict.',
    'publish': 'Publish a portable collection overview and optional explicitly selected source details.',
}


def _collection_schedule(operation, argv):
    command = 'python3 "$(git rev-parse --show-toplevel)/bin/vigilia-collection" ' + operation.replace('_', '-')
    if argv:
        command += ' ' + shlex.join(str(arg) for arg in argv)
    execute_command_array([command], {'propagate_exit_code': 1, 'quiet': 1, 'literal_dry_run': 1})


def _collection_help(operation):
    argument = ('CATALOG.json' if operation == 'build' else
                'QUERY_SNAPSHOT_DIRECTORY' if operation == 'query_index' else
                'EPOCH_DIRECTORY' if operation == 'validate_epoch' else 'COLLECTION_DIRECTORY')
    return (f'{_collection_descriptions[operation]}\n\n'
            'Sources retain their separate native outcomes. A collection is neither a merged report '
            'nor a quality gate. Run from the source checkout.\n\n'
            f'  automation-workflow documentation collection_{operation} {argument} -- [options]\n\n'
            + ''.join(f'  {name}: {description}\n' for name, description in _collection_options[operation].items()))


def _collection_complete(operation, argv, analysis):
    return _completor_generic_expander({
        'analysis': analysis, 'complete_arguments_array': argv,
        'operation_path': ['documentation', 'collection_' + operation],
        'option_descriptions': _collection_options[operation], 'positional_arguments': [],
    })


def documentation_collection_build(argv):
    _collection_schedule('build', argv)


def documentation_collection_build_help(command, argv):
    return _collection_help('build')


def documentation_collection_build_completor(command, argv, analysis):
    return _collection_complete('build', argv, analysis)


def documentation_collection_validate(argv):
    _collection_schedule('validate', argv)


def documentation_collection_validate_help(command, argv):
    return _collection_help('validate')


def documentation_collection_validate_completor(command, argv, analysis):
    return _collection_complete('validate', argv, analysis)


def documentation_collection_query(argv):
    _collection_schedule('query', argv)


def documentation_collection_query_help(command, argv):
    return _collection_help('query')


def documentation_collection_query_completor(command, argv, analysis):
    return _collection_complete('query', argv, analysis)


def documentation_collection_publish(argv):
    _collection_schedule('publish', argv)


def documentation_collection_publish_help(command, argv):
    return _collection_help('publish')


def documentation_collection_publish_completor(command, argv, analysis):
    return _collection_complete('publish', argv, analysis)

def documentation_collection_compare(argv):
    _collection_schedule('compare', argv)


def documentation_collection_compare_help(command, argv):
    return _collection_help('compare')


def documentation_collection_compare_completor(command, argv, analysis):
    return _collection_complete('compare', argv, analysis)


def documentation_collection_prepare_query(argv):
    _collection_schedule('prepare_query', argv)


def documentation_collection_prepare_query_help(command, argv):
    return _collection_help('prepare_query')


def documentation_collection_prepare_query_completor(command, argv, analysis):
    return _collection_complete('prepare_query', argv, analysis)


def documentation_collection_query_index(argv):
    _collection_schedule('query_index', argv)


def documentation_collection_query_index_help(command, argv):
    return _collection_help('query_index')


def documentation_collection_query_index_completor(command, argv, analysis):
    return _collection_complete('query_index', argv, analysis)

def documentation_collection_detail(argv):
    _collection_schedule('detail', argv)


def documentation_collection_detail_help(command, argv):
    return _collection_help('detail')


def documentation_collection_detail_completor(command, argv, analysis):
    return _collection_complete('detail', argv, analysis)


def documentation_collection_serve(argv):
    _collection_schedule('serve', argv)


def documentation_collection_serve_help(command, argv):
    return _collection_help('serve')


def documentation_collection_serve_completor(command, argv, analysis):
    return _collection_complete('serve', argv, analysis)


def documentation_collection_extend(argv):
    _collection_schedule('extend', argv)


def documentation_collection_extend_help(command, argv):
    return _collection_help('extend')


def documentation_collection_extend_completor(command, argv, analysis):
    return _collection_complete('extend', argv, analysis)


def documentation_collection_validate_epoch(argv):
    _collection_schedule('validate_epoch', argv)


def documentation_collection_validate_epoch_help(command, argv):
    return _collection_help('validate_epoch')


def documentation_collection_validate_epoch_completor(command, argv, analysis):
    return _collection_complete('validate_epoch', argv, analysis)
