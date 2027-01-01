#!/usr/bin/env python3
"""D0–D9b: exercise production processing, artifact identities and assertion lifecycle."""

import json
import os
from pathlib import Path
import subprocess
import shutil
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
SOURCE = (ROOT / 'bin/vigilia').read_text()
NATIVE = '--native' in sys.argv
if NATIVE:
    sys.argv.remove('--native')


def function(name):
    start = SOURCE.index(f'\nsub {name}\n')
    return SOURCE[start:SOURCE.index('\n}\n', start) + 3]


def run(argv, cwd=ROOT, env=None, data=None, timeout=30):
    return subprocess.run([str(x) for x in argv], cwd=cwd, env=env,
                          input=data, capture_output=True, text=True, timeout=timeout)


# Compile the production processing packages and lifecycle method without
# loading the full Expect/harness stack. Only reporter, executor, context and
# descriptor serialization are substituted; recorder, journal, JUnit, external
# programs and comparison dispatch are real.
PACKAGES = SOURCE[SOURCE.index('package Heterarch::Test::Template;'):
                  SOURCE.index('\npackage main;', SOURCE.index('package Heterarch::Test::Conversion::Declarative;'))]
DRIVER = r'''
use strict;
use warnings;
use JSON::PP;
use POSIX ();
use Time::HiRes ();
use File::Copy ();
use Neurospaces::Tester::ResultRecorder;
use Neurospaces::Tester::JUnit;
use Neurospaces::Tester::Processing ();
our $global_config;
our $global_conversion_chains = {};
our $global_processing_case_collisions = {};
our $global_conversion_type_2_package = {'linux-cpu-timeline' => 'Heterarch::Test::Conversion::LinuxCpu'};
my $global_result_recorder;
my $global_test_report = {global => {test_counters => {current => {command_test => 0}}}};
my $global_previous_command_side_effects = 0;
my $option_verbose = 0;
my $option_trace;
my $option_debugging;
my $global_exp;
my $global_running_command_definition;
package Utilities;
sub yaml_dump_file {
    open my $fh, '>', $_[0] or die $!;
    print $fh JSON::PP::encode_json($_[1]);
    close $fh or die $!;
}
''' + PACKAGES + '\npackage main;\n' + '\n'.join(function(n) for n in (
    '_resolve_conversion_object', 'apply_invocation_parameters', '_conversion_program', '_conversion_shell_quote',
    '_conversion_subject_stage', '_conversion_run_captured', '_conversion_spawn_to_file',
    '_conversion_spawn', '_conversion_fetch', '_conversion_checkpoints', 'ct_conversion_verify', '_ct_conversion_verify',
)) + r'''
package Heterarch::Test::CommandTest;
''' + function('ct_run_complete') + r'''
sub check_exit_code { $_[2] }
package Reporter;
sub report_message { }
sub report_progress { }
sub report_test_completed { $_[0]->{completed}++ }
sub report_error_add {
    my ($self, $error) = @_;
    push @{$self->{errors}}, $error;
    die 'separate infrastructure event' unless $error->{junit_assertion_failure};
}
package Module;
sub check_name { $_[0]->{name} }
package Context;
sub get_module_definition { $_[0]->{module} }
sub get_command_definition { $_[0]->{command} }
sub get_command_definition_path { 'command-0001' }
sub get_context_path { '1/1/1' }
sub ec_examine { $_[3]->{excluded} ? 'excluded' : '' }
sub ec_end {
    my ($self) = @_;
    $self->{ended}++;
    if ($self->{runtime}) {
        die 'assertion not recorded before context release' unless -s $global_config->{reporting_directory} . '/results.jsonl';
    }
}
package Executor;
sub ex_supports_runtime_assertions { $_[0]->{runtime} }
sub ex_ct_run { $_[0]->{direct} || {} }
package Context;
sub harness_current { $_[0]->{harness} }
package Heterarch::Test::CommandDefinition::Interactive;
sub data_comparator { 0 }
sub process_clauses {}
''' + function('close_pending') + function('spawn_new') + function('cd_start') + r'''
package Executor;
''' + function('ex_cd_start') + r'''
package Expect;
BEGIN { $INC{'Expect.pm'} = 1 }
sub new { bless {}, shift }
sub raw_pty {}
sub log_stdout {}
sub hard_close {}
# Substitute only Expect's transport in the dependency-light driver.
# Execute real argument vectors, never shell strings.
sub spawn {
    my ($self, $command, @args) = @_;
    return undef if $ENV{WV_TEST_SPAWN_REFUSAL};
    my $rc = system {$command} $command, @args;
    return $rc == 0 ? $self : undef;
}
package main;
my $data = JSON::PP::decode_json(do { local $/; <STDIN> });
$global_config = $data->{config};
my $test = bless $data->{test}, 'Heterarch::Test::CommandTest';
my $command = {description => 'produce artifact', command => 'fixture', command_tests => [$test]};
if ($data->{application}) {
    $command = bless {%$command, %{$data->{application}}}, 'Heterarch::Test::CommandDefinition::Interactive';
}
my $module = bless {name => 'case.module.yml', command_definitions => [$command]}, 'Module';
my $reporter = bless {errors => [], completed => 0}, 'Reporter';
my $context = bless {module => $module, command => $command, reporter => $reporter,
    last_command_line => {}, runtime => $data->{runtime}, ended => 0}, 'Context';
my $executor = bless {runtime => $data->{runtime}, direct => $data->{direct}, execution_context => $context}, 'Executor';
$context->{harness} = $data->{harness};
my $override_record;
if ($data->{overrides}) {
    $override_record = apply_invocation_parameters([$module], $data->{overrides},
        !$data->{derive}, $global_config->{tests_directory});
}
if ($data->{derive}) {
    my ($object, $error) = _resolve_conversion_object($test->{conversion});
    die $error if $error;
    $error = $object->run_reference($test->{conversion}->{input}, $data->{base},
        Neurospaces::Tester::Processing::case_mirror($module, $test), $test->{conversion}->{provenance}, $command);
    die $error if $error;
    print JSON::PP::encode_json({derived => 1});
    exit 0;
}
$global_result_recorder = Neurospaces::Tester::ResultRecorder->new(directory => $global_config->{reporting_directory});
$global_result_recorder->set_parameter_overrides($override_record) if $override_record;
$global_result_recorder->register_definitions([$module]);
$executor->ex_cd_start() if $data->{application} && $data->{runtime};
$test->ct_run_complete($context, $executor);
$global_result_recorder->close();
my $rc = @{$reporter->{errors}} ? 1 : 0;
Neurospaces::Tester::JUnit->generate(journal => "$global_config->{reporting_directory}/results.jsonl",
    output => "$global_config->{reporting_directory}/junit.xml");
$global_result_recorder->finish(status => 'Finished', exit_code => $rc);
print JSON::PP::encode_json({errors => $reporter->{errors}, completed => $reporter->{completed}, ended => $context->{ended}});
'''


class Fixture:
    def __init__(self, base):
        self.base = base
        self.specs = base / 'specifications'
        self.specs.mkdir()
        self.report = base / 'report'
        self.report.mkdir()
        self.reference = base / 'reference.raw'
        self.reference.write_text('expected\n')
        self.observed = base / 'observed.raw'
        self.observed.write_text('expected\n')
        self.marker = base / 'converter-called'
        self.env = dict(os.environ, PATH=str(base) + os.pathsep + os.environ['PATH'],
                        NEUROSPACES_HARNESS_OPTION_EMAIL='0',
                        VIGILIA_PROCESSING_ROOT=str(base))
        self.executable('fixture-copy', '#!/bin/sh\nprintf x >> "$VIGILIA_PROCESSING_ROOT/converter-called"\ncp -- "$1" "$2"\n')
        self.executable('fixture-render', '#!/bin/sh\nprintf \'<svg xmlns="http://www.w3.org/2000/svg"><text>fixture</text></svg>\' > "$2"\n')
        self.executable('fixture-signal', '#!/bin/sh\nkill -TERM $$\n')
        self.test = {'name': 'case', 'description': 'derived artifact assertion', 'exit_code': 0,
                     'timeout': 5, 'requirements': ['WV-PROCESS-001'], 'tags': ['runtime'],
                     'conversion': {'input': str(self.reference), 'chain': [
                         {'name': 'normalized', 'program': 'fixture-copy', 'args': ['{input}', '{output}'],
                          'produces': 'text', 'extension': 'txt', 'benchmark': True},
                         {'name': 'figure', 'program': 'fixture-render', 'args': ['{input}', '{output}'],
                          'consumes': 'text', 'extension': 'svg', 'render': {'media_type': 'image/svg+xml'}}],
                         'actual': {'fetch': [{'from': str(self.observed), 'to': '{stem}.raw', 'input': True}]},
                         'compare': {'program': 'cmp', 'args': ['{expected}', '{actual}']}}}
        self.config = base / 'vigilia.config'
        self.config.write_text('''return {core_directory => './',
            tests_directory => "$ENV{VIGILIA_PROCESSING_ROOT}/specifications",
            html_output_directory => "$ENV{VIGILIA_PROCESSING_ROOT}/manual",
            package => {name => 'processing-fixture', version => 'test'}};
''')
        self.catalog = base / 'catalog.json'
        self.catalog.write_text(json.dumps({'schema_version': 1, 'requirements': [
            {'id': 'WV-PROCESS-001', 'statement': 'Derived output matches reference.'}]}))

    def executable(self, name, text):
        p = self.base / name
        p.write_text(text)
        p.chmod(0o755)

    def write_spec(self):
        # JSON is a YAML subset. The document start marker selects native YAML
        # module loading. /bin/cp generates the artifact in the actual CLI case.
        spec = {'name': 'case.module.yml', 'description': 'Processing regression',
                'command_definitions': [{'command': '/bin/cp',
                    'arguments': [str(self.base / 'application-source'), str(self.observed)],
                    'command_tests': [self.test]}]}
        (self.specs / 'case.module.yml').write_text('---\n' + json.dumps(spec) + '\n')
        (self.base / 'application-source').write_bytes(self.observed.read_bytes() if self.observed.exists() else b'expected\n')

    def offline(self, derive=False, runtime=True, direct=None, application=None, harness=False, overrides=None):
        data = {'test': self.test, 'config': {'tests_directory': str(self.specs),
                'reporting_directory': str(self.report)}, 'base': str(self.base),
                'derive': derive, 'runtime': runtime, 'direct': direct,
                'application': application, 'harness': harness, 'overrides': overrides}
        p = run(['perl', '-I' + str(ROOT / 'perl'), '-e', DRIVER], env=self.env, data=json.dumps(data))
        if p.returncode:
            raise AssertionError(p.stderr + p.stdout)
        return json.loads(p.stdout)

    def cli(self, *args):
        return run([ROOT / 'bin/vigilia', *args], cwd=self.base, env=self.env)

    def journal(self):
        return [json.loads(line) for line in (self.report / 'results.jsonl').read_text().splitlines()]


class ProcessingTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='vigilia-processing-')
        self.addCleanup(temporary.cleanup)
        self.fixture = Fixture(Path(temporary.name))
        self.fixture.offline(derive=True)
        self.fixture.marker.unlink()

    def check_outcome(self, expected, diagnostic='', **kwargs):
        f = self.fixture
        result = f.offline(**kwargs)
        self.assertEqual(result['completed'], 1)
        self.assertEqual(result['ended'], 1)
        self.assertEqual(len(result['errors']), int(expected != 'passed'))
        if expected != 'passed':
            self.assertEqual(result['errors'][0]['outcome'], expected)
        self.assert_evidence(expected, diagnostic)

    def assert_evidence(self, expected, diagnostic=''):
        f = self.fixture
        records = f.journal()
        self.assertEqual(len(records), 1, records)
        self.assertEqual(records[0]['kind'], 'test')
        self.assertEqual(records[0]['status'], expected)
        self.assertEqual(records[0]['requirements'], ['WV-PROCESS-001'])
        counts = json.loads((f.report / 'run.json').read_text())['result_counts']
        self.assertEqual(counts['infrastructure_errors'], 0)
        self.assertEqual(counts['journal_records'], 1)
        if diagnostic:
            self.assertIn(diagnostic, records[0]['error'])
        xml = ET.parse(f.report / 'junit.xml').getroot()
        self.assertEqual(xml.get('tests'), '1')
        self.assertEqual(xml.get('failures'), str(int(expected == 'failed')))
        self.assertEqual(xml.get('errors'), str(int(expected == 'error')))
        for command in ([ROOT / 'bin/vigilia-validate-junit', f.report / 'junit.xml'],
                        [ROOT / 'bin/vigilia-validate-run-metadata', f.report / 'run.json'],
                        [ROOT / 'bin/vigilia-validate-processing', f.report],
                        [sys.executable, ROOT / 'ci/requirements-trace.py', 'generate', f.report, '--catalog', f.catalog]):
            p = run(command)
            self.assertEqual(p.returncode, 0, p.stderr + p.stdout)
        trace = json.loads((f.report / 'requirements-trace.json').read_text())
        self.assertEqual(trace['requirements'][0]['status'], 'verified' if expected == 'passed' else expected)

    def test_match_and_preserve_intermediate_and_rendered_artifacts(self):
        self.check_outcome('passed')
        self.assertEqual(self.fixture.marker.read_text(), 'x')
        self.assertEqual(len(list(self.fixture.report.rglob('reference.txt'))), 2)
        self.assertEqual(len(list(self.fixture.report.rglob('reference.svg'))), 1)

    def test_stage_identity_does_not_depend_on_acquired_filename(self):
        f = self.fixture
        f.test['conversion']['actual']['fetch'][0]['to'] = 'another.capture.raw'
        self.check_outcome('passed')
        index_path, = f.report.rglob('artifact-index.json')
        index = json.loads(index_path.read_text())
        self.assertEqual(index['schema_version'], 1)
        self.assertEqual(index['case'], 'case.module/case')
        self.assertTrue(index['source'].endswith('/another.capture.raw'))
        artifacts = index['artifacts']
        self.assertEqual([x['id'] for x in artifacts], ['normalized', 'figure'])
        self.assertEqual([x['input'] for x in artifacts], [None, 'normalized'])
        self.assertEqual(artifacts[0]['domain'], 'text')
        for artifact in artifacts:
            self.assertTrue((f.report / 'timeline-actual/case.module/case' / artifact['path']).is_file())
        self.assertTrue(artifacts[0]['benchmark_path'].endswith('/reference.txt'))
        self.assertTrue(artifacts[1]['path'].endswith('/reference.svg'))

    def test_explicit_case_id_and_multicomponent_extension(self):
        f = self.fixture
        f.test['conversion']['id'] = 'stable-id'
        f.test['conversion']['chain'][0]['extension'] = 'data.txt'
        f.offline(derive=True)
        self.check_outcome('passed')
        case = f.report / 'timeline-actual/case.module/stable-id'
        self.assertTrue((case / 'derived-and-generated/case.module/stable-id/figure/reference.svg').is_file())
        self.assertTrue((case / 'benchmarks/case.module/stable-id/normalized/reference.data.txt').is_file())

    def test_generic_defaults_are_not_cpu_specific(self):
        del self.fixture.test['conversion']['compare']
        self.check_outcome('error', 'generic comparison requires compare.program and compare.args')
        self.assertFalse(self.fixture.marker.exists())

    def test_generic_acquisition_requires_explicit_fetch(self):
        del self.fixture.test['conversion']['actual']['fetch']
        self.check_outcome('error', 'generic acquisition requires actual.fetch')
        self.assertFalse(self.fixture.marker.exists())

    def test_fetch_validation_precedes_acquisition(self):
        f = self.fixture
        f.test['conversion']['actual']['fetch'].append({'from': str(f.observed), 'to': '../bad'})
        self.check_outcome('error', 'safe relative path')
        self.assertFalse(list(f.report.rglob('reference.raw')))
        self.assertFalse(f.marker.exists())

    def test_overlap_in_fetch_paths_is_rejected(self):
        f = self.fixture
        f.test['conversion']['actual']['fetch'].append({'from': str(f.observed), 'to': '{stem}.raw/child'})
        self.check_outcome('error', 'overlapping fetch destination')
        self.assertFalse(list(f.report.rglob('reference.raw')))

    def test_invalid_case_id_is_error(self):
        self.fixture.test['conversion']['id'] = '../escape'
        self.check_outcome('error', 'conversion.id must be a safe identifier')
        self.assertFalse(self.fixture.marker.exists())

    def test_mismatch_is_one_failed_assertion(self):
        self.fixture.observed.write_text('different\n')
        self.check_outcome('failed', 'failed beyond tolerance')

    def test_missing_reference_is_one_error(self):
        next((self.fixture.base / 'benchmarks').rglob('reference.txt')).unlink()
        self.check_outcome('error', 'committed benchmark not found')
        self.assertFalse(self.fixture.marker.exists())

    def test_missing_acquisition_is_one_error(self):
        self.fixture.observed.unlink()
        self.check_outcome('error', 'failed to fetch')

    def test_converter_failure_is_one_error(self):
        self.fixture.test['conversion']['chain'][0]['program'] = 'false'
        self.check_outcome('error', 'actual conversion failed')

    def test_converter_success_without_output_is_error(self):
        self.fixture.test['conversion']['chain'][0]['program'] = 'true'
        self.check_outcome('error', 'missing or not a regular file')

    def test_comparator_launch_failure_is_error(self):
        self.fixture.test['conversion']['compare']['program'] = 'fixture-nonexistent-comparator'
        self.check_outcome('error', 'comparator execution failed')

    def test_comparator_signal_is_error(self):
        self.fixture.test['conversion']['compare']['program'] = 'fixture-signal'
        self.check_outcome('error', 'comparator execution failed')

    def test_comparator_exit_two_is_error(self):
        self.fixture.executable('fixture-error', '#!/bin/sh\nexit 2\n')
        self.fixture.test['conversion']['compare']['program'] = 'fixture-error'
        self.check_outcome('error', 'comparator execution failed')

    def test_bad_chain_is_error(self):
        self.fixture.test['conversion']['chain'][1]['consumes'] = 'wrong-domain'
        self.check_outcome('error', 'previous stage produces')

    def test_template_exception_is_error(self):
        self.fixture.test['conversion']['chain'][0]['args'] = ['{unknown}', '{output}']
        self.check_outcome('error', 'conversion verification')

    def test_stale_work_directory_is_refused(self):
        (self.fixture.report / 'timeline-actual/case.module/case').mkdir(parents=True)
        self.check_outcome('error', 'actual work directory already exists')
        self.assertFalse(self.fixture.marker.exists())

    def test_direct_failure_does_not_run_conversion(self):
        self.check_outcome('failed', 'direct mismatch', direct={'error': 'direct mismatch'})
        self.assertFalse(self.fixture.marker.exists())

    def test_inspection_and_exclusion_do_not_run_conversion(self):
        f = self.fixture
        f.offline(runtime=False)
        self.assertEqual(f.journal(), [])
        self.assertFalse(f.marker.exists())
        f.test['excluded'] = True
        f.offline()
        self.assertEqual(f.journal(), [])
        self.assertFalse(f.marker.exists())

    def test_reference_only_is_not_runtime_verification(self):
        del self.fixture.test['conversion']['actual']
        self.check_outcome('passed')
        self.assertFalse(self.fixture.marker.exists())


class IdentityTests(unittest.TestCase):
    def test_case_collisions_and_invalid_paths(self):
        driver = r'''use Neurospaces::Tester::Processing;
my $p = 'Neurospaces::Tester::Processing';
my $modules = [{name => 'a.module.yml', command_definitions => [{command_tests => [
    {name => 'a b', conversion => {}}, {name => 'a_b', conversion => {}}]}]}];
eval { Neurospaces::Tester::Processing::validate_cases($modules) };
die 'collision not detected' unless $@ =~ /duplicate processing case/;
die 'runtime collision not detected' unless Neurospaces::Tester::Processing::case_collisions($modules)->{'a.module/a_b'};
$modules->[0]->{command_definitions}->[0]->{command_tests}->[1]->{conversion}->{id} = 'unique';
Neurospaces::Tester::Processing::validate_cases($modules);
for my $path ('/absolute', '../x', 'a//b', './x', 'a/../b', 'a/') {
    die "unsafe path accepted: $path" if Neurospaces::Tester::Processing::relative_path($path);
}
die 'valid path rejected' unless Neurospaces::Tester::Processing::relative_path('capture/raw.data');
'''
        result = run(['perl', '-I' + str(ROOT / 'perl'), '-e', driver])
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_publication_never_uses_another_cases_artifact(self):
        with tempfile.TemporaryDirectory() as work:
            base = Path(work)
            other = base / 'different/case/figure/reference.svg'
            other.parent.mkdir(parents=True)
            other.write_text('<svg/>')
            driver = 'use Neurospaces::Tester::Processing;\n' + function('_tldoc_find_actual') + r'''
my $path = _tldoc_find_actual($ARGV[0], 'case.module/case', 'reference', {name => 'figure', ext => 'svg'});
print $path // 'missing';
'''
            result = run(['perl', '-I' + str(ROOT / 'perl'), '-e', driver, base])
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout, 'missing')
            exact = base / 'timeline-actual/case.module/case/derived-and-generated/case.module/case/figure/reference.svg'
            exact.parent.mkdir(parents=True)
            exact.write_text('<svg/>')
            result = run(['perl', '-I' + str(ROOT / 'perl'), '-e', driver, base])
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout, str(exact))
            alternative = base / 'case.module/case/figure/reference.svg'
            alternative.parent.mkdir(parents=True)
            alternative.write_text('<svg/>')
            result = run(['perl', '-I' + str(ROOT / 'perl'), '-e', driver, base])
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('ambiguous observed artifact', result.stderr)

    def test_legacy_cpu_chain_uses_compatibility_defaults(self):
        with tempfile.TemporaryDirectory() as work:
            f = Fixture(Path(work))
            capture = """Test options: CPU=1 priority=80 runtime=5 ms deadline=5 ms period=20 ms duration=1000 ms wait=no
Observed >1 ms execution gaps: 2
  gap[00] =   15.125 ms
  gap[01] =   15.135 ms  (sample timeline 35.136 ms)
"""
            f.reference.write_text(capture)
            (f.base / 'capture.trace').write_text(capture)
            (f.base / 'capture.log').write_text('legacy sibling log')
            f.env['PATH'] = str(ROOT / 'bin') + os.pathsep + f.env['PATH']
            f.test['conversion'] = {'type': 'linux-cpu-timeline', 'input': str(f.reference),
                                    'options': {'format': 'gaplog'},
                                    'actual': {'base': str(f.base / 'capture')},
                                    'tolerance': {'default_ms': 0.1}}
            f.offline(derive=True)
            result = f.offline()
            self.assertEqual(result['errors'], [])
            self.assertEqual(f.journal()[0]['status'], 'passed')
            self.assertTrue(list(f.report.rglob('reference.cpu-timeline')))
            self.assertTrue(list(f.report.rglob('reference.svg')))


def checkpoint_fixture(f):
    """Two reference checkpoints, followed by an observed residual diagnostic."""
    conversion = f.test['conversion']
    del conversion['compare']
    conversion['chain'] = [
        {'name': 'normalize', 'program': 'fixture-copy', 'args': ['{input}', '{output}'],
         'consumes': 'raw-text', 'produces': 'text', 'extension': 'txt', 'benchmark': True},
        {'name': 'second', 'program': 'fixture-copy', 'args': ['{input}', '{output}'],
         'consumes': 'text', 'produces': 'second-text', 'extension': 'txt', 'benchmark': True},
        {'name': 'diagnostic', 'program': 'fixture-diagnostic', 'args': ['{input}', '{output}'],
         'input': 'residual', 'observed_only': True, 'consumes': 'residual-text',
         'produces': 'svg', 'extension': 'svg', 'render': {'media_type': 'image/svg+xml'}},
    ]
    # Deliberately declare the second checkpoint first to exercise chain order.
    conversion['comparisons'] = [
        {'name': 'residual', 'subject': 'second', 'program': 'fixture-compare',
         'args': ['{expected}', '{actual}', '{output}'],
         'output': {'produces': 'residual-text', 'extension': 'txt'}, 'on_mismatch': 'continue'},
        {'name': 'first', 'subject': 'normalize', 'program': 'fixture-first',
         'args': ['{expected}', '{actual}'], 'on_mismatch': 'continue'},
    ]
    f.executable('fixture-first', '#!/bin/sh\nprintf first >> "$VIGILIA_PROCESSING_ROOT/order"\ntest "$(cat "$VIGILIA_PROCESSING_ROOT/converter-called")" = x || exit 2\ncmp "$1" "$2"\n')
    f.executable('fixture-compare', '#!/bin/sh\nprintf second >> "$VIGILIA_PROCESSING_ROOT/order"\ntest "$(cat "$VIGILIA_PROCESSING_ROOT/converter-called")" = xx || exit 2\ncp -- "$2" "$3" || exit 2\ncmp "$1" "$2"\n')
    f.executable('fixture-diagnostic', '#!/bin/sh\nprintf render >> "$VIGILIA_PROCESSING_ROOT/order"\ntest -f "$1" || exit 2\nprintf \'<svg xmlns="http://www.w3.org/2000/svg"><text>%s</text></svg>\' "$(cat "$1")" > "$2"\n')
    return conversion


class CheckpointTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='vigilia-checkpoints-')
        self.addCleanup(temporary.cleanup)
        self.fixture = Fixture(Path(temporary.name))
        self.conversion = checkpoint_fixture(self.fixture)
        self.fixture.offline(derive=True)
        self.assertFalse((self.fixture.base / 'order').exists())
        self.assertEqual(len(list((self.fixture.base / 'benchmarks').rglob('reference.txt'))), 2)
        self.assertFalse(list((self.fixture.base / 'derived-and-generated').rglob('reference.svg')))
        self.fixture.marker.unlink()

    def verify(self, outcome, statuses, order):
        f = self.fixture
        checker = ProcessingTests()
        checker.fixture = f
        checker.check_outcome(outcome)
        record_path, = f.report.rglob('comparison-results.json')
        report = json.loads(record_path.read_text())
        self.assertEqual(report['status'], outcome)
        self.assertEqual([r['name'] for r in report['comparisons']], ['first', 'residual'])
        self.assertEqual([r['status'] for r in report['comparisons']], statuses)
        self.assertEqual((f.base / 'order').read_text() if (f.base / 'order').exists() else '', order)
        return report

    def test_multiple_matches_and_residual_diagnostic(self):
        self.verify('passed', ['passed', 'passed'], 'firstsecondrender')
        f = self.fixture
        index_path, = f.report.rglob('artifact-index.json')
        index = json.loads(index_path.read_text())
        self.assertEqual([a['id'] for a in index['artifacts']], ['normalize', 'second', 'residual', 'diagnostic'])
        self.assertEqual(index['artifacts'][-1]['input'], 'residual')
        self.assertEqual(index['artifacts'][-2]['kind'], 'comparison')
        self.assertEqual(ET.parse(index_path.parent / 'diagnostic/reference.svg').getroot()[0].text, 'expected')

    def test_mismatch_continues_and_is_not_masked_by_render(self):
        self.fixture.observed.write_text('different\n')
        self.verify('failed', ['failed', 'failed'], 'firstsecondrender')
        self.assertEqual(ET.parse(next(self.fixture.report.rglob('reference.svg'))).getroot()[0].text, 'different')

    def test_later_matching_comparison_does_not_mask_mismatch(self):
        self.fixture.observed.write_text('different\n')
        self.fixture.executable('fixture-match', '#!/bin/sh\nprintf second >> "$VIGILIA_PROCESSING_ROOT/order"\ncp -- "$2" "$3"\n')
        self.conversion['comparisons'][0]['program'] = 'fixture-match'
        self.verify('failed', ['failed', 'passed'], 'firstsecondrender')

    def test_observed_only_tail_can_consume_last_derivation(self):
        stage = self.conversion['chain'][-1]
        del stage['input']
        stage['consumes'] = 'second-text'
        self.verify('passed', ['passed', 'passed'], 'firstsecondrender')
        index = json.loads(next(self.fixture.report.rglob('artifact-index.json')).read_text())
        self.assertEqual(index['artifacts'][-1]['input'], 'second')

    def test_mismatch_stops_by_default(self):
        self.fixture.observed.write_text('different\n')
        del self.conversion['comparisons'][1]['on_mismatch']
        self.verify('failed', ['failed', 'not-run'], 'first')
        self.assertFalse(list(self.fixture.report.rglob('reference.svg')))
        self.assertEqual(self.fixture.marker.read_text(), 'x')
        index = json.loads(next(self.fixture.report.rglob('artifact-index.json')).read_text())
        self.assertEqual(index['stopped_at_checkpoint'], 1)

    def test_error_stops_even_when_continue_requested(self):
        self.conversion['comparisons'][1]['program'] = 'fixture-signal'
        self.verify('error', ['error', 'not-run'], '')
        self.assertFalse(list(self.fixture.report.rglob('reference.svg')))

    def test_mismatch_then_processing_error_preserves_first_verdict(self):
        self.fixture.observed.write_text('different\n')
        self.conversion['chain'][1]['program'] = 'false'
        self.verify('error', ['failed', 'not-run'], 'first')
        self.assertIn('failed beyond tolerance', self.fixture.journal()[0]['error'])

    def test_missing_comparison_output_is_error_even_if_verdict_matches(self):
        self.conversion['comparisons'][0]['program'] = 'true'
        report = self.verify('error', ['passed', 'error'], 'first')
        self.assertEqual(report['comparisons'][1]['verdict'], 'passed')
        self.assertIn('output missing', report['comparisons'][1]['error'])
        self.assertFalse(list(self.fixture.report.rglob('reference.svg')))

    def test_duplicate_comparison_refused_before_acquisition(self):
        self.conversion['comparisons'][1]['name'] = 'residual'
        checker = ProcessingTests(); checker.fixture = self.fixture
        checker.check_outcome('error', 'duplicate comparison name')
        self.assertFalse(self.fixture.marker.exists())

    def test_observed_only_domain_mismatch_refused(self):
        self.conversion['chain'][-1]['consumes'] = 'wrong-domain'
        checker = ProcessingTests(); checker.fixture = self.fixture
        checker.check_outcome('error', 'consumes incompatible domain')
        self.assertFalse(self.fixture.marker.exists())

    def test_legacy_and_checkpoint_contracts_mutually_exclusive(self):
        self.conversion['compare'] = {'program': 'cmp', 'args': ['{expected}', '{actual}']}
        checker = ProcessingTests(); checker.fixture = self.fixture
        checker.check_outcome('error', 'mutually exclusive')
        self.assertFalse(self.fixture.marker.exists())

    def test_missing_second_benchmark_refused_before_first_checkpoint(self):
        next((self.fixture.base / 'benchmarks').rglob('second/reference.txt')).unlink()
        checker = ProcessingTests(); checker.fixture = self.fixture
        checker.check_outcome('error', 'committed benchmark not found')
        self.assertFalse(self.fixture.marker.exists())


def graph_fixture(f):
    """One source forks into two outputs, with a second acquired source and a join."""
    c = f.test['conversion']
    del c['chain']; del c['compare']
    c['source_domain'] = 'raw-text'
    (f.base / 'reference-extra.txt').write_text('extra\n')
    (f.base / 'observed-extra.txt').write_text('extra\n')
    c['sources'] = {'extra': {'input': str(f.base / 'reference-extra.txt'), 'produces': 'extra-text'}}
    c['actual']['fetch'].append({'from': str(f.base / 'observed-extra.txt'), 'to': 'extra.txt', 'source': 'extra'})
    def port(artifact, consumes):
        return {'artifact': artifact, 'consumes': consumes}
    def out(domain, benchmark=False):
        return {'produces': domain, 'extension': 'txt', 'benchmark': benchmark}
    c['graph'] = [
        {'name': 'join', 'program': 'fixture-join', 'inputs': {'a': port('left', 'text'), 'b': port('right', 'text'), 'c': port('extra', 'extra-text')},
         'outputs': {'combined': out('combined-text', True)}, 'args': ['{input.a}', '{input.b}', '{input.c}', '{output.combined}']},
        {'name': 'diagnose', 'observed_only': True, 'program': 'fixture-copy', 'inputs': {'residual': port('residual', 'residual-text')},
         'outputs': {'diagnostic': out('diagnostic-text')}, 'args': ['{input.residual}', '{output.diagnostic}']},
        {'name': 'split', 'program': 'fixture-split', 'inputs': {'raw': port('source', 'raw-text')},
         'outputs': {'left': out('text', True), 'right': out('text', True)}, 'args': ['{input.raw}', '{output.left}', '{output.right}']},
        {'name': 'independent', 'program': 'fixture-copy', 'inputs': {'raw': port('extra', 'extra-text')},
         'outputs': {'independent-result': out('extra-text', True)}, 'args': ['{input.raw}', '{output.independent-result}']},
    ]
    c['comparisons'] = [
        {'name': 'combined-check', 'subject': 'combined', 'program': 'cmp', 'args': ['{expected}', '{actual}'], 'on_mismatch': 'continue'},
        {'name': 'residual', 'subject': 'left', 'program': 'fixture-residual', 'args': ['{expected}', '{actual}', '{output}'], 'output': out('residual-text'), 'on_mismatch': 'continue'},
        {'name': 'independent-check', 'subject': 'independent-result', 'program': 'cmp', 'args': ['{expected}', '{actual}']},
    ]
    f.executable('fixture-split', '#!/bin/sh\ncp "$1" "$2" && cp "$1" "$3"\n')
    f.executable('fixture-join', '#!/bin/sh\ncat "$1" "$2" "$3" > "$4"\n')
    f.executable('fixture-residual', '#!/bin/sh\ncp "$2" "$3" || exit 2\ncmp "$1" "$2"\n')
    return c


class GraphTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix='vigilia-graph-')
        self.addCleanup(temp.cleanup)
        self.f = Fixture(Path(temp.name)); self.c = graph_fixture(self.f)
        self.f.offline(derive=True)
        if self.f.marker.exists(): self.f.marker.unlink()

    def verify(self, outcome):
        checker = ProcessingTests(); checker.fixture = self.f
        checker.check_outcome(outcome)
        index, = self.f.report.rglob('artifact-index.json')
        comparison, = self.f.report.rglob('comparison-results.json')
        return json.loads(index.read_text()), json.loads(comparison.read_text())

    def test_graph_join_and_multiple_outputs(self):
        index, comparison = self.verify('passed')
        self.assertEqual([n['name'] for n in index['nodes']], ['split', 'join', 'diagnose', 'independent'])
        self.assertEqual([n['status'] for n in index['nodes']], ['passed'] * 4)
        self.assertEqual([c['status'] for c in comparison['comparisons']], ['passed'] * 3)
        self.assertEqual(next(self.f.report.rglob('combined/reference.txt')).read_text(), 'expected\nexpected\nextra\n')
        self.assertEqual(next(a for a in index['artifacts'] if a['id'] == 'combined')['inputs'], {'a': 'left', 'b': 'right', 'c': 'extra'})
        self.assertFalse(list((self.f.base / 'derived-and-generated').rglob('diagnostic/reference.txt')))

    def test_graph_mismatch_continues(self):
        self.f.observed.write_text('different\n')
        _, comparison = self.verify('failed')
        self.assertEqual([c['status'] for c in comparison['comparisons']], ['failed', 'failed', 'passed'])
        self.assertEqual(next(self.f.report.rglob('diagnostic/reference.txt')).read_text(), 'different\n')

    def test_graph_failed_node_blocks_dependents_but_not_independent(self):
        self.c['on_error'] = 'continue-independent'
        self.f.executable('fixture-split', '#!/bin/sh\ncp "$1" "$2"\n')
        index, comparison = self.verify('error')
        self.assertEqual([n['status'] for n in index['nodes']], ['error', 'blocked', 'blocked', 'passed'])
        self.assertEqual([c['status'] for c in comparison['comparisons']], ['not-run', 'not-run', 'passed'])
        self.assertNotIn('left', [a['id'] for a in index['artifacts']])

    def test_graph_comparator_error_blocks_only_residual(self):
        self.c['on_error'] = 'continue-independent'
        self.f.executable('fixture-residual', '#!/bin/sh\nexit 2\n')
        index, comparison = self.verify('error')
        self.assertEqual([n['status'] for n in index['nodes']], ['passed', 'passed', 'blocked', 'passed'])
        self.assertEqual([c['status'] for c in comparison['comparisons']], ['error', 'passed', 'passed'])
        self.assertEqual(index['status'], 'error')

    def test_graph_default_error_stops(self):
        self.f.executable('fixture-split', '#!/bin/sh\nexit 2\n')
        index, comparison = self.verify('error')
        self.assertEqual([n['status'] for n in index['nodes']], ['error', 'not-run', 'not-run', 'not-run'])
        self.assertEqual([c['status'] for c in comparison['comparisons']], ['not-run'] * 3)

    def invalid(self, text):
        checker = ProcessingTests(); checker.fixture = self.f
        checker.check_outcome('error', text)
        self.assertFalse(self.f.marker.exists())
        self.assertFalse(list(self.f.report.rglob('reference.txt')))

    def test_graph_cycle_refused(self):
        self.c['graph'][2]['inputs']['raw'] = {'artifact': 'combined', 'consumes': 'combined-text'}
        self.invalid('cyclic graph')

    def test_graph_unknown_input_refused(self):
        self.c['graph'][0]['inputs']['a']['artifact'] = 'missing'
        self.invalid('unknown graph artifact')

    def test_graph_domain_mismatch_refused(self):
        self.c['graph'][0]['inputs']['a']['consumes'] = 'wrong'
        self.invalid('incompatible domain')

    def test_graph_reference_cannot_consume_comparison_artifact(self):
        del self.c['graph'][1]['observed_only']
        self.invalid('depends on observed-only artifact')

    def test_graph_duplicate_artifact_refused(self):
        self.c['graph'][3]['outputs']['left'] = {'produces': 'text', 'extension': 'txt'}
        self.invalid('duplicate graph artifact')

    def test_graph_bad_template_refused_before_processing(self):
        self.c['graph'][0]['args'][0] = '{input.absent}'
        self.invalid('undefined placeholder')

    def test_graph_mismatch_stop_blocks_all_later_nodes(self):
        self.c['comparisons'][1]['on_mismatch'] = 'stop'
        self.f.observed.write_text('different\n')
        index, comparison = self.verify('failed')
        self.assertEqual([n['status'] for n in index['nodes']], ['passed', 'not-run', 'not-run', 'not-run'])
        self.assertEqual([c['status'] for c in comparison['comparisons']], ['failed', 'not-run', 'not-run'])

    def test_graph_reference_input_cannot_be_overwritten(self):
        existing, = (self.f.base / 'derived-and-generated').rglob('left/reference.txt')
        self.c['input'] = str(existing)
        original = existing.read_bytes()
        with self.assertRaisesRegex(AssertionError, 'destination aliases an available input artifact'):
            self.f.offline(derive=True)
        self.assertEqual(existing.read_bytes(), original)

    def test_graph_missing_named_acquisition_refused(self):
        self.c['actual']['fetch'].pop()
        self.invalid('missing graph source')


class ParameterTests(unittest.TestCase):
    @staticmethod
    def configure(f, graph=True):
        c = graph_fixture(f) if graph else f.test['conversion']
        literal = '<script>alert(1)</script> {output} $(touch NEVER-CREATED); *'
        c['parameters'] = {'processing': {
            'count': {'type': 'integer', 'default': 4, 'minimum': 1, 'maximum': 8},
            'rate': {'type': 'number', 'default': 1.25, 'minimum': 0, 'unit': 'Hz'},
            'enabled': {'type': 'boolean', 'default': False},
            'label': {'type': 'string', 'default': literal, 'description': 'Literal data'},
            'mode': {'type': 'enum', 'default': 'fast', 'choices': ['fast', 'slow']},
        }}
        args = [{'parameter': 'processing.' + name} for name in c['parameters']['processing']]
        if graph:
            c['graph'][2]['args'].extend(args)
            c['comparisons'][1]['args'].append({'parameter': 'processing.enabled'})
            c['graph'][1]['args'].append({'parameter': 'processing.label'})
        else:
            c['chain'][0]['args'].extend(args)
        return c, literal

    def valid(self, *args):
        p = run([ROOT / 'bin/vigilia-validate-processing', *args])
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)

    def test_graph_and_chain_record_literal_typed_arguments(self):
        for graph in (True, False):
            with self.subTest(graph=graph), tempfile.TemporaryDirectory() as work:
                f = Fixture(Path(work))
                c, literal = self.configure(f, graph)
                # Record actual child argv as well as native provenance; no
                # shell invocation or template rescanning may change data.
                target = 'fixture-split' if graph else 'fixture-copy'
                f.executable(target, '#!/usr/bin/env python3\n'
                    'import json, os, shutil, sys\n'
                    'from pathlib import Path\n'
                    'shutil.copyfile(sys.argv[1], sys.argv[2])\n'
                    + ('shutil.copyfile(sys.argv[1], sys.argv[3])\n' if graph else '') +
                    f'Path(os.environ["VIGILIA_PROCESSING_ROOT"], "child-argv").write_text(json.dumps(sys.argv[{4 if graph else 3}:]))\n')
                original = json.dumps(c, sort_keys=True)
                f.offline(derive=True)
                ref, = (f.base / 'derived-and-generated').rglob('processing-provenance.json')
                self.valid(f.base, '--reference', ref.relative_to(f.base))
                reference = json.loads(ref.read_text())
                expected = ['4', '1.25', 'false', literal, 'fast']
                self.assertEqual(json.loads((f.base / 'child-argv').read_text()), expected)
                ProcessingTests.check_outcome(self._checker(f), 'passed')
                self.assertEqual(json.dumps(c, sort_keys=True), original)
                self.valid(f.report)
                observed, = f.report.rglob('processing-provenance.json')
                record = json.loads(observed.read_text())
                parameters = record['parameters']['processing']
                self.assertEqual(record['parameters'], reference['parameters'])
                self.assertIs(type(parameters['count']['value']), int)
                self.assertIs(type(parameters['rate']['value']), float)
                self.assertIs(parameters['enabled']['value'], False)
                self.assertEqual(parameters['label']['value'], literal)
                self.assertEqual(next(s for s in record['steps'] if s['name'] == ('split' if graph else 'normalized'))['argv'][-5:], expected)
                # Publication reads retained data only and escapes markup.
                output = f.base / 'publication'
                p = run([ROOT / 'bin/vigilia-publish-processing', '--report', f.report,
                         '--reference-base', f.base, '--output-directory', output])
                self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
                html = (output / 'index.html').read_text()
                self.assertIn('Recorded typed processing parameters', html)
                self.assertIn('processing.rate', html)
                self.assertIn('&lt;script&gt;alert(1)&lt;/script&gt;', html)
                self.assertNotIn('<script>alert(1)</script>', html)
                if graph:
                    self.assertIn('comparison residual (argv[4], not run)', html)
                    self.assertIn('comparison residual (argv[4], recorded)', html)

    @staticmethod
    def _checker(f):
        checker = ProcessingTests()
        checker.fixture = f
        return checker

    def test_invalid_declarations_refused_before_acquisition(self):
        variants = [
            (lambda c: c['parameters']['processing']['count'].update(default=9), 'violates maximum'),
            (lambda c: c['parameters']['processing']['rate'].update(default='NaN'), 'finite number'),
            (lambda c: c['parameters']['processing']['rate'].update(default='1e9999'), 'numeric range'),
            (lambda c: c['parameters']['processing']['rate'].update(default='1e-9999'), 'numeric range'),
            (lambda c: c['parameters']['processing']['count'].update(default=1.5), 'finite integer'),
            (lambda c: c['parameters']['processing']['enabled'].update(default='maybe'), 'must be boolean'),
            (lambda c: c['parameters']['processing']['mode'].update(choices=['slow']), 'not a declared choice'),
            (lambda c: c['parameters']['processing']['mode'].update(choices=['fast', 'fast']), 'duplicate choices'),
            (lambda c: c['parameters']['processing']['label'].update(default='bad\x00value'), 'control characters'),
            (lambda c: c['parameters']['processing']['label'].update(minimum=1), 'bounds require'),
            (lambda c: c['parameters']['processing']['count'].update(unknown=1), 'unknown field'),
            (lambda c: c['parameters'].update(application={}), 'only a nonempty processing namespace'),
            (lambda c: c['graph'][2]['args'].append({'parameter': 'processing.missing'}), 'unknown processing parameter'),
            (lambda c: c['graph'][2]['args'].append({'parameter': 'processing.count', 'extra': 1}), 'binding must be'),
            (lambda c: c['parameters']['processing'].update(unused={'type': 'string', 'default': 'x'}), 'unused processing parameter'),
        ]
        for change, message in variants:
            with self.subTest(message=message), tempfile.TemporaryDirectory() as work:
                f = Fixture(Path(work)); c, _ = self.configure(f)
                change(c)
                self._checker(f).check_outcome('error', message)
                self.assertFalse(f.marker.exists())
                self.assertFalse((f.report / 'timeline-actual').exists())

    def test_validator_refuses_parameter_and_binding_tampering(self):
        import copy
        with tempfile.TemporaryDirectory() as work:
            f = Fixture(Path(work)); self.configure(f)
            f.offline(derive=True); f.offline()
            path, = f.report.rglob('processing-provenance.json')
            record = json.loads(path.read_text())
            self.valid(f.report)
            for change in (
                lambda p: p['count'].update(value=3),
                lambda p: p['count'].update(maximum=3),
                lambda p: p['enabled'].update(value=0),
                lambda p: p['mode'].update(choices=['slow']),
                lambda p: p['label'].update(argument='forged'),
                lambda p: p['count']['bindings'][0].update(argv_index=1),
                lambda p: p['count']['bindings'][0].update(name='absent'),
                lambda p: p['count']['bindings'].append(copy.deepcopy(p['count']['bindings'][0])),
            ):
                damaged = copy.deepcopy(record)
                change(damaged['parameters']['processing'])
                path.write_text(json.dumps(damaged))
                p = run([ROOT / 'bin/vigilia-validate-processing', f.report])
                self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
                self.assertIn('parameter', p.stderr)

    def test_publication_distinguishes_different_reference_parameter_records(self):
        with tempfile.TemporaryDirectory() as work:
            f = Fixture(Path(work)); c, _ = self.configure(f)
            f.offline(derive=True)
            c['parameters']['processing']['label']['default'] = 'another declared label'
            # The fixture ignores this label for its measured value. Runtime
            # comparisons still use the existing benchmark. No applicability
            # claim is made for the separately produced reference record.
            self._checker(f).check_outcome('passed')
            output = f.base / 'publication'
            p = run([ROOT / 'bin/vigilia-publish-processing', '--report', f.report,
                     '--reference-base', f.base, '--output-directory', output])
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
            html = (output / 'index.html').read_text()
            self.assertIn('Reference and observed parameter records differ', html)
            self.assertIn('Native assertion outcome: passed', html)

    def test_reference_declared_bindings_need_not_all_execute(self):
        with tempfile.TemporaryDirectory() as work:
            f = Fixture(Path(work)); self.configure(f)
            f.offline(derive=True)
            record, = (f.base / 'derived-and-generated').rglob('processing-provenance.json')
            self.valid(f.base, '--reference', record.relative_to(f.base))
            data = json.loads(record.read_text())
            self.assertTrue(any(b['reference'] == 0 for b in data['parameters']['processing']['label']['bindings']))
            self.assertFalse(any(s['name'] == 'diagnose' for s in data['steps']))


    def test_parameter_inspector_does_not_execute_and_invalidates_stale_output(self):
        start = SOURCE.index('package Heterarch::Test::Output::Formatter::Domains;')
        formatter = SOURCE[start:SOURCE.index('package Heterarch::Test::Output::Formatter::YAML::Modules;', start)]
        driver = r'''
use strict;
use warnings;
use JSON::PP;
use Neurospaces::Tester::Processing ();
our $global_config = { reporting_directory => $ENV{VIGILIA_PROCESSING_ROOT} };
our $global_processing_case_collisions = {};
our $global_conversion_chains = {};
our $global_conversion_type_2_package = {};
my $global_test_report = {};
''' + PACKAGES + '\npackage main;\n' + function('_resolve_conversion_object') + '\n' + formatter + r'''
package Heterarch::Test::Output::Summarizer;
sub ex_cd_start { die 'unexpected runtime command startup' }
package ParameterReporter;
sub report_message_info_no_rulers { print $_[2] }
package ParameterContext;
sub get_module_definition { return {name => 'example.module.yml', command_definitions => [$_[0]->{command}]} }
sub get_command_definition { return $_[0]->{command} }
package main;
my $obj = bless { execution_context => bless({reporter => bless({}, 'ParameterReporter')}, 'ParameterContext') },
    'Heterarch::Test::Output::Formatter::Parameters';
$obj->ex_cd_start();
my $input = JSON::PP::decode_json(do { local $/; <STDIN> });
$obj->{execution_context}->{command} = $input->{application};
my $result = $obj->ex_ct_run({name => 'selected', conversion => $input->{conversion}});
$obj->ex_ct_run({name => 'second-assertion'}) unless $result->{error};
$obj->ex_terminate();
if ($result->{error}) { print STDERR $result->{error}; exit 1 }
'''
        with tempfile.TemporaryDirectory() as work:
            f = Fixture(Path(work)); c, _ = self.configure(f)
            command, expected = ApplicationParameterTests.configure(f)
            manifest = f.base / 'processing-parameters.json'
            def invoke():
                return run(['perl', '-I' + str(ROOT / 'perl'), '-e', driver], env=f.env, data=json.dumps({'conversion': c, 'application': command}))
            p = invoke()
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
            data = json.loads(manifest.read_text())
            self.assertEqual(data['schema_version'], 1)
            case, = data['cases']
            self.assertEqual(case['case'], 'example.module/selected')
            application, = data['commands']
            self.assertEqual(application['command_definition_path'], 'command-0001')
            self.assertEqual(application['argv'], [command['command'], *expected])
            self.assertFalse((f.base / 'app-argv').exists())
            self.assertIs(case['parameters']['processing']['enabled']['value'], False)
            self.assertFalse(f.marker.exists())
            self.assertFalse((f.base / 'derived-and-generated').exists())
            c['parameters']['processing']['count']['default'] = 999
            p = invoke()
            self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
            self.assertFalse(manifest.exists())
            self.assertFalse(f.marker.exists())

            c['parameters']['processing']['count']['default'] = 4
            self.assertEqual(invoke().returncode, 0)
            command['parameters']['application']['amplitude']['default'] = 999
            p = invoke()
            self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
            self.assertFalse(manifest.exists())
            self.assertFalse((f.base / 'app-argv').exists())


class ProvenanceTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='vigilia-provenance-')
        self.addCleanup(temporary.cleanup)
        self.f = Fixture(Path(temporary.name))

    def generate(self, *, mismatch=False, policy=None, graph=False):
        f = self.f
        if graph:
            graph_fixture(f)
        if policy is not None:
            f.test['conversion']['provenance'] = {'external_inputs': policy}
        f.offline(derive=True)
        if mismatch:
            f.observed.write_text('different\n')
        f.offline()
        self.record_path, = f.report.rglob('processing-provenance.json')
        self.record = json.loads(self.record_path.read_text())
        return self.record

    def invoke(self, *args, succeeds=True):
        p = run([ROOT / 'bin/vigilia-validate-processing', *args])
        self.assertEqual(p.returncode, 0 if succeeds else 1, p.stdout + p.stderr)
        return p

    def rewrite(self):
        self.record_path.write_text(json.dumps(self.record))

    def test_reference_and_runtime_are_relocatable_and_sealable(self):
        f = self.f
        record = self.generate()
        self.invoke(f.base, '--reference', 'derived-and-generated/case.module/case/processing-provenance.json')
        self.assertEqual(record['status'], 'passed')
        self.assertEqual(record['run_id'], f.journal()[0]['run_id'])
        self.assertEqual(record['assertion_id'], f.journal()[0]['id'])
        self.assertEqual([s['kind'] for s in record['steps']],
                         ['acquisition', 'derivation', 'benchmark', 'derivation', 'comparison'])
        self.assertEqual(len(record['steps'][1]['program']['sha256']), 64)
        self.assertGreaterEqual(record['steps'][1]['duration_seconds'], 0)
        expected = record['steps'][-1]['inputs']['expected']
        self.assertEqual(expected['retention'], 'snapshot')
        self.assertTrue((self.record_path.parent / expected['path']).is_file())
        for action in ('seal', 'verify'):
            p = run([ROOT / 'bin/vigilia-evidence', action, f.report])
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        moved = f.base / 'relocated-report'
        shutil.copytree(f.report, moved)
        shutil.rmtree(f.base / 'benchmarks')
        f.reference.unlink(); f.observed.unlink()
        self.invoke(moved, '--require-snapshots')
        p = run([ROOT / 'bin/vigilia-evidence', 'verify', moved])
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)

    def test_graph_mismatch_is_valid_evidence(self):
        record = self.generate(graph=True, mismatch=True)
        self.assertEqual(record['status'], 'failed')
        self.assertIn('failed', [s['status'] for s in record['steps'] if s['kind'] == 'comparison'])
        self.assertTrue(any(len(s['outputs']) == 2 for s in record['steps'] if s['kind'] == 'derivation'))
        self.invoke(self.f.report)
        p = run([ROOT / 'bin/vigilia-evidence', 'seal', self.f.report])
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)

    def test_external_digest_only_is_explicit(self):
        record = self.generate(policy='digest-only')
        expected = record['steps'][-1]['inputs']['expected']
        self.assertEqual(expected['retention'], 'digest-only')
        self.assertNotIn('path', expected)
        self.assertFalse((self.record_path.parent / 'processing-snapshots').exists())
        self.invoke(self.f.report)
        self.invoke(self.f.report, '--require-snapshots', succeeds=False)

    def test_output_tampering_is_refused_before_sealing(self):
        self.generate()
        path = self.record['steps'][1]['outputs']['normalized']['path']
        (self.record_path.parent / path).write_text('tampered\n')
        self.invoke(self.f.report, succeeds=False)
        p = run([ROOT / 'bin/vigilia-evidence', 'seal', self.f.report])
        self.assertNotEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertFalse((self.f.report / 'evidence-manifest.json').exists())

    def test_missing_snapshot_and_symlink_are_refused(self):
        self.generate()
        path = self.record_path.parent / self.record['steps'][-1]['inputs']['expected']['path']
        path.unlink()
        self.invoke(self.f.report, succeeds=False)
        path.symlink_to(self.f.reference)
        self.invoke(self.f.report, succeeds=False)

    def test_running_record_and_wrong_run_are_refused(self):
        self.generate()
        self.record['status'] = 'running'; self.rewrite()
        self.invoke(self.f.report, succeeds=False)
        self.record['status'] = 'passed'; self.record['run_id'] = 'another-run'; self.rewrite()
        self.invoke(self.f.report, succeeds=False)

    def test_unlinked_record_and_missing_record_are_refused(self):
        self.generate()
        path = self.f.report / 'results.jsonl'
        original = path.read_text()
        entry = json.loads(original); del entry['processing_provenance']
        path.write_text(json.dumps(entry) + '\n')
        self.invoke(self.f.report, succeeds=False)
        path.write_text(original); self.record_path.unlink()
        self.invoke(self.f.report, succeeds=False)

    def test_error_retains_operation_without_crediting_missing_output(self):
        self.f.offline(derive=True)
        self.f.test['conversion']['chain'][0]['program'] = 'true'
        self.f.offline()
        path, = self.f.report.rglob('processing-provenance.json')
        record = json.loads(path.read_text())
        self.assertEqual(record['status'], 'error')
        self.assertEqual(record['steps'][-1]['status'], 'error')
        self.assertEqual(record['steps'][-1]['outputs'], {})
        self.invoke(self.f.report)

    def test_input_mutation_is_error_not_verified_behavior(self):
        self.f.offline(derive=True)
        self.f.executable('mutate', '#!/bin/sh\ncp "$1" "$2"\nprintf changed > "$1"\n')
        self.f.test['conversion']['chain'][0]['program'] = 'mutate'
        self.f.offline()
        self.assertEqual(self.f.journal()[0]['status'], 'error')
        path, = self.f.report.rglob('processing-provenance.json')
        self.assertIn('integrity_error', json.loads(path.read_text()))
        self.invoke(self.f.report, succeeds=False)

    def test_declared_script_is_preserved_and_transport_arguments_are_expanded(self):
        f = self.f
        script = f.base / 'support.py'
        script.write_text('print("support")\n')
        f.test['conversion']['provenance'] = {'inputs': {'script': str(script)}}
        f.test['conversion']['actual']['transport'] = {'mode': 'copy', 'args': ['cp', '{from}', '{to}']}
        record = self.generate()
        entry = record['declared_inputs']['script']
        self.assertEqual(entry['retention'], 'snapshot')
        self.assertEqual((self.record_path.parent / entry['path']).read_bytes(), script.read_bytes())
        acquisition = record['steps'][0]
        self.assertEqual(acquisition['argv'][0], 'cp')
        self.assertEqual(acquisition['argv'][1], str(f.observed))
        self.assertEqual(len(acquisition['program']['sha256']), 64)
        self.invoke(f.report, '--require-snapshots')

    def test_missing_declared_script_is_an_execution_error(self):
        f = self.f
        f.offline(derive=True)
        f.test['conversion']['provenance'] = {'inputs': {'missing': str(f.base / 'absent-script')}}
        f.offline()
        self.assertEqual(f.journal()[0]['status'], 'error')
        path, = f.report.rglob('processing-provenance.json')
        self.assertEqual(json.loads(path.read_text())['steps'], [])
        self.invoke(f.report)

    def test_path_escape_refused_even_when_bytes_match(self):
        self.generate()
        self.record['steps'][0]['outputs']['source']['path'] = '../reference.raw'
        self.rewrite()
        self.invoke(self.f.report, succeeds=False)


class ParameterSetTests(unittest.TestCase):
    def configure(self, f, graph=True):
        if graph:
            c, _ = ParameterTests.configure(f)
        else:
            c = f.test['conversion']
            c.pop('compare')
            c['comparisons'] = [{'name': 'check', 'subject': 'normalized', 'program': 'cmp',
                                 'args': ['{expected}', '{actual}']}]
            c['parameters'] = {'processing': {'label': {'type': 'string', 'default': 'µV 测试'}}}
            c['chain'][0]['args'].append({'parameter': 'processing.label'})
        c['reference_identity'] = 'parameter-set'
        return c

    def validate(self, *args, expected=0):
        p = run([ROOT / 'bin/vigilia-validate-processing', *args])
        self.assertEqual(p.returncode, expected, p.stdout + p.stderr)
        return p

    def test_independent_graph_and_chain_reference_sets(self):
        for graph in (True, False):
            with self.subTest(graph=graph), tempfile.TemporaryDirectory() as work:
                f = Fixture(Path(work)); c = self.configure(f, graph)
                command, _ = ApplicationParameterTests.configure(f)
                f.offline(derive=True, application=command)
                self.assertFalse((f.base / 'app-argv').exists())
                first, = (f.base / 'parameter-sets').iterdir()
                ref, = first.rglob('processing-provenance.json')
                data = json.loads(ref.read_text())
                self.assertEqual(data['parameter_set_id'], first.name)
                self.assertNotIn('application_execution', data)
                self.assertEqual(data['reference_application_plan']['parameters']['application']['amplitude']['value'], 1.25)
                self.validate(first, '--reference', ref.relative_to(first))
                original = {p: p.read_bytes() for p in first.rglob('*') if p.is_file()}
                # Re-derivation cannot overwrite an accepted indexed case.
                with self.assertRaisesRegex(AssertionError, 'indexed reference case already exists'):
                    f.offline(derive=True, application=command)
                command['parameters']['application']['amplitude']['default'] = 2
                f.offline(derive=True, application=command)
                second, = set((f.base / 'parameter-sets').iterdir()) - {first}
                self.assertNotEqual(first, second)
                self.assertEqual(original, {p: p.read_bytes() for p in original})
                f.offline(application=command)
                self.assertEqual(f.journal()[0]['status'], 'passed')
                self.validate(f.report, '--require-snapshots')
                observed, = f.report.rglob('processing-provenance.json')
                record = json.loads(observed.read_text())
                self.assertEqual(record['parameter_set_id'], second.name)
                self.assertEqual(record['declared_inputs']['parameter-reference']['retention'], 'snapshot')
                self.assertTrue(all(f'/parameter-sets/{second.name}/' in step['inputs']['expected']['original_path']
                                    for step in record['steps'] if step['kind'] == 'comparison'))
                # A separately supplied reference for another configuration is
                # not silently substituted for the exact consumed benchmark.
                out = f.base / 'publication'
                p = run([ROOT / 'bin/vigilia-publish-processing', '--report', f.report,
                         '--reference-base', first, '--output-directory', out])
                self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
                html = (out / 'index.html').read_text()
                self.assertIn('Reference and observed parameter-set identities differ', html)
                self.assertIn('Declared reference application parameters', html)
                self.assertIn('Native assertion outcome: passed', html)
                self.assertIn(first.name, html)
                self.assertIn(second.name, html)
                shutil.rmtree(first)
                shutil.rmtree(second)
                self.validate(f.report, '--require-snapshots')
                # Independent validator rejects a forged observed ID.
                record['parameter_set_id'] = first.name
                observed.write_text(json.dumps(record))
                self.validate(f.report, expected=1)

    def test_no_fallback_to_legacy_or_other_parameter_set(self):
        with tempfile.TemporaryDirectory() as work:
            f = Fixture(Path(work)); c = self.configure(f)
            c.pop('reference_identity')
            f.offline(derive=True)
            c['reference_identity'] = 'parameter-set'
            f.offline(derive=True)
            c['parameters']['processing']['count']['default'] = 5
            f.marker.unlink(missing_ok=True)
            ParameterTests._checker(f).check_outcome('error', 'parameter-set reference not found')
            self.assertFalse(f.marker.exists())
            self.assertFalse((f.report / 'timeline-actual').exists())

    def test_modified_benchmark_and_reference_record_refused(self):
        for fault in ('benchmark', 'identity', 'status', 'symlink'):
            with self.subTest(fault=fault), tempfile.TemporaryDirectory() as work:
                f = Fixture(Path(work)); self.configure(f, graph=False)
                f.offline(derive=True)
                base, = (f.base / 'parameter-sets').iterdir()
                reference, = base.rglob('processing-provenance.json')
                benchmark, = (base / 'benchmarks').rglob('*.txt')
                if fault == 'benchmark':
                    benchmark.write_text('mutated\n')
                elif fault == 'symlink':
                    target = benchmark.with_suffix('.copy')
                    benchmark.rename(target)
                    benchmark.symlink_to(target)
                else:
                    record = json.loads(reference.read_text())
                    if fault == 'identity':
                        record['parameter_set_id'] = '0' * 64
                    else:
                        record['status'] = 'error'
                    reference.write_text(json.dumps(record))
                f.marker.unlink(missing_ok=True)
                ParameterTests._checker(f).check_outcome('error', {
                    'benchmark': 'benchmark differs from reference record',
                    'identity': 'reference identity or status mismatch',
                    'status': 'reference identity or status mismatch',
                    'symlink': 'symlink in parameter reference path'}[fault])
                self.assertFalse(f.marker.exists())

    def test_application_only_indexed_reference(self):
        with tempfile.TemporaryDirectory() as work:
            f = Fixture(Path(work)); c = self.configure(f, graph=False)
            c.pop('parameters')
            c['chain'][0]['args'].pop()
            command, _ = ApplicationParameterTests.configure(f)
            f.offline(derive=True, application=command)
            base, = (f.base / 'parameter-sets').iterdir()
            reference, = base.rglob('processing-provenance.json')
            self.validate(base, '--reference', reference.relative_to(base))
            f.offline(application=command)
            self.assertEqual(f.journal()[0]['status'], 'passed')
            self.validate(f.report, '--require-snapshots')

    def test_same_id_with_changed_contract_refused(self):
        with tempfile.TemporaryDirectory() as work:
            f = Fixture(Path(work)); self.configure(f)
            command, _ = ApplicationParameterTests.configure(f)
            f.offline(derive=True, application=command)
            command['arguments'][0] = '--different-option'
            f.marker.unlink(missing_ok=True)
            ParameterTests._checker(f).check_outcome('error', 'reference declaration or application argv differs',
                                                    application=command)
            self.assertFalse(f.marker.exists())

    def test_indexed_mode_refuses_unsupported_contracts(self):
        for fault in ('no-parameters', 'legacy', 'digest-only', 'reserved'):
            with self.subTest(fault=fault), tempfile.TemporaryDirectory() as work:
                f = Fixture(Path(work)); c = self.configure(f, graph=False)
                if fault == 'no-parameters':
                    c.pop('parameters')
                    c['chain'][0]['args'].pop()
                elif fault == 'legacy':
                    c.pop('comparisons')
                    c['compare'] = {'program': 'cmp', 'args': ['{expected}', '{actual}']}
                else:
                    c['provenance'] = ({'external_inputs': 'digest-only'} if fault == 'digest-only'
                                       else {'inputs': {'parameter-reference': str(f.reference)}})
                with self.assertRaisesRegex(AssertionError, 'parameter-set|indexed reference|reference_identity'):
                    f.offline(derive=True)
                self.assertFalse(f.marker.exists())


class ParameterOverrideTests(unittest.TestCase):
    def fixture(self, work):
        f = Fixture(Path(work)); c = ParameterSetTests().configure(f)
        c['id'] = 'case'
        command, _ = ApplicationParameterTests.configure(f)
        return f, c, command

    def test_literal_typed_overrides_and_retained_run_plan(self):
        with tempfile.TemporaryDirectory() as work:
            f, c, command = self.fixture(work)
            literal = 'µV = {output} $(touch NEVER-CREATED); *'
            overrides = ['application.amplitude=0.5', 'application.empty=',
                         'application.enabled=true', 'processing.count=8', 'processing.label=' + literal]
            original_spec, original_command = json.dumps(c), json.dumps(command)
            f.offline(derive=True, application=command, overrides=overrides)
            base, = (f.base / 'parameter-sets').iterdir()
            reference, = base.rglob('processing-provenance.json')
            self.assertFalse((f.base / 'app-argv').exists())
            f.offline(application=command, overrides=overrides)
            self.assertEqual(f.journal()[0]['status'], 'passed')
            metadata = json.loads((f.report / 'run.json').read_text())
            plan = metadata['parameter_overrides']
            self.assertEqual(plan['parameter_set_id'], base.name)
            self.assertEqual(plan['arguments'], dict(x.split('=', 1) for x in overrides))
            self.assertIn('parameter_overrides', metadata['selection']['filters'])
            self.assertEqual(json.dumps(c), original_spec)
            self.assertEqual(json.dumps(command), original_command)
            data = json.loads(reference.read_text())
            self.assertEqual(data['parameters']['processing']['label']['argument'], literal)
            self.assertEqual(data['reference_application_plan']['parameters']['application']['amplitude']['value'], .5)
            self.assertFalse((f.base / 'NEVER-CREATED').exists())
            for tool, target in [('vigilia-validate-run-metadata', f.report / 'run.json'),
                                 ('vigilia-validate-processing', f.report)]:
                result = run([ROOT / 'bin' / tool, target])
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            output = f.base / 'publication'
            published = run([ROOT / 'bin/vigilia-publish-processing', '--report', f.report,
                             '--reference-base', base, '--output-directory', output])
            self.assertEqual(published.returncode, 0, published.stdout + published.stderr)
            page = (output / 'index.html').read_text()
            self.assertIn('Invocation parameter overrides', page)
            self.assertIn('application.amplitude', page)
            # Forged invocation plan or identity must not agree with the
            # observed processing record even if metadata shape is valid.
            for field, value in [('parameter_set_id', '0' * 64), ('arguments', {'processing.count': '7'})]:
                damaged = dict(plan, **{field: value})
                (f.report / 'run.json').write_text(json.dumps(dict(metadata, parameter_overrides=damaged)))
                result = run([ROOT / 'bin/vigilia-validate-processing', f.report])
                self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_invalid_or_unmatched_overrides_never_start_application(self):
        variants = [
            (['application.amplitude=0.5'], 'parameter-set reference not found'),
            (['application.amplitude=20'], 'violates maximum'),
            (['processing.count=1.5'], 'finite integer'),
            (['processing.rate=NaN'], 'finite number'),
            (['application.enabled=maybe'], 'must be boolean'),
            (['processing.mode=other'], 'not a declared choice'),
            (['application.amplitude=1', 'application.amplitude=2'], 'duplicate parameter override'),
            (['processing.unknown=2'], 'unknown parameter override'),
            (['presentation.zoom=2'], 'requires application.NAME'),
            (['application.label=a\x00b'], 'control characters'),
        ]
        for overrides, diagnostic in variants:
            with self.subTest(overrides=overrides), tempfile.TemporaryDirectory() as work:
                f, c, command = self.fixture(work)
                with self.assertRaisesRegex(AssertionError, diagnostic):
                    f.offline(application=command, overrides=overrides)
                self.assertFalse((f.base / 'app-argv').exists())
                self.assertFalse(f.marker.exists())

    def test_unindexed_or_harnessed_target_refused(self):
        for fault in ('legacy', 'harness', 'disabled', 'invalid-default'):
            with self.subTest(fault=fault), tempfile.TemporaryDirectory() as work:
                f, c, command = self.fixture(work)
                if fault == 'legacy':
                    c.pop('reference_identity')
                elif fault == 'harness':
                    command['harnessing'] = {}
                elif fault == 'disabled':
                    f.test['disabled'] = True
                else:
                    c['parameters']['processing']['count']['default'] = 99
                with self.assertRaisesRegex(AssertionError, 'parameter-set|enabled local case|violates maximum'):
                    f.offline(derive=True, application=command, overrides=['processing.count=4'])
                self.assertFalse(f.marker.exists())


