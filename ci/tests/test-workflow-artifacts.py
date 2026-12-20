#!/usr/bin/env python3
"""Offline test of the configured workflow command adapter."""
from pathlib import Path
import subprocess
import unittest

SCRIPT = Path(__file__).resolve().parents[2] / 'configured-workflows/automation-commands-ci.py'


class WorkflowAdapterTests(unittest.TestCase):
    def setUp(self):
        self.commands = []
        self.options = []
        def schedule(commands, options=None):
            self.commands.append(commands)
            self.options.append(options)
        namespace = {'execute_command_array': schedule}
        exec(compile(SCRIPT.read_text(), str(SCRIPT), 'exec'), namespace)
        self.ns = namespace

    def test_ci_probe_propagates_child_failure_without_perl_traceback(self):
        self.ns['ci_status'](['--revision', 'a' * 40])
        self.assertEqual(self.options, [{'propagate_exit_code': 1}])

    def test_ci_run_uses_shared_bootstrap_and_does_not_authorize_full(self):
        self.ns['ci_run'](['smoke', '--test-only', '--continue-independent'])
        self.assertEqual(self.commands.pop(), ['env VIGILIA_TEST_PROFILE=smoke bash '
                         '"$(git rev-parse --show-toplevel)/ci/test.sh" --test-only --continue-independent'])
        self.assertEqual(self.options.pop(), {'propagate_exit_code': 1})
        self.ns['ci_run'](['--focused', '--test-only'])
        self.assertEqual(self.commands.pop(), ['bash "$(git rev-parse --show-toplevel)/ci/test.sh" '
                                               '--focused --test-only'])
        self.ns['ci_run'](['full', '--test-only'])
        command = self.commands.pop()[0]
        self.assertIn('VIGILIA_TEST_PROFILE=full', command)
        self.assertNotIn('VIGILIA_ALLOW_FULL', command)
        with self.assertRaises(ValueError):
            self.ns['ci_run'](['invalid'])

    def test_ci_plan_is_inspection_only_and_preserves_arguments(self):
        self.ns['ci_plan'](['--focused', '--report-directory', '/report path; $(touch unwanted)'])
        self.assertEqual(self.commands.pop(), ['python3 "$(git rev-parse --show-toplevel)/'
                         "configured-workflows/ci_stage_plan.py\" --focused --report-directory '/report path; $(touch unwanted)'"])
        self.assertEqual(self.options.pop(), {'propagate_exit_code': 1})
        self.ns['_completor_generic_expander'] = lambda obj: obj
        for name in ('run', 'plan'):
            result = self.ns['ci_' + name + '_completor']('ci ' + name, [], {})
            self.assertEqual(result['operation_path'], ['ci', name])
            self.assertIn('--test-only', result['option_descriptions'])
            self.assertIn('ci ' + name, self.ns['ci_' + name + '_help']('ci ' + name, []))

    def test_schedules_without_invoking_api(self):
        self.ns['ci_artifacts_download'](['latest-successful', '--provider', 'github'])
        self.assertEqual(len(self.commands), 1)
        self.assertIn('download --mode latest-successful --provider github', self.commands[0][0])

    def test_revision_quoting(self):
        self.ns['ci_artifacts_download'](['a12a68e57552'])
        self.assertIn('--mode revision --revision a12a68e57552', self.commands[0][0])

    def test_no_shell_injection(self):
        self.ns['ci_artifacts_list'](['--branch', 'master; echo UNSAFE'])
        self.assertIn("'master; echo UNSAFE'", self.commands[0][0])

    def test_completion_uses_registered_operation_path(self):
        self.ns['_completor_generic_expander'] = lambda obj: obj
        actual = self.ns['ci_artifacts_download_completor']('ci artifacts_download', [], {})
        self.assertEqual(actual['operation_path'], ['ci', 'artifacts_download'])

    def test_unknown_selector_rejected(self):
        with self.assertRaises(ValueError):
            self.ns['ci_artifacts_download'](['random-selector'])

    def test_other_commands(self):
        for command in ['list', 'inventory', 'verify', 'report']:
            self.ns['ci_artifacts_' + command]([])
        self.assertEqual(len(self.commands), 4)

    def test_latest_wait_positional_selector(self):
        self.ns['ci_artifacts_download'](['latest-wait', '--profile', 'docker',
                                          '--wait-timeout', '900'])
        self.assertIn('download --mode latest-wait --profile docker --wait-timeout 900',
                      self.commands[0][0])

    def test_latest_wait_with_docker_positional_selector(self):
        self.ns['ci_artifacts_download'](['docker', '--mode', 'latest-wait',
                                          '--poll-interval', '5'])
        self.assertIn('download --profile docker --mode latest-wait --poll-interval 5',
                      self.commands[0][0])

    def test_download_full_profile(self):
        self.ns['ci_artifacts_download'](['full', '--mode', 'latest-wait',
                                          '--wait-timeout', '5400'])
        self.assertIn('download --profile full --mode latest-wait --wait-timeout 5400',
                      self.commands[0][0])

    def test_download_docker_pilot(self):
        self.ns['ci_artifacts_download'](['docker', '--provider', 'github',
                                          '--mode', 'latest'])
        self.assertIn('download --profile docker --provider github --mode latest',
                      self.commands[0][0])

    def test_download_explicit_job_id(self):
        self.ns['ci_artifacts_download'](['--provider', 'gitlab', '--run-id',
                                          '12345', '--id', '56789'])
        self.assertIn('download --provider gitlab --run-id 12345 --id 56789',
                      self.commands[0][0])

    def test_download_all(self):
        self.ns['ci_artifacts_download'](['all', '--provider', 'gitlab'])
        self.assertIn('download --all --provider gitlab', self.commands[0][0])

    def test_knowledge_base_direct_and_isolated_execution(self):
        self.ns['test_run'](['--module', '20_vigilia/30_docker.t',
                             '--module', '40_workflow-automator/27_schedule/summary.yml'])
        command = self.commands.pop()[0]
        self.assertIn('bin/vigilia --module 20_vigilia/30_docker.t --module', command)
        self.ns['test_run'](['--isolate-modules', '--module', '20_vigilia/30_docker.t'])
        self.assertIn('./ci/docker-suite.sh --module 20_vigilia/30_docker.t',
                      self.commands.pop()[0])

    def test_knowledge_base_prevents_accidental_full_execution(self):
        for operation in ('run', 'inspect'):
            with self.assertRaises(ValueError):
                self.ns['test_' + operation]([])
        with self.assertRaises(ValueError):
            self.ns['test_run'](['--isolate-modules', '--all'])
        with self.assertRaises(ValueError):
            self.ns['test_run'](['--module', 'a.t; touch /tmp/unsafe', '--other'])
        self.ns['test_run'](['--all'])
        self.assertIn('bin/vigilia', self.commands.pop()[0])

    def test_knowledge_base_inspection_and_completion(self):
        self.ns['test_modules']([])
        self.assertIn('--show-modules', self.commands.pop()[0])
        self.ns['test_inspect'](['--module', '20_vigilia/30_docker.t'])
        self.assertIn('--show-command-descriptions --module', self.commands.pop()[0])
        self.ns['_completor_generic_expander'] = lambda obj: obj
        comp = self.ns['test_run_completor']('test run', [], {})
        self.assertEqual(comp['operation_path'], ['test', 'run'])
        self.assertIn('--isolate-modules', comp['positional_arguments'][0]['completions'])
        self.assertIn('--module', self.ns['test_inspect_help']('test inspect', []))
        # Completion is a consumer of the native inventory, not a second scanner.
        from pathlib import Path
        import subprocess
        root = Path(__file__).resolve().parents[2]
        expected = subprocess.check_output([str(root / 'bin/vigilia-modules')],
                                           cwd=root, text=True).splitlines()
        self.assertTrue(expected)
        self.assertEqual(self.ns['_test_module_candidates'](),
                         {path: 'Vigilia module' for path in expected})

    def test_ci_status_wait_runs_and_help(self):
        for name, operation in [('runs', 'list'), ('status', 'status'), ('wait', 'wait')]:
            self.ns['ci_' + name](['--revision', 'a' * 40])
            self.assertIn(' ' + operation + ' --revision', self.commands.pop()[0])
            self.ns['_completor_generic_expander'] = lambda obj: obj
            result = self.ns['ci_' + name + '_completor']('ci ' + name, [], {})
            self.assertEqual(result['operation_path'], ['ci', name])
            self.assertIn('ci ' + name, self.ns['ci_' + name + '_help']('ci ' + name, []))

    def test_native_report_operations_and_completion(self):
        for name in ('results', 'failures', 'compare', 'timings', 'logs', 'failure_logs', 'diagnose'):
            self.ns['ci_' + name](['--provider', 'github'])
            command = self.commands.pop()[0]
            self.assertIn('report-analysis.py', command)
            self.assertIn(' ' + name + ' --provider github', command)
            self.ns['ci_' + name](['--manifest', 'ci-artifacts/abc/manifest.json'])
            self.assertIn(' --manifest ci-artifacts/abc/manifest.json', self.commands.pop()[0])
            self.ns['_completor_generic_expander'] = lambda obj: obj
            result = self.ns['ci_' + name + '_completor']('ci ' + name, [], {})
            self.assertEqual(result['operation_path'], ['ci', name])
            self.assertIn('--manifest', result['positional_arguments'][0]['completions'])
            self.assertIn('ci ' + name, self.ns['ci_' + name + '_help']('ci ' + name, []))

    def test_archived_log_operation_quotes_selectors(self):
        self.ns['ci_logs'](['github', 'make-check', '--contains', 'error; echo UNSAFE'])
        self.assertIn("logs github make-check --contains 'error; echo UNSAFE'", self.commands[0][0])
        self.assertEqual(self.options, [{'propagate_exit_code': 1}])

    def test_diagnostic_presentation_options(self):
        self.ns['_completor_generic_expander'] = lambda obj: obj
        for name in ('logs', 'failure_logs', 'diagnose'):
            complete = self.ns['ci_' + name + '_completor']
            options = complete('ci ' + name, ['ci', name, '--'],
                               {'string_before_point': 'automation-workflow ci ' + name + ' -- '})
            self.assertTrue({'--format', '--output', '--summary'} <= set(options['option_descriptions']))
            values = complete('ci ' + name, ['ci', name, '--', '--format'],
                              {'string_before_point': 'automation-workflow ci ' + name + ' -- --format '})
            self.assertEqual(set(values['option_descriptions']), {'json', 'text'})
            self.ns['ci_' + name](['--output', '/tmp/diagnosis file.json'])
            self.assertIn("--output '/tmp/diagnosis file.json'", self.commands.pop()[0])

    def test_native_report_export_options(self):
        self.ns['_completor_generic_expander'] = lambda obj: obj
        for name in ('results', 'failures', 'compare', 'timings'):
            with self.subTest(operation=name):
                complete = self.ns['ci_' + name + '_completor']
                options = complete('ci ' + name, ['ci', name, '--'],
                                   {'string_before_point': 'automation-workflow ci ' + name + ' -- '})
                self.assertIn('--output', options['option_descriptions'])
                self.assertNotIn('--summary', options['option_descriptions'])
                self.assertNotIn('--format', options['option_descriptions'])
                self.assertIn('--output FILE', self.ns['ci_' + name + '_help']('ci ' + name, []))
                self.ns['ci_' + name](['--output', '/tmp/report file.json'])
                self.assertIn(name + " --output '/tmp/report file.json'", self.commands.pop()[0])
                self.assertEqual(self.options.pop(), {'propagate_exit_code': 1})

    def test_ci_completion_after_separator_and_values(self):
        self.ns['_completor_generic_expander'] = lambda obj: obj
        complete = self.ns['ci_status_completor']
        options = complete('ci status', ['ci', 'status', '--'],
                           {'string_before_point': 'automation-workflow ci status -- '})
        self.assertIn('--provider', options['option_descriptions'])
        self.assertIn('--branch', options['option_descriptions'])
        self.assertNotIn('--wait-timeout', options['option_descriptions'])
        providers = complete('ci status', ['ci', 'status', '--', '--provider'],
                             {'string_before_point': 'automation-workflow ci status -- --provider '})
        self.assertEqual(set(providers['option_descriptions']), {'github', 'gitlab'})
        downloads = self.ns['ci_artifacts_download_completor'](
            'ci artifacts_download', ['ci', 'artifacts_download', 'full', '--', '--mode'],
            {'string_before_point': 'automation-workflow ci artifacts_download full -- --mode '})
        self.assertIn('latest', downloads['option_descriptions'])
        self.assertIn('latest-wait', downloads['option_descriptions'])

    def test_evidence_key_generation_requires_directory_and_schedules_only(self):
        with self.assertRaises(ValueError):
            self.ns['ci_evidence_keys_generate']([])
        self.ns['ci_evidence_keys_generate'](['--directory', '/tmp/secure keys'])
        self.assertIn('ci/evidence-keys.py', self.commands[-1][0])
        self.assertIn("--directory '/tmp/secure keys'", self.commands[-1][0])
        self.assertEqual(self.options[-1], {'propagate_exit_code': 1})

    def test_evidence_workflows_quote_arguments_and_support_completion(self):
        invocations = {
            'evidence_report_seal': 'evidence.py" seal',
            'evidence_report_sign': 'evidence.py" sign',
            'evidence_report_verify': 'evidence.py" verify',
            'evidence_artifact_seal': 'ci-artifact-evidence.py" seal',
            'evidence_artifact_sign': 'ci-artifact-evidence.py" sign',
            'evidence_artifact_verify': 'ci-artifact-evidence.py" verify',
            'evidence_artifact_verify_zip': 'ci-artifact-evidence.py" verify-zip',
        }
        for name, expected in invocations.items():
            self.ns['ci_' + name](['/tmp/report; touch /tmp/UNSAFE'])
            self.assertIn(expected, self.commands[-1][0])
            self.assertIn("'/tmp/report; touch /tmp/UNSAFE'", self.commands[-1][0])
            self.assertEqual(self.options[-1], {'propagate_exit_code': 1})
        self.ns['_completor_generic_expander'] = lambda result: result
        completion = self.ns['ci_evidence_keys_generate_completor'](
            'ci evidence_keys_generate', [], {})
        self.assertEqual(completion['operation_path'], ['ci', 'evidence_keys_generate'])
        self.assertIn('--directory', completion['option_descriptions'])
        self.assertIn('ci evidence_keys_generate',
                      self.ns['ci_evidence_keys_generate_help']('ci evidence_keys_generate', []))

    def test_three_assurance_workflows_are_scheduled_and_discoverable(self):
        operations = ('prepare', 'sign', 'approve')
        self.ns['_completor_generic_expander'] = lambda result: result
        for name in operations:
            self.ns['ci_assurance_' + name](['/tmp/report; echo INJECTION',
                                             '--scope', 'approve; rm -rf /tmp/nope'])
            self.assertIn('assurance-workflow.py', self.commands[-1][0])
            self.assertIn(' ' + name + ' ', self.commands[-1][0])
            self.assertIn("'/tmp/report; echo INJECTION'", self.commands[-1][0])
            self.assertIn("'approve; rm -rf /tmp/nope'", self.commands[-1][0])
            self.assertEqual(self.options[-1], {'propagate_exit_code': 1})
            completion = self.ns['ci_assurance_' + name + '_completor'](
                'ci assurance_' + name, [], {})
            self.assertEqual(completion['operation_path'], ['ci', 'assurance_' + name])
            self.assertIn('ci assurance_' + name,
                          self.ns['ci_assurance_' + name + '_help'](
                              'ci assurance_' + name, []))
        self.assertIn('--confirm-approval', self.ns['ci_assurance_approve_completor'](
            'ci assurance_approve', [], {})['option_descriptions'])
        with self.assertRaises(ValueError):
            self.ns['ci_assurance_prepare']([])

    def test_inventory_path_completion(self):
        self.ns['_completor_generic_expander'] = lambda obj: obj
        result = self.ns['ci_artifacts_inventory_completor']('ci artifacts_inventory', [], {})
        self.assertEqual(result['operation_path'], ['ci', 'artifacts_inventory'])


