#!/usr/bin/env python3
"""Offline regressions for serial, independently evidenced Docker CI modules.

A fake repository, test entry point, and docker CLI avoid requiring a daemon,
Perl dependencies or GitHub/GitLab access on the developer's workstation.
"""
from pathlib import Path
import os
import shutil
import subprocess
import tempfile
import unittest

import yaml

SOURCE = Path(__file__).resolve().parents[1] / 'docker-suite.sh'
ROOT = SOURCE.parents[1]
INVENTORY = ROOT / 'bin/vigilia-modules'
MODULES = ('20_vigilia/30_docker.t',
           '20_vigilia/12_error_checking/summary.yml')
FAKE_TEST = '''#!/usr/bin/env bash
set -euo pipefail
printf '%s|%s|%s|%s\\n' "$VIGILIA_EXACT_MODULE" "$*" \
    "$CI_RESULTS_DIR" "${VIGILIA_TEST_PROFILE:-<unset>}" >> "$FAKE_TEST_LOG"
printf 'test:%s\\n' "$VIGILIA_EXACT_MODULE" >> "$FAKE_EVENT_LOG"
if [[ -n ${VIGILIA_REGEX_SELECTOR+x} ]]; then
    echo 'Unexpected inherited regex' >&2
    exit 9
fi
printf 'module console: %s\\n' "$VIGILIA_EXACT_MODULE"
mkdir -p "$CI_RESULTS_DIR/run.fixture/report"
printf 'tested\\n' > "$CI_RESULTS_DIR/run.fixture/report/report.yml"
if [[ -n "${FAKE_FAIL_SELECTOR:-}" && "$VIGILIA_EXACT_MODULE" == *"$FAKE_FAIL_SELECTOR"* ]]; then
    exit 7
fi
'''
FAKE_DOCKER = '''#!/usr/bin/env bash
set -euo pipefail
printf '%s\\n' "$*" >> "$FAKE_DOCKER_LOG"
printf 'docker:%s\\n' "$*" >> "$FAKE_EVENT_LOG"
if [[ "${1:-}" == info && "${FAKE_DOCKER_UNAVAILABLE:-0}" == 1 ]]; then
    exit 3
fi
'''