class ApplicationParameterTests(unittest.TestCase):
    @staticmethod
    def configure(f):
        f.executable('application-argv', '#!/usr/bin/env python3\n'
                     'import json, os, sys\n'
                     'from pathlib import Path\n'
                     'Path(os.environ["VIGILIA_PROCESSING_ROOT"], "app-argv").write_text(json.dumps(sys.argv[1:]))\n')
        literal = "two words ' \" $(touch NEVER-CREATED); * {output}"
        params = {
            'amplitude': {'type': 'number', 'default': 1.25, 'minimum': 0, 'maximum': 10},
            'enabled': {'type': 'boolean', 'default': False},
            'label': {'type': 'string', 'default': literal},
            'empty': {'type': 'string', 'default': ''},
            'mode': {'type': 'enum', 'default': 'fast', 'choices': ['fast', 'slow']},
        }
        command = {'command': str(f.base / 'application-argv'),
                   'arguments': ['--amplitude', {'parameter': 'application.amplitude'},
                                 *[{'parameter': 'application.' + name} for name in ('enabled', 'label', 'empty', 'mode', 'label')]],
                   'parameters': {'application': params}}
        return command, ['--amplitude', '1.25', 'false', literal, '', 'fast', literal]

    def test_application_argv_and_provenance(self):
        with tempfile.TemporaryDirectory() as work:
            f = Fixture(Path(work)); command, expected = self.configure(f)
            f.offline(derive=True, application=command)
            self.assertFalse((f.base / 'app-argv').exists())
            reference, = (f.base / 'derived-and-generated').rglob('processing-provenance.json')
            self.assertNotIn('application_execution', json.loads(reference.read_text()))
            f.offline(application=command)
            record, = f.journal()
            self.assertEqual(record['status'], 'passed')
            execution = record['application_execution']
            self.assertEqual(execution['argv'], [command['command'], *expected])
            self.assertEqual(json.loads((f.base / 'app-argv').read_text()), expected)
            self.assertIs(execution['parameters']['application']['enabled']['value'], False)
            self.assertEqual(execution['parameters']['application']['label']['bindings'],
                             [{'argv_index': 4}, {'argv_index': 7}])
            provenance, = f.report.rglob('processing-provenance.json')
            self.assertEqual(json.loads(provenance.read_text())['application_execution'], execution)
            for tool, target in [('vigilia-validate-processing', f.report),
                                 ('vigilia-validate-run-metadata', f.report / 'run.json')]:
                p = run([ROOT / 'bin' / tool, target])
                self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
            # Even internally self-consistent changes in only one record
            # must be refused by the native assertion/provenance link.
            data = json.loads(provenance.read_text())
            data['application_execution']['argv'][1] = '--other-option'
            provenance.write_text(json.dumps(data))
            p = run([ROOT / 'bin/vigilia-validate-processing', f.report])
            self.assertNotEqual(p.returncode, 0, p.stdout + p.stderr)
            execution['argv'][2] = '999'
            (f.report / 'results.jsonl').write_text(json.dumps(record) + '\n')
            p = run([ROOT / 'bin/vigilia-validate-run-metadata', f.report / 'run.json'])
            self.assertNotEqual(p.returncode, 0, p.stdout + p.stderr)

    def test_invalid_or_failed_start_never_credits_assertion(self):
        for fault in ('bounds', 'namespace', 'unknown', 'unused', 'recycle', 'shell-string',
                      'class', 'command_user', 'harness', 'spawn'):
            with self.subTest(fault=fault), tempfile.TemporaryDirectory() as work:
                f = Fixture(Path(work)); command, _ = self.configure(f)
                if fault == 'bounds':
                    command['parameters']['application']['amplitude']['default'] = 99
                elif fault == 'namespace':
                    command['parameters']['processing'] = {}
                elif fault == 'unknown':
                    command['arguments'].append({'parameter': 'application.missing'})
                elif fault == 'unused':
                    command['parameters']['application']['unused'] = {'type': 'integer', 'default': 1}
                elif fault == 'shell-string':
                    command['command'] += ' extra'
                elif fault in ('recycle', 'class', 'command_user'):
                    command[fault] = 'yes'
                elif fault == 'spawn':
                    f.env['WV_TEST_SPAWN_REFUSAL'] = '1'
                f.offline(application=command, harness=fault == 'harness')
                record, = f.journal()
                self.assertEqual(record['status'], 'error')
                self.assertNotIn('application_execution', record)
                self.assertFalse((f.base / 'app-argv').exists())
                self.assertFalse(f.marker.exists())


class PublicationTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix='vigilia-publication-')
        self.addCleanup(temp.cleanup)
        self.f = Fixture(Path(temp.name))

    def generate(self, mismatch=False, policy=None, second_figure=False):
        f = self.f
        if policy:
            f.test['conversion']['provenance'] = {'external_inputs': policy}
        if second_figure:
            f.test['conversion']['chain'].append({'name': 'figure-two', 'program': 'fixture-render',
                'args': ['{input}', '{output}'], 'consumes': 'figure', 'produces': 'svg',
                'extension': 'svg', 'render': {'media_type': 'image/svg+xml'}})
        f.offline(derive=True)
        if mismatch:
            f.observed.write_text('different\n')
        f.offline()

    def publish(self, *args, name='publication', succeeds=True):
        output = self.f.base / name
        p = run([ROOT / 'bin/vigilia-publish-processing', '--output-directory', output, *args])
        self.assertEqual(p.returncode, 0 if succeeds else 1, p.stdout + p.stderr)
        if succeeds:
            self.assertIn('xdg-open ', p.stdout.splitlines()[-1])
            return (output / 'index.html').read_text()
        self.assertFalse(output.exists())
        return p.stderr

    def test_application_parameters_are_read_only_and_observed_only(self):
        f = self.f
        command, _ = ApplicationParameterTests.configure(f)
        command['parameters']['application']['label']['default'] = '<script>alert(1)</script>'
        f.offline(derive=True, application=command)
        f.offline(application=command)
        self.assertEqual(f.journal()[0]['status'], 'passed')
        before = (f.report / 'results.jsonl').read_bytes()
        page = self.publish('--reference-base', f.base, '--report', f.report)
        self.assertEqual(page.count('Recorded typed application parameters'), 1)
        self.assertIn('application.amplitude', page)
        self.assertIn('&lt;script&gt;alert(1)&lt;/script&gt;', page)
        self.assertNotIn('<script>alert(1)</script>', page)
        self.assertEqual((f.report / 'results.jsonl').read_bytes(), before)
        reference = self.publish('--reference-base', f.base, name='reference-publication')
        self.assertNotIn('Recorded typed application parameters', reference)

    def test_multiple_figures_exact_benchmark_and_sealed_report_read_only(self):
        self.generate(second_figure=True)
        f = self.f
        p = run([ROOT / 'bin/vigilia-evidence', 'seal', f.report])
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        before = f.marker.read_bytes()
        page = self.publish('--reference-base', f.base, '--report', f.report)
        self.assertEqual(page.count('src="data:image/svg+xml;base64,'), 4)
        self.assertIn('Native assertion outcome: passed', page)
        self.assertIn('same recorded digest and size', page)
        self.assertIn('Evidence manifest verified', page)
        self.assertEqual(before, f.marker.read_bytes())
        p = run([ROOT / 'bin/vigilia-evidence', 'verify', f.report])
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)

    def test_configured_publication_workflow_preserves_sealed_failed_report(self):
        self.generate(mismatch=True)
        f = self.f
        p = run([ROOT / 'bin/vigilia-evidence', 'seal', f.report])
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        before = f.marker.read_bytes()
        output = f.base / "a publication's output"
        p = run([sys.executable, ROOT / 'configured-workflows/publication-workflows.py', 'combined',
                 '--workspace', f.base, '--reference-base', f.base, '--report', f.report,
                 '--output-directory', output.name, '--require-snapshots', '--interactive'])
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn('Native assertion outcome: failed', (output / 'index.html').read_text())
        self.assertIn('Interactive presentation only', (output / 'index.html').read_text())
        self.assertEqual(f.marker.read_bytes(), before)
        p = run([ROOT / 'bin/vigilia-evidence', 'verify', f.report])
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)

    def test_reference_only_and_changed_reference_not_substituted(self):
        self.generate(mismatch=True)
        f = self.f
        page = self.publish('--reference-base', f.base, name='reference-publication')
        self.assertIn('Reference-only publication', page)
        self.assertNotIn('Native assertion outcome:', page)
        f.reference.write_text('changed reference\n')
        f.offline(derive=True)
        page = self.publish('--reference-base', f.base, '--report', f.report)
        self.assertIn('not established as the benchmark consumed', page)
        self.assertIn('Native assertion outcome: failed', page)
        self.assertIn('<pre>expected\n</pre>', page)
        self.assertIn('<pre>changed reference\n</pre>', page)
        self.assertIn('<pre>different\n</pre>', page)

    def test_relocated_report_without_references_and_digest_only(self):
        self.generate()
        f = self.f
        relocated = f.base / 'relocated'
        shutil.copytree(f.report, relocated)
        shutil.rmtree(f.base / 'benchmarks')
        f.reference.unlink()
        page = self.publish('--report', relocated, '--require-snapshots')
        self.assertIn('<pre>expected\n</pre>', page)
        self.assertIn('No reference derivation supplied', page)

    def test_digest_only_never_reads_original_reference(self):
        self.generate(policy='digest-only')
        f = self.f
        shutil.rmtree(f.base / 'benchmarks')
        page = self.publish('--report', f.report)
        self.assertIn('Bytes not retained (digest only)', page)
        self.publish('--report', f.report, '--require-snapshots', name='strict', succeeds=False)

    def test_graph_mismatch_and_comparison_artifact(self):
        f = self.f
        graph_fixture(f)
        self.generate(mismatch=True)
        page = self.publish('--reference-base', f.base, '--report', f.report)
        for item in ('Native assertion outcome: failed', 'combined-check · failed',
                     'residual · failed', 'independent-check · passed', 'diagnostic-text',
                     'No recorded artifact on this side', 'Graph', 'WV-PROCESS-001'):
            self.assertIn(item.lower(), page.lower())

    def test_error_and_not_run_checkpoint_are_explicit(self):
        f = self.f
        conversion = graph_fixture(f)
        f.offline(derive=True)
        next(node for node in conversion['graph'] if node['name'] == 'split')['program'] = 'false'
        f.offline()
        page = self.publish('--report', f.report)
        self.assertIn('Native assertion outcome: error', page)
        self.assertIn('combined-check · not-run', page)
        self.assertNotIn('<h4>combined</h4>', page)

    def test_selection_missing_case_and_empty_selection(self):
        self.generate()
        f = self.f
        selection = f.base / 'processing-selection.json'
        selection.write_text(json.dumps({'schema_version': 1, 'cases': [
            {'case': 'other.module/absent', 'description': 'Selected <case>'}]}))
        page = self.publish('--reference-base', f.base, '--report', f.report, '--selection', selection)
        self.assertIn('Selected &lt;case&gt;', page)
        self.assertIn('No linked observed processing record', page)
        self.assertNotIn('case.module/case', page)
        selection.write_text(json.dumps({'schema_version': 1, 'cases': []}))
        page = self.publish('--report', f.report, '--selection', selection, name='empty')
        self.assertIn('Selected processing cases: 0', page)
        self.publish('--report', f.report, '--case', 'other.module/absent', name='unknown', succeeds=False)

    def test_tampering_refused_and_no_output_inside_evidence(self):
        self.generate()
        f = self.f
        p = run([ROOT / 'bin/vigilia-publish-processing', '--report', f.report,
                 '--output-directory', f.report / 'publication'])
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertFalse((f.report / 'publication').exists())
        path, = f.report.rglob('reference.svg')
        path.write_text('tampered')
        self.publish('--report', f.report, succeeds=False)

    def test_active_markup_is_not_embedded_as_page_content(self):
        f = self.f
        f.reference.write_text('<script>alert(1)</script>\n')
        f.observed.write_bytes(f.reference.read_bytes())
        f.executable('fixture-render', '#!/bin/sh\nprintf \'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(2)</script></svg>\' > "$2"\n')
        self.generate()
        page = self.publish('--reference-base', f.base, '--report', f.report)
        self.assertNotIn('<script>', page)
        self.assertNotIn('<svg', page)
        self.assertIn('&lt;script&gt;alert(1)&lt;/script&gt;', page)
        self.assertIn("default-src 'none'; img-src data:", page)


    def interactive_browser(self, output, exercise, media=False, local=False):
        """Optional browser checks without adding a browser dependency to CI."""
        if os.environ.get('WV_PUBLICATION_BROWSER') != '1':
            return
        from playwright.sync_api import sync_playwright
        errors, unexpected = [], []
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(
                executable_path=os.environ.get('WV_PUBLICATION_CHROMIUM') or None)
            try:
                page = browser.new_page()
                page.on('pageerror', lambda error: errors.append(str(error)))
                page.on('console', lambda message: errors.append(message.text)
                        if message.type == 'error' else None)
                def route(request):
                    # No remote resources or navigation are needed.
                    unexpected.append(request.request.url)
                    request.abort()
                page.route('http://**/*', route)
                page.route('https://**/*', route)
                if local or (media and os.environ.get('WV_PUBLICATION_BROWSER_LOCAL_MEDIA') == '1'):
                    page.goto((output / 'index.html').resolve().as_uri())
                else:
                    document = (output / 'index.html').read_text()
                    if media:
                        # Exercise the unchanged control script and real media
                        # decoders in an isolated DOM without file navigation.
                        # Only this test copy uses data URLs for local assets.
                        import base64
                        import re
                        types = {'.webm': 'video/webm', '.wav': 'audio/wav', '.gif': 'image/gif'}
                        def embed(match):
                            asset = output / match[1]
                            encoded = base64.b64encode(asset.read_bytes()).decode()
                            return f'src="data:{types[asset.suffix]};base64,{encoded}"'
                        document = re.sub(r'src="(assets/[a-f0-9]{64}\.(?:webm|wav|gif))"', embed, document)
                        document = document.replace("media-src 'self';", 'media-src data:;')
                    page.set_content(document)
                exercise(page)
                self.assertEqual(errors, [], errors)
                self.assertEqual(unexpected, [], unexpected)
            finally:
                browser.close()

    def test_interactive_tables_curves_and_static_fallback(self):
        import base64
        import hashlib
        import re
        f = self.f
        f.test['conversion']['chain'][0]['extension'] = 'csv'
        f.reference.write_text('sample,note\n10,alpha\n2,<script>alert(1)</script>\n-3,gamma\n')
        f.observed.write_text('sample,note\n10,alpha\n4,<script>alert(1)</script>\n-3,gamma\n')
        self.generate()
        p = run([ROOT / 'bin/vigilia-evidence', 'seal', f.report])
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        before = f.marker.read_bytes()
        static = self.publish('--reference-base', f.base, '--report', f.report, name='static')
        self.assertNotIn('<script>', static)
        self.assertNotIn('data-vigilia-csv', static)
        page = self.publish('--reference-base', f.base, '--report', f.report, '--interactive')
        self.assertIn('Native assertion outcome: failed', page)
        self.assertIn('Interactive presentation only', page)
        self.assertIn('&lt;script&gt;alert(1)&lt;/script&gt;', page)
        scripts = re.findall(r'<script>(.*?)</script>', page, re.S)
        self.assertEqual(len(scripts), 1)
        digest = base64.b64encode(hashlib.sha256(scripts[0].encode()).digest()).decode()
        self.assertIn(f"script-src 'sha256-{digest}'", page)
        self.assertNotIn("script-src 'unsafe-inline'", page)
        self.assertNotIn('innerHTML', scripts[0])
        self.assertIn('data-vigilia-csv', page)
        output = f.base / 'publication'
        self.assertEqual(run([ROOT / 'bin/vigilia-validate-publication', output]).returncode, 0)
        def exercise(browser):
            table = browser.locator('table[data-vigilia-csv]').first
            controls = browser.get_by_role('group', name='Table presentation controls').first
            controls.get_by_role('combobox', name='Sort by', exact=True).select_option('0')
            self.assertEqual(table.locator('tr').nth(1).locator('td').first.inner_text(), '-3')
            controls.get_by_label('Filter rows').fill('gamma')
            self.assertEqual(table.locator('tr:visible').count(), 2)
            controls.get_by_role('button', name='Reset table').click()
            self.assertEqual(table.locator('tr').nth(1).locator('td').first.inner_text(), '10')
            panel = browser.locator('.interactive-plot').first
            panel.locator('summary').click()
            self.assertEqual(panel.locator('polyline').count(), 1)
            panel.locator('input[type=checkbox]').nth(1).check()
            self.assertEqual(panel.locator('polyline').count(), 2)
            panel.get_by_label('First row').fill('2')
            panel.get_by_label('Last row').fill('2')
            panel.get_by_label('Last row').dispatch_event('change')
            self.assertEqual(panel.locator('circle').count(), 2)
            panel.get_by_role('button', name='Next rows').click()
            self.assertEqual(panel.get_by_label('First row').input_value(), '3')
            panel.get_by_role('button', name='Previous rows').click()
            self.assertEqual(panel.get_by_label('First row').input_value(), '2')
            panel.get_by_label('First row').fill('3')
            panel.get_by_label('First row').dispatch_event('change')
            self.assertIn('Choose an inclusive row range', panel.inner_text())
            panel.get_by_role('button', name='Reset plot').click()
            self.assertEqual(panel.locator('polyline').count(), 1)
            self.assertIn('Native assertion outcome: failed', browser.locator('body').inner_text())
        self.interactive_browser(output, exercise)
        self.assertEqual(f.marker.read_bytes(), before)
        self.assertEqual(run([ROOT / 'bin/vigilia-evidence', 'verify', f.report]).returncode, 0)
        self.assertEqual(run([ROOT / 'bin/vigilia-validate-publication', output]).returncode, 0)

    def test_typed_presentation_defaults_and_reset(self):
        import html
        import re
        import zipfile
        f = self.f
        f.test['conversion']['chain'][0]['extension'] = 'csv'
        literal = '<script>alert(1)</script>'
        f.reference.write_text(f'sample,note\n10,alpha\n2,{literal}\n-3,gamma\n')
        f.observed.write_text(f'sample,note\n10,alpha\n4,{literal}\n-3,gamma\n')
        self.generate()
        p = run([ROOT / 'bin/vigilia-evidence', 'seal', f.report])
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        before = (f.report / 'results.jsonl').read_bytes(), f.marker.read_bytes()
        profile = {'schema_version': 1, 'views': [
            {'case': 'case.module/case', 'artifact': 'normalized', 'presentation': {
                'table-filter': 'gamma', 'table-sort-column': 1, 'table-sort-order': 'descending',
                'plot-open': True, 'plot-column': 1, 'plot-first-row': 2, 'plot-last-row': 3}},
            {'case': 'case.module/case', 'comparison': 'normalized',
             'presentation': {'table-filter': literal, 'plot-open': False}}]}
        path = f.base / 'profile with spaces.json'
        path.write_text(json.dumps(profile))
        page = self.publish('--reference-base', f.base, '--report', f.report,
                            '--interactive', '--presentation', path)
        self.assertEqual(page.count('data-vigilia-presentation='), 2)
        self.assertEqual(page.count('Declared presentation defaults'), 2)
        self.assertIn('Native assertion outcome: failed', page)
        self.assertNotIn(literal, page)
        attributes = [json.loads(html.unescape(item)) for item in
                      re.findall(r'data-vigilia-presentation="([^"]*)"', page)]
        self.assertEqual(attributes, [profile['views'][1]['presentation'], profile['views'][0]['presentation']])
        output = f.base / 'publication'
        self.assertEqual(json.loads((output / 'presentation-profile.json').read_text()), profile)
        def exercise(browser):
            comparison = browser.locator('.comparison .pair[data-vigilia-presentation]')
            self.assertEqual(comparison.get_by_label('Filter rows').first.input_value(), literal)
            pair = browser.locator('article .pair[data-vigilia-presentation]')
            table = pair.locator('table').first
            controls = pair.get_by_role('group', name='Table presentation controls').first
            self.assertEqual(controls.get_by_label('Filter rows').input_value(), 'gamma')
            self.assertEqual(table.locator('tr:visible').count(), 2)
            self.assertEqual(controls.get_by_role('combobox', name='Sort by', exact=True).input_value(), '0')
            self.assertEqual(controls.get_by_role('combobox', name='Sort order', exact=True).input_value(), '-1')
            controls.get_by_label('Filter rows').fill('')
            controls.get_by_role('combobox', name='Sort order', exact=True).select_option('1')
            controls.get_by_role('button', name='Reset table').click()
            self.assertEqual(controls.get_by_label('Filter rows').input_value(), 'gamma')
            self.assertEqual(controls.get_by_role('combobox', name='Sort order', exact=True).input_value(), '-1')
            panel = pair.locator('xpath=following-sibling::details[contains(@class, "interactive-plot")][1]')
            self.assertTrue(panel.evaluate('panel => panel.open'))
            self.assertEqual(panel.locator('polyline').count(), 2)
            self.assertEqual(panel.get_by_label('First row').input_value(), '2')
            self.assertEqual(panel.get_by_label('Last row').input_value(), '3')
            panel.get_by_label('First row').fill('1')
            panel.locator('input[type=checkbox]').first.uncheck()
            panel.get_by_role('button', name='Reset plot').click()
            self.assertEqual(panel.get_by_label('First row').input_value(), '2')
            self.assertEqual(panel.get_by_label('Last row').input_value(), '3')
            self.assertEqual(panel.locator('polyline').count(), 2)
            self.assertIn('Native assertion outcome: failed', browser.locator('body').inner_text())
        self.interactive_browser(output, exercise)
        self.assertEqual(before, ((f.report / 'results.jsonl').read_bytes(), f.marker.read_bytes()))
        self.assertEqual(run([ROOT / 'bin/vigilia-evidence', 'verify', f.report]).returncode, 0)
        validator = ROOT / 'bin/vigilia-validate-publication'
        archive = f.base / 'profile.zip'
        check = run([validator, output, '--package', archive])
        self.assertEqual(check.returncode, 0, check.stdout + check.stderr)
        with zipfile.ZipFile(archive) as zipped:
            zipped.extractall(f.base / 'relocated')
        self.assertEqual(run([validator, f.base / 'relocated']).returncode, 0)
        (f.base / 'relocated/presentation-profile.json').write_text('{}')
        self.assertNotEqual(run([validator, f.base / 'relocated']).returncode, 0)

    def test_invalid_presentation_profiles_refused(self):
        import copy
        f = self.f
        f.test['conversion']['chain'][0]['extension'] = 'csv'
        f.reference.write_text('sample,note\n1,alpha\n2,beta\n')
        f.observed.write_text('sample,note\n1,alpha\n2,beta\n')
        self.generate()
        original = (f.report / 'results.jsonl').read_bytes(), f.marker.read_bytes()
        good = {'schema_version': 1, 'views': [
            {'case': 'case.module/case', 'artifact': 'normalized',
             'presentation': {'plot-column': 1}}]}
        path = f.base / 'views.json'
        path.write_text(json.dumps(good))
        args = ['--reference-base', f.base, '--report', f.report, '--presentation', path]
        self.assertIn('requires --interactive', self.publish(*args, succeeds=False))
        args += ['--interactive']
        cases = [
            ('unknown setting', {'application.amplitude': 2}),
            ('bool is not int', {'plot-column': True}),
            ('integer is not bool', {'plot-open': 1}),
            ('control characters', {'table-filter': 'a\nb'}),
            ('invalid enum', {'table-sort-order': 'backwards'}),
            ('unavailable table column', {'table-sort-column': 3}),
            ('nonnumeric plot column', {'plot-column': 2}),
            ('unavailable rows', {'plot-last-row': 3}),
            ('inverted range', {'plot-first-row': 2, 'plot-last-row': 1}),
            ('absent players', {'playback-speed': 1.5}),
            ('unsupported playback rate', {'playback-speed': 10}),
            ('nonfinite seconds', {'playback-seconds': float('inf')}),
        ]
        for label, params in cases:
            with self.subTest(label=label):
                data = copy.deepcopy(good)
                data['views'][0]['presentation'] = params
                path.write_text(json.dumps(data))
                self.publish(*args, succeeds=False)
        for label in ('unselected', 'unknown artifact', 'duplicate', 'two target kinds', 'image', 'wrong schema', 'empty views'):
            with self.subTest(label=label):
                data = copy.deepcopy(good)
                view = data['views'][0]
                if label == 'unselected':
                    view['case'] = 'other/case'
                elif label == 'unknown artifact':
                    view['artifact'] = 'missing'
                elif label == 'duplicate':
                    data['views'].append(view)
                elif label == 'two target kinds':
                    view['comparison'] = 'normalized'
                elif label == 'image':
                    view['artifact'] = 'figure'
                elif label == 'wrong schema':
                    data['schema_version'] = True
                else:
                    data['views'] = []
                path.write_text(json.dumps(data))
                self.publish(*args, succeeds=False)
        path.write_text('{"schema_version":1,"schema_version":1,"views":[]}')
        self.publish(*args, succeeds=False)
        path.write_text(' ' * (256 * 1024 + 1))
        self.publish(*args, succeeds=False)
        path.unlink()
        (f.base / 'target.json').write_text(json.dumps(good))
        path.symlink_to(f.base / 'target.json')
        self.publish(*args, succeeds=False)
        self.assertEqual(original, ((f.report / 'results.jsonl').read_bytes(), f.marker.read_bytes()))

    def test_interactive_preview_limits(self):
        import runpy
        preview = runpy.run_path(str(ROOT / 'bin/vigilia-publish-processing'))['csv_preview']
        data = ('value\n' + '\n'.join(map(str, range(1010))) + '\n').encode()
        static = preview(data)
        interactive = preview(data, True)
        self.assertEqual(static.count('<tr>'), 21)
        self.assertEqual(interactive.count('<tr>'), 1001)
        self.assertIn('Preview limited to 1000 data rows and 16 columns', interactive)
        self.assertNotIn('data-vigilia-csv', preview(b'bad,"unclosed', True))

    def test_portable_media_assets_relocate_and_package(self):
        import base64
        import wave
        import zipfile
        f = self.f
        # Genuine tiny two-frame VP8 WebM and animated GIF fixtures; no encoder
        # or third-party media library is needed by the regression suite.
        media = {
            'clip.webm': base64.b64decode(
                'GkXfo59ChoEBQveBAULygQRC84EIQoKEd2VibUKHgQJChYECGFOAZwEAAAAAAAIXEU2bdLpNu4tTq4QVSalmU6yB'
                'oU27i1OrhBZUrmtTrIHWTbuMU6uEElTDZ1OsggEjTbuMU6uEHFO7a1OsggIB7AEAAAAAAABZAAAAAAAAAAAAAAAA'
                'AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA'
                'AAAAAAAAAAAAAAAVSalmsCrXsYMPQkBNgIxMYXZmNjEuNy4xMDNXQYxMYXZmNjEuNy4xMDNEiYhAj0AAAAAAABZU'
                'rmvIrgEAAAAAAAA/14EBc8WIP30Bjosj7SycgQAitZyDdW5kiIEAhoVWX1ZQOIOBASPjg4QdzWUA4JCwgRC6gRCa'
                'gQJVsIRVuYEBElTDZ/tzc59jwIBnyJlFo4dFTkNPREVSRIeMTGF2ZjYxLjcuMTAzc3PWY8CLY8WIP30Bjosj7Sxn'
                'yKFFo4dFTkNPREVSRIeUTGF2YzYxLjE5LjEwMSBsaWJ2cHhnyKFFo4hEVVJBVElPTkSHkzAwOjAwOjAxLjAwMDAw'
                'MDAwMAAfQ7Z12eeBAKO9gQAAgPACAJ0BKhAAEAAARwiFhYiFhIgCAgJ1qgP4A/oCDU0YAP79bvP/45k3MMT/jm3/'
                '8WE8DijI//FRAKOVgQH0ALEBAAUQrAAYABhYL/QACAAAHFO7a5G7j7OBALeK94EB8YIBo/CBAw=='),
            'animation.gif': base64.b64decode('R0lGODlhAgACAIEAAP8AAAAAAAAAAAAAACH/C05FVFNDQVBFMi4wAwEAAAAh+QQAMgAAACwAAAAAAgACAAAIBgABCAQQEAAh+QQBMgABACwAAAAAAgACAIEAAP8AAAAAAAAAAAAIBgABCAQQEAA7'),
        }
        with wave.open(str(f.base / 'tone.wav'), 'wb') as sound:
            sound.setnchannels(1)
            sound.setsampwidth(1)
            sound.setframerate(8000)
            sound.writeframes(bytes([128, 160, 128, 96]) * 100)
        media['tone.wav'] = (f.base / 'tone.wav').read_bytes()
        for name, contents in media.items():
            (f.base / name).write_bytes(contents)
        conversion = f.test['conversion']
        conversion['provenance'] = {'inputs': {name: str(f.base / name) for name in media}}
        for name, mime in [('clip.webm', 'video/webm'), ('animation.gif', 'image/gif'), ('tone.wav', 'audio/wav')]:
            stem, ext = name.split('.')
            conversion['chain'].append({'name': stem, 'program': 'fixture-copy',
                'args': [str(f.base / name), '{output}'], 'produces': stem, 'extension': ext,
                'render': {'media_type': mime}})
        self.generate()
        before = f.marker.read_bytes()
        p = run([ROOT / 'bin/vigilia-evidence', 'seal', f.report])
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        page = self.publish('--reference-base', f.base, '--report', f.report, '--media-assets', '--interactive')
        output = f.base / 'publication'
        self.assertEqual(page.count('<video controls'), 2)
        self.assertEqual(page.count('<audio controls'), 2)
        self.assertIn("media-src 'self'", page)
        assets = list((output / 'assets').iterdir())
        self.assertEqual(len(assets), 3)  # Identical reference and observed media share files.
        self.assertEqual({p.read_bytes() for p in assets}, set(media.values()))
        self.assertIn('Shared playback (elapsed media seconds', page)
        def exercise(browser):
            panels = browser.locator('.shared-playback')
            self.assertEqual(panels.count(), 2)
            for i in range(2):
                panel = panels.nth(i)
                pair = panel.locator('xpath=preceding-sibling::div[contains(@class, "pair")][1]')
                players = pair.locator('video,audio')
                self.assertEqual(players.count(), 2)
                # Wait for metadata; require real decoding for the optional test.
                for j in range(2):
                    players.nth(j).evaluate('player => new Promise((resolve, reject) => { if (Number.isFinite(player.duration)) resolve(); else { player.addEventListener("loadedmetadata", resolve, {once:true}); setTimeout(() => reject(new Error("No media metadata")), 4000); } })')
                panel.get_by_label('Elapsed seconds').fill('0.01')
                panel.get_by_label('Speed').select_option('0.5')
                panel.get_by_role('button', name='Seek both').click()
                for j in range(2):
                    self.assertAlmostEqual(players.nth(j).evaluate('player => player.currentTime'), .01, places=2)
                    self.assertEqual(players.nth(j).evaluate('player => player.playbackRate'), .5)
                panel.get_by_role('button', name='Reset playback').click()
                for j in range(2):
                    self.assertEqual(players.nth(j).evaluate('player => player.playbackRate'), 1)
                    self.assertTrue(players.nth(j).evaluate('player => player.paused'))
        self.interactive_browser(output, exercise, media=True)
        profile = f.base / 'media-profile.json'
        profile.write_text(json.dumps({'schema_version': 1, 'views': [
            {'case': 'case.module/case', 'artifact': 'clip',
             'presentation': {'playback-speed': 1.5, 'playback-seconds': 0.01}}]}))
        self.publish('--reference-base', f.base, '--report', f.report, '--interactive',
                     '--presentation', profile, name='no-assets', succeeds=False)
        self.publish('--reference-base', f.base, '--report', f.report, '--interactive',
                     '--media-assets', '--presentation', profile, name='media-defaults')
        def exercise_defaults(browser):
            pair = browser.locator('.pair[data-vigilia-presentation]')
            panel = pair.locator('xpath=following-sibling::div[contains(@class, "shared-playback")][1]')
            self.assertEqual(panel.get_by_label('Speed').input_value(), '1.5')
            self.assertEqual(panel.get_by_label('Elapsed seconds').input_value(), '0.01')
            players = pair.locator('video')
            for j in range(2):
                players.nth(j).evaluate('player => new Promise((resolve, reject) => { if (Number.isFinite(player.duration)) resolve(); else { player.addEventListener("loadedmetadata", resolve, {once:true}); setTimeout(() => reject(new Error("No media metadata")), 4000); } })')
                self.assertTrue(players.nth(j).evaluate('player => player.paused'))
            panel.get_by_label('Speed').select_option('0.5')
            panel.get_by_role('button', name='Reset playback').click()
            for j in range(2):
                self.assertEqual(players.nth(j).evaluate('player => player.playbackRate'), 1.5)
                self.assertAlmostEqual(players.nth(j).evaluate('player => player.currentTime'), .01, places=2)
                self.assertTrue(players.nth(j).evaluate('player => player.paused'))
        self.interactive_browser(f.base / 'media-defaults', exercise_defaults, media=True)
        self.assertEqual(before, f.marker.read_bytes())
        p = run([ROOT / 'bin/vigilia-evidence', 'verify', f.report])
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        archive = f.base / 'publication.zip'
        validator = ROOT / 'bin/vigilia-validate-publication'
        for args in [(output,), (output, '--package', archive)]:
            p = run([validator, *args])
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        relocated = f.base / 'relocated-publication'
        with zipfile.ZipFile(archive) as zipped:
            zipped.extractall(relocated)
        p = run([validator, relocated])
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        changed = next((relocated / 'assets').iterdir())
        changed.write_bytes(b'changed')
        self.assertEqual(run([validator, relocated]).returncode, 1)
        self.assertEqual(run([validator, output, '--package', archive]).returncode, 1)
        self.assertEqual(run([validator, output, '--package', output / 'inside.zip']).returncode, 1)
        self.assertFalse((output / 'inside.zip').exists())

    def test_publication_manifest_refuses_broken_links_and_inventory_changes(self):
        f = self.f
        validator = ROOT / 'bin/vigilia-validate-publication'
        output = f.base / 'manual'
        (output / 'nested').mkdir(parents=True)
        page = output / 'index.html'
        page.write_text('<a href="nested/page.html">Manual</a>')
        self.assertEqual(run([validator, output, '--create-manifest']).returncode, 1)
        self.assertFalse((output / 'publication-manifest.json').exists())
        nested = output / 'nested/page.html'
        nested.write_text('<a href="../../reference.raw">Outside</a>')
        self.assertEqual(run([validator, output, '--create-manifest']).returncode, 1)
        nested.write_text('<a href="../index.html">Back</a><a href="https://example.org/">External reference</a>')
        p = run([validator, output, '--create-manifest'])
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual(run([validator, output, '--create-manifest']).returncode, 1)
        self.assertEqual(run([validator, output]).returncode, 0)
        extra = output / 'extra.txt'
        extra.write_text('unlisted')
        self.assertEqual(run([validator, output]).returncode, 1)
        extra.unlink()
        nested.unlink()
        nested.symlink_to(page)
        self.assertEqual(run([validator, output]).returncode, 1)