class WorkflowConfigurationTests(unittest.TestCase):
    """The shipped configuration must work with CI's YAML::PP dependency."""

    def perl(self, code):
        # Reject the legacy module even on developer machines where it is
        # installed, rather than relying on a particular runner image.
        guard = r"""
BEGIN {
    die "YAML.pm was already loaded" if exists $INC{'YAML.pm'};
    unshift @INC, sub {
        die "legacy YAML.pm is unavailable in this fixture\n"
            if $_[1] eq 'YAML.pm';
        return;
    };
}
"""
        result = subprocess.run(['perl', '-e', guard + code],
                                cwd=SCRIPT.parent, capture_output=True,
                                text=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

    def test_configuration_loads_ci_target_without_legacy_yaml(self):
        self.perl(r"""
local $0 = '/fixture/automation-workflow';
my $configuration = do './automation-configuration';
die $@ if $@;
die "configuration did not return a hash" unless ref($configuration) eq 'HASH';
die "missing ci target" unless exists $configuration->{targets}->{ci};
die "missing CI command adapter" unless grep { $_ eq 'automation-commands-ci.py' }
    @{$configuration->{workflow_filenames}};
""")

    def test_perl_commands_and_container_completion_without_legacy_yaml(self):
        self.perl(r"""
local $main::global_field_project_configuration = {sources_configuration_directory => '.'};
my $loaded = do './automation-commands';
die $@ if $@;
die "command file failed to load" unless $loaded;
# Supply deterministic data instead of starting Vigilia or Docker.
no warnings 'redefine';
local *Command::_test_read_known_containers = sub {
    return "selected:\n  fixture:\n    name_container: fixture-container\n";
};
my $completions = Command::test_enter_completions();
die "missing completion" unless exists $completions->{'fixture-container'};
""")


if __name__ == '__main__':
    unittest.main(verbosity=2)
