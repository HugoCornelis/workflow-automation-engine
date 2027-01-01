#!/usr/bin/env python3
"""Offline report analysis tests using two synthetic provider artifact archives."""
import contextlib
from datetime import datetime
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

import yaml

SCRIPT = Path(__file__).resolve().parents[1] / 'report-analysis.py'
spec = importlib.util.spec_from_file_location('vigilia_report_analysis', SCRIPT)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
SHA = 'a12a68e575522285dea96bb61a7edff8d315c60d'


class ReportAnalysisTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='vigilia-report-analysis-')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        base = self.root / SHA
        manifest = {'revision': SHA, 'artifacts': []}
        for provider, failed in [('github', False), ('gitlab', True)]:
            report = {
                'global': {'status': 'Finished', 'error_count': int(failed),
                           'time_start': datetime(2026, 11, 23, 12, 0, 0),
                           'time_end': datetime(2026, 11, 23, 12, 3, 5),
                           'test_counters': {'executed_totals': {'command_test': 2},
                                             'discovered_totals': {'command_test': 3}}},
                'timings': {'module/a.t': {'first': 1.2, 'second': 2.3}},
            }
            if failed:
                report['errors'] = {'error_reports': {'1': {
                    'module_name': 'module/a.t', 'description': 'expected value',
                    'error': '1:TIMEOUT', 'executed_command': 'sleep 300'}}}
            data = io.BytesIO()
            with zipfile.ZipFile(data, 'w') as z:
                z.writestr('run.fixture/environment.txt', SHA + '\n')
                z.writestr('run.fixture/report/report.yml', yaml.safe_dump(report))
            location = f'{provider}/full/artifact-100.zip'
            filename = base / location
            filename.parent.mkdir(parents=True, exist_ok=True)
            filename.write_bytes(data.getvalue())
            manifest['artifacts'].append({
                'provider': provider, 'profile': 'full', 'run_status': 'failed' if failed else 'success',
                'job_status': 'failed' if failed else 'available', 'file': location,
                'sha256': hashlib.sha256(data.getvalue()).hexdigest(),
                'embedded_revision_verified': True,
            })
        (base / 'manifest.json').write_text(json.dumps(manifest))
        (self.root / 'latest.json').write_text(json.dumps({
            'revision': SHA, 'manifest': f'{SHA}/manifest.json'}))

    def invoke(self, command, *argv):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            self.assertEqual(mod.main([command, '--directory', str(self.root), *argv]), 0)
        return json.loads(output.getvalue())

    def test_results_are_revision_matched_and_verified(self):
        result = self.invoke('results')
        self.assertEqual(result['revision'], SHA)
        self.assertEqual([r['executed'] for r in result['records']], [2, 2])
        self.assertEqual([r['duration_seconds'] for r in result['records']], [185.0, 185.0])

    def test_preliminary_reports_do_not_change_main_report_counters(self):
        base = self.root / SHA
        manifest_path = base / 'manifest.json'
        manifest = json.loads(manifest_path.read_text())
        for item in manifest['artifacts']:
            path = base / item['file']
            with zipfile.ZipFile(path, 'a') as z:
                z.writestr('run.fixture/preliminary-reports/report-analysis-regression/report.yml',
                           yaml.safe_dump({'global': {'status': 'Finished', 'error_count': 0,
                               'test_counters': {'executed_totals': {'command_test': 1}}}}))
            item['sha256'] = hashlib.sha256(path.read_bytes()).hexdigest()
        manifest_path.write_text(json.dumps(manifest))
        records = self.invoke('results')['records']
        self.assertEqual(len(records), 2)
        self.assertEqual([r['executed'] for r in records], [2, 2])
        self.assertTrue(all(r['report_path'].endswith('/report/report.yml') for r in records))

    def test_failure_details_do_not_include_successful_provider(self):
        failure = self.invoke('failures')
        self.assertEqual(len(failure['failures']), 1)
        self.assertEqual(failure['failures'][0]['provider'], 'gitlab')
        self.assertEqual(failure['failures'][0]['diagnostics'][0]['module'], 'module/a.t')

    def test_current_and_historical_outcome_counts(self):
        self.assertEqual(mod.outcome_counts({'error_count': 5}, 5),
                         {'non_success_count': 5, 'failure_count': None, 'execution_error_count': None})
        current = {'non_success_count': 5, 'failure_count': 4, 'execution_error_count': 1}
        self.assertEqual(mod.outcome_counts(current, 5), current)
        # Exercise archived current-format report through the public operation,
        # alongside the untouched historical report from the other provider.
        self.replace_archive('gitlab', {
            'run.fixture/environment.txt': SHA + '\n',
            'run.fixture/report/report.yml': yaml.safe_dump({'global': {'status': 'Finished', **current}}),
        })
        result = self.invoke('compare')['providers']
        for key, value in current.items():
            self.assertEqual(result['gitlab'][key], value)
        self.assertIsNone(result['github']['failure_count'])
        for change in ({'failure_count': 0}, {'execution_error_count': None},
                       {'error_count': 0}, {'non_success_count': False}):
            with self.subTest(change=change), self.assertRaises(mod.artifacts.ArtifactError):
                mod.outcome_counts(current | change, 5)

    def test_compare_and_native_timings(self):
        comparison = self.invoke('compare')
        self.assertEqual(comparison['providers']['github']['non_success_count'], 0)
        self.assertEqual(comparison['providers']['gitlab']['non_success_count'], 1)
        times = self.invoke('timings', '--last', '2', '--top', '1')
        self.assertEqual(times['runs'][0]['providers'][0]['slowest_modules'][0]['assertion_seconds'], 3.5)

    def test_explicit_manifest_overrides_provider_only_latest(self):
        base = self.root / SHA
        combined = base / 'manifest-combined.json'
        combined.write_bytes((base / 'manifest.json').read_bytes())
        selected = json.loads(combined.read_text())
        selected['artifacts'] = [item for item in selected['artifacts']
                                 if item['provider'] == 'gitlab']
        single = base / 'manifest-gitlab.json'
        single.write_text(json.dumps(selected))
        pointer = self.root / 'latest.json'
        pointer.write_text(json.dumps({'revision': SHA, 'manifest': f'{SHA}/{single.name}'}))
        before = pointer.read_bytes()

        self.assertEqual(len(self.invoke('results')['records']), 1)
        explicit = self.invoke('results', '--manifest', str(combined))
        self.assertEqual({row['provider'] for row in explicit['records']},
                         {'github', 'gitlab'})
        relative = self.invoke('compare', '--manifest', f'{SHA}/{combined.name}')
        self.assertEqual(set(relative['providers']), {'github', 'gitlab'})
        self.assertEqual(len(self.invoke('failures', '--manifest', str(combined))['failures']), 1)
        self.assertEqual(len(self.invoke('timings', '--manifest', str(combined), '--top', '1')['runs']), 1)
        self.assertEqual(pointer.read_bytes(), before)

    def test_explicit_manifest_requires_verified_in_root_revision(self):
        base = self.root / SHA
        external = Path(self.temp.name).parent / ('outside-' + SHA + '.json')
        # Do not rely on any actual external file: reject the path itself.
        with self.assertRaisesRegex(mod.artifacts.ArtifactError, 'outside artifact directory'):
            self.invoke('results', '--manifest', str(external))

        wrong = self.root / ('f' * 40)
        wrong.mkdir()
        (wrong / 'manifest.json').write_bytes((base / 'manifest.json').read_bytes())
        with self.assertRaisesRegex(mod.artifacts.ArtifactError, 'revision does not match'):
            self.invoke('results', '--manifest', str(wrong / 'manifest.json'))

        nested = base / 'unexpected'
        nested.mkdir()
        (nested / 'manifest.json').write_bytes((base / 'manifest.json').read_bytes())
        with self.assertRaisesRegex(mod.artifacts.ArtifactError, 'revision directory'):
            self.invoke('results', '--manifest', str(nested / 'manifest.json'))

        with self.assertRaisesRegex(mod.artifacts.ArtifactError, 'not found'):
            self.invoke('results', '--manifest', f'{SHA}/missing.json')

    def test_explicit_manifest_rejects_modified_archive_and_incompatible_last(self):
        selected = self.root / SHA / 'manifest.json'
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as failure:
            mod.main(['timings', '--directory', str(self.root), '--last', '2',
                      '--manifest', str(selected)])
        self.assertEqual(failure.exception.code, 2)
        archive = self.root / SHA / 'github/full/artifact-100.zip'
        archive.write_bytes(archive.read_bytes() + b'modified')
        with self.assertRaises(mod.artifacts.ArtifactError):
            self.invoke('results', '--manifest', str(selected))

    def replace_archive(self, provider, entries):
        base = self.root / SHA
        manifest_file = base / 'manifest.json'
        manifest = json.loads(manifest_file.read_text())
        item = next(item for item in manifest['artifacts'] if item['provider'] == provider)
        archive = base / item['file']
        with zipfile.ZipFile(archive, 'w') as bundle:
            for name, value in entries.items():
                bundle.writestr(name, value)
        item['sha256'] = hashlib.sha256(archive.read_bytes()).hexdigest()
        manifest_file.write_text(json.dumps(manifest))

    def structured_fixture(self, provider='github', rc=0, finalize=True):
        m = mod.execution
        run = 'run.fixture/'
        data = m.new_record(SHA, provider, 'full', dict(regex='.*', exact_module='',
                            build=False, focused=False, continue_independent=False),
                            [('build', False, 'test-only', []), ('make-check', True, 'selected', [])])
        m.start(data, 'make-check')
        m.finish(data, 'make-check', rc)
        if finalize:
            m.finalize(data, rc)
        entries = {run + 'environment.txt': SHA + '\n',
                   run + 'report/report.yml': 'global: {status: Finished, error_count: 0}\n',
                   run + 'make-check.log': 'test command output\n',
                   run + 'make-check.exit-code.txt': str(rc) + '\n',
                   run + m.NAME: json.dumps(data)}
        if finalize:
            entries[run + 'exit-code.txt'] = str(rc) + '\n'
        self.replace_archive(provider, entries)
        return data, entries

    def test_structured_execution_and_legacy_coexist(self):
        self.structured_fixture()
        records = self.invoke('results')['records']
        self.assertEqual(records[0]['stage_source'], 'structured')
        self.assertEqual(records[1]['stage_source'], 'legacy-exit-codes')
        self.assertIsNone(records[1]['execution_metadata'])
        stages = records[0]['stages']
        self.assertEqual([s['status'] for s in stages], ['skipped', 'passed'])
        self.assertIsNone(stages[0]['log_path'])
        self.assertEqual(self.invoke('failure_logs', '--provider', 'github')['failures'], [])

    def test_unfinalized_structured_run_is_incomplete_in_all_diagnostics(self):
        self.structured_fixture(finalize=False)
        failures = self.invoke('failures', '--provider', 'github')['failures']
        self.assertEqual(len(failures), 1)
        self.assertFalse(failures[0]['execution_metadata']['finalized'])
        self.assertEqual(failures[0]['failed_stages'], [])
        diagnosis = self.invoke('diagnose', '--provider', 'github', '--no-baseline', '--summary')
        self.assertEqual(diagnosis['assessment'], 'failed-or-incomplete')
        self.assertEqual(diagnosis['records'][0]['stage_counts'], {'skipped': 1, 'passed': 1})

    def test_cancelled_stage_is_not_an_assertion_failure_or_pass(self):
        m = mod.execution
        data, entries = self.structured_fixture(finalize=False)
        # Construct a live interrupted record with no completed exit sidecar.
        data = m.new_record(SHA, 'github', 'full', data['selection'],
                            [('make-check', True, 'selected', []), ('validate-report', True, 'selected',
                              [{'stage': 'make-check', 'condition': 'finished'}])])
        m.start(data, 'make-check')
        m.finalize(data, 143)
        entries.pop('run.fixture/make-check.exit-code.txt')
        entries['run.fixture/exit-code.txt'] = '143\n'
        entries['run.fixture/ci-execution.json'] = json.dumps(data)
        self.replace_archive('github', entries)
        failure = self.invoke('failure_logs', '--provider', 'github')['failures'][0]
        self.assertEqual(failure['failed_stages'], [])
        self.assertEqual([s['status'] for s in failure['incomplete_stages']], ['cancelled', 'blocked'])
        self.assertEqual(failure['logs'][0]['reason'], 'interrupted-stage-context')

    def test_stage_timings_and_coverage(self):
        self.structured_fixture('github')
        timing = self.invoke('timings', '--top', '1')['runs'][0]['providers']
        self.assertEqual(timing[0]['slowest_stages'][0]['stage'], 'make-check')
        self.assertIsNotNone(timing[0]['harness_duration_seconds'])
        self.assertIsNone(timing[1]['slowest_stages'])
        comparison = self.invoke('compare')['stage_timing_comparison']
        self.assertIsNone(comparison['gitlab_minus_github'])
        self.structured_fixture('gitlab', rc=2)
        comparison = self.invoke('compare')['stage_timing_comparison']
        self.assertIsNotNone(comparison['gitlab_minus_github']['make-check']['delta_seconds'])
        self.assertIsNone(comparison['gitlab_minus_github']['build']['delta_seconds'])
        self.assertEqual(comparison['gitlab']['make-check']['states'], {'failed': 1})
        # Missing or unequal coverage must not be converted to zero time.
        current = {'make-check': {'observed_seconds': 5, 'timed_runs': 1, 'runs': 2}}
        baseline = {'make-check': {'observed_seconds': 4, 'timed_runs': 1, 'runs': 1}}
        self.assertIsNone(mod.stage_timing_delta(current, baseline)['make-check']['delta_seconds'])
        current['make-check'].update(runs=1, timed_selections=[{'profile': 'full'}])
        baseline['make-check']['timed_selections'] = [{'profile': 'smoke'}]
        self.assertIsNone(mod.stage_timing_delta(current, baseline)['make-check']['delta_seconds'])

    def test_historical_structured_timing_delta(self):
        data, _ = self.structured_fixture('github')
        sha, manifest_path = self.successful_baseline()
        manifest = json.loads(manifest_path.read_text())
        item = manifest['artifacts'][0]
        archive = manifest_path.parent / item['file']
        m = mod.execution
        baseline = m.new_record(sha, 'github', 'full', data['selection'],
                                [('build', False, 'test-only', []), ('make-check', True, 'selected', [])])
        m.start(baseline, 'make-check')
        m.finish(baseline, 'make-check', 0)
        m.finalize(baseline, 0)
        with zipfile.ZipFile(archive, 'a') as bundle:
            bundle.writestr('run.baseline/ci-execution.json', json.dumps(baseline))
            bundle.writestr('run.baseline/make-check.log', 'ok\n')
            bundle.writestr('run.baseline/make-check.exit-code.txt', '0\n')
        item['sha256'] = hashlib.sha256(archive.read_bytes()).hexdigest()
        manifest_path.write_text(json.dumps(manifest))
        diagnosis = self.invoke('diagnose', '--provider', 'github', '--baseline-manifest', str(manifest_path))
        comparison = diagnosis['comparison']['github']
        delta = comparison['stage_timing_deltas']['make-check']
        self.assertIsNotNone(delta['delta_seconds'])
        self.assertEqual(delta['delta_seconds'], round(delta['current']['observed_seconds'] -
                                                       delta['baseline']['observed_seconds'], 6))
        summary = self.invoke('diagnose', '--provider', 'github', '--baseline-manifest', str(manifest_path), '--summary')
        self.assertNotIn('stage_timing_deltas', summary['comparison']['github'])

    def test_structured_metadata_contradiction_does_not_fall_back(self):
        data, entries = self.structured_fixture()
        entries['run.fixture/make-check.exit-code.txt'] = '1\n'
        self.replace_archive('github', entries)
        with self.assertRaisesRegex(mod.artifacts.ArtifactError, 'stage exit sidecar mismatch'):
            self.invoke('results')
        data, entries = self.structured_fixture()
        data['revision'] = 'b' * 40
        entries['run.fixture/ci-execution.json'] = json.dumps(data)
        self.replace_archive('github', entries)
        with self.assertRaisesRegex(mod.artifacts.ArtifactError, 'revision mismatch'):
            self.invoke('results')

    def test_missing_native_report_exposes_failed_preliminary_stage(self):
        for provider, prefix in [('github', ''), ('gitlab', 'ci-results/')]:
            run = prefix + 'run.fixture/'
            self.replace_archive(provider, {
                run + 'environment.txt': SHA + '\n',
                run + 'exit-code.txt': '1\n',
                run + 'cpan-regression.exit-code.txt': '0\n',
                run + 'example-regression.exit-code.txt': '1\n',
                run + 'example-regression.log': 'assertion failed\n',
                prefix + 'negative-probe/run.other/exit-code.txt': '2\n',
            })
        records = self.invoke('results')['records']
        self.assertEqual(len(records), 2)
        for record in records:
            self.assertEqual(record['status'], 'missing-report')
            self.assertIsNone(record['non_success_count'])
            self.assertIsNone(record['executed'])
            self.assertEqual(record['exit_code'], 1)
            self.assertEqual([s['exit_code'] for s in record['stages']], [0, 1])
        for failure in self.invoke('failures')['failures']:
            self.assertEqual(failure['failed_stages'], [{
                'stage': 'example-regression', 'exit_code': 1,
                'log_path': failure['run_path'] + '/example-regression.log'}])
        for record in self.invoke('compare')['providers'].values():
            self.assertEqual(record['failed_stages'][0]['stage'], 'example-regression')

    def test_stage_failure_with_successful_native_report(self):
        run = 'run.fixture/'
        self.replace_archive('github', {
            run + 'environment.txt': SHA + '\n',
            run + 'report/report.yml': 'global: {status: Finished, error_count: 0}\n',
            run + 'exit-code.txt': '1\n',
            run + 'evidence-verify.exit-code.txt': '1\n',
        })
        failure = next(row for row in self.invoke('failures')['failures']
                       if row['provider'] == 'github')
        self.assertEqual(failure['non_success_count'], 0)
        self.assertEqual(failure['failed_stages'][0]['stage'], 'evidence-verify')
        self.assertIsNone(failure['failed_stages'][0]['log_path'])

    def test_missing_module_report_is_not_hidden_by_successful_module(self):
        run = 'docker-suite/run.suite/01-module/run.first/'
        other = 'docker-suite/run.suite/02-module/run.second/'
        self.replace_archive('github', {
            run + 'environment.txt': SHA + '\n',
            run + 'report/report.yml': 'global: {status: Finished, error_count: 0}\n',
            run + 'exit-code.txt': '0\n',
            other + 'environment.txt': SHA + '\n',
            other + 'exit-code.txt': '2\n',
            other + 'build.exit-code.txt': '2\n',
        })
        records = self.invoke('results', '--provider', 'github')['records']
        self.assertEqual(len(records), 2)
        failures = self.invoke('failures', '--provider', 'github')['failures']
        self.assertEqual(len(failures), 1)
        self.assertEqual(failures[0]['run_path'], other.rstrip('/'))
        self.assertEqual(failures[0]['failed_stages'][0]['stage'], 'build')
        self.assertEqual(len(self.invoke('compare')['runs']), 3)

    def test_malformed_stage_exit_code_is_rejected(self):
        self.replace_archive('github', {
            'run.fixture/environment.txt': SHA + '\n',
            'run.fixture/check.exit-code.txt': 'not an exit code\n',
        })
        with self.assertRaisesRegex(mod.artifacts.ArtifactError, 'Malformed stage exit code'):
            self.invoke('failures')

    def test_logs_list_and_select_without_native_report(self):
        self.replace_archive('github', {
            'run.fixture/environment.txt': SHA + '\n',
            'run.fixture/build.log': 'first\nerror: real failure\nlast\n',
            'run.fixture/report/report.yml': 'malformed: [',
            'deps.log': 'bootstrap\n',
            'negative-probe/run.fake/build.log': 'expected failure\n',
        })
        listing = self.invoke('logs')
        self.assertEqual([x['log_path'] for x in listing['logs']],
                         ['deps.log', 'run.fixture/build.log'])
        self.assertNotIn('text', listing['logs'][0])
        result = self.invoke('logs', 'github', 'build', '--tail', '1')
        self.assertEqual(result['logs'][0]['text'], 'last\n')
        self.assertTrue(result['logs'][0]['truncated'])
        result = self.invoke('logs', 'github', 'run.fixture/build.log', '--contains', 'real failure')
        self.assertEqual(result['logs'][0]['text'], 'error: real failure\n')
        self.assertEqual(result['logs'][0]['matched_fragments'], 1)

    def test_logs_accept_interleaved_options_and_positionals(self):
        self.replace_archive('github', {
            'run.fixture/environment.txt': SHA + '\n',
            'run.fixture/build.log': 'first\nlast\n',
        })
        directory = ['--directory', str(self.root)]
        for argv in (
            ['logs', *directory, 'github', 'build', '--tail', '1'],
            ['logs', 'github', 'build', *directory, '--tail', '1'],
            ['logs', 'github', *directory, 'build', '--tail', '1'],
            [*directory, 'logs', 'github', '--tail', '1', 'build'],
        ):
            with self.subTest(argv=argv), contextlib.redirect_stdout(io.StringIO()) as output:
                self.assertEqual(mod.main(argv), 0)
                result = json.loads(output.getvalue())
                self.assertEqual(result['logs'][0]['provider'], 'github')
                self.assertEqual(result['logs'][0]['text'], 'last\n')

    def test_logs_bound_large_fragments_and_refuse_missing_log(self):
        self.replace_archive('github', {'run.fixture/environment.txt': SHA + '\n',
                                        'run.fixture/build.log': 'x' * (2 * mod.MAX_EXCERPT_BYTES)})
        result = self.invoke('logs', 'github', 'build')['logs'][0]
        self.assertTrue(result['truncated'])
        self.assertLessEqual(len(result['text'].encode()), mod.MAX_EXCERPT_BYTES)
        with self.assertRaisesRegex(mod.artifacts.ArtifactError, 'No archived log matches'):
            self.invoke('logs', 'github', 'not-here')
        with self.assertRaisesRegex(mod.artifacts.ArtifactError, 'lacks outer evidence seal'):
            self.invoke('logs', '--require-ci-seal')

    def test_logs_reject_unsafe_members_and_tampered_archives(self):
        self.replace_archive('github', {'run.fixture/environment.txt': SHA + '\n',
                                        '../outside.log': 'bad'})
        with self.assertRaisesRegex(mod.artifacts.ArtifactError, 'Unsafe or duplicate ZIP member'):
            self.invoke('logs')
        archive = self.root / SHA / 'gitlab/full/artifact-100.zip'
        archive.write_bytes(archive.read_bytes() + b'modified')
        with self.assertRaisesRegex(mod.artifacts.ArtifactError, 'Missing or modified artifact'):
            self.invoke('logs')

    def test_failure_logs_include_actual_harness_diagnostic(self):
        run = 'run.fixture/'
        self.replace_archive('gitlab', {
            run + 'environment.txt': SHA + '\n',
            run + 'report/report.yml': 'global: {status: Finished, error_count: 1}\n',
            run + 'exit-code.txt': '2\n',
            run + 'make-check.exit-code.txt': '2\n',
            run + 'make-check.log': 'Automake failed\n',
            run + 'run_harness.sh.log': 'automation-workflow: *** Error: target ci does not exist\n' + 'later\n' * 200,
            run + 'validate-report.exit-code.txt': '255\n',
            'negative-probe/run.fake/make-check.log': 'expected failure\n',
        })
        failures = self.invoke('failure_logs')['failures']
        self.assertEqual(len(failures), 1)
        failed = failures[0]
        self.assertEqual(failed['provider'], 'gitlab')
        self.assertIn('validate-report', failed['missing_logs'])
        self.assertEqual([x['reason'] for x in failed['logs']], ['failed-stage', 'native-harness'])
        self.assertIn('target ci does not exist', failed['logs'][1]['text'])
        self.assertEqual(self.invoke('failure_logs', '--provider', 'github')['failures'], [])

    def test_failure_logs_before_run_exists(self):
        self.replace_archive('gitlab', {'ci-results/bootstrap.log': 'dependency failed\n'})
        manifest = self.root / SHA / 'manifest.json'
        data = json.loads(manifest.read_text())
        data['artifacts'][1]['embedded_revision_verified'] = False
        manifest.write_text(json.dumps(data))
        failure = self.invoke('failure_logs')['failures'][0]
        self.assertIsNone(failure['run_path'])
        self.assertEqual(failure['logs'][0]['reason'], 'unattributed-context')
        self.assertEqual(failure['logs'][0]['text'], 'dependency failed\n')

    def successful_baseline(self):
        sha = 'b' * 40
        base = self.root / sha
        manifest = {'revision': sha, 'artifacts': []}
        for provider in ('github', 'gitlab'):
            path = f'{provider}/full/artifact-1.zip'
            archive = base / path
            archive.parent.mkdir(parents=True, exist_ok=True)
            report = {'global': {'status': 'Finished', 'error_count': 0,
                                'time_start': '2026-11-22T12:00:00',
                                'time_end': '2026-11-22T12:01:00',
                                'test_counters': {'executed_totals': {'command_test': 2},
                                                  'discovered_totals': {'command_test': 3}}}}
            with zipfile.ZipFile(archive, 'w') as bundle:
                bundle.writestr('run.baseline/environment.txt', sha + '\n')
                bundle.writestr('run.baseline/report/report.yml', yaml.safe_dump(report))
                bundle.writestr('run.baseline/exit-code.txt', '0\n')
            manifest['artifacts'].append({'provider': provider, 'profile': 'full',
                                         'run_status': 'success', 'job_status': 'success',
                                         'file': path, 'sha256': hashlib.sha256(archive.read_bytes()).hexdigest(),
                                         'embedded_revision_verified': True})
        path = base / 'manifest.json'
        path.write_text(json.dumps(manifest))
        return sha, path

    def test_diagnose_explicit_baseline_and_evidence_status(self):
        sha, path = self.successful_baseline()
        before = (self.root / 'latest.json').read_bytes()
        result = self.invoke('diagnose', '--baseline-manifest', str(path))
        self.assertEqual(result['baseline']['revision'], sha)
        self.assertEqual(result['baseline_selection'], 'explicit')
        self.assertEqual(result['assessment'], 'failed-or-incomplete')
        self.assertEqual(result['comparison']['gitlab']['deltas']['non_success_count'], 1)
        self.assertEqual(result['comparison']['github']['deltas']['report_duration_seconds'], 125)
        self.assertEqual(result['artifacts'][0]['outer_seal'], 'missing')
        self.assertEqual(result['artifacts'][0]['signature'], 'absent')
        self.assertEqual((self.root / 'latest.json').read_bytes(), before)

    def test_diagnose_uses_ancestry_not_download_order(self):
        sha, path = self.successful_baseline()
        with patch.object(mod, 'first_parent_ancestors', return_value=[sha]):
            result = self.invoke('diagnose')
        self.assertEqual(result['baseline']['revision'], sha)
        self.assertEqual(result['baseline_selection'], 'first-parent-ancestor')
        with patch.object(mod, 'first_parent_ancestors', return_value=[]):
            self.assertIsNone(self.invoke('diagnose')['baseline'])
        self.assertEqual(self.invoke('diagnose', '--no-baseline')['baseline_selection'], 'disabled')

    def test_diagnose_refuses_invalid_explicit_baseline_and_marks_missing_provider(self):
        sha, path = self.successful_baseline()
        data = json.loads(path.read_text())
        data['artifacts'].pop()
        path.write_text(json.dumps(data))
        with self.assertRaisesRegex(mod.artifacts.ArtifactError, 'Baseline lacks successful'):
            self.invoke('diagnose', '--baseline-manifest', str(path))
        current = self.root / SHA / 'manifest.json'
        data = json.loads(current.read_text())
        data['artifacts'].pop()
        current.write_text(json.dumps(data))
        result = self.invoke('diagnose', '--no-baseline')
        self.assertEqual(result['missing_providers'], ['gitlab'])
        self.assertEqual(result['assessment'], 'incomplete-selection')

    def test_identical_harness_excerpts_preserve_alternate_source(self):
        run = 'run.fixture/'
        report = {'global': {'status': 'Finished', 'error_count': 1},
                  'errors': {'error_reports': {'1': {'error': 'failure'}}}}
        log = 'header\nroot cause\n*** Error 1: failure\n'
        entries = {run + 'environment.txt': SHA + '\n',
                   run + 'report/report.yml': yaml.safe_dump(report),
                   run + 'run_harness.sh.log': log,
                   run + 'test-suite.log': 'different header\n' + log}
        self.replace_archive('gitlab', entries)
        deduped = self.invoke('failure_logs', '--tail', '2')['failures'][0]['logs']
        self.assertEqual(len(deduped), 1)
        self.assertEqual(deduped[0]['log_path'], run + 'run_harness.sh.log')
        self.assertEqual(deduped[0]['also_in'][0]['log_path'], run + 'test-suite.log')
        self.assertNotEqual(deduped[0]['size_bytes'], deduped[0]['also_in'][0]['size_bytes'])
        # Distinct text (and distinct truncation metadata) must remain visible.
        entries[run + 'test-suite.log'] = 'another cause\n*** Error 1: failure\n'
        self.replace_archive('gitlab', entries)
        self.assertEqual(len(self.invoke('failure_logs')['failures'][0]['logs']), 2)
        self.assertEqual(len(self.invoke('failure_logs', '--summary')['failures'][0]['logs']), 2)
        self.assertEqual(len(self.invoke('logs', 'gitlab', 'test-suite')['logs']), 1)

    def test_native_anchors_exclude_later_expected_error_messages(self):
        report = {'global': {'status': 'Finished', 'error_count': 2},
                  'errors': {'error_reports': {
                      '1': {'error': 'actual failure\ncomparison details', 'module_name': 'a.t'},
                      '2': {'error': 'other failure', 'module_name': 'b.t'},
                  }}}
        run = 'run.fixture/'
        log = ('prelude\nactual root cause\n*** Failure 1: actual failure (a.t)\nassertion details\n'
               + 'unrelated\n' * 40 + 'workflow: *** Error: expected negative test\n' * 100)
        self.replace_archive('gitlab', {
            run + 'environment.txt': SHA + '\n',
            run + 'report/report.yml': yaml.safe_dump(report),
            run + 'make-check.exit-code.txt': '2\n',
            run + 'run_harness.sh.log': log,
        })
        excerpt = self.invoke('failure_logs', '--tail', '30')['failures'][0]['logs'][0]
        self.assertEqual(excerpt['selection'], 'native-assertion-anchors')
        self.assertEqual(excerpt['matched_assertion_ids'], ['1'])
        self.assertEqual(excerpt['unmatched_assertion_ids'], ['2'])
        self.assertIn('actual root cause', excerpt['text'])
        self.assertNotIn('expected negative test', excerpt['text'])
        explicit = self.invoke('failure_logs', '--contains', 'negative test', '--tail', '1')['failures'][0]['logs'][0]
        self.assertEqual(explicit['selection'], 'explicit-literal')
        self.assertIn('expected negative test', explicit['text'])
        self.replace_archive('gitlab', {
            run + 'environment.txt': SHA + '\n',
            run + 'report/report.yml': yaml.safe_dump(report),
            run + 'run_harness.sh.log': 'workflow: *** Error: old format\n',
        })
        fallback = self.invoke('failure_logs')['failures'][0]['logs'][0]
        self.assertEqual(fallback['selection'], 'unattributed-harness-context')
        self.assertEqual(fallback['unmatched_assertion_ids'], ['1', '2'])
        self.assertIn('old format', fallback['text'])

    def test_context_merges_windows_and_preserves_bounds(self):
        self.replace_archive('github', {
            'run.fixture/environment.txt': SHA + '\n',
            'run.fixture/build.log': 'outside\nbefore\nMATCH one\nbetween\nMATCH two\nafter\noutside\n',
        })
        result = self.invoke('logs', 'github', 'build', '--contains', 'MATCH', '--context', '1')['logs'][0]
        self.assertEqual(result['text'], 'before\nMATCH one\nbetween\nMATCH two\nafter\n')
        self.assertEqual(result['matched_fragments'], 2)
        self.assertFalse(result['truncated'])
        bounded = self.invoke('logs', 'github', 'build', '--contains', 'MATCH', '--context', '1', '--tail', '2')['logs'][0]
        self.assertEqual(bounded['text'], 'MATCH two\nafter\n')
        self.assertTrue(bounded['truncated'])
        for args in (['logs', 'github', 'build', '--context', '2'],
                     ['logs', 'github', 'build', '--contains', 'MATCH', '--context', '101']):
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                mod.main([*args, '--directory', str(self.root)])

    def test_text_summary_and_secure_output(self):
        def raw(*args):
            with contextlib.redirect_stdout(io.StringIO()) as output:
                self.assertEqual(mod.main([*args, '--directory', str(self.root)]), 0)
            return output.getvalue()
        self.replace_archive('gitlab', {
            'run.fixture/environment.txt': SHA + '\n',
            'run.fixture/report/report.yml': 'global: {status: Finished, error_count: 1}\n',
            'run.fixture/make-check.exit-code.txt': '2\n',
            'run.fixture/make-check.log': 'first\nsecond\x1b[2J\n',
        })
        text = raw('logs', 'gitlab', 'make-check', '--format', 'text')
        self.assertIn('first\nsecond', text)
        self.assertNotIn('\x1b', text)
        self.assertIn(r'\x1b[2J', text)
        with patch.object(mod, 'log_excerpt', side_effect=AssertionError('summary read log')):
            summary = self.invoke('diagnose', '--summary', '--no-baseline')
            self.assertTrue(summary['summary'])
            self.assertEqual(summary['assessment'], 'failed-or-incomplete')
            self.assertEqual(summary['failures'][0]['failed_stages'][0]['exit_code'], 2)
            self.assertNotIn('text', summary['failures'][0]['logs'][0])
            self.assertNotIn('stages', summary['records'][0])
            self.assertIn('Failed stage: make-check exit: 2', raw('diagnose', '--format', 'text', '--summary', '--no-baseline'))
        with tempfile.TemporaryDirectory() as outside:
            path = Path(outside) / 'diagnosis.json'
            self.assertEqual(raw('diagnose', '--summary', '--output', str(path), '--no-baseline'), '')
            self.assertEqual(json.loads(path.read_text())['revision'], SHA)
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            before = path.read_bytes()
            with self.assertRaises(FileExistsError):
                raw('diagnose', '--output', str(path), '--no-baseline')
            self.assertEqual(path.read_bytes(), before)
        with self.assertRaisesRegex(mod.artifacts.ArtifactError, 'outside the artifact directory'):
            raw('logs', '--output', str(self.root / 'new.json'))

    def test_all_report_operations_export_without_changing_json(self):
        def raw(*args):
            with contextlib.redirect_stdout(io.StringIO()) as output:
                self.assertEqual(mod.main([*args, '--directory', str(self.root)]), 0)
            return output.getvalue()

        commands = [('results',), ('failures',), ('compare',),
                    ('timings', '--top', '36'), ('logs',), ('failure_logs',),
                    ('diagnose', '--no-baseline')]
        # Exercise the actual structured stage/timing export as well as a
        # legacy artifact in the same selection.
        self.structured_fixture('github')
        selection = (self.root / 'latest.json').read_bytes()
        with tempfile.TemporaryDirectory() as outside:
            for command in commands:
                with self.subTest(command=command):
                    path = Path(outside) / (command[0] + '.json')
                    expected = raw(*command)
                    self.assertEqual(raw(*command, '--output', str(path)), '')
                    self.assertEqual(path.read_text(), expected)
                    self.assertEqual(path.stat().st_mode & 0o777, 0o600)
                    with self.assertRaises(FileExistsError):
                        raw(*command, '--output', str(path))
                    self.assertEqual(path.read_text(), expected)
                    with self.assertRaisesRegex(mod.artifacts.ArtifactError,
                                                'outside the artifact directory'):
                        raw(*command, '--output', str(self.root / 'new.json'))
                    self.assertFalse((self.root / 'new.json').exists())
        self.assertEqual((self.root / 'latest.json').read_bytes(), selection)

    def test_legacy_report_export_rejects_unsupported_text_and_summary(self):
        for command in ('results', 'failures', 'compare', 'timings'):
            for option in (['--format', 'text'], ['--summary']):
                with self.subTest(command=command, option=option):
                    with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as exc:
                        mod.main([command, *option, '--directory', str(self.root)])
                    self.assertEqual(exc.exception.code, 2)

    def test_modified_archive_is_rejected(self):
        path = self.root / SHA / 'github/full/artifact-100.zip'
        path.write_bytes(path.read_bytes() + b'corrupt')
        with self.assertRaises(mod.artifacts.ArtifactError):
            self.invoke('results')


if __name__ == '__main__':
    unittest.main(verbosity=2)