class DomainTests(unittest.TestCase):
    def test_domain_inspector_resolves_and_deduplicates_declared_domains(self):
        formatter_start = SOURCE.index('package Heterarch::Test::Output::Formatter::Domains;')
        formatter = SOURCE[formatter_start:SOURCE.index('package Heterarch::Test::Output::Formatter::YAML::Modules;', formatter_start)]
        driver = r'''
use strict;
use warnings;
use JSON::PP;
use Neurospaces::Tester::Processing ();
# The extracted conversion packages also reference the runtime configuration.
our $global_config = {};
our $global_processing_case_collisions = {};
our $global_conversion_type_2_package = {'linux-cpu-timeline' => 'Heterarch::Test::Conversion::LinuxCpu'};
our $global_conversion_chains = { reusable => [ {name => 'one', program => 'never-execute',
    consumes => 'input-domain', produces => 'text', args => []} ] };
my $global_test_report = {};
$global_config->{reporting_directory} = $ENV{VIGILIA_SELECTION_DIR} if $ENV{VIGILIA_SELECTION_DIR};
''' + PACKAGES + '\npackage main;\n' + function('_resolve_conversion_object') + '\n' + formatter + r'''
package Heterarch::Test::Output::Summarizer;
sub ex_cd_start { die 'unexpected runtime command startup' }
package DomainReporter;
sub report_message_info_no_rulers { print $_[2] }
package DomainContext;
sub get_module_definition { return {name => 'example.module.yml'} }
package main;
my $obj = bless {execution_context => bless({reporter => bless({}, 'DomainReporter')}, 'DomainContext')},
    'Heterarch::Test::Output::Formatter::Domains';
$obj->ex_cd_start();
my $conversion = JSON::PP::decode_json(do { local $/; <STDIN> });
for my $test ({name => 'inline', conversion => $conversion}, {name => 'one', conversion => {type => 'reusable'}},
              {name => 'cpu', conversion => {type => 'linux-cpu-timeline'}}, {name => 'two', conversion => {type => 'reusable'}}, {}) {
    my $result = $obj->ex_ct_run($test);
    die $result->{error} if $result->{error};
}
$obj->ex_terminate();
# Exercise the YAML report boundary even without YAML::PP installed. In
# particular no JSON boolean objects may leak into the native report.
for my $case (@{$global_test_report->{processing_cases}}) {
    die 'non-scalar has_actual in native report' if ref($case->{has_actual});
    die 'incorrect native report flag' unless defined($case->{has_actual})
        && $case->{has_actual} =~ /\A[01]\z/;
}
# Run the real serializer when present; the native CLI test always does so.
if (eval { require YAML::PP; 1 }) {
    YAML::PP::DumpFile("$global_config->{reporting_directory}/report.yml", $global_test_report);
}
'''
        with tempfile.TemporaryDirectory() as work:
            f = Fixture(Path(work)); conversion = checkpoint_fixture(f)
            result = run(['perl', '-I' + str(ROOT / 'perl'), '-e', driver], data=json.dumps(conversion),
                         env=dict(os.environ, VIGILIA_SELECTION_DIR=work))
            self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
            self.assertEqual(result.stdout.splitlines(), ['Processing domains:', 'annotated-ftrace',
                'cpu-timeline', 'input-domain', 'raw-text', 'residual-text', 'second-text', 'svg', 'text'])
            self.assertFalse(f.marker.exists())
            selection = json.loads((Path(work) / 'processing-selection.json').read_text())
            self.assertEqual([item['case'] for item in selection['cases']],
                             ['example.module/cpu', 'example.module/inline', 'example.module/one', 'example.module/two'])
            self.assertEqual([item['has_actual'] for item in selection['cases']],
                             [False, True, False, False])
            self.assertTrue(all(type(item['has_actual']) is bool for item in selection['cases']))
        with tempfile.TemporaryDirectory() as work:
            f = Fixture(Path(work)); conversion = graph_fixture(f)
            result = run(['perl', '-I' + str(ROOT / 'perl'), '-e', driver], data=json.dumps(conversion),
                         env=dict(os.environ, VIGILIA_SELECTION_DIR=work))
            self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
            self.assertEqual(result.stdout.splitlines(), ['Processing domains:', 'annotated-ftrace',
                'combined-text', 'cpu-timeline', 'diagnostic-text', 'extra-text', 'input-domain',
                'raw-text', 'residual-text', 'svg', 'text'])
            self.assertFalse(f.marker.exists())


class UtilityTests(unittest.TestCase):
    def test_subcommand_help_and_rejected_options_have_distinct_status(self):
        # Execute the real dispatcher's early option/help path with core Perl
        # only. The native graph example below also exercises the full CLI.
        driver = r'''
use Getopt::Long qw(GetOptionsFromArray :config require_order);
''' + function('command_line_dispatch') + r'''
my ($help, $output);
my $configuration = {command_configuration => {known_commands => {derive => {
    description => 'derive reference artifacts',
    help => {synopsis => 'derive --output-directory DIR'},
    options => {'help!' => \$help, 'output-directory=s' => \$output},
}}}};
command_line_dispatch($configuration, 'derive', [@ARGV]);
die 'option/help path unexpectedly continued to execution';
'''
        for args, expected in ((['--help'], 0),
                               (['--output-directory', 'vigilia', '--reporting-directory', 'inspect'], 2),
                               (['--output-directory'], 2),
                               (['--help', '--unknown-option'], 2)):
            with self.subTest(args=args):
                p = run(['perl', '-e', driver, '--', *args])
                self.assertEqual(p.returncode, expected, p.stdout + p.stderr)
                self.assertIn('derive --output-directory DIR', p.stdout)

    def test_existing_domain_utilities(self):
        for utility in ('cpu_trace_2_timeline', 'cpu_timeline_compare', 'cpu_timeline_2_figure', 'ftrace_2_annotated'):
            with self.subTest(utility=utility):
                p = run([ROOT / 'bin' / utility, '--selftest'])
                self.assertEqual(p.returncode, 0, p.stdout + p.stderr)

    def test_cpu_comparator_bad_input_returns_error_not_mismatch(self):
        with tempfile.TemporaryDirectory() as work:
            bad = Path(work) / 'bad'
            bad.write_text('not a timeline\n')
            p = run([ROOT / 'bin/cpu_timeline_compare', '--expected', bad, '--actual', bad])
            self.assertEqual(p.returncode, 2, p.stdout + p.stderr)


class SweepTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import runpy
        cls.sweep = runpy.run_path(str(ROOT / 'bin/vigilia-sweep'))

    def plan(self, *values, **settings):
        return {'schema_version': 1, 'module': 'case.module.yml', 'sets': [
            {'id': f'case-{i}', 'parameters': {'processing.count': value}}
            for i, value in enumerate(values, 1)], **settings}

    def test_expansion_is_ordered_bounded_and_nonexecuting(self):
        plan = {'schema_version': 1, 'module': 'signal.module.yml', 'max_runs': 4,
                'axes': {'processing.histogram-bins': ['4', '8'], 'application.amplitude': ['1', '0.5']}}
        points = self.sweep['expand'](plan)
        self.assertEqual([p['id'] for p in points], [f'point-{i:04d}' for i in range(1, 5)])
        self.assertEqual([list(p['parameters'].values()) for p in points],
                         [['1', '4'], ['1', '8'], ['0.5', '4'], ['0.5', '8']])
        for bad in (dict(plan, max_runs=3), dict(plan, max_runs=65), dict(plan, timeout_seconds=0),
                    dict(plan, axes={'processing.x': ['1', '1']}), dict(plan, sets=[]),
                    dict(plan, axes={'presentation.zoom': ['2']}), dict(plan, module='../module.yml'),
                    dict(plan, axes={'processing.x': [1]}), dict(plan, axes={'processing.x': ['a\n']}),
                    dict(plan, axes={'processing.x': ['x']}, config_filename='../config'),
                    self.plan('4', '4'), dict(plan, on_mismatch='ignore')):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.sweep['expand'](bad)
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            path = root / 'plan.json'; path.write_text(json.dumps(plan))
            preview = run([ROOT / 'bin/vigilia-sweep', 'plan', path], cwd=root)
            self.assertEqual(preview.returncode, 0, preview.stderr)
            self.assertEqual(json.loads(preview.stdout)['points'], points)
            refused = run([ROOT / 'bin/vigilia-sweep', 'run', path, '--output-directory', root / 'refused'], cwd=root)
            self.assertNotEqual(refused.returncode, 0)
            self.assertFalse((root / 'refused').exists())
            path.write_text('{"schema_version":1,"schema_version":1,"module":"m","axes":{"processing.x":["1"]}}')
            self.assertNotEqual(run([ROOT / 'bin/vigilia-sweep', 'plan', path]).returncode, 0)

    def fixture(self, root, value, mismatch=False, extra_overrides=(), numeric=False):
        root.mkdir()
        f, _, application = ParameterOverrideTests().fixture(root)
        overrides = [f'processing.count={value}', *extra_overrides]
        if numeric:
            f.reference.write_text('x,y,edge\n0,1,1\n1,2,2\n')
            f.observed.write_bytes(f.reference.read_bytes())
        f.offline(derive=True, application=application, overrides=overrides)
        if mismatch:
            f.observed.write_text(('x,y,edge\n0,0.5,1\n2,2,2\n' if numeric == 'unaligned' else
                                   'x,y,edge\n0,0.5,1\n1,2,2\n') if numeric else 'different\n')
        f.offline(application=application, overrides=overrides)
        metadata = json.loads((f.report / 'run.json').read_text())
        record = metadata['parameter_overrides']
        reference, = (root / 'parameter-sets').rglob('processing-provenance.json')
        retained = json.loads(reference.read_text())
        inspection = root / 'inspection'
        inspection.mkdir()
        (inspection / 'parameter-overrides.json').write_text(json.dumps(record))
        (inspection / 'processing-parameters.json').write_text(json.dumps({'schema_version': 1, 'cases': [
            {'case': record['case'], 'parameter_set_id': record['parameter_set_id'], 'parameters': retained['parameters']}],
            'commands': [dict(retained['reference_application_plan'], module='case.module.yml',
                              command_definition_path='command-0001')]}))
        return inspection, f.report, metadata['exit_code']

    def runner(self, fixtures, calls, exceptions=None):
        def invoke(argv, workspace, log, timeout):
            dest = Path(argv[argv.index('--reporting-directory') + 1])
            inspection = '--show-parameters' in argv
            calls.append((dest.name, inspection, argv))
            log.write_text('fixture native invocation\n')
            if exceptions and (dest.name, inspection) in exceptions:
                return exceptions[dest.name, inspection]
            source, report, code = fixtures[dest.name]
            shutil.copytree(source if inspection else report, dest)
            return 0 if inspection else code
        return invoke

    def test_sealed_sweep_pass_mismatch_continue_and_stop(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            fixtures = {f'case-{i}': self.fixture(root / f'fixture-{i}', str(i + 2), mismatch=i == 2)
                        for i in range(1, 4)}
            for policy, expected in [('continue', ['passed', 'failed', 'passed']),
                                     ('stop', ['passed', 'failed', 'not-run'])]:
                out = root / policy; calls = []
                plan = self.plan('3', '4', '5', on_mismatch=policy, require_snapshots=True)
                self.assertEqual(self.sweep['execute'](plan, root, out, self.runner(fixtures, calls)), 1)
                result = self.sweep['validate'](out)
                self.assertEqual([p['status'] for p in result['points']], expected)
                self.assertEqual([v[1] for v in calls[:3]], [True] * 3)
                self.assertEqual(len([v for v in calls if not v[1]]), 3 if policy == 'continue' else 2)
                for point in result['points']:
                    if point['status'] in ('passed', 'failed'):
                        self.assertTrue((out / 'runs' / point['id'] / 'evidence-manifest.json').is_file())
                valid = run([ROOT / 'bin/vigilia-sweep', 'validate', out]); self.assertEqual(valid.returncode, 0, valid.stderr)
                self.assertNotEqual(run([ROOT / 'bin/vigilia-sweep', 'validate', out, '--require-pass']).returncode, 0)
                # Relocation and inspection must not depend on original source files.
                relocated = root / ('relocated-' + policy); shutil.copytree(out, relocated)
                self.assertEqual(self.sweep['validate'](relocated), result)
                with self.assertRaises(OSError):
                    self.sweep['execute'](plan, root, out, self.runner(fixtures, []))
                with self.assertRaises(ValueError):
                    self.sweep['execute'](plan, root, out / 'nested', self.runner(fixtures, []))
                # Even a recomputed outer inventory cannot substitute a passing result.
                result['points'][1]['status'] = 'passed'
                self.sweep['write_json'](relocated / 'sweep.json', result)
                self.sweep['write_json'](relocated / 'sweep-manifest.json', self.sweep['manifest'](relocated))
                with self.assertRaisesRegex(ValueError, 'disagrees'):
                    self.sweep['validate'](relocated)

    def test_duplicate_effective_identity_invalid_inspection_and_timeout(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            fixture = self.fixture(root / 'fixture', '4')
            fixtures = {'case-1': fixture, 'case-2': fixture}
            # Both different literal sets resolve to identical effective values.
            # The second set explicitly supplies one more already-defaulted value.
            plan = self.plan('4', '4')
            plan['sets'][1]['parameters']['application.amplitude'] = '1.25'
            inspection, report, code = fixture
            second = root / 'second'; shutil.copytree(inspection, second)
            p = second / 'parameter-overrides.json'; accepted = json.loads(p.read_text())
            accepted['arguments']['application.amplitude'] = '1.25'; p.write_text(json.dumps(accepted))
            fixtures['case-2'] = (second, report, code)
            calls = []; output = root / 'duplicate'
            self.assertEqual(self.sweep['execute'](plan, root, output, self.runner(fixtures, calls)), 1)
            self.assertEqual([row['inspection_status'] for row in self.sweep['validate'](output)['points']], ['accepted'] * 2)
            self.assertTrue(all(call[1] for call in calls))
            self.assertFalse(list((output / 'runs').iterdir()))
            for label, params, exceptions, states in [
                ('invalid', self.plan('8'), {}, ('error', 'not-run')),
                ('inspection-timeout', self.plan('4'), {('case-1', True): 'timeout'}, ('timeout', 'not-run')),
                ('runtime-timeout', self.plan('4'), {('case-1', False): 'timeout'}, ('accepted', 'timeout')),
                ('runtime-refused', self.plan('4'), {('case-1', False): 1}, ('accepted', 'error')),
                ('interrupted', self.plan('4'), {('case-1', True): 'interrupted'}, ('interrupted', 'not-run'))]:
                out = root / label
                code = self.sweep['execute'](params, root, out, self.runner(fixtures, [], exceptions))
                self.assertEqual(code, 130 if label == 'interrupted' else 1)
                row, = self.sweep['validate'](out)['points']
                self.assertEqual((row['inspection_status'], row['status']), states)

    def test_native_report_lock_sidecars_are_bounded_and_sealed(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            fixtures = {'case-1': self.fixture(root / 'fixture', '4')}
            runner = self.runner(fixtures, [])

            def locked_runner(argv, workspace, log, timeout):
                code = runner(argv, workspace, log, timeout)
                report = Path(argv[argv.index('--reporting-directory') + 1])
                report.with_name(report.name + '.vigilia.lock').touch()
                return code

            out = root / 'sweep'
            self.assertEqual(self.sweep['execute'](self.plan('4'), root, out, locked_runner), 0)
            self.assertEqual(self.sweep['validate'](out)['counts']['passed'], 1)
            paths = {entry['path'] for entry in self.sweep['manifest'](out)['files']}
            self.assertIn('inspection/case-1.vigilia.lock', paths)
            self.assertIn('runs/case-1.vigilia.lock', paths)

            def reseal():
                self.sweep['write_json'](out / 'sweep-manifest.json', self.sweep['manifest'](out))

            for folder in ('inspection', 'runs'):
                unknown = out / folder / 'unplanned.vigilia.lock'
                unknown.touch(); reseal()
                with self.assertRaisesRegex(ValueError, 'invalid .* entries'):
                    self.sweep['validate'](out)
                unknown.unlink()
                lock = out / folder / 'case-1.vigilia.lock'
                lock.write_text('unexpected data'); reseal()
                with self.assertRaisesRegex(ValueError, 'invalid .* report lock'):
                    self.sweep['validate'](out)
                lock.write_bytes(b'')
                reseal()
                self.assertEqual(self.sweep['validate'](out)['counts']['passed'], 1)
                lock.unlink()
                with self.assertRaisesRegex(ValueError, 'inventory/digests'):
                    self.sweep['validate'](out)
                lock.touch(); reseal()

    def test_literal_transport_success_and_outer_inventory(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            fixture = self.fixture(root / 'fixture', '4')
            calls = []; output = root / 'sweep'
            # The checked-in signal example uses this same input filename.
            plan = self.plan('4')
            source = root / 'sweep.json'
            source.write_text(json.dumps(plan))
            original_plan = source.read_bytes()
            self.assertEqual(self.sweep['execute'](plan, root, output,
                             self.runner({'case-1': fixture}, calls)), 0)
            self.assertEqual(source.read_bytes(), original_plan)
            self.assertEqual(self.sweep['validate'](output)['counts']['passed'], 1)
            valid = run([ROOT / 'bin/vigilia-sweep', 'validate', output, '--require-pass'])
            self.assertEqual(valid.returncode, 0, valid.stderr)
            literal = 'µV = $(touch NEVER-CREATED); * {output}'
            point = {'parameters': {'processing.label': literal}}
            command = self.sweep['native_command'](self.plan('4'), point, output, True)
            self.assertIn('processing.label=' + literal, command)
            path = output / 'logs/case-1.run.log'; saved = path.read_bytes(); path.write_text('modified')
            with self.assertRaisesRegex(ValueError, 'inventory/digests'):
                self.sweep['validate'](output)
            path.write_bytes(saved)
            # The effective identity alone does not bind fixed argv slots.
            inventory = output / 'inspection/case-1/processing-parameters.json'
            original = inventory.read_bytes(); forged = json.loads(original)
            forged['commands'][0]['argv'][1] = '--changed-amplitude-option'
            inventory.write_text(json.dumps(forged))
            self.sweep['write_json'](output / 'sweep-manifest.json', self.sweep['manifest'](output))
            with self.assertRaisesRegex(ValueError, 'disagrees'):
                self.sweep['validate'](output)
            inventory.write_bytes(original)
            # Even if the outer inventory is rewritten, the inner native
            # seal and semantic link must still validate.
            (output / 'runs/case-1/junit.xml').write_text('tampered')
            self.sweep['write_json'](output / 'sweep-manifest.json', self.sweep['manifest'](output))
            with self.assertRaisesRegex(ValueError, 'disagrees'):
                self.sweep['validate'](output)

    def test_output_guard_protects_native_partial_and_aggregate_evidence(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            plan = self.plan('4')
            # No native invocation may occur for a refused destination.
            def unexpected(*args):
                self.fail('native invocation inside protected evidence')
            for label, marker, contents in [
                ('native-run', 'run.json', '{}'),
                ('native-seal', 'evidence-manifest.json', '{}'),
                ('sweep-seal', 'sweep-manifest.json', '{}'),
                ('aggregate', 'sweep.json', json.dumps(
                    {'schema_version': 1, 'points': [], 'exit_code': 1})),
                ('malformed', 'sweep.json', '{'),
                ('oversized', 'sweep.json', ' ' * (1024 * 1024 + 1)),
            ]:
                parent = root / label
                parent.mkdir()
                (parent / marker).write_text(contents)
                with self.subTest(label=label), self.assertRaisesRegex(ValueError, 'existing evidence'):
                    self.sweep['execute'](plan, root, parent / 'nested', unexpected)
                self.assertFalse((parent / 'nested').exists())
                self.assertEqual((parent / marker).read_text(), contents)
            partial = root / 'partial'
            partial.mkdir()
            for folder in ('inspection', 'runs', 'logs'):
                (partial / folder).mkdir()
            (partial / 'plan.json').write_text(json.dumps(plan))
            # Even a valid-looking sweep.json must not override this protection.
            for with_source in (False, True):
                if with_source:
                    (partial / 'sweep.json').write_text(json.dumps(plan))
                with self.subTest(with_source=with_source), self.assertRaisesRegex(ValueError, 'existing evidence'):
                    self.sweep['execute'](plan, root, partial / 'runs' / 'nested', unexpected)
                self.assertFalse((partial / 'runs' / 'nested').exists())
            alias = root / 'alias'
            alias.symlink_to(partial, target_is_directory=True)
            with self.assertRaisesRegex(ValueError, 'existing evidence'):
                self.sweep['execute'](plan, root, alias / 'nested', unexpected)
            self.assertFalse((partial / 'nested').exists())
            unsafe = root / 'unsafe'
            unsafe.mkdir()
            (unsafe / 'sweep.json').symlink_to(root / 'missing')
            with self.assertRaisesRegex(ValueError, 'existing evidence'):
                self.sweep['execute'](plan, root, unsafe / 'nested', unexpected)
            self.assertFalse((unsafe / 'nested').exists())

    def test_sweep_publication_retained_values_and_static_fallback(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            literal = 'µV </script><script>alert(1)</script> & "literal"'
            extras = ['application.amplitude=0.5', 'processing.label=' + literal]
            fixtures = {'case-1': self.fixture(root / 'fixture-1', '3'),
                        'case-2': self.fixture(root / 'fixture-2', '4', mismatch=True, extra_overrides=extras),
                        'case-3': self.fixture(root / 'fixture-3', '5')}
            plan = self.plan('3', '4', '5', on_mismatch='stop')
            plan['sets'][1]['parameters'].update(dict(x.split('=', 1) for x in extras))
            # The source workspace may have a checked-in input named sweep.json.
            (root / 'sweep.json').write_text(json.dumps(plan))
            source = root / 'sweep'
            self.assertEqual(self.sweep['execute'](plan, root, source, self.runner(fixtures, [])), 1)
            evidence = self.sweep['manifest'](source)
            source_manifest = (source / 'sweep-manifest.json').read_bytes()
            # Relocation and publishing must not require original fixtures,
            # application executables or reference trees.
            relocated = root / 'relocated'
            shutil.move(source, relocated)
            for path in root.glob('fixture-*'):
                shutil.rmtree(path)
            tool = ROOT / 'bin/vigilia-sweep'
            static = root / 'static'
            output = root / 'interactive'
            for destination, flags in [(static, []), (output, ['--interactive', '--media-assets'])]:
                result = run([tool, 'publish', relocated, '--output-directory', destination, *flags])
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                page = (destination / 'index.html').read_text()
                self.assertIn('Original sweep totals', page)
                self.assertIn('passed: 1', page)
                self.assertIn('failed: 1', page)
                self.assertIn('not-run: 1', page)
                self.assertIn('application.amplitude', page)
                self.assertIn('processing.count', page)
                self.assertIn('processing.label', page)
                self.assertIn('&lt;/script&gt;&lt;script&gt;alert(1)&lt;/script&gt;', page)
                self.assertNotIn('<script>alert(1)</script>', page)
                self.assertEqual({p.parent.name for p in (destination / 'points').glob('*/index.html')},
                                 {'case-1', 'case-2'})
                for point, outcome in [('case-1', 'passed'), ('case-2', 'failed')]:
                    detail = (destination / 'points' / point / 'index.html').read_text()
                    self.assertIn('Native assertion outcome: ' + outcome, detail)
                    self.assertIn('Expected benchmark consumed by this comparison', detail)
                    self.assertIn('../../index.html', detail)
                    self.assertIn('Run ID:', detail)
                validation = run([ROOT / 'bin/vigilia-validate-publication', destination])
                self.assertEqual(validation.returncode, 0, validation.stderr)
            page = (static / 'index.html').read_text()
            self.assertNotIn('<script>', page)
            self.assertIn('points/case-1/index.html', page)
            self.assertNotIn('points/case-3/index.html', page)
            self.assertIn("script-src 'sha256-", (output / 'index.html').read_text())

            def exercise(page):
                rows = page.locator('tbody tr[data-values]')
                visible = page.locator('tbody tr[data-values]:visible')
                self.assertEqual(rows.count(), 3)
                self.assertEqual(visible.count(), 3)
                totals = page.locator('#sweep-totals').inner_text()
                page.get_by_label('processing.count', exact=True).select_option(label='integer: "3" (1)')
                self.assertEqual(visible.count(), 1)
                self.assertIn('case-1', visible.inner_text())
                # Both values occur in accepted inspections, but not together.
                page.get_by_label('application.amplitude', exact=True).select_option(label='number: "0.5" (0)')
                self.assertEqual(visible.count(), 0)
                self.assertIn('No retained point matches', page.get_by_role('status').inner_text())
                self.assertEqual(page.locator('#sweep-totals').inner_text(), totals)
                page.get_by_role('button', name='Explore outcome matrix').click()
                # Both axes have accepted values, but the selected cross
                # combination has no accepted coordinate or borrowed verdict.
                page.get_by_label('Horizontal parameter').select_option(label='application.amplitude')
                page.get_by_label('Vertical parameter').select_option(label='processing.count')
                self.assertEqual(page.locator('#sweep-matrix td').inner_text(), 'No accepted point')
                page.get_by_role('button', name='Reset filters').click()
                self.assertEqual(visible.count(), 3)
                page.get_by_label('Verification outcome', exact=True).select_option(label='not-run')
                self.assertEqual(visible.count(), 1)
                self.assertIn('No verified processing result', visible.inner_text())
                self.assertEqual(visible.get_by_role('link').count(), 0)
                page.get_by_label('Verification outcome', exact=True).select_option(label='failed')
                self.assertIn('case-2', visible.inner_text())
                visible.get_by_role('link', name='Processing evidence').click()
                self.assertIn('Native assertion outcome: failed', page.locator('body').inner_text())
                page.get_by_role('link', name='Back to sweep overview').click()
                self.assertEqual(page.locator('tbody tr[data-values]:visible').count(), 3)

            PublicationTests.interactive_browser(self, output, exercise, local=True)
            package = root / 'publication.zip'
            validation = run([ROOT / 'bin/vigilia-validate-publication', output, '--package', package])
            self.assertEqual(validation.returncode, 0, validation.stderr)
            import zipfile
            unpacked = root / 'unpacked'
            with zipfile.ZipFile(package) as archive:
                archive.extractall(unpacked)
            self.assertEqual(run([ROOT / 'bin/vigilia-validate-publication', unpacked]).returncode, 0)
            for destination in (relocated / 'nested', relocated / 'runs' / 'case-1' / 'nested', output):
                refused = run([tool, 'publish', relocated, '--output-directory', destination])
                self.assertNotEqual(refused.returncode, 0)
                if destination != output:
                    self.assertFalse(destination.exists())
            # Packaging and generic publication manifest creation cannot
            # add files to finalized sweep evidence either.
            refused = run([ROOT / 'bin/vigilia-validate-publication', output, '--package', relocated / 'archive.zip'])
            self.assertNotEqual(refused.returncode, 0)
            self.assertFalse((relocated / 'archive.zip').exists())
            self.assertEqual(self.sweep['manifest'](relocated), evidence)
            self.assertEqual((relocated / 'sweep-manifest.json').read_bytes(), source_manifest)
            # A tampered source is refused before a publication is created.
            (relocated / 'logs/case-1.run.log').write_text('tampered')
            bad = root / 'tampered-publication'
            refusal = run([tool, 'publish', relocated, '--output-directory', bad])
            self.assertNotEqual(refusal.returncode, 0)
            self.assertFalse(bad.exists())

    def test_sweep_view_numeric_ranks_preserve_literal_types_and_units(self):
        def entry(kind, argument, unit=''):
            return {'type': kind, 'argument': argument, 'unit': unit}
        values = [
            {'processing.value': entry('number', '9007199254740992', 'Hz'),
             'processing.mixed': entry('number', '1', 'Hz'),
             'processing.kind': entry('integer', '1'),
             'processing.label': entry('string', 'literal')},
            {'processing.value': entry('number', '9007199254740993', 'Hz'),
             'processing.mixed': entry('number', '1', 'kHz'),
             'processing.kind': entry('enum', '1')},
            {'processing.value': entry('number', '1e-2', 'Hz')},
            {},
            {'processing.value': entry('number', '0.010', 'Hz')},
        ]
        copy = json.loads(json.dumps(values))
        indexed = self.sweep['sweep_view_values'](values)
        self.assertEqual(values, copy)
        self.assertEqual([row['processing.value']['rank'] if row else None for row in indexed],
                         [1, 2, 0, None, 0])
        self.assertEqual(indexed[4]['processing.value']['argument'], '0.010')
        self.assertEqual(indexed[1]['processing.value']['argument'], '9007199254740993')
        self.assertNotIn('rank', indexed[0]['processing.mixed'])
        self.assertNotIn('rank', indexed[1]['processing.mixed'])
        self.assertNotIn('rank', indexed[0]['processing.kind'])
        self.assertNotIn('rank', indexed[1]['processing.kind'])
        self.assertNotIn('rank', indexed[0]['processing.label'])
        self.assertEqual(indexed[3], {})

    def test_sweep_explorer_pagination_ranges_facets_and_sparse_matrix(self):
        # Presentation-only synthetic index: exercise a larger navigation
        # model without producing extra native runs or accepting fake source
        # evidence. The adjacent publisher test exercises the actual validated
        # sweep and refusal boundaries.
        import collections
        import hashlib
        import re
        import base64

        def entry(kind, argument, unit=''):
            return {'type': kind, 'argument': str(argument), 'unit': unit}

        records, values = [], []

        def point(id_, x, y, status, mode='normal'):
            recorded = ({} if x is None else {
                'application.axis': entry('number', x, 'Hz'),
                'processing.bins': entry('integer', y),
                'processing.mode': entry('enum', mode),
                'processing.mixed-unit': entry('number', 1, 'Hz' if mode == 'normal' else 'kHz')})
            parameters = {name: data['argument'] for name, data in recorded.items()}
            row = {'id': id_, 'parameters': parameters, 'accepted': (
                {'case': 'case.module/case', 'parameter_set_id': 'a' * 64} if recorded else None),
                'inspection_status': 'accepted' if recorded else 'error', 'inspection_exit': 0 if recorded else 1,
                'status': status, 'execution_exit': 0 if status == 'passed' else 1 if status == 'failed' else None,
                'run_id': id_ + '-native' if status in ('passed', 'failed') else None}
            records.append(row)
            values.append(recorded)

        for i in range(21):
            point(f'p-{i:02d}', i, i, 'passed' if i != 2 else 'failed')
        point('p-mixed', 1, 1, 'failed', 'alternate')
        point('p-unrun', 1, 1, 'not-run', 'alternate')
        point('p-error', 2, 1, 'error')
        point('p-timeout', 2, 0, 'timeout')
        point('p-interrupted', 0, 2, 'interrupted')
        point('p-refused', None, None, 'not-run')

        result = {'points': records, 'counts': dict(collections.Counter(row['status'] for row in records)),
                  'inspection_counts': dict(collections.Counter(row['inspection_status'] for row in records)),
                  'inspection_gate': 'refused', 'exit_code': 1}
        # Synthetic rows model navigation states only; the publisher still
        # refuses an inconsistent native aggregate.
        plan = {'module': 'case.module.yml'}
        with tempfile.TemporaryDirectory() as work:
            output = Path(work)
            static = self.sweep['sweep_page'](plan, result, values, 'a' * 64, False)
            interactive = self.sweep['sweep_page'](plan, result, values, 'a' * 64, True)
            self.assertEqual(static.count('<tr data-status='), 27)
            self.assertEqual(interactive.count('<tr data-status='), 27)
            self.assertNotIn('<script>', static)
            self.assertNotIn('sweep-projection', static.split('</style>', 1)[1])
            script, = re.findall(r'<script>(.*?)</script>', interactive, re.S)
            digest = base64.b64encode(hashlib.sha256(script.encode('utf-8')).digest()).decode()
            self.assertIn(f"script-src 'sha256-{digest}'", interactive)
            self.assertIn("default-src 'none'", interactive)
            self.assertNotIn('points/p-unrun/index.html', interactive)
            self.assertNotIn('points/p-refused/index.html', interactive)
            (output / 'index.html').write_text(interactive)

            def exercise(page):
                visible = page.locator('#sweep-points tr:visible')
                message = page.locator('#sweep-matches')
                totals = page.locator('#sweep-totals').inner_text()

                def choose(name, prefix):
                    control = page.get_by_label(name, exact=True)
                    matching = [o for o in control.locator('option').all_text_contents()
                                if o == prefix or o.startswith(prefix + ' (')]
                    self.assertEqual(len(matching), 1, matching)
                    control.select_option(label=matching[0])

                self.assertEqual(visible.count(), 10)
                self.assertIn('27 of 27', message.inner_text())
                choose('Points per page', '5')
                self.assertEqual(visible.count(), 5)
                page.get_by_role('button', name='Next page').click()
                self.assertIn('p-05', visible.first.inner_text())
                choose('Sort points by', 'application.axis')
                choose('Point sort direction', 'Descending')
                self.assertIn('p-20', visible.first.inner_text())
                choose('Points per page', 'All')
                self.assertIn('p-refused', visible.last.inner_text())
                page.get_by_role('button', name='Explore outcome matrix').click()
                self.assertIn('limit 256', page.locator('#sweep-projection-message').inner_text())
                self.assertEqual(page.locator('#sweep-matrix td').count(), 0)
                self.assertEqual(page.get_by_label('processing.mixed-unit minimum', exact=True).count(), 0)

                # Inclusive numeric bounds use server-side ranks, no browser
                # conversion or lexical ordering of numeric values.
                choose('application.axis minimum', 'number: "1" Hz')
                choose('application.axis maximum', 'number: "2" Hz')
                choose('processing.bins maximum', 'integer: "2"')
                self.assertEqual(visible.count(), 6)
                matrix = page.locator('#sweep-matrix')
                self.assertEqual(matrix.locator('td').count(), 6)
                self.assertIn('p-01: passed', matrix.locator('.matrix-mixed').inner_text())
                self.assertIn('p-mixed: failed', matrix.locator('.matrix-mixed').inner_text())
                self.assertIn('p-unrun: not-run', matrix.locator('.matrix-mixed').inner_text())
                self.assertEqual(matrix.locator('.matrix-mixed a').count(), 2)
                self.assertEqual(matrix.locator('.matrix-error').inner_text(), 'p-error: error')
                self.assertEqual(matrix.locator('.matrix-timeout').inner_text(), 'p-timeout: timeout')
                self.assertEqual(matrix.locator('.matrix-unrecorded').count(), 2)
                self.assertIn('1 of 27', page.locator('#sweep-projection-message').inner_text())
                # Facet counts reflect the other filters (but not the field's
                # own range/exact filter); zero-count choices are not disabled.
                choose('processing.mode', 'enum: "alternate"')
                self.assertEqual(visible.count(), 2)
                self.assertEqual(matrix.locator('.matrix-filtered').count(), 3)
                label_control = page.get_by_label('processing.bins', exact=True)
                self.assertIn('integer: "2" (0)', label_control.locator('option').all_text_contents())
                choose('processing.bins', 'integer: "2"')
                self.assertEqual(visible.count(), 0)
                self.assertIn('No retained point matches', message.inner_text())
                self.assertEqual(page.locator('#sweep-totals').inner_text(), totals)
                page.get_by_role('button', name='Reset filters').click()
                self.assertEqual(visible.count(), 27)
                # Search unplaced/refused point and prove no link or projected verdict.
                page.get_by_label('Search points and evidence identities').fill('P-REFUSED')
                self.assertEqual(visible.count(), 1)
                self.assertEqual(visible.get_by_role('link').count(), 0)
                self.assertIn('p-refused', visible.inner_text())
                page.get_by_role('button', name='Reset filters').click()
                choose('application.axis minimum', 'number: "10" Hz')
                choose('application.axis maximum', 'number: "2" Hz')
                self.assertIn('Minimum exceeds maximum', message.inner_text())
                self.assertEqual(visible.count(), 0)
                page.get_by_role('button', name='Reset filters').click()
                choose('Horizontal parameter', 'processing.bins')
                self.assertIn('Choose two different', page.locator('#sweep-projection-message').inner_text())
                self.assertEqual(page.locator('#sweep-totals').inner_text(), totals)
                # With scripting disabled, the full original source order and
                # links are visible; there is no matrix masquerading as evidence.
                context = page.context.browser.new_context(java_script_enabled=False)
                try:
                    static_page = context.new_page()
                    static_page.goto((output / 'index.html').resolve().as_uri())
                    self.assertEqual(static_page.locator('#sweep-points tr:visible').count(), 27)
                    self.assertIn('p-00', static_page.locator('#sweep-points tr').first.inner_text())
                    self.assertFalse(static_page.locator('#sweep-controls').is_visible())
                    self.assertFalse(static_page.locator('#sweep-projection').is_visible())
                finally:
                    context.close()

            PublicationTests.interactive_browser(self, output, exercise, local=True)

    def test_sweep_publication_refused_inspection_and_unverified_runtime(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            fixtures = {'case-1': self.fixture(root / 'fixture', '4')}
            plan = self.plan('4')
            # Accepted inspection followed by a timeout is not verification.
            # A rejected inspection has no effective parameter values at all.
            for name, exceptions, outcome in [
                ('timeout', {('case-1', False): 'timeout'}, 'timeout'),
                ('refused', {('case-1', True): 'timeout'}, 'not-run')]:
                source = root / name
                self.assertEqual(self.sweep['execute'](plan, root, source,
                                 self.runner(fixtures, [], exceptions)), 1)
                destination = root / (name + '-publication')
                result = run([ROOT / 'bin/vigilia-sweep', 'publish', source, '--output-directory', destination,
                              '--interactive'])
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                page = (destination / 'index.html').read_text()
                self.assertIn(f'data-status="{outcome}"', page)
                self.assertIn('No verified processing result', page)
                self.assertFalse((destination / 'points').exists())
                if name == 'refused':
                    self.assertIn('No accepted inspection', page)
                    self.assertIn('data-values="{}"', page)
                else:
                    self.assertIn('application.amplitude', page)
                self.assertEqual(run([ROOT / 'bin/vigilia-validate-publication', destination]).returncode, 0)

    def test_real_child_timeout_and_literal_arguments(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            code = self.sweep['invoke']([sys.executable, '-c', 'import sys; print(sys.argv[1])', '$(touch bad)'],
                                        root, root / 'literal.log', 3)
            self.assertEqual(code, 0)
            self.assertEqual((root / 'literal.log').read_text().strip(), '$(touch bad)')
            self.assertFalse((root / 'bad').exists())
            code = self.sweep['invoke']([sys.executable, '-c', 'import time; print("started", flush=True); time.sleep(30)'],
                                        root, root / 'timeout.log', 1)
            self.assertEqual(code, 'timeout')
            self.assertIn('started', (root / 'timeout.log').read_text())


class CollectionTests(unittest.TestCase):
    def setUp(self):
        import runpy
        temp = tempfile.TemporaryDirectory(prefix="vigilia-collection-")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.sources = self.root / 'retained sources'
        self.sources.mkdir()
        self.collection = runpy.run_path(str(ROOT / 'bin/vigilia-collection'))
        self.sweep = self.collection['SWEEP']
        self.execution = self.collection['EXECUTION']
        self.tool = ROOT / 'bin/vigilia-collection'
        self.fixture = SweepTests()
        self.calls = []
        self.catalog_path = self.root / 'catalog.json'
        self.output = self.root / 'collection'

    def prepare_sources(self, numeric=False):
        fixtures = {'case-1': self.fixture.fixture(self.root / 'native-1', '3', numeric=numeric),
                    'case-2': self.fixture.fixture(self.root / 'native-2', '4', mismatch=True, numeric=numeric)}
        plan = self.fixture.plan('3', '4', require_snapshots=True)
        self.assertEqual(self.sweep['execute'](plan, self.root, self.sources / 'sweep-one',
                         self.fixture.runner(fixtures, self.calls)), 1)
        # A separate native invocation may use the same effective parameter
        # set: equality of parameters does not imply equality of runs.
        request_fixture = {'case-1': self.fixture.fixture(self.root / 'native-request', '3', numeric=numeric)}
        project = self.root / 'reviewed project'
        project.mkdir()
        approval_plan = project / 'sweep.json'
        approval_plan.write_text(json.dumps(plan))
        approval = self.root / 'approval.json'
        pin = self.execution['approve'](approval_plan, project, approval)
        self.assertEqual(self.execution['request'](approval, pin, 'case-1', project,
                         self.sources / 'request one', self.fixture.runner(request_fixture, self.calls)), 0)
        self.assertEqual(self.sweep['execute'](self.fixture.plan('3'), self.root, self.sources / 'refused',
                         self.fixture.runner(fixtures, self.calls, {('case-1', True): 'timeout'})), 1)
        # Original project and unsealed native fixtures are not required.
        shutil.rmtree(project)
        approval.unlink()
        for fixture in self.root.glob('native-*'):
            shutil.rmtree(fixture)
        self.catalog = {'schema_version': 1, 'sources': [
            {'id': 'first', 'kind': 'sweep', 'path': 'sweep-one'},
            {'id': 'repeat', 'kind': 'request', 'path': 'request one', 'approval_sha256': pin},
            {'id': 'refused', 'kind': 'sweep', 'path': 'refused'}]}
        self.catalog_path.write_text(json.dumps(self.catalog))

    def call(self, operation, directory=None, *options, expected=0, root=None):
        directory = directory if directory is not None else self.output
        result = run([self.tool, operation, directory, '--source-root', root or self.sources, *options], timeout=60)
        self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
        return result

    def test_collection_epoch_pins_lineage_relocation_and_comparison(self):
        import hashlib
        self.prepare_sources(numeric=True)
        self.call('build', self.catalog_path, '--output-directory', self.output)
        parent, parent_pin = self.collection['validate'](self.output, self.sources)
        snapshot = self.root / 'old-snapshot'
        old_receipt = json.loads(self.call('prepare-query', None, '--output-directory', snapshot).stdout)
        old_snapshot = self.execution['manifest'](snapshot)
        old_index = self.execution['manifest'](self.output)
        project = self.root / 'reviewed'
        project.mkdir()
        plan = project / 'sweep.json'
        plan.write_text(json.dumps(self.fixture.plan('3', '4', require_snapshots=True)))
        approval = self.root / 'approval.json'
        pin = self.execution['approve'](plan, project, approval)
        fixture = self.fixture.fixture(self.root / 'native-fresh', '4', numeric=True)
        raw = self.execution['canonical'](self.execution['prepare'](approval, pin, 'case-2', project))
        proposal_pin = hashlib.sha256(raw).hexdigest()
        request = self.sources / 'fresh request'
        self.assertEqual(self.execution['submit'](approval, pin, raw, proposal_pin, project, request,
                         authorization='explicit-cli-trust',
                         runner=self.fixture.runner({'case-2': fixture}, self.calls)), 0)
        manifest_pin = hashlib.sha256((request / 'execution-manifest.json').read_bytes()).hexdigest()
        evidence = self.execution['manifest'](self.sources)
        before_calls = list(self.calls)
        epoch = self.root / 'epoch'
        admission = ['fresh', request.name, pin, proposal_pin, manifest_pin]
        base = ['--index-sha256', parent_pin, '--output-directory', epoch]
        for i in (2, 3, 4):
            wrong = list(admission)
            wrong[i] = '0' * 64
            self.call('extend', None, *base, '--request', *wrong, expected=1)
            self.assertFalse(epoch.exists())
        self.call('extend', None, *base, '--request', *admission, '--request', *admission, expected=1)
        self.call('extend', None, *base, '--request', 'first', *admission[1:], expected=1)
        self.call('extend', None, *base, '--request', 'legacy', 'request one',
                  parent['sources'][1]['approval_sha256'], proposal_pin,
                  parent['sources'][1]['manifest_sha256'], expected=1)
        self.assertFalse(epoch.exists())
        receipt = json.loads(self.call('extend', None, *base, '--request', *admission).stdout)
        self.assertEqual(receipt['parent_index_sha256'], parent_pin)
        self.assertEqual(receipt['point_count'], 5)
        self.assertEqual(receipt['source_count'], 4)
        self.assertEqual(receipt['added_requests'][0]['proposal_sha256'], proposal_pin)
        index, pin2 = self.collection['validate'](epoch / 'collection', self.sources)
        self.assertEqual(index['sources'][:-1], parent['sources'])
        self.assertEqual(index['catalog']['sources'][:-1], parent['catalog']['sources'])
        self.assertEqual(pin2, receipt['index_sha256'])
        self.assertEqual(json.loads(self.call('validate-epoch', epoch, '--receipt-sha256',
                                              receipt['receipt_sha256']).stdout), receipt)
        moved = self.root / 'relocated-epoch'
        shutil.copytree(epoch, moved)
        self.call('validate-epoch', moved, '--receipt-sha256', receipt['receipt_sha256'])
        query = self.collection['query_index'](epoch / 'query-snapshot', receipt['snapshot_sha256'],
                                                source='fresh', point='case-2')
        self.assertEqual(query['point_count'], 5)
        self.assertEqual(query['points'][0]['status'], 'passed')
        old = self.collection['query_index'](snapshot, old_receipt['snapshot_sha256'])
        self.assertEqual(old['point_count'], 4)
        comparative = self.root / 'epoch-comparison'
        self.call('compare', epoch / 'collection', '--output-directory', comparative,
                  '--point', 'first', 'case-2', '--point', 'fresh', 'case-2',
                  '--checkpoint', 'residual', '--domain', 'text', '--x-column', 'x',
                  '--y-column', 'y', '--match-column', 'edge')
        data = json.loads((comparative / 'comparison.json').read_text())
        self.assertEqual([x['native_outcome'] for x in data['series']], ['failed', 'passed'])
        self.assertEqual(len({x['run_id'] for x in data['series']}), 2)
        self.assertEqual(len({x['parameter_set_id'] for x in data['series']}), 1)
        self.call('prepare-query', epoch / 'collection', '--output-directory', epoch / 'nested', expected=1)
        self.call('extend', None, *base, '--request', *admission, expected=1)
        # Even a freshly pinned forged ancestry must be rejected.
        receipt_path = moved / 'collection-epoch-receipt.json'
        forged = json.loads(receipt_path.read_text())
        forged['parent_index_sha256'] = '0' * 64
        forged_raw = self.collection['canonical'](forged)
        receipt_path.write_bytes(forged_raw)
        self.call('validate-epoch', moved, '--receipt-sha256', hashlib.sha256(forged_raw).hexdigest(), expected=1)
        self.assertEqual(self.execution['manifest'](self.sources), evidence)
        self.assertEqual(self.execution['manifest'](snapshot), old_snapshot)
        self.assertEqual(self.execution['manifest'](self.output), old_index)
        self.assertEqual(self.calls, before_calls)
        # A changed historical source must prevent admission as well as
        # validation; the old offline query snapshot remains readable.
        old_manifest = self.sources / 'sweep-one' / 'sweep-manifest.json'
        original = old_manifest.read_bytes()
        old_manifest.write_bytes(original + b' ')
        self.call('extend', None, '--index-sha256', parent_pin, '--output-directory',
                  self.root / 'bad-parent', '--request', *admission, expected=1)
        self.assertFalse((self.root / 'bad-parent').exists())
        self.call('validate-epoch', epoch, '--receipt-sha256', receipt['receipt_sha256'], expected=1)
        self.assertEqual(self.collection['query_index'](snapshot, old_receipt['snapshot_sha256'])['point_count'], 4)
        old_manifest.write_bytes(original)
        # Replacing snapshot bytes must not pass even with intact native sources.
        relocated_db = moved / 'query-snapshot/collection-query.sqlite3'
        relocated_db.chmod(0o600)
        receipt_path.write_bytes((epoch / 'collection-epoch-receipt.json').read_bytes())
        with relocated_db.open('ab') as stream:
            stream.write(b'changed')
        self.call('validate-epoch', moved, '--receipt-sha256', receipt['receipt_sha256'], expected=1)
        tampered = request / 'execution-manifest.json'
        tampered.write_bytes(tampered.read_bytes() + b' ')
        self.call('validate-epoch', epoch, '--receipt-sha256', receipt['receipt_sha256'], expected=1)
        self.call('extend', None, '--index-sha256', parent_pin, '--output-directory',
                  self.root / 'bad-epoch', '--request', *admission, expected=1)
        self.assertFalse((self.root / 'bad-epoch').exists())

    def test_explorer_empty_query_compatible_with_strict_parsers(self):
        from unittest import mock
        from urllib.parse import parse_qs

        parse = self.collection['explorer_fields']

        # Python versions that reject an empty query under strict parsing
        # must still display the unfiltered explorer page. Simulate that
        # behavior even when this test runs on a newer Python.
        def strict_legacy_parser(encoded, **options):
            if encoded == '':
                raise ValueError("bad query field: ''")
            return parse_qs(encoded, **options)

        with mock.patch('urllib.parse.parse_qs', side_effect=strict_legacy_parser) as legacy:
            self.assertEqual(parse('', ('search',)), {})
            legacy.assert_not_called()
            self.assertEqual(parse('search=', ('search',)), {'search': ['']})
            self.assertEqual(parse('search=a%26b', ('search',)), {'search': ['a&b']})
            # Do not relax strict parsing or the request-field allowlist.
            for invalid in ('search', 'search=x&', '&', 'unknown=x'):
                with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                    parse(invalid, ('search',))
            with self.assertRaises(ValueError):
                parse('search=' + 'x' * self.collection['EXPLORER_MAX_FORM'], ('search',))

    def test_local_explorer_http_and_retained_publication_boundaries(self):
        import http.client
        import re
        import select
        import signal
        from urllib.parse import urlencode, urlsplit

        self.prepare_sources(numeric=True)
        source_bytes = self.execution['manifest'](self.sources)
        self.call('build', self.catalog_path, '--output-directory', self.output)
        snapshot = self.root / 'snapshot'
        receipt = json.loads(self.call('prepare-query', None, '--output-directory', snapshot).stdout)
        index_pin, snapshot_pin = receipt['index_sha256'], receipt['snapshot_sha256']
        index_bytes = (self.output / self.collection['INDEX']).read_bytes()
        db = snapshot / self.collection['QUERY_DB']
        db_bytes = db.read_bytes()
        output = self.root / 'session output'
        args = [self.tool, 'serve', self.output, '--source-root', self.sources,
                '--index-sha256', index_pin, '--query-snapshot', snapshot,
                '--snapshot-sha256', snapshot_pin, '--output-directory', output,
                '--max-publications', '2']
        for option in ('--index-sha256', '--snapshot-sha256'):
            wrong = list(args)
            wrong[wrong.index(option) + 1] = '0' * 64
            self.assertEqual(run(wrong).returncode, 1)
            self.assertFalse(output.exists())
        mismatched_snapshot = self.root / 'different snapshot'
        mismatched_snapshot.mkdir()
        foreign_db = mismatched_snapshot / self.collection['QUERY_DB']
        index, _ = self.collection['validate'](self.output, self.sources)
        self.collection['write_query_db'](foreign_db, index, 'a' * 64)
        wrong = list(args)
        wrong[wrong.index('--query-snapshot') + 1] = mismatched_snapshot
        wrong[wrong.index('--snapshot-sha256') + 1] = self.collection['query_db_digest'](foreign_db)
        self.assertIn('different collection index', run(wrong).stderr)
        self.assertFalse(output.exists())
        wrong = list(args)
        wrong[wrong.index('--output-directory') + 1] = self.output / 'nested'
        self.assertEqual(run(wrong).returncode, 1)
        self.assertFalse((self.output / 'nested').exists())
        proc = subprocess.Popen([str(x) for x in args], cwd=ROOT, text=True,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            self.assertTrue(select.select([proc.stdout], [], [], 20)[0], 'explorer did not announce URL')
            line = proc.stdout.readline()
            self.assertTrue(line.startswith('Collection explorer: '), line)
            url = urlsplit(line.split(': ', 1)[1].strip())
            self.assertEqual(url.hostname, '127.0.0.1')
            base, origin = url.path, f'http://{url.netloc}'

            def request(route='', form=None, headers=None, status=200, raw=False, path=None):
                connection = http.client.HTTPConnection(url.hostname, url.port, timeout=30)
                try:
                    default = {} if form is None else {'Content-Type': 'application/x-www-form-urlencoded',
                                                       'Origin': origin}
                    default.update(headers or {})
                    default = {key: value for key, value in default.items() if value is not None}
                    body = None if form is None else urlencode(form, doseq=True)
                    target = path or base + route
                    connection.request('GET' if form is None else 'POST', target, body, default)
                    response = connection.getresponse()
                    content = response.read()
                    self.assertEqual(response.status, status, content[:1500])
                    self.assertEqual(response.getheader('Cache-Control'), 'no-store')
                    self.assertEqual(response.getheader('X-Content-Type-Options'), 'nosniff')
                    # Successful form-bearing overview pages need a same-origin
                    # referrer policy so HTML POSTs keep their real Origin.
                    # Every other response retains the stricter no-referrer.
                    policy = 'same-origin' if (status == 200 and form is None and
                                               urlsplit(target).path == base) else 'no-referrer'
                    self.assertEqual(response.getheader('Referrer-Policy'), policy)
                    self.assertIsNone(response.getheader('Access-Control-Allow-Origin'))
                    return content if raw else content.decode()
                finally:
                    connection.close()

            page = request()
            self.assertIn('4 of 4 points match', page)
            self.assertIn('Historical metadata', page)
            self.assertNotIn('Prepare approved experiment', page)
            request('prepare', status=404)
            request('prepare', {'point': 'case-1'}, status=404)
            self.assertIn('first/case-2', page)
            self.assertIn('refused/case-1', page)
            self.assertIn('Not available', page)
            query = urlencode(dict(name1='processing.count', kind1='integer', argument1='3', unit1=''))
            filtered = request('?' + query)
            self.assertIn('2 of 4 points match', filtered)
            self.assertNotIn('first/case-2</th>', filtered)
            self.assertIn('1 of 4 points match', request('?source=first&outcome=failed'))
            self.assertIn('offset 1, showing 3', request('?limit=10&offset=1'))
            self.assertIn('0 of 4 points match', request('?' + urlencode(dict(search='<script>alert(987654321)</script>'))))
            self.assertNotIn('<script>alert(987654321)</script>', request('?' + urlencode(dict(search='<script>alert(987654321)</script>'))))
            request('?limit=256', status=400)
            request('?source=first&source=repeat', status=400)
            request('?source-root=/etc', status=400)
            request(path='/not-the-session/', status=404)
            request(headers={'Host': 'example.org'}, status=403)
            request(headers={'Sec-Fetch-Site': 'cross-site'}, status=403)
            request('detail?observation=first/case-2', status=404)
            request('detail', {'observation': 'first/case-2'}, {'Origin': 'http://example.org'}, status=403)
            request('detail', {'observation': 'first/case-2'}, {'Origin': 'null'}, status=403)
            request('detail', {'observation': 'first/case-2'}, {'Origin': None}, status=403)
            request('detail', {'observation': 'first/case-2'}, {'Sec-Fetch-Site': 'cross-site'}, status=403)
            request('detail', {'observation': 'refused/case-1'}, status=400)
            request('detail', {'observation': '../collection'}, status=400)
            request('detail', {'observation': 'first/case-2', 'command': 'not permitted'}, status=400)
            request('detail', {'observation': 'first/case-2', 'unused': 'x' * 17000}, status=400)
            self.assertEqual(list(output.iterdir()), [])

            generated = request('detail', {'observation': 'first/case-2'})
            self.assertIn('Generated detail publication', generated)
            publication = re.search(r'href="([^"]+/index.html)"', generated)[1]
            key = publication.split('/')[-2]
            detail_path = output / key
            self.assertIn('Native assertion outcome: failed', request(path=publication))
            binding = json.loads(request(path=publication.replace('index.html', 'detail.json')))
            self.assertEqual(binding['point']['status'], 'failed')
            manifest = request(path=publication.replace('index.html', 'publication-manifest.json'), raw=True)
            self.assertIn(self.collection['digest'](manifest), generated)
            before = self.execution['manifest'](output)
            self.assertIn('Reused pinned publication', request('detail', {'observation': 'first/case-2'}))
            self.assertEqual(self.execution['manifest'](output), before)
            request(path=publication.replace('index.html', '../collection-index.json'), status=400)

            comparison = dict(observation=['first/case-1', 'first/case-2'], checkpoint='residual',
                              domain='text', alignment='column', x_column='x', y_column='y',
                              match_columns='edge', vary='processing.count')
            request('compare', dict(comparison, vary=''), status=400)
            self.assertEqual(self.execution['manifest'](output), before)
            # Optional real browser exercises both genuine HTML POST forms
            # and checks their actual Origin and HTTP status before waiting
            # for a result element. A 403 must not look like a locator timeout.
            if os.environ.get('WV_PUBLICATION_BROWSER') == '1':
                from playwright.sync_api import sync_playwright
                with sync_playwright() as playwright:
                    browser = playwright.chromium.launch(executable_path=os.environ.get('WV_PUBLICATION_CHROMIUM') or None)
                    try:
                        browser_page = browser.new_page()

                        def submit(button, route):
                            with browser_page.expect_response(
                                lambda response: response.request.method == 'POST' and
                                urlsplit(response.url).path == base + route
                            ) as pending:
                                browser_page.get_by_role('button', name=button, exact=True).click()
                            response = pending.value
                            sent_origin = response.request.all_headers().get('origin')
                            self.assertEqual(response.status, 200,
                                             f'Browser POST /{route} sent Origin={sent_origin!r}: {response.text()[-1000:]}')
                            self.assertEqual(sent_origin, origin, f'Browser POST /{route} must carry the same Origin')
                            return response

                        initial = browser_page.goto(origin + base)
                        self.assertEqual(initial.status, 200)
                        self.assertEqual(initial.headers.get('referrer-policy'), 'same-origin')
                        browser_page.locator('select[name=source]').select_option('first')
                        browser_page.locator('select[name=outcome]').select_option('failed')
                        browser_page.get_by_role('button', name='Search', exact=True).click()
                        self.assertIn('1 of 4 points match', browser_page.locator('#matches').inner_text())
                        submit('Open detail', 'detail')
                        self.assertIn('Reused pinned publication', browser_page.locator('h1').inner_text())
                        browser_page.get_by_role('link', name='Open retained publication').click()
                        self.assertIn('Native assertion outcome: failed', browser_page.locator('body').inner_text())
                        self.assertEqual(self.execution['manifest'](output), before)

                        browser_page.goto(origin + base)
                        for observation in comparison['observation']:
                            browser_page.get_by_role('checkbox', name='Compare ' + observation, exact=True).check()
                        for field in ('checkpoint', 'domain', 'x_column', 'y_column', 'match_columns', 'vary'):
                            browser_page.locator(f'#compare input[name={field}]').fill(comparison[field])
                        browser_page.locator('#compare select[name=alignment]').select_option(comparison['alignment'])
                        result = submit('Publish comparison', 'compare').text()
                    finally:
                        browser.close()
            else:
                result = request('compare', comparison)
            self.assertIn('Generated comparative publication', result)
            comparative = re.search(r'href="([^"]+/index.html)"', result)[1]
            data = json.loads(request(path=comparative.replace('index.html', 'comparison.json')))
            self.assertEqual(data['collection_sha256'], index_pin)
            self.assertEqual([x['native_outcome'] for x in data['series']], ['passed', 'failed'])
            self.assertEqual(data['series'][1]['rows'][0]['residual'], '-0.5')
            self.assertIn('session publication limit reached', request('detail', {'observation': 'repeat/case-1'}, status=400))
            self.assertIn('Reused pinned publication', request('detail', {'observation': 'first/case-2'}))

            self.assertEqual(self.execution['manifest'](self.sources), source_bytes)
            self.assertEqual((self.output / self.collection['INDEX']).read_bytes(), index_bytes)
            self.assertEqual(db.read_bytes(), db_bytes)

            # Offline metadata stays available even if an unrelated source
            # is removed, and selected-source reuse is independent of it.
            shutil.rmtree(self.sources / 'refused')
            self.assertIn('4 of 4 points match', request())
            self.assertIn('Reused pinned publication', request('detail', {'observation': 'first/case-2'}))
            log = self.sources / 'sweep-one/logs/case-1.run.log'
            log.write_text('mutated evidence')
            request('detail', {'observation': 'first/case-2'}, status=400)
            self.assertIn('4 of 4 points match', request())
            # Already materialized pages are historical pinned bytes, not
            # a live source check. Changed served bytes are refused.
            self.assertIn('Native assertion outcome: failed', request(path=publication))
            (detail_path / 'index.html').write_text('mutated publication')
            request(path=publication, status=400)
            (detail_path / 'publication-manifest.json').unlink()
            self.collection['PUBLICATION']['create_manifest'](detail_path)
            request(path=publication, status=400)
            db.chmod(0o600)
            db.write_bytes(db_bytes + b'altered')
            self.assertIn('pin mismatch', request(status=400))
        finally:
            proc.send_signal(signal.SIGINT)
            try:
                stdout, stderr = proc.communicate(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
                stdout, stderr = proc.communicate()
            self.assertEqual(proc.returncode, 0, stdout + stderr)
        self.assertTrue(output.is_dir())
        self.assertEqual(len(list(output.iterdir())), 2)
        # A previous session cache is never silently adopted.
        self.assertEqual(run(args).returncode, 1)


    def test_local_explorer_execution_proposal_is_nonexecuting(self):
        import http.client
        import re
        import select
        import shlex
        import signal
        from urllib.parse import urlencode, urlsplit

        self.prepare_sources()
        self.call('build', self.catalog_path, '--output-directory', self.output)
        snapshot = self.root / 'snapshot'
        receipt = json.loads(self.call('prepare-query', None, '--output-directory', snapshot).stdout)
        project = self.root / 'reviewed project'
        project.mkdir()
        plan_path = project / 'sweep.json'
        plan = self.fixture.plan('3', '4', require_snapshots=True)
        literal = '<script>alert(987654321)</script>&"'
        plan['sets'][1]['parameters']['application.text'] = literal
        plan_path.write_text(json.dumps(plan))
        # A project that must not be loaded or executed by the review operation.
        marker = self.root / 'application-started'
        (project / 'producer').write_text('#!/bin/sh\ntouch ' + shlex.quote(str(marker)) + '\n')
        (project / 'producer').chmod(0o755)
        approval = self.root / 'reviewed.json'
        pin = self.execution['approve'](plan_path, project, approval)
        before = self.execution['manifest'](self.root)
        output = self.root / 'review session'
        args = [self.tool, 'serve', self.output, '--source-root', self.sources,
                '--index-sha256', receipt['index_sha256'], '--query-snapshot', snapshot,
                '--snapshot-sha256', receipt['snapshot_sha256'], '--output-directory', output]
        provision = ['--execution-approval', approval, '--execution-approval-sha256', pin,
                     '--execution-workspace', project]
        for extra in (provision[:2], provision[:2] + ['--execution-approval-sha256', '0' * 64] + provision[4:]):
            self.assertEqual(run(args + extra).returncode, 1)
            self.assertFalse(output.exists())
        wrong = list(args)
        wrong[wrong.index('--output-directory') + 1] = project / 'nested'
        self.assertEqual(run(wrong + provision).returncode, 1)
        self.assertFalse((project / 'nested').exists())
        proc = subprocess.Popen([str(x) for x in args + provision], cwd=ROOT, text=True,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            self.assertTrue(select.select([proc.stdout], [], [], 20)[0], 'explorer did not announce URL')
            line = proc.stdout.readline()
            self.assertTrue(line.startswith('Collection explorer: '), line)
            url = urlsplit(line.split(': ', 1)[1].strip())
            base, origin = url.path, f'http://{url.netloc}'

            def request(route='', form=None, status=200, origin_header=origin):
                connection = http.client.HTTPConnection(url.hostname, url.port, timeout=30)
                try:
                    headers = {} if form is None else {'Content-Type': 'application/x-www-form-urlencoded'}
                    if form is not None and origin_header is not None:
                        headers['Origin'] = origin_header
                    body = None if form is None else urlencode(form, doseq=True)
                    connection.request('GET' if form is None else 'POST', base + route, body, headers)
                    response = connection.getresponse()
                    content = response.read()
                    self.assertEqual(response.status, status, content[:1500])
                    self.assertEqual(response.getheader('Cache-Control'), 'no-store')
                    self.assertEqual(response.getheader('Referrer-Policy'),
                                     'same-origin' if status == 200 and form is None and route in ('', 'prepare')
                                     else 'no-referrer')
                    return content
                finally:
                    connection.close()

            self.assertIn(b'Prepare approved experiment', request())
            catalog = request('prepare')
            self.assertIn(b'case-1', catalog)
            self.assertIn(b'case-2', catalog)
            self.assertIn(pin.encode(), catalog)
            self.assertNotIn(b'<script>alert(987654321)</script>', catalog)
            self.assertIn(b'&lt;script&gt;alert(987654321)&lt;/script&gt;', catalog)
            for form in ({'point': 'unknown'}, {'point': ['case-1', 'case-2']},
                         {'point': 'case-2', 'trusted': 'true'}, {'point': 'case-2', 'workspace': '/etc'},
                         {'point': 'case-2', 'parameter': 'processing.count=9'}):
                request('prepare', form, status=400)
            for foreign in (None, 'null', 'http://example.org'):
                request('prepare', {'point': 'case-2'}, status=403, origin_header=foreign)
            request('request', {'point': 'case-2'}, status=404)
            request('execute', {'confirm': 'yes'}, status=404)
            request('executions', status=404)
            request('prepare?point=case-2', status=404)
            review = request('prepare', {'point': 'case-2'})
            self.assertIn(b'Prepared, not authorized', review)
            self.assertNotIn(b'<script>alert(987654321)</script>', review)
            self.assertIn(b'&lt;script&gt;alert(987654321)&lt;/script&gt;', review)
            proposal_route = re.search(rb'href="' + base.encode() + rb'(proposal/[a-f0-9]{64}/proposal.json)"', review)[1].decode()
            raw = request(proposal_route)
            self.assertEqual(self.collection['digest'](raw), proposal_route.split('/')[1])
            proposal = json.loads(raw)
            self.assertEqual(proposal['status'], 'prepared-not-authorized')
            self.assertFalse(proposal['execution_authorized'])
            self.assertEqual(proposal['plan']['sets'], [{'id': 'case-2', 'parameters': {'processing.count': '4', 'application.text': literal}}])
            self.assertEqual(raw, self.execution['canonical'](self.execution['prepare'](approval, pin, 'case-2', project)))
            if os.environ.get('WV_PUBLICATION_BROWSER') == '1':
                from playwright.sync_api import sync_playwright
                with sync_playwright() as playwright:
                    browser = playwright.chromium.launch(executable_path=os.environ.get('WV_PUBLICATION_CHROMIUM') or None)
                    try:
                        page = browser.new_page()
                        page.goto(origin + base)
                        page.get_by_role('link', name='Prepare approved experiment').click()
                        page.locator('select[name=point]').select_option('case-2')
                        with page.expect_response(lambda response: response.request.method == 'POST' and
                                                  urlsplit(response.url).path == base + 'prepare') as pending:
                            page.get_by_role('button', name='Review proposal').click()
                        response = pending.value
                        self.assertEqual(response.status, 200, response.text()[-1000:])
                        self.assertEqual(response.request.all_headers().get('origin'), origin)
                        self.assertIn(proposal_route, page.get_by_role('link', name='Download proposal JSON').get_attribute('href'))
                        self.assertIn('Prepared, not authorized', page.locator('body').inner_text())
                    finally:
                        browser.close()
            # A different review invalidates the first download and creates
            # no persistent authorization or evidence directory.
            request('prepare', {'point': 'case-1'})
            request(proposal_route, status=400)
            prior = plan_path.read_bytes()
            plan_path.write_text('mutated')
            request('prepare', {'point': 'case-2'}, status=400)
            plan_path.write_bytes(prior)
            original = approval.read_bytes()
            approval.write_bytes(original + b' ')
            request('prepare', {'point': 'case-2'}, status=400)
            approval.write_bytes(original)
            self.assertEqual(list(output.iterdir()), [])
            self.assertFalse(marker.exists())
        finally:
            proc.send_signal(signal.SIGINT)
            try:
                stdout, stderr = proc.communicate(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
                stdout, stderr = proc.communicate()
            self.assertEqual(proc.returncode, 0, stdout + stderr)
        output.rmdir()
        self.assertEqual(self.execution['manifest'](self.root), before)


    def test_local_explorer_explicit_one_shot_authorization(self):
        import http.client
        import re
        import select
        import signal
        from urllib.parse import urlencode, urlsplit

        self.prepare_sources()
        source_before = {p.name: self.execution['manifest'](p) for p in self.sources.iterdir()}
        self.call('build', self.catalog_path, '--output-directory', self.output)
        snapshot = self.root / 'snapshot'
        receipt = json.loads(self.call('prepare-query', None, '--output-directory', snapshot).stdout)
        collection_before = self.execution['manifest'](self.output)
        snapshot_before = self.execution['manifest'](snapshot)
        project = self.root / 'reviewed'
        project.mkdir()
        plan_path = project / 'sweep.json'
        plan_path.write_text(json.dumps(self.fixture.plan('3', '4', require_snapshots=True)))
        approval = self.root / 'approval.json'
        pin = self.execution['approve'](plan_path, project, approval)
        fixture = self.fixture.fixture(self.root / 'new-native-fixture', '4', mismatch=True)
        publication = self.root / 'publications'
        requests = self.sources / 'requests'
        epoch = self.root / 'epoch'
        args = [self.tool, 'serve', self.output, '--source-root', self.sources,
                '--index-sha256', receipt['index_sha256'], '--query-snapshot', snapshot,
                '--snapshot-sha256', receipt['snapshot_sha256'], '--output-directory', publication,
                '--execution-approval', approval, '--execution-approval-sha256', pin,
                '--execution-workspace', project]
        for extra in (['--execution-trusted'], ['--execution-output-directory', requests],
                      ['--max-executions', '2'], ['--epoch-output-directory', epoch], ['--execution-trusted', '--execution-output-directory', publication],
                      ['--execution-trusted', '--execution-output-directory', self.output / 'nested'],
                      ['--execution-trusted', '--execution-output-directory', requests, '--max-executions', '9']):
            result = run(args + extra)
            self.assertNotEqual(result.returncode, 0, result.stdout)
            self.assertFalse(publication.exists())
            self.assertFalse(requests.exists())
        args += ['--execution-trusted', '--execution-output-directory', requests, '--max-executions', '2',
                 '--epoch-output-directory', epoch]
        # Normal HTTP and broker paths run in a separate process. Substitute
        # only the native invocation with real sealed native fixtures.
        program = """
import runpy, sys
from pathlib import Path
tool, inspection, report, code, test, *args = sys.argv[1:]
ns = runpy.run_path(tool)
fixture = runpy.run_path(test)['SweepTests']()
runner = fixture.runner({'case-2': (Path(inspection), Path(report), int(code))}, [])
submit = ns['EXECUTION']['submit']
ns['EXECUTION']['submit'] = lambda *a, **kw: submit(*a, **kw, runner=runner)
sys.exit(ns['main'](args))
"""
        proc = subprocess.Popen([sys.executable, '-c', program, str(self.tool),
                                 str(fixture[0]), str(fixture[1]), str(fixture[2]), str(Path(__file__).resolve()),
                                 *map(str, args[1:])], cwd=ROOT, text=True,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            self.assertTrue(select.select([proc.stdout], [], [], 20)[0], 'explorer did not announce URL')
            line = proc.stdout.readline()
            self.assertTrue(line.startswith('Collection explorer: '), line)
            url = urlsplit(line.split(': ', 1)[1].strip())
            base, origin = url.path, f'http://{url.netloc}'

            def request(route='', form=None, status=200, origin_header=origin):
                conn = http.client.HTTPConnection(url.hostname, url.port, timeout=30)
                try:
                    headers = {} if form is None else {'Content-Type': 'application/x-www-form-urlencoded'}
                    if form is not None and origin_header is not None:
                        headers['Origin'] = origin_header
                    conn.request('GET' if form is None else 'POST', base + route,
                                 None if form is None else urlencode(form, doseq=True), headers)
                    response = conn.getresponse()
                    content = response.read().decode()
                    self.assertEqual(response.status, status, content[:1500])
                    return content, response.getheader('Referrer-Policy')
                finally:
                    conn.close()

            def review():
                page, policy = request('prepare', {'point': 'case-2'})
                self.assertEqual(policy, 'same-origin')
                form = {key: re.search(r'name="' + key + r'" value="([^"]+)"', page)[1]
                        for key in ('proposal_sha256', 'review_token')}
                return dict(form, confirm='yes')

            self.assertIn('0 / 2 admitted', request()[0])
            self.assertIn('Admissions: 0 / 2', request('executions')[0])
            self.assertEqual(list(requests.iterdir()), [])
            request('epoch', status=404)
            request('epoch', {'request': 'unknown'}, status=400)
            request('execute', status=404)
            first = review()
            second = review()
            self.assertEqual(first['proposal_sha256'], second['proposal_sha256'])
            self.assertNotEqual(first['review_token'], second['review_token'])
            request('execute', first, status=400)
            request('execute', dict(second, confirm=''), status=400)
            request('execute', dict(second, proposal_sha256='0'*64), status=400)
            request('execute', dict(second, point='case-1'), status=400)
            request('execute', dict(second, confirm=['yes', 'yes']), status=400)
            for foreign in (None, 'null', 'http://example.org'):
                request('execute', second, status=403, origin_header=foreign)
            self.assertEqual(list(requests.iterdir()), [])

            # A fresh workspace check is mandatory even after review.
            original = plan_path.read_bytes()
            plan_path.write_text('changed')
            page, _ = request('execute', second)
            self.assertIn('case-2: refused', page)
            self.assertIn('Admissions: 1 / 2', page)
            self.assertEqual(list(requests.iterdir()), [])
            plan_path.write_bytes(original)
            request('execute', second, status=400)

            if os.environ.get('WV_PUBLICATION_BROWSER') == '1':
                from playwright.sync_api import sync_playwright
                with sync_playwright() as playwright:
                    browser = playwright.chromium.launch(executable_path=os.environ.get('WV_PUBLICATION_CHROMIUM') or None)
                    try:
                        page = browser.new_page()
                        page.goto(origin + base + 'prepare')
                        page.locator('select[name=point]').select_option('case-2')
                        page.get_by_role('button', name='Review proposal').click()
                        self.assertIn('Prepared, not authorized', page.locator('body').inner_text())
                        page.get_by_role('checkbox', name='I authorize local execution of this exact reviewed proposal').check()
                        with page.expect_response(lambda response: response.request.method == 'POST' and
                                                  urlsplit(response.url).path == base + 'execute') as pending:
                            page.get_by_role('button', name='Authorize and execute').click()
                        response = pending.value
                        self.assertEqual(response.status, 200, response.text()[-1000:])
                        self.assertEqual(response.request.all_headers().get('origin'), origin)
                        self.assertIn('case-2: retained', page.locator('body').inner_text())
                        page.locator('input[name=request]').check()
                        with page.expect_response(lambda response: response.request.method == 'POST' and
                                                  urlsplit(response.url).path == base + 'epoch') as pending:
                            page.get_by_role('button', name='Create collection epoch').click()
                        response = pending.value
                        self.assertEqual(response.status, 200, response.text()[-1000:])
                        self.assertEqual(response.request.all_headers().get('origin'), origin)
                        self.assertIn('New collection epoch', page.locator('body').inner_text())
                    finally:
                        browser.close()
            else:
                token = review()
                page, _ = request('execute', token)
                self.assertIn('case-2: retained', page)
                request('execute', token, status=400)
            out = requests / 'request-0002'
            record, result = self.execution['validate'](out, pin, second['proposal_sha256'])
            if not epoch.exists():
                request('epoch', {'request': record['request_id']}, status=403, origin_header='http://example.org')
                request('epoch', {'request': [record['request_id'], record['request_id']]}, status=400)
                request('epoch', {'request': 'unknown'}, status=400)
                request('epoch', {'request': record['request_id'], 'path': 'arbitrary'}, status=400)
                self.assertFalse(epoch.exists())
                page, _ = request('epoch', {'request': record['request_id']})
                self.assertIn('New collection epoch', page)
            self.assertIn('New collection epoch', request('epoch')[0])
            request('epoch', {'request': record['request_id']}, status=400)
            import hashlib
            epoch_pin = hashlib.sha256((epoch / 'collection-epoch-receipt.json').read_bytes()).hexdigest()
            new_receipt = json.loads(self.call('validate-epoch', epoch, '--receipt-sha256', epoch_pin).stdout)
            self.assertEqual(new_receipt['point_count'], 5)
            self.assertEqual(new_receipt['parent_index_sha256'], receipt['index_sha256'])
            self.assertEqual(new_receipt['added_requests'][0]['request_id'], record['request_id'])
            self.assertIn('4 of 4 points match', request()[0])
            self.assertEqual(record['authorization'], 'local-explorer-confirmation')
            self.assertEqual(result['points'][0]['status'], 'failed')
            self.assertEqual(result['exit_code'], 1)
            self.assertEqual(list(requests.iterdir()), [out])
            page, _ = request('executions')
            self.assertIn(record['request_id'], page)
            self.assertIn(result['points'][0]['run_id'], page)
            self.assertIn(result['points'][0]['accepted']['parameter_set_id'], page)
            self.assertIn('Admissions: 2 / 2', page)
            self.assertIn('failed', page)
            page, policy = request('prepare', {'point': 'case-2'})
            self.assertEqual(policy, 'no-referrer')
            self.assertNotIn('Authorize and execute', page)
            self.assertIn('Execution admission limit reached', page)
            request('execute', second, status=400)
            self.assertEqual(list(publication.iterdir()), [])
            self.assertEqual({name: self.execution['manifest'](self.sources / name)
                              for name in source_before}, source_before)
            self.assertEqual(self.execution['manifest'](self.output), collection_before)
            self.assertEqual(self.execution['manifest'](snapshot), snapshot_before)
            # V2 envelopes are usable by the existing collection reader.
            # No previous collection is modified or implicitly refreshed.
            catalog = self.root / 'new-catalog.json'
            catalog.write_text(json.dumps({'schema_version': 1, 'sources': [
                {'id': 'new', 'kind': 'request', 'path': out.name, 'approval_sha256': pin}]}))
            separate = self.root / 'new-collection'
            self.call('build', catalog, '--output-directory', separate, root=requests)
            indexed = json.loads((separate / self.collection['INDEX']).read_text())
            self.assertEqual(indexed['sources'][0]['request']['proposal_sha256'], second['proposal_sha256'])
            self.assertEqual(indexed['sources'][0]['points'][0]['status'], 'failed')
            self.assertEqual(self.execution['manifest'](self.output), collection_before)
        finally:
            proc.send_signal(signal.SIGINT)
            try:
                stdout, stderr = proc.communicate(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
                stdout, stderr = proc.communicate()
            self.assertEqual(proc.returncode, 0, stdout + stderr)


    def test_on_demand_detail_cache_identity_and_selected_source_validation(self):
        self.prepare_sources()
        before = self.execution['manifest'](self.sources)
        self.call('build', self.catalog_path, '--output-directory', self.output)
        index, pin = self.collection['validate'](self.output, self.sources)
        index_file = self.output / self.collection['INDEX']
        index_bytes = index_file.read_bytes()
        cache = self.root / "detail cache's"
        cache.mkdir()
        point = index['sources'][0]['points'][1]
        point_id = point['id']

        def detail(source='first', point_id=point_id, *options, expected=0, directory=cache, sha=pin):
            result = self.call('detail', None, '--index-sha256', sha, '--source', source, '--point', point_id,
                               '--cache-directory', directory, *options, expected=expected)
            if expected:
                self.assertEqual(result.stdout, '')
                return result.stderr
            data = json.loads(result.stdout)
            self.assertEqual(data['source_validation'], 'selected-source-reconciled-only')
            self.assertEqual(data['index_sha256'], pin)
            self.assertEqual(data['source'], source)
            self.assertEqual(data['point'], point_id)
            return data

        receipt = detail('first', point_id, '--interactive')
        self.assertFalse(receipt['cache_hit'])
        self.assertEqual(receipt['native_outcome'], 'failed')
        self.assertEqual(receipt['run_id'], point['run_id'])
        path = Path(receipt['directory'])
        self.assertEqual(path.parent, cache)
        self.assertEqual(path.name, receipt['cache_key'])
        binding = json.loads((path / 'detail.json').read_text())
        self.assertEqual(binding['point']['native_manifest_sha256'], point['native_manifest_sha256'])
        self.assertEqual(binding['point']['status'], 'failed')
        self.assertEqual(binding['source_manifest_sha256'], index['sources'][0]['manifest_sha256'])
        self.assertEqual(binding['cache_key'], receipt['cache_key'])
        self.assertEqual(binding['presentation'], {'interactive': True, 'media_assets': False})
        key_fields = {k: v for k, v in binding.items() if k != 'cache_key'}
        self.assertEqual(self.collection['digest'](self.collection['canonical'](key_fields)), receipt['cache_key'])
        page = (path / 'index.html').read_text()
        self.assertIn('Native assertion outcome: failed', page)
        self.assertIn('other sources were not revalidated', page)
        self.assertIn('href="detail.json"', page)
        self.assertNotIn('Back to sweep overview', page)
        self.assertEqual({p.name for p in path.iterdir()}, {'index.html', 'detail.json', 'publication-manifest.json'})
        publication_pin = receipt['publication_manifest_sha256']
        self.assertEqual(publication_pin, self.collection['digest']((path / 'publication-manifest.json').read_bytes()))
        archive = self.root / 'one-point.zip'
        packaged = run([ROOT / 'bin/vigilia-validate-publication', path, '--package', archive])
        self.assertEqual(packaged.returncode, 0, packaged.stdout + packaged.stderr)
        original = self.execution['manifest'](cache)
        reuse = ('--interactive', '--publication-sha256', publication_pin)
        self.assertTrue(detail('first', point_id, *reuse)['cache_hit'])
        self.assertEqual(self.execution['manifest'](cache), original)

        # A hit must revalidate the selected source but never render again.
        from unittest import mock
        retrieve = self.collection['detail']
        with mock.patch.dict(retrieve.__globals__, {'render_detail': mock.Mock(side_effect=AssertionError('render on hit'))}):
            reused = retrieve(self.output, self.sources, pin, 'first', point_id, cache, True,
                              publication_pin=publication_pin)
        self.assertTrue(reused['cache_hit'])
        self.assertIn('requires', detail('first', point_id, '--interactive', expected=1))
        self.assertIn('pin mismatch', detail('first', point_id, '--interactive', '--publication-sha256',
                                              '0'*64, expected=1))
        self.assertIn('missing', detail('first', point_id, '--publication-sha256', publication_pin, expected=1))
        detail('first', point_id, sha='0'*64, expected=1)
        detail('first', 'absent', expected=1)
        detail('refused', 'case-1', expected=1)
        detail('absent', point_id, expected=1)
        for directory in (self.output, self.sources / 'sweep-one', path):
            detail('first', point_id, directory=directory, expected=1)
        self.assertEqual(self.execution['manifest'](cache), original)
        self.assertEqual(self.execution['manifest'](self.sources), before)
        self.assertEqual(index_file.read_bytes(), index_bytes)

        def exercise(browser_page):
            self.assertEqual(browser_page.get_by_role('heading', name='Selected retained collection observation').count(), 1)
            self.assertEqual(browser_page.get_by_role('link', name='Detail identity and presentation binding (JSON)').count(), 1)
            self.assertIn('Native assertion outcome: failed', browser_page.locator('body').inner_text())
        PublicationTests.interactive_browser(self, path, exercise, local=True)

        # A different presentation is a separately keyed publication.
        static = detail('first', point_id)
        self.assertFalse(static['cache_hit'])
        self.assertNotEqual(static['cache_key'], receipt['cache_key'])
        self.assertNotIn('<script>', (Path(static['directory']) / 'index.html').read_text())
        # Cache entries are relocatable; their identity does not contain
        # the absolute collection/source/cache paths.
        relocated = self.root / 'relocated cache'
        shutil.move(cache, relocated)
        self.assertTrue(detail('first', point_id, *reuse, directory=relocated)['cache_hit'])

        # An unrelated missing source makes full collection validation fail,
        # but must not block a live selected-source detail or hit.
        shutil.rmtree(self.sources / 'refused')
        self.call('validate', expected=1)
        self.assertTrue(detail('first', point_id, *reuse, directory=relocated)['cache_hit'])
        approved = detail('repeat', 'case-1', directory=relocated)
        approved_binding = json.loads((Path(approved['directory']) / 'detail.json').read_text())
        self.assertEqual(approved_binding['request']['approval_sha256'], self.catalog['sources'][1]['approval_sha256'])
        self.assertEqual(approved['native_outcome'], 'passed')

        # Existing cache entries do not allow stale selected evidence.
        log = self.sources / 'sweep-one/logs/case-1.run.log'
        saved_log = log.read_bytes()
        log.write_text('tampered')
        detail('first', point_id, *reuse, directory=relocated, expected=1)
        log.write_bytes(saved_log)

        # The publication manifest pin detects a maliciously re-inventoried
        # cache as well as an ordinary unmanifested file mutation.
        path = relocated / receipt['cache_key']
        (path / 'index.html').write_text(page + '\n<!-- altered -->\n')
        detail('first', point_id, *reuse, directory=relocated, expected=1)
        manifest = path / 'publication-manifest.json'
        manifest.unlink()
        self.collection['PUBLICATION']['create_manifest'](path)
        self.assertIn('pin mismatch', detail('first', point_id, *reuse, directory=relocated, expected=1))

        # Mutation during new rendering must remove only the new entry.
        # The preexisting cache contents stay byte-identical.
        previous = self.execution['manifest'](relocated)
        original_render = self.collection['render_detail']
        def changed(*args):
            original_render(*args)
            index_file.write_bytes(index_bytes + b' ')
        try:
            with mock.patch.dict(retrieve.__globals__, {'render_detail': changed}):
                with self.assertRaises(ValueError):
                    retrieve(self.output, self.sources, pin, 'first', point_id, relocated,
                             media_assets=True)
        finally:
            index_file.write_bytes(index_bytes)
        self.assertEqual(self.execution['manifest'](relocated), previous)

    def test_pinned_query_snapshot_reconciliation_and_offline_retrieval(self):
        self.prepare_sources()
        before = self.execution['manifest'](self.sources)
        self.call('build', self.catalog_path, '--output-directory', self.output)
        index, index_hash = self.collection['validate'](self.output, self.sources)
        index_bytes = (self.output / self.collection['INDEX']).read_bytes()
        snapshot = self.root / "derived # query's"
        command = '--output-directory', snapshot
        receipt = json.loads(self.call('prepare-query', None, *command).stdout)
        pin = receipt['snapshot_sha256']
        db = snapshot / self.collection['QUERY_DB']
        original = db.read_bytes()
        self.assertEqual(receipt['index_sha256'], index_hash)
        self.assertEqual(receipt['source_validation'], 'collection-reconciled-at-preparation-only')
        self.assertEqual(receipt['point_count'], 4)
        self.assertEqual(receipt['source_count'], 3)
        self.assertEqual(pin, self.collection['digest'](original))

        def lookup(*options, expected=0, directory=snapshot, sha=pin):
            result = run([self.tool, 'query-index', directory, '--snapshot-sha256', sha, *options])
            self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
            if expected:
                self.assertEqual(result.stdout, '')
                return result.stderr
            data = json.loads(result.stdout)
            self.assertEqual(data['snapshot_sha256'], pin)
            self.assertEqual(data['index_sha256'], index_hash)
            self.assertEqual(data['source_validation'], 'collection-reconciled-at-preparation-only')
            return data

        # Exact compatibility with the native collection query and stable
        # source/point order across pages, including refused inspections.
        for options in ([], ['--outcome', 'failed'], ['--source', 'refused'],
                        ['--parameter', 'processing.count', 'integer', '3', '',
                         '--outcome', 'passed', '--limit', '1', '--offset', '1'],
                        ['--parameter', 'processing.count', 'number', '3', ''],
                        ['--search', 'FIRST'], ['--limit', '1', '--offset', '99999999999999999999999999']):
            actual = lookup(*options)
            expected = json.loads(self.call('query', None, *options).stdout)
            for key in ('matched_points', 'offset', 'limit', 'points'):
                self.assertEqual(actual[key], expected[key], (key, options))
        first = index['sources'][0]['points'][0]
        self.assertEqual(lookup('--source', 'first', '--point', first['id'])['points'][0]['run_id'], first['run_id'])
        self.assertEqual(lookup('--run-id', first['run_id'])['matched_points'], 1)
        self.assertEqual(lookup('--parameter-set-id', first['parameter_set_id'])['matched_points'], 2)
        for options in (['--limit', '257'], ['--offset', '-1'], ['--point', first['id']],
                        ['--source', 'first', '--point', 'absent'], ['--source', 'absent'],
                        ['--parameter-set-id', 'not-an-id'],
                        ['--parameter', 'processing.count', 'integer', '3', '',
                         '--parameter', 'processing.count', 'integer', '3', '']):
            lookup(*options, expected=1)
        self.assertEqual(lookup('--search', "'; DROP TABLE points; --")['matched_points'], 0)
        self.assertIn('pin mismatch', lookup(sha='0' * 64, expected=1))

        # Preparation is never an overwrite, and live artifacts and derived
        # snapshots are protected from output-producing workflows.
        for out in (snapshot, snapshot / 'nested', self.output / 'nested', self.sources / 'sweep-one' / 'nested'):
            self.call('prepare-query', None, '--output-directory', out, expected=1)
            if out != snapshot:
                self.assertFalse(out.exists())
        self.call('publish', None, '--output-directory', snapshot / 'publication', expected=1)
        self.assertEqual(self.execution['manifest'](self.sources), before)
        self.assertEqual((self.output / self.collection['INDEX']).read_bytes(), index_bytes)
        self.assertEqual(db.read_bytes(), original)
        # A mutation between the initial reconciliation and final pin must
        # remove the private incomplete destination, not issue a receipt.
        from unittest import mock
        prepare = self.collection['prepare_query']
        build_db = self.collection['write_query_db']
        incomplete = self.root / 'incomplete snapshot'
        index_file = self.output / self.collection['INDEX']
        def changed(path, index, index_hash):
            count = build_db(path, index, index_hash)
            index_file.write_bytes(index_bytes + b' ')
            return count
        try:
            with mock.patch.dict(prepare.__globals__, {'write_query_db': changed}):
                with self.assertRaises(ValueError):
                    prepare(self.output, self.sources, incomplete)
            self.assertFalse(incomplete.exists())
        finally:
            index_file.write_bytes(index_bytes)

        # A stale snapshot stays a historical metadata view, not live
        # verification. Preparation and live validation refuse changed sources.
        log = self.sources / 'sweep-one/logs/case-1.run.log'
        log.write_text('tampered')
        self.call('validate', expected=1)
        rejected = self.root / 'rejected'
        self.call('prepare-query', None, '--output-directory', rejected, expected=1)
        self.assertFalse(rejected.exists())
        self.assertEqual(lookup('--source', 'first')['matched_points'], 2)
        shutil.rmtree(self.sources)
        shutil.rmtree(self.output)
        moved = self.root / 'relocated snapshot'
        shutil.move(snapshot, moved)
        self.assertEqual(lookup(directory=moved)['matched_points'], 4)
        alias = self.root / 'snapshot alias'
        alias.symlink_to(moved, target_is_directory=True)
        lookup(directory=alias, expected=1)
        # Supplying a correct pin for an arbitrary non-database is not
        # sufficient: the format is checked and the response is refused.
        unknown = self.root / 'unknown database'
        unknown.mkdir()
        (unknown / self.collection['QUERY_DB']).write_bytes(b'not SQLite')
        lookup(directory=unknown, sha=self.collection['digest'](b'not SQLite'), expected=1)

        # Disallow journals, symlink substitution and tampered bytes, even
        # when only the snapshot is available. No successful query response
        # is produced on refusal.
        db = moved / self.collection['QUERY_DB']
        sidecar = moved / (db.name + '-wal')
        sidecar.touch()
        lookup(directory=moved, expected=1)
        sidecar.unlink()
        target = self.root / 'substituted.sqlite3'
        db.rename(target)
        db.symlink_to(target)
        lookup(directory=moved, expected=1)
        db.unlink()
        target.rename(db)
        db.chmod(0o600)
        db.write_bytes(original + b'altered')
        self.assertIn('pin mismatch', lookup(directory=moved, expected=1))

    def test_query_snapshot_large_index_and_typed_exactness(self):
        # Exercise the maximum current collection cardinality without
        # manufacturing 4096 native evidence envelopes. The preparation
        # contract itself is tested against real retained evidence above.
        sources = []
        for source_number in range(64):
            points = []
            for point_number in range(64):
                i = source_number * 64 + point_number
                points.append({'id': f'point-{point_number}', 'run_id': f'run-{i}',
                               'parameter_set_id': f'{point_number:064x}',
                               'status': 'failed' if point_number % 2 else 'passed',
                               'effective': {
                                   'processing.count': {'type': 'integer', 'argument': str(point_number), 'unit': ''},
                                   'processing.label': {'type': 'string', 'argument': "Straße'; DROP TABLE points; --",
                                                        'unit': ''}}})
            sources.append({'id': f'source-{source_number}', 'kind': 'sweep', 'module': 'case.module.yml',
                            'sweep_manifest_sha256': f'{source_number:064x}', 'request': None, 'points': points})
        snapshot = self.root / 'large'
        snapshot.mkdir()
        db = snapshot / self.collection['QUERY_DB']
        index = {'sources': sources}
        count = self.collection['write_query_db'](db, index, 'a' * 64)
        self.assertEqual(count, 4096)
        pin = self.collection['query_db_digest'](db)
        query = self.collection['query_index']
        page = query(snapshot, pin, outcome='failed', offset=2046, limit=2)
        self.assertEqual(page['matched_points'], 2048)
        self.assertEqual([p['id'] for p in page['points']], ['point-61', 'point-63'])
        self.assertEqual([p['source'] for p in page['points']], ['source-63', 'source-63'])
        exact = [('processing.count', 'integer', '7', ''),
                 ('processing.label', 'string', "Straße'; DROP TABLE points; --", '')]
        page = query(snapshot, pin, parameters=exact, search='STRASSE', offset=63, limit=1)
        self.assertEqual(page['matched_points'], 64)
        self.assertEqual(page['points'][0]['source'], 'source-63')
        self.assertEqual(query(snapshot, pin, parameters=[('processing.count', 'integer', '07', '')])
                         ['matched_points'], 0)
        self.assertEqual(query(snapshot, pin, parameters=[('processing.count', 'number', '7', '')])
                         ['matched_points'], 0)
        self.assertEqual(query(snapshot, pin, parameters=[('processing.count', 'integer', '7', 'Hz')])
                         ['matched_points'], 0)
        self.assertEqual(query(snapshot, pin, run_id='run-4095')['points'][0]['id'], 'point-63')
        self.assertEqual(query(snapshot, pin, parameter_set_id=f'{7:064x}')['matched_points'], 64)
        self.assertEqual(query(snapshot, pin, limit=256)['points'],
                         self.collection['query'](index, limit=256)['points'])
        self.assertEqual(self.collection['query_db_digest'](db), pin)
        # Render only a bounded index page, not all 4096 rows or detail
        # publications. This synthetic snapshot makes no native evidence claim.
        explorer = self.collection['CollectionExplorer'].__new__(self.collection['CollectionExplorer'])
        explorer.sources = [source['id'] for source in sources]
        explorer.index_pin, explorer.snapshot_pin = 'a' * 64, pin
        explorer.maximum, explorer.publications = 16, {}
        explorer.query = lambda **kwargs: query(snapshot, pin, **kwargs)
        page = explorer.page('outcome=failed&limit=10&offset=100', '/session/')
        self.assertEqual(page.count('<th scope="row">'), 10)
        self.assertIn('2048 of 4096 points match', page)
        self.assertIn('Previous page', page)
        self.assertIn('Next page', page)
        self.assertIn('offset=110', page)
        self.assertNotIn('<th scope="row">source-63/point-63</th>', page)
        self.assertEqual(self.collection['query_db_digest'](db), pin)

    def test_comparison_numeric_input_bounds(self):
        parse = self.collection['decimal_cell']
        for value in ('NaN', 'Infinity', '1e500', '1e-500', ' 1', '1'*129):
            with self.subTest(value=value), self.assertRaises(ValueError):
                parse(value)
        self.assertEqual(str(parse('0.0001')), '0.0001')
        reader = self.collection['numeric_csv']
        from types import SimpleNamespace
        case = SimpleNamespace(base=self.root)
        def retained(base, entry, limit):
            return content
        for content in (b'x,y\n0,1\n1', b'x,x\n0,1', b'x,y\n0,nan',
                        b'x,y\n' + b'0,1\n'*1025):
            with self.subTest(content=content[:40]), self.assertRaises(ValueError):
                reader({'retained': retained}, case, {'retention': 'snapshot', 'size': len(content)}, ['x', 'y'])
        with self.assertRaises(ValueError):
            reader({}, case, {'retention': 'digest-only', 'size': 1}, ['x'])
        with self.assertRaises(ValueError):
            reader({}, case, {'retention': 'snapshot', 'size': 524289}, ['x'])

    def test_comparative_publication_exact_values_and_refusals(self):
        fixtures = {'case-1': self.fixture.fixture(self.root / 'native-1', '3', numeric=True),
                    'case-2': self.fixture.fixture(self.root / 'native-2', '4', mismatch=True, numeric=True)}
        plan = self.fixture.plan('3', '4', require_snapshots=True)
        self.assertEqual(self.sweep['execute'](plan, self.root, self.sources / 'sweep-one',
                         self.fixture.runner(fixtures, self.calls)), 1)
        other = {'case-1': self.fixture.fixture(self.root / 'native-3', '4', mismatch=True, numeric='unaligned')}
        self.assertEqual(self.sweep['execute'](self.fixture.plan('4'), self.root, self.sources / 'sweep-other',
                         self.fixture.runner(other, self.calls)), 1)
        repeated = {'case-1': self.fixture.fixture(self.root / 'native-4', '3', numeric=True)}
        project = self.root / 'reviewed'
        project.mkdir()
        catalog = project / 'sweep.json'
        catalog.write_text(json.dumps(plan))
        approval = self.root / 'approval.json'
        pin = self.execution['approve'](catalog, project, approval)
        self.assertEqual(self.execution['request'](approval, pin, 'case-1', project,
                         self.sources / 'request', self.fixture.runner(repeated, self.calls)), 0)
        self.catalog_path.write_text(json.dumps({'schema_version': 1, 'sources': [
            {'id': 'first', 'kind': 'sweep', 'path': 'sweep-one'},
            {'id': 'other', 'kind': 'sweep', 'path': 'sweep-other'},
            {'id': 'repeat', 'kind': 'request', 'path': 'request', 'approval_sha256': pin}]}))
        self.call('build', self.catalog_path, '--output-directory', self.output)
        before = self.execution['manifest'](self.sources)
        options = ['--point', 'first', 'case-1', '--point', 'first', 'case-2',
                   '--checkpoint', 'residual', '--domain', 'text', '--x-column', 'x',
                   '--y-column', 'y', '--match-column', 'edge']
        for interactive in (False, True):
            dest = self.root / ('interactive' if interactive else 'static')
            self.call('compare', None, '--output-directory', dest, *options,
                      '--vary-parameter', 'processing.count', *(['--interactive'] if interactive else []))
            data = json.loads((dest / 'comparison.json').read_text())
            self.assertEqual([s['native_outcome'] for s in data['series']], ['passed', 'failed'])
            self.assertEqual([s['checkpoint_outcome'] for s in data['series']], ['passed', 'failed'])
            self.assertEqual(data['series'][1]['rows'][0]['residual'], '-0.5')
            self.assertEqual(data['series'][0]['rows'][0]['residual'], '0')
            self.assertEqual(data['series'][0]['rows'][1]['coordinates'], ['1', '2'])
            self.assertEqual('<script>' in (dest / 'index.html').read_text(), interactive)
            zip_path = self.root / (dest.name + '.zip')
            result = run([ROOT / 'bin/vigilia-validate-publication', dest, '--package', zip_path])
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        def exercise(page):
            self.assertEqual(page.locator('svg g[data-series="0"]:visible').count(), 2)
            page.get_by_label('first/case-1', exact=True).uncheck()
            self.assertEqual(page.locator('svg g[data-series="0"]:visible').count(), 0)
            self.assertEqual(page.locator('svg g[data-series="1"]:visible').count(), 2)
            page.get_by_role('button', name='Reset series').click()
            self.assertEqual(page.locator('svg g[data-series="0"]:visible').count(), 2)
        PublicationTests.interactive_browser(self, self.root / 'interactive', exercise, local=True)
        invalid = self.root / 'invalid'
        self.call('compare', None, '--output-directory', invalid, *options, expected=1)
        for option, value in [('--domain', 'unknown'), ('--y-column', 'missing'),
                              ('--checkpoint', 'unknown'), ('--vary-parameter', 'processing.unknown')]:
            self.call('compare', None, '--output-directory', invalid, *options,
                      '--vary-parameter', 'processing.count', option, value, expected=1)
            self.assertFalse(invalid.exists())
        self.call('compare', None, '--output-directory', self.output / 'nested', *options,
                  '--vary-parameter', 'processing.count', expected=1)
        self.call('compare', None, '--output-directory', invalid,
                  '--point', 'first', 'case-1', '--point', 'other', 'case-1',
                  *options[6:], '--vary-parameter', 'processing.count', expected=1)
        self.assertFalse(invalid.exists())
        cross = self.root / 'cross-source'
        self.call('compare', None, '--output-directory', cross,
                  '--point', 'first', 'case-1', '--point', 'repeat', 'case-1', *options[6:])
        cross_data = json.loads((cross / 'comparison.json').read_text())
        self.assertEqual(len({s['run_id'] for s in cross_data['series']}), 2)
        self.assertEqual(len({s['parameter_set_id'] for s in cross_data['series']}), 1)
        self.assertEqual(self.execution['manifest'](self.sources), before)
        # Reconciliation must refuse an independently changed retained source.
        manifest = self.sources / 'sweep-other' / 'sweep-manifest.json'
        manifest.write_bytes(manifest.read_bytes() + b' ')
        self.call('compare', None, '--output-directory', invalid, *options,
                  '--vary-parameter', 'processing.count', expected=1)
        self.assertFalse(invalid.exists())

    def test_collection_reconciliation_query_relocation_and_publication(self):
        self.prepare_sources()
        before = self.execution['manifest'](self.sources)
        self.call('build', self.catalog_path, '--output-directory', self.output)
        index, pin = self.collection['validate'](self.output, self.sources)
        first, repeat, refused = index['sources']
        self.assertEqual([p['status'] for p in first['points']], ['passed', 'failed'])
        self.assertEqual([p['status'] for p in repeat['points']], ['passed'])
        self.assertEqual(refused['points'][0]['effective'], {})
        self.assertEqual(refused['points'][0]['status'], 'not-run')
        self.assertIsNone(refused['points'][0]['run_id'])
        self.assertEqual(first['points'][0]['parameter_set_id'], repeat['points'][0]['parameter_set_id'])
        self.assertNotEqual(first['points'][0]['run_id'], repeat['points'][0]['run_id'])
        self.assertEqual(repeat['request']['approval_sha256'], self.catalog['sources'][1]['approval_sha256'])
        self.assertEqual(first['counts']['failed'], 1)
        rows = json.loads(self.call('query', None, '--parameter', 'processing.count', 'integer', '3', '',
                                    '--outcome', 'passed', '--limit', '1', '--offset', '1').stdout)
        self.assertEqual(rows['matched_points'], 2)
        self.assertEqual(rows['points'][0]['source'], 'repeat')
        self.assertEqual(rows['points'][0]['request_id'], repeat['request']['request_id'])
        self.assertEqual(rows['index_sha256'], pin)
        self.assertEqual(json.loads(self.call('query', None, '--parameter', 'processing.count', 'number',
                                             '3', '').stdout)['matched_points'], 0)
        self.assertEqual(json.loads(self.call('query', None, '--source', 'refused').stdout)['matched_points'], 1)
        self.assertEqual(json.loads(self.call('query', None, '--search', first['points'][0]['run_id']).stdout)
                         ['matched_points'], 1)
        self.call('query', None, '--limit', '257', expected=1)
        self.call('query', None, '--source', 'unknown', expected=1)
        self.assertEqual(self.execution['manifest'](self.sources), before)
        # Relocate the sources and the index independently. Neither the old
        # catalog pathname nor the approved project may be consulted.
        self.catalog_path.unlink()
        moved = self.root / 'relocated sources'
        shutil.move(self.sources, moved)
        relocated_index = self.root / 'relocated collection'
        shutil.move(self.output, relocated_index)
        self.call('validate', relocated_index, root=moved)
        self.assertEqual(self.collection['validate'](relocated_index, moved), (index, pin))
        static, publication = self.root / 'static', self.root / 'publication'
        self.call('publish', relocated_index, '--output-directory', static, root=moved)
        self.assertFalse((static / 'sources').exists())
        self.assertNotIn('<script>', (static / 'index.html').read_text())
        self.call('publish', relocated_index, '--output-directory', publication, '--include-source', 'repeat',
                  '--interactive', root=moved)
        self.assertEqual({p.name for p in (publication / 'sources').iterdir()}, {'repeat'})
        html = (publication / 'index.html').read_text()
        self.assertIn('sources/repeat/points/case-1/index.html', html)
        self.assertNotIn('sources/first/points/', html)
        self.assertIn('No verified processing result', html)
        self.assertIn('Not included in this package', html)
        self.assertIn(pin, html)
        self.assertNotIn(str(moved), html)
        packaged = self.root / 'publication.zip'
        result = run([ROOT / 'bin/vigilia-validate-publication', publication, '--package', packaged])
        self.assertEqual(result.returncode, 0, result.stderr)
        import zipfile
        unpacked = self.root / 'unpacked'
        with zipfile.ZipFile(packaged) as archive:
            archive.extractall(unpacked)
        self.assertEqual(run([ROOT / 'bin/vigilia-validate-publication', unpacked]).returncode, 0)
        self.assertEqual(self.execution['manifest'](moved), before)
        self.assertEqual(self.collection['validate'](relocated_index, moved), (index, pin))

        def exercise(page):
            visible = page.locator('#collection-points tr:visible')
            self.assertEqual(visible.count(), 4)
            page.get_by_label('Collection source', exact=True).select_option('repeat')
            self.assertEqual(visible.count(), 1)
            page.get_by_label('Verification outcome', exact=True).select_option('failed')
            self.assertEqual(visible.count(), 0)
            self.assertIn('No retained point matches', page.get_by_role('status').inner_text())
            page.get_by_role('button', name='Reset filters').click()
            page.get_by_label('Search points and evidence identities', exact=True).fill(repeat['points'][0]['run_id'])
            self.assertEqual(visible.count(), 1)
            visible.get_by_role('link', name='Processing evidence').click()
            self.assertIn('Native assertion outcome: passed', page.locator('body').inner_text())
        PublicationTests.interactive_browser(self, publication, exercise, local=True)

    def test_collection_refuses_aliases_pins_tampering_and_protected_destinations(self):
        self.prepare_sources()
        self.call('build', self.catalog_path, '--output-directory', self.output)
        before = self.execution['manifest'](self.sources)
        index_path = self.output / self.collection['INDEX']
        original = index_path.read_bytes()
        index = json.loads(original)
        index['sources'][0]['points'][1]['status'] = 'passed'
        index_path.write_bytes(self.collection['canonical'](index))
        self.call('validate', expected=1)
        self.call('publish', None, '--output-directory', self.root / 'invalid', expected=1)
        self.assertFalse((self.root / 'invalid').exists())
        index_path.write_bytes(original)
        for directory in (self.output, self.output / 'nested', self.sources / 'sweep-one' / 'nested',
                          self.sources / 'request one' / 'sweep' / 'nested'):
            self.call('build', self.catalog_path, '--output-directory', directory, expected=1)
            self.call('publish', None, '--output-directory', directory, expected=1)
            if directory != self.output:
                self.assertFalse(directory.exists())
        self.call('publish', None, '--output-directory', self.root / 'invalid', '--include-source', 'missing', expected=1)
        self.assertFalse((self.root / 'invalid').exists())
        path = self.sources / 'sweep-one' / 'logs/case-1.run.log'
        saved = path.read_bytes()
        path.write_text('tampered')
        self.call('validate', expected=1)
        path.write_bytes(saved)
        self.assertEqual(self.execution['manifest'](self.sources), before)
        # Source paths cannot be symlinks, escape the declared root, overlap
        # another entry, or select the nested sweep of an approved request.
        copied = self.sources / 'copy'
        shutil.copytree(self.sources / 'sweep-one', copied)
        (self.sources / 'symlink').symlink_to(self.sources / 'sweep-one', target_is_directory=True)
        (self.sources / 'incomplete').mkdir()
        first, request, _ = self.catalog['sources']
        bad = [
            [first, dict(first, id='FIRST', path='copy')],
            [first, dict(first, id='duplicate')],
            [first, dict(first, id='copied', path='copy')],
            [dict(first, path='symlink')],
            [dict(first, path='../retained sources/sweep-one')],
            [dict(first, path='incomplete')],
            [dict(first, path='request one/sweep')],
            [request, dict(first, path='request one/sweep')],
            [dict(request, approval_sha256='0' * 64)],
            [{k: v for k, v in request.items() if k != 'approval_sha256'}],
            [dict(first, extra='unknown')],
        ]
        for entries in bad:
            with self.subTest(entries=entries):
                self.catalog_path.write_text(json.dumps({'schema_version': 1, 'sources': entries}))
                self.call('build', self.catalog_path, '--output-directory', self.root / 'invalid', expected=1)
                self.assertFalse((self.root / 'invalid').exists())
        self.assertEqual(self.collection['validate'](self.output, self.sources)[1],
                         self.collection['digest'](original))
        # Generic publication packaging also refuses to write into the
        # immutable collection index directory.
        pub = self.root / 'publication'
        self.call('publish', None, '--output-directory', pub)
        result = run([ROOT / 'bin/vigilia-validate-publication', pub, '--package', self.output / 'zip'])
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse((self.output / 'zip').exists())
        result = run([ROOT / 'bin/vigilia-sweep', 'publish', self.sources / 'sweep-one',
                      '--output-directory', self.output / 'nested'])
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse((self.output / 'nested').exists())

    def test_collection_rejects_repeated_native_run_across_distinct_sweeps(self):
        fixture = {'case-1': self.fixture.fixture(self.root / 'fixture', '3')}
        plan = self.fixture.plan('3')
        for name, timeout in [('one', 120), ('two', 121)]:
            self.assertEqual(self.sweep['execute'](dict(plan, timeout_seconds=timeout), self.root,
                             self.sources / name, self.fixture.runner(fixture, self.calls)), 0)
        self.assertNotEqual((self.sources / 'one/sweep-manifest.json').read_bytes(),
                            (self.sources / 'two/sweep-manifest.json').read_bytes())
        catalog = {'schema_version': 1, 'sources': [{'id': name, 'kind': 'sweep', 'path': name}
                                                    for name in ('one', 'two')]}
        self.catalog_path.write_text(json.dumps(catalog))
        result = self.call('build', self.catalog_path, '--output-directory', self.output, expected=1)
        self.assertIn('duplicate native run identity', result.stderr)
        self.assertFalse(self.output.exists())

    def test_collection_browser_pagination_and_static_fallback(self):
        # Presentation-only synthetic records, not admitted as evidence.
        points = [{'id': f'point-{i:02d}', 'status': 'failed' if i == 31 else 'passed',
                   'effective': {'processing.label': {'type': 'string', 'argument': '<script>alert(1)</script>', 'unit': ''}},
                   'inspection_status': 'accepted', 'case': 'case', 'parameter_set_id': 'a' * 64,
                   'run_id': str(i), 'native_manifest_sha256': 'b' * 64} for i in range(32)]
        index = {'sources': [{'id': 'source', 'kind': 'sweep', 'points': points, 'module': 'case.module.yml',
                              'request': None, 'inspection_gate': 'ready', 'exit_code': 1,
                              'counts': {'passed': 31, 'failed': 1}, 'inspection_counts': {'accepted': 32},
                              'manifest_sha256': 'c' * 64, 'sweep_manifest_sha256': 'c' * 64}]}
        html = self.collection['collection_page'](index, 'd' * 64, [], True)
        self.assertEqual(html.count('<tr data-source='), 32)
        self.assertNotIn('<script>alert(1)</script>', html)
        self.assertIn('&lt;script&gt;alert(1)&lt;/script&gt;', html)
        import base64
        import hashlib
        import re
        script, = re.findall(r'<script>(.*?)</script>', html, re.S)
        sha = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
        self.assertIn(f"script-src 'sha256-{sha}'", html)
        self.assertIn("default-src 'none'", html)
        self.output.mkdir()
        (self.output / 'index.html').write_text(html)

        def exercise(page):
            visible = page.locator('#collection-points tr:visible')
            self.assertEqual(visible.count(), 25)
            page.get_by_role('button', name='Next page').click()
            self.assertEqual(visible.count(), 7)
            self.assertIn('point-25', visible.first.inner_text())
            page.get_by_label('Verification outcome', exact=True).select_option('failed')
            self.assertEqual(visible.count(), 1)
            self.assertIn('point-31', visible.inner_text())
            page.get_by_role('button', name='Reset filters').click()
            page.get_by_label('Points per page', exact=True).select_option('all')
            self.assertEqual(visible.count(), 32)
            page.get_by_label('Search points and evidence identities', exact=True).fill('nonexistent')
            self.assertEqual(visible.count(), 0)
            context = page.context.browser.new_context(java_script_enabled=False)
            try:
                static = context.new_page()
                static.goto((self.output / 'index.html').resolve().as_uri())
                self.assertEqual(static.locator('#collection-points tr:visible').count(), 32)
                self.assertFalse(static.locator('#collection-controls').is_visible())
            finally:
                context.close()
        PublicationTests.interactive_browser(self, self.output, exercise, local=True)



class ExecutionTests(unittest.TestCase):
    def setUp(self):
        import runpy
        temp = tempfile.TemporaryDirectory(prefix='vigilia-execution-test-')
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.project = self.root / 'reviewed project'
        self.project.mkdir()
        (self.project / 'empty').mkdir()
        (self.project / 'producer').write_text('#!/bin/sh\nexit 0\n')
        (self.project / 'producer').chmod(0o755)
        (self.project / 'reference').write_text('independent reference\n')
        self.execution = runpy.run_path(str(ROOT / 'bin/vigilia-execute'))
        self.fixture = SweepTests()
        self.plan = self.fixture.plan('3', '4', require_snapshots=True, timeout_seconds=17)
        self.plan_path = self.project / 'sweep.json'
        self.plan_path.write_text(json.dumps(self.plan))
        self.approval = self.root / 'approval.json'
        self.tool = ROOT / 'bin/vigilia-execute'

    def approve(self):
        result = run([self.tool, 'approve', self.plan_path, '--workspace', self.project,
                      '--output', self.approval, '--trusted'])
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        pin = result.stdout.strip()
        self.assertRegex(pin, r'^[0-9a-f]{64}$')
        return pin

    def request_cli(self, pin, point, output, *extra):
        return run([self.tool, 'request', self.approval, '--approval-sha256', pin, '--point', point,
                    '--workspace', self.project, '--output-directory', output, *extra])

    def test_approval_catalog_is_explicit_pinned_and_nonexecuting(self):
        denied = run([self.tool, 'approve', self.plan_path, '--workspace', self.project, '--output', self.approval])
        self.assertNotEqual(denied.returncode, 0)
        self.assertFalse(self.approval.exists())
        pin = self.approve()
        saved = self.approval.read_bytes()
        listing = run([self.tool, 'list', self.approval, '--approval-sha256', pin])
        self.assertEqual(listing.returncode, 0, listing.stderr)
        catalog = json.loads(listing.stdout)
        self.assertEqual([p['id'] for p in catalog['points']], ['case-1', 'case-2'])
        self.assertEqual(catalog['approval_sha256'], pin)
        for point, digest, opts in (
                ('case-1', pin, []), ('unknown', pin, ['--trusted']),
                ('../case-1', pin, ['--trusted']), ('case-1', '0' * 64, ['--trusted']),
                ('case-1', pin, ['--trusted', '--parameter', 'processing.count=9']),
                ('case-1', pin, ['--trusted', '--module', 'other.yml'])):
            with self.subTest(point=point, digest=digest, opts=opts):
                out = self.root / 'refused'
                result = self.request_cli(digest, point, out, *opts)
                self.assertNotEqual(result.returncode, 0, result.stdout)
                self.assertFalse(out.exists())
        # A newly re-serialized approval, even with a valid catalog and
        # inventory, cannot substitute for the independently pinned bytes.
        data = json.loads(saved)
        data['plan']['sets'][0]['parameters']['processing.count'] = '8'
        self.approval.write_bytes(self.execution['canonical'](data))
        self.assertNotEqual(run([self.tool, 'list', self.approval, '--approval-sha256', pin]).returncode, 0)
        self.approval.write_bytes(saved)
        self.assertEqual(self.approval.read_bytes(), saved)
        self.assertFalse(any(self.root.glob('.vigilia-execution-*')))

    def test_prepare_proposal_pin_and_workspace_identity_nonexecuting(self):
        from unittest import mock
        pin = self.approve()
        before = self.execution['inventory'](self.project)
        command = [self.tool, 'prepare', self.approval, '--approval-sha256', pin,
                   '--point', 'case-2', '--workspace', self.project]
        result = run(command)
        self.assertEqual(result.returncode, 0, result.stderr)
        proposal = json.loads(result.stdout)
        self.assertEqual(proposal['approval_sha256'], pin)
        self.assertEqual(proposal['workspace_inventory_sha256'],
                         self.execution['sha'](self.execution['canonical'](before)))
        self.assertEqual(proposal['plan_sha256'], self.execution['sha'](self.execution['canonical'](proposal['plan'])))
        self.assertEqual(proposal['plan']['timeout_seconds'], 17)
        self.assertEqual(proposal['plan']['max_runs'], 1)
        self.assertEqual(proposal['plan']['sets'], [{'id': 'case-2', 'parameters': {'processing.count': '4'}}])
        self.assertFalse(proposal['execution_authorized'])
        execute = mock.Mock(side_effect=AssertionError('execution must not occur'))
        with mock.patch.dict(self.execution['SWEEP'], {'execute': execute}):
            self.assertEqual(self.execution['prepare'](self.approval, pin, 'case-2', self.project), proposal)
        execute.assert_not_called()
        self.assertEqual(run(command).stdout, result.stdout)
        for option, value in (('--point', 'unknown'), ('--approval-sha256', '0' * 64)):
            wrong = list(command)
            wrong[wrong.index(option) + 1] = value
            self.assertNotEqual(run(wrong).returncode, 0)
        self.assertNotEqual(run(command + ['--trusted']).returncode, 0)
        (self.project / 'reference').write_text('mutated')
        self.assertNotEqual(run(command).returncode, 0)
        (self.project / 'reference').write_text('independent reference\n')
        self.assertEqual(self.execution['inventory'](self.project), before)
        self.assertFalse(any(self.root.glob('.vigilia-execution-*')))

    def test_submit_revalidates_exact_proposal_and_retains_independent_binding(self):
        pin = self.approve()
        proposal = self.execution['prepare'](self.approval, pin, 'case-2', self.project)
        raw = self.execution['canonical'](proposal)
        digest = self.execution['sha'](raw)
        proposal_path = self.root / 'proposal.json'
        proposal_path.write_bytes(raw)
        output = self.root / 'submitted'
        command = [self.tool, 'submit', self.approval, '--approval-sha256', pin, '--proposal', proposal_path,
                   '--proposal-sha256', digest, '--workspace', self.project, '--output-directory', output]
        self.assertNotEqual(run(command).returncode, 0)
        self.assertFalse(output.exists())
        fixture = self.fixture.fixture(self.root / 'native-fixture', '4', mismatch=True)
        calls = []
        runner = self.fixture.runner({'case-2': fixture}, calls)

        def submit(data=raw, proposal_pin=digest, mode='explicit-cli-trust'):
            return self.execution['submit'](self.approval, pin, data, proposal_pin, self.project, output,
                                            authorization=mode, runner=runner)

        with self.assertRaises(ValueError):
            submit(mode=None)
        with self.assertRaises(ValueError):
            submit(proposal_pin='a' * 64)
        for changes in (dict(execution_authorized=True), dict(point='case-1'),
                        dict(plan=dict(proposal['plan'], timeout_seconds=18)),
                        dict(workspace_inventory_sha256='0' * 64)):
            altered = self.execution['canonical'](dict(proposal, **changes))
            with self.assertRaises(ValueError):
                submit(altered, self.execution['sha'](altered))
        reference = self.project / 'reference'
        reference.write_text('mutated')
        with self.assertRaises(ValueError):
            submit()
        reference.write_text('independent reference\n')
        self.assertEqual(calls, [])
        self.assertFalse(output.exists())
        # A retained mismatch is not a successful verdict, but has a valid
        # v2 request envelope and exact proposal bytes.
        self.assertEqual(submit(), 1)
        self.assertEqual([x[:2] for x in calls], [('case-2', True), ('case-2', False)])
        record, result = self.execution['validate'](output, pin, digest)
        self.assertEqual(record['schema_version'], 2)
        self.assertEqual(record['authorization'], 'explicit-cli-trust')
        self.assertEqual(record['proposal_sha256'], digest)
        self.assertEqual((output / 'proposal.json').read_bytes(), raw)
        self.assertEqual(result['counts']['failed'], 1)
        verify = [self.tool, 'validate', output, '--approval-sha256', pin, '--proposal-sha256', digest]
        self.assertEqual(run(verify).returncode, 0)
        self.assertNotEqual(run(verify + ['--require-pass']).returncode, 0)
        with self.assertRaises(ValueError):
            self.execution['validate'](output, pin, 'b' * 64)
        # Re-sealing an altered proposal and request digest cannot make
        # the altered plan agree with the approval and nested sweep.
        forged = self.execution['canonical'](dict(proposal, execution_authorized=True))
        (output / 'proposal.json').write_bytes(forged)
        (output / 'request.json').write_bytes(self.execution['canonical'](
            dict(record, proposal_sha256=self.execution['sha'](forged))))
        (output / self.execution['MANIFEST']).write_bytes(
            self.execution['canonical'](self.execution['manifest'](output)))
        with self.assertRaisesRegex(ValueError, 'does not match the exact approved point'):
            self.execution['validate'](output, pin)


    def test_submit_timeout_and_partial_never_credit_passing_evidence(self):
        pin = self.approve()
        raw = self.execution['canonical'](self.execution['prepare'](self.approval, pin, 'case-2', self.project))
        proposal_pin = self.execution['sha'](raw)
        fixture = self.fixture.fixture(self.root / 'native-fixture', '4')
        output = self.root / 'timeout'
        runner = self.fixture.runner({'case-2': fixture}, [], {('case-2', False): 'timeout'})
        self.assertEqual(self.execution['submit'](self.approval, pin, raw, proposal_pin, self.project, output,
                         authorization='local-explorer-confirmation', runner=runner), 1)
        record, result = self.execution['validate'](output, pin, proposal_pin)
        self.assertEqual(record['sweep_exit_code'], 1)
        self.assertEqual(result['counts']['timeout'], 1)
        self.assertEqual((output / 'proposal.json').read_bytes(), raw)
        partial = self.root / 'partial'

        def broken(*args):
            raise OSError('fixture interruption')

        with self.assertRaises(OSError):
            self.execution['submit'](self.approval, pin, raw, proposal_pin, self.project, partial,
                                    authorization='local-explorer-confirmation', runner=broken)
        self.assertTrue((partial / self.execution['INCOMPLETE']).exists())
        self.assertEqual((partial / 'proposal.json').read_bytes(), raw)
        with self.assertRaises(ValueError):
            self.execution['validate'](partial, pin, proposal_pin)


    def test_source_inventory_and_destinations_are_checked_before_execution(self):
        pin = self.approve()
        before = self.execution['inventory'](self.project)
        out = self.root / 'refused'
        for mutate, restore in [
                (lambda: (self.project / 'reference').write_text('mutated'),
                 lambda: (self.project / 'reference').write_text('independent reference\n')),
                (lambda: (self.project / 'producer').chmod(0o644),
                 lambda: (self.project / 'producer').chmod(0o755)),
                (lambda: (self.project / 'extra').mkdir(), lambda: (self.project / 'extra').rmdir()),
                (lambda: (self.project / 'link').symlink_to(self.project / 'reference'),
                 lambda: (self.project / 'link').unlink()),
                (lambda: os.mkfifo(self.project / 'pipe'), lambda: (self.project / 'pipe').unlink()),
                (lambda: (self.project / '.git').mkdir(), lambda: (self.project / '.git').rmdir())]:
            mutate()
            try:
                refused = self.request_cli(pin, 'case-1', out, '--trusted')
                self.assertNotEqual(refused.returncode, 0, refused.stdout)
                self.assertFalse(out.exists())
            finally:
                restore()
        self.assertEqual(self.execution['inventory'](self.project), before)
        for destination in (self.project / 'nested', self.project / 'empty', self.approval):
            refused = self.request_cli(pin, 'case-1', destination, '--trusted')
            self.assertNotEqual(refused.returncode, 0)
        self.assertFalse((self.project / 'nested').exists())
        too_large = self.project / 'oversized'
        with too_large.open('wb') as stream:
            stream.truncate(self.execution['MAX_WORKSPACE_BYTES'] + 1)
        refused = self.request_cli(pin, 'case-1', out, '--trusted')
        self.assertNotEqual(refused.returncode, 0)
        self.assertIn('byte limit exceeded', refused.stderr)
        self.assertFalse(out.exists())
        too_large.unlink()
        self.assertFalse(any(self.root.glob('.vigilia-execution-*')))
        # This destination would also cause approval to change its own source.
        result = run([self.tool, 'approve', self.plan_path, '--workspace', self.project,
                      '--output', self.project / 'approval.json', '--trusted'])
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse((self.project / 'approval.json').exists())
        # The local request requires snapshots because its private copy disappears.
        self.plan_path.write_text(json.dumps(dict(self.plan, require_snapshots=False)))
        result = run([self.tool, 'approve', self.plan_path, '--workspace', self.project,
                      '--output', self.root / 'unsafe-approval.json', '--trusted'])
        self.assertNotEqual(result.returncode, 0)

    def test_one_point_uses_private_copy_and_retains_independent_evidence(self):
        pin = self.approve()
        before = self.execution['inventory'](self.project)
        fixture = self.fixture.fixture(self.root / 'native-fixture', '4')
        calls, staged = [], []
        delegate = self.fixture.runner({'case-2': fixture}, calls)

        def runner(argv, workspace, log, timeout):
            self.assertNotEqual(workspace, self.project)
            self.assertEqual(timeout, 17)
            self.assertTrue((workspace / 'empty').is_dir())
            self.assertTrue(os.access(workspace / 'producer', os.X_OK))
            self.assertIn('processing.count=4', argv)
            self.assertNotIn('processing.count=3', argv)
            staged.append(workspace)
            (workspace / 'private-output').write_text('only in execution copy')
            return delegate(argv, workspace, log, timeout)

        output = self.root / 'request'
        self.assertEqual(self.execution['request'](self.approval, pin, 'case-2', self.project, output, runner), 0)
        self.assertEqual([call[:2] for call in calls], [('case-2', True), ('case-2', False)])
        self.assertEqual(staged[0], staged[1])
        self.assertFalse(staged[0].exists())
        self.assertEqual(self.execution['inventory'](self.project), before)
        self.assertFalse((self.project / 'private-output').exists())
        record, result = self.execution['validate'](output, pin)
        self.assertEqual(record['point'], 'case-2')
        self.assertEqual(result['counts']['passed'], 1)
        verified = run([self.tool, 'validate', output, '--approval-sha256', pin, '--require-pass'])
        self.assertEqual(verified.returncode, 0, verified.stderr)
        refused = run([self.tool, 'validate', output, '--approval-sha256', '0' * 64])
        self.assertNotEqual(refused.returncode, 0)
        # A retained request can be relocated and verified without its
        # original project, approval file or native source fixture.
        relocated = self.root / 'relocated'
        shutil.move(output, relocated)
        shutil.rmtree(self.project)
        self.approval.unlink()
        shutil.rmtree(self.root / 'native-fixture')
        self.assertEqual(self.execution['validate'](relocated, pin), (record, result))
        published = self.root / 'publication'
        result = run([ROOT / 'bin/vigilia-sweep', 'publish', relocated / 'sweep',
                      '--output-directory', published, '--interactive'])
        self.assertEqual(result.returncode, 0, result.stderr)
        refused = run([ROOT / 'bin/vigilia-validate-publication', published, '--package', relocated / 'archive.zip'])
        self.assertNotEqual(refused.returncode, 0)
        self.assertFalse((relocated / 'archive.zip').exists())
        # Changing the recorded requested point remains invalid even if
        # someone recomputes the outer inventory.
        path = relocated / 'request.json'
        saved = path.read_bytes()
        path.write_bytes(self.execution['canonical'](dict(record, point='case-1')))
        (relocated / 'execution-manifest.json').write_bytes(
            self.execution['canonical'](self.execution['manifest'](relocated)))
        with self.assertRaisesRegex(ValueError, 'does not match the approved point'):
            self.execution['validate'](relocated, pin)
        path.write_bytes(saved)
        (relocated / 'execution-manifest.json').write_bytes(
            self.execution['canonical'](self.execution['manifest'](relocated)))
        (relocated / 'sweep/logs/case-2.run.log').write_text('tampered')
        (relocated / 'execution-manifest.json').write_bytes(
            self.execution['canonical'](self.execution['manifest'](relocated)))
        with self.assertRaises(ValueError):
            self.execution['validate'](relocated, pin)

    def test_mismatch_and_timeout_are_not_successful_quality_gates(self):
        pin = self.approve()
        fixture = self.fixture.fixture(self.root / 'native-fixture', '4', mismatch=True)
        for name, exceptions, status in (
                ('mismatch', {}, 'failed'),
                ('timeout', {('case-2', False): 'timeout'}, 'timeout')):
            with self.subTest(name=name):
                output = self.root / name
                runner = self.fixture.runner({'case-2': fixture}, [], exceptions)
                self.assertEqual(self.execution['request'](self.approval, pin, 'case-2', self.project, output, runner), 1)
                record, result = self.execution['validate'](output, pin)
                self.assertEqual(record['sweep_exit_code'], 1)
                self.assertEqual(result['points'][0]['status'], status)
                self.assertEqual(run([self.tool, 'validate', output, '--approval-sha256', pin]).returncode, 0)
                self.assertNotEqual(run([self.tool, 'validate', output, '--require-pass']).returncode, 0)

    def test_unexpected_partial_request_never_validates(self):
        pin = self.approve()
        def fail(*args):
            raise OSError('fixture execution interrupted before finalization')
        output = self.root / 'partial'
        with self.assertRaises(OSError):
            self.execution['request'](self.approval, pin, 'case-1', self.project, output, fail)
        self.assertTrue((output / 'execution-incomplete.json').is_file())
        self.assertFalse((output / 'execution-manifest.json').exists())
        self.assertNotEqual(run([self.tool, 'validate', output]).returncode, 0)
        refused = self.request_cli(pin, 'case-1', output / 'nested', '--trusted')
        self.assertNotEqual(refused.returncode, 0)
        self.assertFalse((output / 'nested').exists())
        self.assertFalse(any(self.root.glob('.vigilia-execution-*')))


@unittest.skipUnless(NATIVE, 'use --native with the full Vigilia dependencies')
class NativeTests(unittest.TestCase):
    def test_real_chain_reference_runtime_and_publication(self):
        for outcome in ('passed', 'failed', 'error'):
            with self.subTest(outcome=outcome), tempfile.TemporaryDirectory(prefix='vigilia-native-processing-') as work:
                f = Fixture(Path(work))
                f.write_spec()
                p = f.cli('--config-filename', f.config, 'derive', '--output-directory', f.base)
                self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
                self.assertEqual(len(list((f.base / 'benchmarks').rglob('reference.txt'))), 1)
                f.marker.unlink()
                if outcome == 'failed':
                    f.observed.write_text('different\n')
                elif outcome == 'error':
                    f.test['conversion']['compare']['program'] = 'fixture-nonexistent-comparator'
                f.test['conversion']['actual']['fetch'][0]['to'] = 'different.capture.raw'
                f.write_spec()
                f.observed.unlink()
                # Explicit rendering and inspection must never acquire actual artifacts
                # or execute the tested application.
                for options in (['--output-html'], ['--show-command-tests']):
                    p = f.cli('--config-filename', f.config, '--module', 'case.module.yml',
                              '--reporting-directory', f.base / ('inspect-' + options[0][2:]), *options)
                    self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
                    self.assertFalse(f.marker.exists())
                    self.assertFalse(f.observed.exists())
                p = f.cli('--config-filename', f.config, '--module', 'case.module.yml',
                          '--reporting-directory', f.report, '--console-type', 'linear', '--output-xml-junit')
                self.assertEqual(p.returncode, int(outcome != 'passed'), p.stdout + p.stderr)
                self.assertEqual(f.marker.read_text(), 'x')
                runtime_stdout = p.stdout
                # Reuse the same evidence checks as the offline lifecycle tests.
                checker = ProcessingTests()
                checker.fixture = f
                checker.assert_evidence(outcome)
                p = run(['perl', '-MYAML::PP', '-MJSON::PP', '-e',
                         'my $r=YAML::PP::LoadFile($ARGV[0]); print JSON::PP::encode_json($r->{global});',
                         f.report / 'report.yml'])
                self.assertEqual(p.returncode, 0, p.stderr)
                counters = json.loads(p.stdout)
                self.assertEqual(counters['test_counters']['current']['command_test'], 1)
                self.assertNotIn('error_count', counters)
                self.assertEqual(counters['non_success_count'], int(outcome != 'passed'))
                self.assertEqual(counters['failure_count'], int(outcome == 'failed'))
                self.assertEqual(counters['execution_error_count'], int(outcome == 'error'))
                # The CLI output is from the earlier runtime invocation.
                self.assertIn(f"{int(outcome == 'failed')} failure(s), {int(outcome == 'error')} error(s)", runtime_stdout)
                publication = f.base / 'publication'
                p = f.cli('--config-filename', f.config, 'timelines-document',
                          '--output-directory', publication, '--actual-from', f.report)
                self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
                for side in ('expected', 'actual'):
                    self.assertIn('<svg', (publication / f'processing-fixture-{side}.html').read_text())

    def test_native_ordered_checkpoints(self):
        for expected in ('passed', 'failed'):
            with self.subTest(expected=expected), tempfile.TemporaryDirectory() as work:
                f = Fixture(Path(work)); checkpoint_fixture(f); f.write_spec()
                p = f.cli('--config-filename', f.config, 'derive', '--output-directory', f.base)
                self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
                self.assertFalse((f.base / 'order').exists())
                f.marker.unlink()
                if expected == 'failed':
                    f.observed.write_text('different\n')
                f.write_spec(); f.observed.unlink()
                p = f.cli('--config-filename', f.config, '--module', 'case.module.yml',
                          '--reporting-directory', f.report, '--console-type', 'linear', '--output-xml-junit')
                self.assertEqual(p.returncode, int(expected != 'passed'), p.stdout + p.stderr)
                checker = ProcessingTests(); checker.fixture = f; checker.assert_evidence(expected)
                self.assertEqual((f.base / 'order').read_text(), 'firstsecondrender')
                self.assertEqual(json.loads(next(f.report.rglob('comparison-results.json')).read_text())['status'], expected)
                self.assertTrue(list(f.report.rglob('reference.svg')))

    def test_native_domain_selection_does_not_execute(self):
        with tempfile.TemporaryDirectory() as work:
            f = Fixture(Path(work)); checkpoint_fixture(f); f.write_spec()
            spec_path = f.specs / 'case.module.yml'
            spec = json.loads(spec_path.read_text().split('\n', 1)[1])
            import copy
            excluded = copy.deepcopy(spec['command_definitions'][0]['command_tests'][0])
            excluded['name'] = 'excluded'; excluded['tags'] = ['other']
            excluded['conversion'] = {'input': str(f.reference), 'chain': [
                {'name': 'excluded', 'program': 'fixture-copy', 'args': ['{input}', '{output}'],
                 'produces': 'excluded-domain'}]}
            spec['command_definitions'][0]['command_tests'].append(excluded)
            spec_path.write_text('---\n' + json.dumps(spec) + '\n')
            f.observed.unlink()
            expected = ['raw-text', 'residual-text', 'second-text', 'svg', 'text']
            for opts, domains in ((['--tag-query', 'runtime'], expected),
                                  ([], ['excluded-domain'] + expected),
                                  (['--tag-query', 'absent'], [])):
                p = f.cli('--config-filename', f.config, '--module', 'case.module.yml',
                          '--reporting-directory', f.base / 'domains-inspection', '--show-domains', *opts)
                self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
                self.assertIn('Processing domains:\n' + ('\n'.join(domains) if domains else '(none)'), p.stdout)
                self.assertFalse(f.observed.exists())
                self.assertFalse(f.marker.exists())
                self.assertFalse((f.base / 'order').exists())
                self.assertFalse((f.base / 'domains-inspection' / 'results.jsonl').exists())
                selection = json.loads((f.base / 'domains-inspection' / 'processing-selection.json').read_text())
                self.assertEqual(selection['domains'], domains)
                self.assertEqual(len(selection['cases']), 1 if opts and domains else 2 if domains else 0)
                report_path = f.base / 'domains-inspection' / 'report.yml'
                report = run(['perl', '-MYAML::PP', '-MJSON::PP', '-e',
                              'my $r=YAML::PP::LoadFile($ARGV[0]); print JSON::PP::encode_json($r->{processing_cases});',
                              report_path])
                self.assertEqual(report.returncode, 0, report.stderr)
                report_cases = json.loads(report.stdout)
                self.assertTrue(all(type(item['has_actual']) is bool for item in selection['cases']))
                self.assertTrue(all(type(item['has_actual']) is int for item in report_cases))
                self.assertEqual(report_cases, [{**item, 'has_actual': int(item['has_actual'])}
                                                for item in selection['cases']])
                self.assertEqual(sorted(item['has_actual'] for item in selection['cases']),
                                 [True] if opts and domains else [False, True] if domains else [])
            p = f.cli('--config-filename', f.config, '--show-domains', '--output-html')
            self.assertNotEqual(p.returncode, 0, p.stdout + p.stderr)
            self.assertFalse(f.observed.exists())

    def test_native_application_parameters(self):
        with tempfile.TemporaryDirectory() as work:
            f = Fixture(Path(work)); command, expected = ApplicationParameterTests.configure(f)
            test = {'description': 'verify application exit', 'exit_code': 0, 'tags': ['runtime']}
            command['command_tests'] = [test]
            legacy = {'command': '/bin/true', 'command_tests': [test.copy()]}
            invalid = json.loads(json.dumps(command))
            invalid['parameters']['application']['amplitude']['default'] = 999
            invalid['command_tests'][0]['tags'] = ['invalid']
            spec = {'name': 'case.module.yml', 'description': 'Application parameters',
                    'command_definitions': [command, legacy, invalid]}
            (f.specs / 'case.module.yml').write_text('---\n' + json.dumps(spec) + '\n')
            inspection = f.base / 'inspect'
            opts = ('--config-filename', f.config, '--show-parameters', '--reporting-directory', inspection)
            p = f.cli(*opts, '--tag-query', 'runtime')
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
            plan, = json.loads((inspection / 'processing-parameters.json').read_text())['commands']
            self.assertEqual(plan['argv'], [command['command'], *expected])
            self.assertFalse((f.base / 'app-argv').exists())
            p = f.cli(*opts)
            self.assertNotEqual(p.returncode, 0, p.stdout + p.stderr)
            self.assertFalse((inspection / 'processing-parameters.json').exists())
            p = f.cli('--config-filename', f.config, '--tag-query', 'runtime',
                      '--reporting-directory', f.report, '--console-type', 'linear')
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
            first, second = f.journal()
            self.assertEqual([first['status'], second['status']], ['passed', 'passed'])
            self.assertEqual(first['application_execution']['argv'], plan['argv'])
            self.assertNotIn('application_execution', second)
            self.assertEqual(json.loads((f.base / 'app-argv').read_text()), expected)
            (f.base / 'app-argv').unlink()
            p = f.cli('--config-filename', f.config, '--tag-query', 'invalid',
                      '--reporting-directory', f.base / 'invalid', '--console-type', 'linear')
            self.assertNotEqual(p.returncode, 0, p.stdout + p.stderr)
            self.assertFalse((f.base / 'app-argv').exists())
            record, = [json.loads(line) for line in (f.base / 'invalid/results.jsonl').read_text().splitlines()]
            self.assertEqual(record['status'], 'error')
            self.assertNotIn('application_execution', record)

    def test_native_parameter_selection_and_validation(self):
        with tempfile.TemporaryDirectory() as work:
            f = Fixture(Path(work))
            c, _ = ParameterTests.configure(f)
            f.write_spec()
            spec_path = f.specs / 'case.module.yml'
            spec = json.loads(spec_path.read_text().split('\n', 1)[1])
            import copy
            excluded = copy.deepcopy(spec['command_definitions'][0]['command_tests'][0])
            excluded['name'] = 'excluded'; excluded['tags'] = ['other']
            excluded['conversion']['parameters']['processing']['count']['default'] = 999
            spec['command_definitions'][0]['command_tests'].append(excluded)
            spec_path.write_text('---\n' + json.dumps(spec) + '\n')
            f.observed.unlink()
            report = f.base / 'inspection'
            manifest = report / 'processing-parameters.json'
            opts = ('--config-filename', f.config, '--show-parameters', '--reporting-directory', report)
            p = f.cli(*opts, '--tag-query', 'runtime')
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
            self.assertIn('Processing parameters:', p.stdout)
            case, = json.loads(manifest.read_text())['cases']
            self.assertEqual(case['case'], 'case.module/case')
            self.assertIs(case['parameters']['processing']['enabled']['value'], False)
            self.assertFalse(f.marker.exists())
            self.assertFalse(f.observed.exists())
            self.assertFalse((report / 'results.jsonl').exists())
            self.assertTrue((report / 'report.yml').is_file())
            p = f.cli(*opts)
            self.assertNotEqual(p.returncode, 0, p.stdout + p.stderr)
            self.assertFalse(manifest.exists())
            p = f.cli(*opts, '--tag-query', 'absent')
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
            self.assertEqual(json.loads(manifest.read_text())['cases'], [])
            p = f.cli(*opts, '--show-domains')
            self.assertNotEqual(p.returncode, 0, p.stdout + p.stderr)
            p = f.cli(*opts, '--output-html')
            self.assertNotEqual(p.returncode, 0, p.stdout + p.stderr)
            self.assertFalse(f.observed.exists())
            self.assertFalse(f.marker.exists())

    def test_native_graph(self):
        with tempfile.TemporaryDirectory() as work:
            f = Fixture(Path(work)); graph_fixture(f); f.write_spec()
            p = f.cli('--config-filename', f.config, '--show-domains', '--reporting-directory', f.base / 'inspect')
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
            self.assertIn('combined-text\ndiagnostic-text\nextra-text\nraw-text\nresidual-text\ntext', p.stdout)
            self.assertFalse(f.marker.exists())
            p = f.cli('--config-filename', f.config, 'derive', '--output-directory', f.base)
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
            f.observed.unlink()
            p = f.cli('--config-filename', f.config, '--module', 'case.module.yml',
                      '--reporting-directory', f.report, '--console-type', 'linear', '--output-xml-junit')
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
            checker = ProcessingTests(); checker.fixture = f; checker.assert_evidence('passed')
            self.assertEqual(next(f.report.rglob('combined/reference.txt')).read_text(), 'expected\nexpected\nextra\n')

    def test_native_checked_in_graph_example(self):
        with tempfile.TemporaryDirectory() as work:
            example = Path(work) / 'example'
            shutil.copytree(ROOT / 'examples/processing-graph', example)
            def invoke(*args):
                return run([ROOT / 'bin/vigilia', *args], cwd=example,
                           env=dict(os.environ, NEUROSPACES_HARNESS_OPTION_EMAIL='0'))
            p = invoke('--show-domains', '--reporting-directory', 'inspect')
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
            self.assertIn('offset\nresidual-summary\nsample-residual\nsample-subsequence\nsample-total\nsamples', p.stdout)
            self.assertFalse((example / 'observed.txt').exists())
            p = invoke('derive', '--output-directory', 'vigilia', '--reporting-directory', 'derive-inspection')
            self.assertEqual(p.returncode, 2, p.stdout + p.stderr)
            self.assertIn('Unknown option: reporting-directory', p.stderr)
            self.assertFalse((example / 'vigilia/benchmarks').exists())
            p = invoke('--reporting-directory', 'derive-inspection', 'derive', '--output-directory', 'vigilia')
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
            self.assertIn('derive: ran 1 conversion(s)', p.stdout)
            self.assertTrue((example / 'derive-inspection').is_dir())
            self.assertEqual((example / 'vigilia/benchmarks/graph.module/sample-characterization/even-samples/reference.txt').read_text(), '1\n3\n')
            p = invoke('--console-type', 'linear', '--reporting-directory', 'report', '--output-xml-junit')
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
            xml = ET.parse(example / 'report/junit.xml').getroot()
            self.assertEqual((xml.get('tests'), xml.get('failures'), xml.get('errors')), ('1', '0', '0'))
            self.assertEqual(next((example / 'report').rglob('total/reference.txt')).read_text(), '20\n')
            self.assertEqual(next((example / 'report').rglob('residual-total/reference.txt')).read_text(), '0\n')

    def test_native_approved_execution(self):
        import runpy
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            example = root / 'example'
            shutil.copytree(ROOT / 'examples/signal-processing', example)
            env = dict(os.environ, NEUROSPACES_HARNESS_OPTION_EMAIL='0',
                       PATH=str(ROOT / 'bin') + os.pathsep + os.environ['PATH'])
            env.pop('WV_SIGNAL_FAULT', None)

            def invoke(tool, *args, expected=0, extra_env=None):
                result = run([ROOT / 'bin' / tool, *args], cwd=example,
                             env=dict(env, **(extra_env or {})), timeout=120)
                self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
                return result

            spec = example / 'vigilia/specifications/signal.module.yml'
            spec.write_text(spec.read_text().replace('id: signal-characterization',
                'id: signal-characterization\n          reference_identity: parameter-set', 1))
            (example / 'reference.csv').write_text('build,sample\n' + ''.join(
                f'reference,{x}\n' for x in (0, 1, 0, -1, 0, 1, 0, -1)))
            invoke('vigilia', '--module', 'signal.module.yml', '--parameter', 'application.amplitude=1',
                   '--parameter', 'processing.histogram-bins=4', '--reporting-directory', root / 'derive',
                   'derive', '--output-directory', 'vigilia')
            inventory = runpy.run_path(str(ROOT / 'bin/vigilia-execute'))['inventory']
            before = inventory(example)
            approval = root / 'approval.json'
            pin = invoke('vigilia-execute', 'approve', 'sweep.json', '--workspace', example,
                         '--output', approval, '--trusted').stdout.strip()
            self.assertRegex(pin, r'^[0-9a-f]{64}$')
            ids, native_ids = [], []
            for name in ('request-1', 'request-2'):
                output = root / name
                if name == 'request-1':
                    invoke('vigilia-execute', 'request', approval, '--approval-sha256', pin, '--point', 'unit',
                           '--workspace', example, '--output-directory', output, '--trusted')
                    extra = []
                else:
                    import hashlib
                    proposal = root / 'proposal.json'
                    proposal.write_text(invoke('vigilia-execute', 'prepare', approval, '--approval-sha256', pin,
                                               '--point', 'unit', '--workspace', example).stdout)
                    proposal_pin = hashlib.sha256(proposal.read_bytes()).hexdigest()
                    invoke('vigilia-execute', 'submit', approval, '--approval-sha256', pin, '--proposal', proposal,
                           '--proposal-sha256', proposal_pin, '--workspace', example,
                           '--output-directory', output, '--trusted')
                    extra = ['--proposal-sha256', proposal_pin]
                invoke('vigilia-execute', 'validate', output, '--approval-sha256', pin, '--require-pass', *extra)
                request = json.loads((output / 'request.json').read_text())
                result = json.loads((output / 'sweep/sweep.json').read_text())
                self.assertEqual([p['status'] for p in result['points']], ['passed'])
                ids.append(request['request_id'])
                native_ids.append(result['points'][0]['run_id'])
                self.assertEqual(inventory(example), before)
                self.assertFalse((example / 'observed.csv').exists())
            self.assertNotEqual(*ids)
            self.assertNotEqual(*native_ids)
            # The other approved point has no applicable independent reference.
            # Approval is policy, not verification or a promise of availability.
            output = root / 'missing-reference'
            invoke('vigilia-execute', 'request', approval, '--approval-sha256', pin, '--point', 'half',
                   '--workspace', example, '--output-directory', output, '--trusted', expected=1)
            invoke('vigilia-execute', 'validate', output, '--approval-sha256', pin)
            invoke('vigilia-execute', 'validate', output, '--require-pass', expected=1)
            self.assertEqual(inventory(example), before)
            self.assertFalse((example / 'observed.csv').exists())

    def test_native_parameter_sweep(self):
        with tempfile.TemporaryDirectory() as work:
            example = Path(work) / 'example'
            shutil.copytree(ROOT / 'examples/signal-processing', example)
            env = dict(os.environ, NEUROSPACES_HARNESS_OPTION_EMAIL='0',
                       PATH=str(ROOT / 'bin') + os.pathsep + os.environ['PATH'])
            env.pop('WV_SIGNAL_FAULT', None)
            def invoke(tool, *args, expected=0, extra_env=None):
                result = run([ROOT / 'bin' / tool, *args], cwd=example, env=dict(env, **(extra_env or {})),
                             timeout=120 if tool == 'vigilia-sweep' else 30)
                self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
                return result
            spec = example / 'vigilia/specifications/signal.module.yml'
            spec.write_text(spec.read_text().replace('id: signal-characterization',
                'id: signal-characterization\n          reference_identity: parameter-set', 1))
            original = spec.read_bytes()
            plan = json.loads((example / 'sweep.json').read_text())
            points = json.loads(invoke('vigilia-sweep', 'plan', 'sweep.json').stdout)['points']
            # Independently prepared reference data for each point, not copied from the application.
            for point in points:
                amplitude = float(point['parameters']['application.amplitude'])
                (example / 'reference.csv').write_text('build,sample\n' + ''.join(
                    f'reference,{amplitude * x}\n' for x in (0, 1, 0, -1, 0, 1, 0, -1)))
                options = sum((['--parameter', f'{key}={value}'] for key, value in point['parameters'].items()), [])
                invoke('vigilia', '--module', plan['module'], *options, '--reporting-directory',
                       f"derive-{point['id']}", 'derive', '--output-directory', 'vigilia')
            self.assertFalse((example / 'observed.csv').exists())
            def sweep(name, expected=0, extra_env=None):
                invoke('vigilia-sweep', 'run', 'sweep.json', '--trusted', '--workspace', example,
                       '--output-directory', example / name, expected=expected, extra_env=extra_env)
                invoke('vigilia-sweep', 'validate', example / name)
                return json.loads((example / name / 'sweep.json').read_text())
            normal = sweep('sweep-pass')
            self.assertEqual([p['status'] for p in normal['points']], ['passed', 'passed'])
            self.assertNotEqual(*[p['accepted']['parameter_set_id'] for p in normal['points']])
            self.assertNotEqual(*[p['run_id'] for p in normal['points']])
            invoke('vigilia-sweep', 'validate', 'sweep-pass', '--require-pass')
            broken = sweep('sweep-fault', expected=1, extra_env={'WV_SIGNAL_FAULT': '1'})
            self.assertEqual([p['status'] for p in broken['points']], ['failed', 'failed'])
            invoke('vigilia-sweep', 'validate', 'sweep-fault', '--require-pass', expected=1)
            # A missing applicable reference is a non-verification, never a mismatch.
            (example / 'observed.csv').unlink()
            plan['sets'][0]['parameters']['application.amplitude'] = '0.75'
            (example / 'sweep.json').write_text(json.dumps(plan))
            missing = sweep('sweep-missing', expected=1)
            self.assertEqual([p['status'] for p in missing['points']], ['error', 'not-run'])
            self.assertFalse((example / 'observed.csv').exists())
            self.assertEqual(spec.read_bytes(), original)
            # Validate relocated retained artifacts without access to the project/reference tree.
            relocated = Path(work) / 'relocated'
            shutil.copytree(example / 'sweep-pass', relocated)
            shutil.rmtree(example)
            validation = run([ROOT / 'bin/vigilia-sweep', 'validate', relocated, '--require-pass'])
            self.assertEqual(validation.returncode, 0, validation.stdout + validation.stderr)
            # Publish from genuinely native relocated evidence, not from the
            # original application workspace or regenerated references.
            publication = Path(work) / 'published'
            source_manifest = (relocated / 'sweep-manifest.json').read_bytes()
            published = run([ROOT / 'bin/vigilia-sweep', 'publish', relocated,
                             '--output-directory', publication, '--interactive'])
            self.assertEqual(published.returncode, 0, published.stdout + published.stderr)
            page = (publication / 'index.html').read_text()
            self.assertIn('passed: 2', page)
            for point in ('unit', 'half'):
                self.assertIn('points/' + point + '/index.html', page)
                detail = (publication / 'points' / point / 'index.html').read_text()
                self.assertIn('Native assertion outcome: passed', detail)
                self.assertIn('Expected benchmark consumed by this comparison', detail)
            validation = run([ROOT / 'bin/vigilia-validate-publication', publication])
            self.assertEqual(validation.returncode, 0, validation.stdout + validation.stderr)
            self.assertEqual((relocated / 'sweep-manifest.json').read_bytes(), source_manifest)
            verification = run([ROOT / 'bin/vigilia-sweep', 'validate', relocated, '--require-pass'])
            self.assertEqual(verification.returncode, 0, verification.stdout + verification.stderr)

    def test_native_invocation_parameter_overrides(self):
        with tempfile.TemporaryDirectory() as work:
            example = Path(work) / 'example'
            shutil.copytree(ROOT / 'examples/signal-processing', example)
            env = dict(os.environ, NEUROSPACES_HARNESS_OPTION_EMAIL='0',
                       PATH=str(ROOT / 'bin') + os.pathsep + os.environ['PATH'])
            env.pop('WV_SIGNAL_FAULT', None)
            def invoke(*args, expected=0):
                result = run([ROOT / 'bin/vigilia', *args], cwd=example, env=env)
                if expected == 0:
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                else:
                    self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
                return result
            spec = example / 'vigilia/specifications/signal.module.yml'
            spec.write_text(spec.read_text().replace('id: signal-characterization',
                'id: signal-characterization\n          reference_identity: parameter-set'))
            original = spec.read_bytes()
            (example / 'reference.csv').write_text('build,sample\n' + ''.join(
                f'reference,{.5 * x}\n' for x in (0, 1, 0, -1, 0, 1, 0, -1)))
            selected = ('--module', 'signal.module.yml')
            overrides = ('--parameter', 'application.amplitude=0.5',
                         '--parameter', 'processing.histogram-bins=8')
            invoke(*selected, *overrides, '--reporting-directory', 'inspect', '--show-parameters')
            inventory = json.loads((example / 'inspect/processing-parameters.json').read_text())
            case, = inventory['cases']
            app, = inventory['commands']
            identity = case['parameter_set_id']
            self.assertEqual(app['argv'][-1], '0.5')
            self.assertEqual(case['parameters']['processing']['histogram-bins']['value'], 8)
            self.assertFalse((example / 'observed.csv').exists())
            for index, bad in enumerate((
                    (*selected, '--parameter', 'application.amplitude=99'),
                    (*selected, '--parameter', 'processing.unknown=0'),
                    (*selected, '--parameter', 'processing.histogram-bins=2.5'),
                    (*selected, *overrides, '--tag-query', 'example'),
                    (*overrides,), (*selected, *overrides, '--trace', 'strace'))):
                invoke(*bad, '--console-type', 'linear', '--reporting-directory', f'invalid-{index}', expected=1)
                self.assertFalse((example / 'observed.csv').exists())
            missing = invoke(*selected, *overrides, '--console-type', 'linear', '--reporting-directory', 'missing', expected=1)
            self.assertIn('parameter-set reference not found', missing.stdout + missing.stderr)
            self.assertFalse((example / 'observed.csv').exists())
            invoke(*selected, *overrides, '--reporting-directory', 'derive-inspection',
                   'derive', '--output-directory', 'vigilia')
            self.assertFalse((example / 'observed.csv').exists())
            self.assertTrue((example / 'vigilia/parameter-sets' / identity).is_dir())
            invoke(*selected, *overrides, '--reporting-directory', 'report', '--console-type', 'linear', '--output-xml-junit')
            report = example / 'report'
            record = json.loads((report / 'run.json').read_text())
            self.assertEqual(record['parameter_overrides']['parameter_set_id'], identity)
            self.assertEqual(record['parameter_overrides']['arguments'],
                             {'application.amplitude': '0.5', 'processing.histogram-bins': '8'})
            for tool, target in [('vigilia-validate-processing', report), ('vigilia-validate-run-metadata', report / 'run.json')]:
                validation = run([ROOT / 'bin' / tool, target])
                self.assertEqual(validation.returncode, 0, validation.stdout + validation.stderr)
            # A later invocation cannot clean or replace a retained report.
            before = {p: p.read_bytes() for p in report.rglob('*') if p.is_file()}
            invoke(*selected, *overrides, '--reporting-directory', 'report', expected=1)
            self.assertEqual(before, {p: p.read_bytes() for p in before})
            self.assertEqual(spec.read_bytes(), original)

    def test_native_indexed_signal_references(self):
        import csv
        with tempfile.TemporaryDirectory() as work:
            example = Path(work) / 'example'
            shutil.copytree(ROOT / 'examples/signal-processing', example)
            env = dict(os.environ, NEUROSPACES_HARNESS_OPTION_EMAIL='0',
                       PATH=str(ROOT / 'bin') + os.pathsep + os.environ['PATH'])
            env.pop('WV_SIGNAL_FAULT', None)
            def invoke(*args, expected=0):
                result = run([ROOT / 'bin/vigilia', *args], cwd=example, env=env)
                self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
                return result
            spec = example / 'vigilia/specifications/signal.module.yml'
            original = spec.read_text().replace('id: signal-characterization', 'id: signal-characterization\n          reference_identity: parameter-set')
            identities = []
            for label, amplitude in [('unit', 1), ('half', 0.5)]:
                spec.write_text(original.replace('default: 1\n          minimum: 0', f'default: {amplitude}\n          minimum: 0', 1))
                # Analytical reference, independent of application execution.
                (example / 'reference.csv').write_text('build,sample\n' + ''.join(
                    f'reference,{amplitude * x}\n' for x in (0, 1, 0, -1, 0, 1, 0, -1)))
                inspected = example / f'inspect-{label}'
                invoke('--show-parameters', '--reporting-directory', inspected)
                case, = json.loads((inspected / 'processing-parameters.json').read_text())['cases']
                identity = case['parameter_set_id']
                identities.append(identity)
                if label == 'half':
                    missing = invoke('--console-type', 'linear', '--reporting-directory', 'missing', expected=1)
                    self.assertIn('parameter-set reference not found', missing.stdout + missing.stderr)
                invoke('--reporting-directory', f'derive-{label}', 'derive', '--output-directory', 'vigilia')
                base = example / 'vigilia/parameter-sets' / identity
                reference, = base.rglob('processing-provenance.json')
                validation = run([ROOT / 'bin/vigilia-validate-processing', base, '--reference', reference.relative_to(base)])
                self.assertEqual(validation.returncode, 0, validation.stdout + validation.stderr)
                spectrum, = (base / 'benchmarks').rglob('spectrum/reference.csv')
                with spectrum.open() as stream:
                    rows = list(csv.DictReader(stream))
                self.assertAlmostEqual(float(rows[2]['amplitude']), amplitude, places=12)
                report = example / f'report-{label}'
                invoke('--console-type', 'linear', '--reporting-directory', report, '--output-xml-junit')
                validation = run([ROOT / 'bin/vigilia-validate-processing', report, '--require-snapshots'])
                self.assertEqual(validation.returncode, 0, validation.stdout + validation.stderr)
                observed, = report.rglob('processing-provenance.json')
                self.assertEqual(json.loads(observed.read_text())['parameter_set_id'], identity)
                self.assertEqual(json.loads((report / 'results.jsonl').read_text())['status'], 'passed')
            self.assertNotEqual(*identities)

    def test_native_signal_processing_example(self):
        import csv
        with tempfile.TemporaryDirectory() as work:
            example = Path(work) / 'example'
            shutil.copytree(ROOT / 'examples/signal-processing', example)
            env = dict(os.environ, NEUROSPACES_HARNESS_OPTION_EMAIL='0',
                       PATH=str(ROOT / 'bin') + os.pathsep + os.environ['PATH'])
            env.pop('WV_SIGNAL_FAULT', None)
            def invoke(*args):
                return run([ROOT / 'bin/vigilia', *args], cwd=example, env=env)
            p = invoke('--show-domains', '--reporting-directory', 'inspect')
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
            for domain in ('amplitude-spectrum', 'histogram', 'spectral-residual', 'comparison-json'):
                self.assertIn(domain, p.stdout.splitlines())
            self.assertFalse((example / 'observed.csv').exists())
            p = invoke('--show-parameters', '--reporting-directory', 'parameter-inspection')
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
            inventory = json.loads((example / 'parameter-inspection/processing-parameters.json').read_text())
            case, = inventory['cases']
            application, = inventory['commands']
            self.assertEqual(application['argv'], ['python3', 'produce.py', '--amplitude', '1'])
            self.assertEqual(application['parameters']['application']['amplitude']['value'], 1)
            self.assertEqual(case['case'], 'signal.module/signal-characterization')
            params = case['parameters']['processing']
            self.assertEqual(params['sample-rate']['value'], 8)
            self.assertEqual(params['sample-rate']['unit'], 'Hz')
            self.assertEqual(params['histogram-bins']['value'], 4)
            self.assertFalse((example / 'observed.csv').exists())
            selection = example / 'inspect/processing-selection.json'
            selected = json.loads(selection.read_text())
            self.assertEqual([item['case'] for item in selected['cases']], ['signal.module/signal-characterization'])
            p = invoke('derive', '--output-directory', 'vigilia')
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
            benchmark, = (example / 'vigilia/benchmarks').rglob('spectrum/reference.csv')
            original = benchmark.read_bytes()
            with benchmark.open(newline='') as stream:
                rows = list(csv.DictReader(stream))
            self.assertEqual([float(r['frequency_hz']) for r in rows], [0, 1, 2, 3, 4])
            for row, expected in zip(rows, [0, 0, 1, 0, 0]):
                self.assertAlmostEqual(float(row['amplitude']), expected, places=12)
            for label, fault, expected in [('pass', False, 'passed'), ('fail', True, 'failed'),
                                           ('recovery', False, 'passed')]:
                if fault:
                    env['WV_SIGNAL_FAULT'] = '1'
                else:
                    env.pop('WV_SIGNAL_FAULT', None)
                report = example / ('report-' + label)
                p = invoke('--console-type', 'linear', '--reporting-directory', report, '--output-xml-junit')
                self.assertEqual(p.returncode, int(fault), p.stdout + p.stderr)
                records = [json.loads(line) for line in (report / 'results.jsonl').read_text().splitlines()]
                self.assertEqual([r['status'] for r in records], [expected])
                xml = ET.parse(report / 'junit.xml').getroot()
                self.assertEqual((xml.get('tests'), xml.get('failures'), xml.get('errors')), ('1', str(int(fault)), '0'))
                index, = report.rglob('artifact-index.json')
                self.assertEqual(json.loads(index.read_text())['status'], 'completed')
                comparison, = report.rglob('comparison-results.json')
                self.assertEqual([r['status'] for r in json.loads(comparison.read_text())['comparisons']], [expected] * 4)
                for name in ('waveform-figure', 'spectrum-figure', 'residual-figure'):
                    figure, = report.rglob(f'{name}/reference.svg')
                    self.assertEqual(ET.parse(figure).getroot().tag, '{http://www.w3.org/2000/svg}svg')
                provenance, = report.rglob('processing-provenance.json')
                retained = json.loads(provenance.read_text())
                self.assertEqual(retained['parameters'], case['parameters'])
                self.assertEqual(retained['application_execution'], records[0]['application_execution'])
                self.assertEqual(retained['application_execution']['argv'], application['argv'])
                self.assertEqual(retained['application_execution']['parameters'], application['parameters'])
                residual, = report.rglob('spectrum-check/reference.json')
                self.assertEqual(json.loads(residual.read_text())['verdict'], expected)
                histogram, = (p for p in report.rglob('histogram/reference.csv') if 'derived-and-generated' in p.parts)
                with histogram.open(newline='') as stream:
                    counts = [float(row['count']) for row in csv.DictReader(stream)]
                self.assertEqual(counts, [2, 0, 4, 2] if not fault else [2, 0, 5, 1])
                self.assertEqual(benchmark.read_bytes(), original)
                for command in ([ROOT / 'bin/vigilia-validate-junit', report / 'junit.xml'],
                                [ROOT / 'bin/vigilia-validate-run-metadata', report / 'run.json'],
                                [ROOT / 'bin/vigilia-validate-processing', report, '--require-snapshots']):
                    validation = run(command)
                    self.assertEqual(validation.returncode, 0, validation.stdout + validation.stderr)
                publication = example / ('publication-' + label)
                p = run([ROOT / 'bin/vigilia-publish-processing', '--reference-base', example / 'vigilia',
                         '--report', report, '--selection', selection, '--output-directory', publication,
                         '--require-snapshots', *(['--interactive', '--presentation', example / 'presentation.json'] if fault else [])])
                self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
                page = (publication / 'index.html').read_text()
                self.assertIn('application.amplitude', page)
                if fault:
                    self.assertEqual(page.count('data-vigilia-presentation='), 2)
                    self.assertEqual(json.loads((publication / 'presentation-profile.json').read_text()),
                                     json.loads((example / 'presentation.json').read_text()))
                    self.assertIn('data-vigilia-csv', page)
                    self.assertIn("script-src 'sha256-", page)
                else:
                    self.assertNotIn('<script>', page)
                self.assertEqual(page.count('src="data:image/svg+xml;base64,'), 5)
                self.assertIn('Native assertion outcome: ' + expected, page)
                for name in ('waveform-check', 'spectrum-check', 'statistics-check', 'histogram-check'):
                    self.assertIn(name + ' · ' + expected, page)
                self.assertIn('<th>frequency_hz</th>', page)
                self.assertIn('No recorded artifact on this side', page)
                self.assertEqual(benchmark.read_bytes(), original)

    def test_template_selftest(self):
        p = run([ROOT / 'bin/vigilia', 'template-selftest'])
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn('all checks passed', p.stdout)


if __name__ == '__main__':
    unittest.main(verbosity=2)