class ModuleInventoryTests(unittest.TestCase):
    """The real bootstrap selector runs with core Perl, without Vigilia startup."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix='vigilia-inventory-')
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / 'specifications with spaces'
        self.root.mkdir()
        for name in (*MODULES, 'other/summary.yml', 'a.module.yml',
                     'a..b.t', 'not-a-module.yml', 'space name.t'):
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            # Discovery must not execute Perl module bodies or parse YAML.
            path.write_text('die "not to be executed";\n')
        (self.root / 'directory.t').mkdir()
        (self.root / 'broken.t').symlink_to('absent.t')
        (self.root / 'alias').symlink_to('other', target_is_directory=True)

    def invoke(self, *args, root=None):
        return subprocess.run([str(INVENTORY), '--root', str(root or self.root), *args],
                              capture_output=True, text=True, timeout=10)

    def test_inventory_is_sorted_exact_selectable_and_nonexecuting(self):
        proc = self.invoke()
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout.splitlines(), sorted((*MODULES, 'other/summary.yml',
                                                          'a.module.yml', 'a..b.t')))
        # Trailing slashes and an explicit relative root are valid.
        proc = self.invoke(root=str(self.root) + '/')
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout.splitlines(), sorted((*MODULES, 'other/summary.yml',
                                                          'a.module.yml', 'a..b.t')))

    def test_exact_selection_preserves_request_order(self):
        proc = self.invoke('--module', MODULES[0], '--module', 'a.module.yml',
                           '--module', MODULES[1])
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout.splitlines(), [MODULES[0], 'a.module.yml', MODULES[1]])

    def test_invalid_or_partial_selection_emits_nothing(self):
        for bad in ('', '../a.t', '/a.t', './a.t', 'other/../a.t',
                    'other//summary.yml', 'other/./summary.yml', 'other/(a).t',
                    'a.t; touch bad', 'space name.t', 'absent.t', 'directory.t',
                    'broken.t', 'alias/summary.yml', MODULES[0]):
            with self.subTest(bad=bad):
                proc = self.invoke('--module=' + MODULES[0], '--module=' + bad)
                self.assertEqual(proc.returncode, 2, proc.stderr)
                self.assertEqual(proc.stdout, '')
                self.assertTrue(proc.stderr)

    def test_missing_root_is_not_an_empty_success(self):
        proc = self.invoke(root=self.root / 'missing')
        self.assertEqual(proc.returncode, 2)
        self.assertFalse(proc.stdout)

    def test_repository_inventory_matches_discovered_files(self):
        # Independent filesystem enumeration checks the checked-in library;
        # neither CI nor completion maintains a curated list of modules.
        base = ROOT / 'vigilia/specifications'
        paths = sorted(p.relative_to(base).as_posix() for p in base.rglob('*')
                       if p.is_file() and (p.name.endswith(('.t', '.module.yml'))
                                           or p.name == 'summary.yml'))
        proc = self.invoke(root=base)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout.splitlines(), paths)


class DockerSuiteTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='vigilia-docker-suite-')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / 'ci').mkdir()
        (self.root / 'bin').mkdir()
        shutil.copyfile(SOURCE, self.root / 'ci/docker-suite.sh')
        shutil.copy2(INVENTORY, self.root / 'bin/vigilia-modules')
        library = self.root / 'perl/Neurospaces/Tester'
        library.mkdir(parents=True)
        shutil.copy2(ROOT / 'perl/Neurospaces/Tester/ModuleSelection.pm', library)
        runtime = self.root / 'bin/workflow-files'
        runtime.mkdir()
        shutil.copy2(ROOT / 'bin/workflow-files/local-stage-execution.bash', runtime)
        self.test_file = self.root / 'ci/test.sh'
        self.test_file.write_text(FAKE_TEST)
        self.test_file.chmod(0o755)
        self.docker_file = self.root / 'bin/docker'
        self.docker_file.write_text(FAKE_DOCKER)
        self.docker_file.chmod(0o755)
        self.modules_file = self.root / 'ci/docker-suite.modules'
        self.modules_file.write_text('\n'.join(MODULES) + '\n')
        for module in MODULES:
            path = self.root / 'vigilia/specifications' / module
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text('dummy specification\n')
        self.results = self.root / 'results'
        self.env = os.environ.copy()
        self.env.update({
            'PATH': f'{self.root / "bin"}:{self.env["PATH"]}',
            'CI_RESULTS_DIR': str(self.results),
            'FAKE_TEST_LOG': str(self.root / 'test.log'),
            'FAKE_DOCKER_LOG': str(self.root / 'docker.log'),
            'FAKE_EVENT_LOG': str(self.root / 'events.log'),
            'VIGILIA_REGEX_SELECTOR': 'inherited.*',
            'VIGILIA_TEST_PROFILE': 'regression',  # ensure no inherited tags
        })
        for key in ('VIGILIA_DOCKER_MODULES_FILE', 'VIGILIA_DOCKER_MODULES', 'FAKE_FAIL_SELECTOR',
                    'FAKE_DOCKER_UNAVAILABLE'):
            self.env.pop(key, None)

    def suite_run(self):
        runs = list((self.results / 'docker-suite').glob('run.*'))
        self.assertEqual(len(runs), 1)
        return runs[0]

    def invoke(self, *args, **env_changes):
        return subprocess.run(['bash', 'ci/docker-suite.sh', *args],
                              cwd=self.root, env=dict(self.env, **env_changes),
                              capture_output=True, text=True, timeout=20)

    def test_two_modules_run_independently_and_build_once(self):
        proc = self.invoke()
        self.assertEqual(proc.returncode, 0, proc.stderr)
        lines = (self.root / 'test.log').read_text().splitlines()
        self.assertEqual(len(lines), 2)
        self.assertIn('20_vigilia/30_docker.t|--focused|', lines[0])
        self.assertIn('20_vigilia/12_error_checking/summary.yml|--focused --test-only|', lines[1])
        self.assertTrue(all(line.endswith('|<unset>') for line in lines))
        summary = (self.suite_run() / 'summary.tsv').read_text()
        self.assertEqual(summary.count('\tPASS\t0\t'), 2)
        subdirs = sorted(x for x in self.suite_run().iterdir()
                         if x.is_dir())
        self.assertEqual(len(subdirs), 2)
        for index, directory in enumerate(subdirs, 1):
            self.assertTrue((directory / 'console.log').exists())
            self.assertEqual((directory / 'console.log').read_bytes(),
                             (self.suite_run() / f'module-{index}.log').read_bytes())
            self.assertEqual((self.suite_run() / f'module-{index}.exit-code.txt').read_text(), '0\n')
            self.assertEqual((directory / 'selector.txt').read_text(), MODULES[index-1] + '\n')
            self.assertTrue((directory / 'docker-containers.log').exists())
            self.assertTrue((directory / 'run.fixture/report/report.yml').exists())

    def test_failure_does_not_skip_later_module(self):
        proc = self.invoke(FAKE_FAIL_SELECTOR='30_docker')
        self.assertEqual(proc.returncode, 1)
        lines = (self.root / 'test.log').read_text().splitlines()
        self.assertEqual(len(lines), 2)
        summary = (self.suite_run() / 'summary.tsv').read_text()
        self.assertIn('\tFAIL\t7\t', summary)
        self.assertIn('\tPASS\t0\t', summary)
        self.assertEqual((self.suite_run() / 'module-1.exit-code.txt').read_text(), '7\n')
        self.assertEqual((self.suite_run() / 'module-2.exit-code.txt').read_text(), '0\n')
        events = (self.root / 'events.log').read_text().splitlines()
        self.assertEqual(events, ['docker:info',
                         'docker:container rm -f vigilia_test_container', 'test:' + MODULES[0],
                         'docker:ps -a', 'docker:network ls', 'docker:image ls',
                         'docker:logs vigilia_test_container',
                         'docker:container rm -f vigilia_test_container', 'test:' + MODULES[1],
                         'docker:ps -a', 'docker:network ls', 'docker:image ls',
                         'docker:logs vigilia_test_container'])

    def test_test_only_option_disables_build_for_every_module(self):
        proc = self.invoke('--test-only')
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertTrue(all('--test-only|' in line for line in
                            (self.root / 'test.log').read_text().splitlines()))

    def test_empty_list_rejected_before_test_execution(self):
        self.modules_file.write_text('  # nothing\n\n')
        proc = self.invoke()
        self.assertEqual(proc.returncode, 2)
        self.assertIn('at least one explicitly selected module', proc.stderr)
        self.assertFalse((self.root / 'test.log').exists())

    def test_invalid_and_missing_modules_are_rejected_up_front(self):
        for invalid in ('../other.t', '20_vigilia/(foo).t',
                        '20_vigilia/nonexistent.t', MODULES[0] + ' ',
                        MODULES[0] + '\n' + MODULES[0]):
            with self.subTest(invalid=invalid):
                self.modules_file.write_text(invalid + '\n')
                proc = self.invoke()
                self.assertEqual(proc.returncode, 2)
                self.assertFalse((self.root / 'test.log').exists())

    def test_command_line_modules_and_environment_selection(self):
        proc = self.invoke('--module', MODULES[1], '--module', MODULES[0])
        self.assertEqual(proc.returncode, 0, proc.stderr)
        lines = (self.root / 'test.log').read_text().splitlines()
        self.assertEqual(len(lines), 2)
        self.assertIn('12_error_checking', lines[0])
        self.assertIn('30_docker', lines[1])
        (self.root / 'test.log').unlink()
        proc = self.invoke(VIGILIA_DOCKER_MODULES=','.join(MODULES))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(len((self.root / 'test.log').read_text().splitlines()), 2)

    def test_selection_source_conflicts_and_untrusted_input_rejected(self):
        bad = ('../other.t', '20_vigilia/(foo).t',
               '20_vigilia/a.t;touch /tmp/bad', '20_vigilia/not-found.t')
        for module in bad:
            with self.subTest(module=module):
                proc = self.invoke(VIGILIA_DOCKER_MODULES=module)
                self.assertEqual(proc.returncode, 2, proc.stdout)
                self.assertFalse((self.root / 'test.log').exists())
        proc = self.invoke('--module', MODULES[0],
                           VIGILIA_DOCKER_MODULES=MODULES[1])
        self.assertEqual(proc.returncode, 2)
        self.assertIn('only one', proc.stderr)
        self.assertFalse((self.root / 'test.log').exists())

    def test_invalid_second_module_prevents_all_side_effects(self):
        proc = self.invoke('--module', MODULES[0], '--module', 'missing.t')
        self.assertEqual(proc.returncode, 2, proc.stderr)
        self.assertFalse(self.results.exists())
        self.assertFalse((self.root / 'docker.log').exists())
        self.assertFalse((self.root / 'test.log').exists())

    def test_empty_comma_fields_are_rejected(self):
        for selection in (',' + MODULES[0], MODULES[0] + ',', MODULES[0] + ',,' + MODULES[1]):
            with self.subTest(selection=selection):
                proc = self.invoke(VIGILIA_DOCKER_MODULES=selection)
                self.assertEqual(proc.returncode, 2, proc.stderr)
                self.assertFalse(self.results.exists())

    def test_lifecycle_recording_failure_stops_dispatch(self):
        # Fail log publication after the real runtime has opened its stage log.
        link = self.root / 'bin/ln'
        link.write_text('#!/bin/sh\nexit 1\n')
        link.chmod(0o755)
        proc = self.invoke()
        self.assertEqual(proc.returncode, 2, proc.stderr)
        self.assertIn('lifecycle incomplete', proc.stderr)
        self.assertFalse((self.root / 'test.log').exists())
        suite = self.suite_run()
        self.assertTrue((suite / 'module-1.log').exists())
        self.assertFalse((suite / 'module-1.exit-code.txt').exists())
        self.assertFalse((suite / 'module-2.log').exists())
        self.assertEqual((suite / 'summary.tsv').read_text().splitlines(),
                         ['module\tstatus\texit_code\tevidence'])

    def test_outer_seal_retains_runtime_and_per_module_console(self):
        proc = self.invoke()
        self.assertEqual(proc.returncode, 0, proc.stderr)
        evidence = ROOT / 'ci/ci-artifact-evidence.py'
        for action in ('seal', 'verify'):
            proc = subprocess.run(['python3', str(evidence), action, str(self.results)],
                                  cwd=ROOT, capture_output=True, text=True, timeout=20)
            self.assertEqual(proc.returncode, 0, proc.stderr)
        import json
        inventory = json.loads((self.results / 'ci-evidence-manifest.json').read_text())
        entries = {item['path']: item['sha256'] for item in inventory['files']}
        suite = self.suite_run().relative_to(self.results).as_posix()
        console = f'{suite}/01-{MODULES[0].replace("/", "_")}/console.log'
        self.assertEqual(entries[f'{suite}/module-1.log'], entries[console])
        self.assertIn(f'{suite}/module-1.exit-code.txt', entries)
        (self.suite_run() / 'module-1.log').write_text('tampered\n')
        proc = subprocess.run(['python3', str(evidence), 'verify', str(self.results)],
                              cwd=ROOT, capture_output=True, text=True, timeout=20)
        self.assertNotEqual(proc.returncode, 0)

    def test_committed_docker_list_is_empty_and_full_only_on_trusted_push(self):
        root = SOURCE.parents[1]
        module_list = (root / 'ci/docker-suite.modules').read_text().splitlines()
        self.assertTrue(all(not x.strip() or x.lstrip().startswith('#')
                            for x in module_list))
        github = yaml.safe_load((root / '.github/workflows/regression-tests.yml').read_text())
        jobs = github['jobs']
        self.assertIn("github.event_name == 'pull_request'", jobs['regression-tests']['if'])
        self.assertEqual(jobs['regression-tests']['strategy']['matrix']['profile'], ['regression'])
        self.assertIn("github.event_name == 'workflow_dispatch'", jobs['docker-pilot']['if'])
        self.assertIn("inputs.docker_modules != ''", jobs['docker-pilot']['if'])
        self.assertIn("github.event_name == 'push'", jobs['full-tests']['if'])
        self.assertEqual(jobs['docker-pilot']['env']['VIGILIA_DOCKER_MODULES'],
                         '${{ inputs.docker_modules }}')
        gitlab = yaml.safe_load((root / '.gitlab-ci.yml').read_text())
        self.assertEqual(gitlab['vigilia-full']['extends'], 'vigilia-docker-pilot')
        self.assertIn('CI_PIPELINE_SOURCE == "push"',
                      gitlab['vigilia-full']['rules'][0]['if'])
        self.assertEqual(gitlab['vigilia-docker-pilot']['rules'][0]['when'], 'manual')
        self.assertEqual(gitlab['vigilia-regression']['rules'][0]['when'], 'manual')
        cfg = yaml.safe_load((root / 'configured-workflows/automation-configuration-data/ci_artifacts.yml').read_text())
        self.assertEqual(cfg['ci_artifacts']['profiles'], ['full'])

    def test_override_file_is_used(self):
        custom = self.root / 'extra-list'
        custom.write_text('# custom\n' + MODULES[1] + '\n')
        proc = self.invoke(VIGILIA_DOCKER_MODULES_FILE=str(custom))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(len((self.root / 'test.log').read_text().splitlines()), 1)
        self.assertIn('12_error_checking', (self.root / 'test.log').read_text())

    def test_full_jobs_use_unfiltered_vigilia_profile(self):
        """Full CI must not become a second curated list of specifications."""
        root = SOURCE.parents[1]
        github = yaml.safe_load((root / '.github/workflows/regression-tests.yml').read_text())
        full = github['jobs']['full-tests']
        self.assertEqual(full['env']['VIGILIA_TEST_PROFILE'], 'full')
        self.assertEqual(full['env']['VIGILIA_ALLOW_FULL'], '1')
        self.assertNotIn('VIGILIA_REGEX_SELECTOR', full['env'])
        self.assertTrue(any(step.get('run') == './ci/test.sh' for step in full['steps']))

        gitlab = yaml.safe_load((root / '.gitlab-ci.yml').read_text())
        self.assertEqual(gitlab['vigilia-full']['extends'], 'vigilia-docker-pilot')
        self.assertEqual(gitlab['vigilia-full']['variables']['VIGILIA_DOCKER_EXECUTION'], 'full')
        self.assertIn('VIGILIA_TEST_PROFILE=full VIGILIA_ALLOW_FULL=1',
                      gitlab['vigilia-docker-pilot']['script'][0])
        self.assertNotIn('VIGILIA_REGEX_SELECTOR', gitlab['vigilia-full']['variables'])

    def test_docker_unavailable_prevents_any_module_execution(self):
        proc = self.invoke(FAKE_DOCKER_UNAVAILABLE='1')
        self.assertEqual(proc.returncode, 2)
        self.assertIn('Docker daemon is unavailable', proc.stderr)
        self.assertFalse((self.root / 'test.log').exists())


if __name__ == '__main__':
    unittest.main(verbosity=2)
