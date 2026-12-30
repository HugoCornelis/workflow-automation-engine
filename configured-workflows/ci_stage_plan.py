#!/usr/bin/env python3
"""Project-specific CI process knowledge; usable by the bootstrap and workflow.

This module describes a plan and selects stages. It does not execute commands,
write evidence, validate historical records, or grant assurance approval.
"""
import argparse
import json


# The shared CI process definition, including executable argv.
PRELIMINARY = (
    ('cpan-regression', ('bash', 'ci/tests/test-cpan-install-strict.sh')),
    ('execution-metadata-regression', ('python3', 'ci/tests/test-execution-metadata.py')),
    ('artifact-regression', ('python3', 'ci/tests/test-download-artifacts.py')),
    ('workflow-native-colour-regression', ('python3', 'ci/tests/test-workflow-native-colour.py')),
    ('markdown-view-regression', ('python3', 'ci/tests/test-markdown-view.py')),
    ('docker-build-regression', ('python3', 'ci/tests/test-docker-build.py')),
    ('docker-network-regression', ('python3', 'ci/tests/test-docker-network.py')),
    ('docker-suite-regression', ('python3', 'ci/tests/test-docker-suite.py')),
    ('junit-regression', ('python3', 'ci/tests/test-junit-report.py')),
    ('run-metadata-regression', ('python3', 'ci/tests/test-run-metadata.py')),
    ('evidence-integrity-regression', ('python3', 'ci/tests/test-evidence-integrity.py')),
    ('ci-artifact-evidence-regression', ('python3', 'ci/tests/test-ci-artifact-evidence.py')),
    ('evidence-keys-regression', ('python3', 'ci/tests/test-evidence-keys.py')),
    ('requirements-trace-regression', ('python3', 'ci/tests/test-requirements-trace.py')),
    ('assurance-policy-regression', ('python3', 'ci/tests/test-assurance-policy.py')),
    ('assurance-orchestration-regression', ('python3', 'ci/tests/test-assurance-orchestration.py')),
    ('docker-file-content-regression', ('python3', 'ci/tests/test-vigilia-file-content.py')),
)
# Native specifications need a working Vigilia engine and its report recorder.
# IDs remain stable; the executable product assertions live in the separate
# preliminary specification library, not in this process definition.
NATIVE_PRELIMINARY = (
    'artifact-workflow',
    'knowledge-authoring-regression',
    'workflow-export-sh-regression',
    'workflow-python-cache-regression',
    'report-analysis-regression',
)
BUILD = (
    ('sudo-check', ('sudo', '-n', 'true')),
    ('autogen', ('./autogen.sh',)),
    ('configure', ('./configure',)),
    ('build', ('make',)),
    ('install', ('sudo', '-n', 'env', 'CPAN_INSTALL_STRICT_TESTS=1', 'make', 'install')),
)
SELECTION_CHECKS = (
    ('module-selection-regression', ('bash', 'ci/tests/test-exact-module-selection.sh')),
    ('report-counters', ('bash', 'ci/tests/test-report-counters.sh')),
)


def stage_definitions(build, focused, report_dir='', require_satisfied=False):
    """Ordered graph with argv and failure-policy group for each stage."""
    plan = []

    def add(name, argv, group='report', selected=True, reason='selected', passed=(), finished=()):
        deps = ([{'stage': stage, 'condition': 'passed'} for stage in passed] +
                [{'stage': stage, 'condition': 'finished'} for stage in finished])
        plan.append((name, selected, reason, deps if selected else [], group, argv))

    for name, argv in PRELIMINARY:
        add(name, argv, 'preliminary', not focused, 'focused mode' if focused else 'selected')
    gate = () if focused else tuple(name for name, _ in PRELIMINARY)
    for name, argv in BUILD:
        add(name, argv, 'gate', build, 'selected' if build else 'test-only', passed=gate)
        if build:
            gate = (name,)
    for name, argv in SELECTION_CHECKS:
        add(name, argv, 'gate', not focused, 'focused mode' if focused else 'selected', passed=gate)
    if not focused:
        gate = tuple(name for name, _ in SELECTION_CHECKS)
    # Native preliminary checks use the same validated engine as the main
    # run. They are independent of each other, but not of bootstrap gates.
    for name in NATIVE_PRELIMINARY:
        argv = ('bash', 'ci/run-preliminary-specification.sh', name,
                report_dir + '/../preliminary-reports/' + name)
        add(name, argv, 'preliminary', not focused,
            'focused mode' if focused else 'selected', passed=gate)
    if not focused:
        gate = gate + NATIVE_PRELIMINARY
    add('make-check', ('make', 'check'), passed=gate)
    add('validate-report', ('perl', 'ci/validate-report.pl', report_dir + '/report.yml'), finished=('make-check',))
    add('validate-junit', ('python3', 'ci/validate-junit.py', report_dir + '/junit.xml'), finished=('make-check',))
    add('validate-run-metadata', ('python3', 'ci/validate-run-metadata.py', report_dir + '/run.json'), finished=('make-check',))
    for action, prerequisite in (('generate', 'validate-run-metadata'), ('verify', 'requirements-generate')):
        add('requirements-' + action, ('python3', 'ci/requirements-trace.py', action,
            report_dir, '--catalog', 'ci/requirements/catalog.json'), passed=(prerequisite,))
    for action, prerequisite in (('generate', 'requirements-verify'), ('verify', 'assurance-generate')):
        argv = ('python3', 'ci/assurance-policy.py', action, report_dir,
                '--policy', 'ci/requirements/assurance-policy.json', '--catalog', 'ci/requirements/catalog.json')
        if action == 'verify' and require_satisfied:
            argv += ('--require-satisfied',)
        add('assurance-' + action, argv, passed=(prerequisite,))
    # Seal whatever native evidence exists, even after unsuccessful tests
    # or policy validation. This is not a successful assurance decision.
    add('evidence-seal', ('python3', 'ci/evidence.py', 'seal', report_dir), finished=('make-check',))
    add('evidence-verify', ('python3', 'ci/evidence.py', 'verify', report_dir), passed=('evidence-seal',))
    return plan



def failure_stops_dispatch(group, continue_independent):
    """Project quality-gate policy, independent of the execution mechanism."""
    return group == 'gate' or (group == 'preliminary' and not continue_independent)


def select_next(definitions, statuses, continue_independent):
    """Select an eligible stage in document order from a validated live record.

    The recorder independently validates record shape and dependencies. Here
    the plan determines which command to run and whether to continue at all.
    """
    for name, _, _, _, group, _ in definitions:
        if statuses[name] == 'failed' and failure_stops_dispatch(group, continue_independent):
            return ()
    for name, _, _, deps, group, argv in definitions:
        if statuses[name] == 'pending' and all(
            statuses[dep['stage']] in (('passed',) if dep['condition'] == 'passed'
                                      else ('passed', 'failed')) for dep in deps
        ):
            return (group, name, *argv)
    return ()


def describe_plan(build, focused, report_dir, require_satisfied=False, continue_independent=False):
    """A prospective plan, not evidence of observed execution."""
    return {
        'kind': 'ci-stage-plan',
        'build': build,
        'focused': focused,
        'continue_independent': continue_independent,
        'require_satisfied': require_satisfied,
        'stages': [dict(stage=name, selected=selected, selection_reason=reason,
                        dependencies=deps, group=group, argv=list(argv),
                        on_failure=('stop' if failure_stops_dispatch(group, continue_independent)
                                    else 'continue-independent'))
                   for name, selected, reason, deps, group, argv in
                   stage_definitions(build, focused, report_dir, require_satisfied)],
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description='Inspect the CI plan without executing any stages.')
    parser.add_argument('--test-only', action='store_true')
    parser.add_argument('--focused', action='store_true')
    parser.add_argument('--continue-independent', action='store_true')
    parser.add_argument('--require-satisfied', action='store_true')
    parser.add_argument('--report-directory', default='<report-directory>')
    args = parser.parse_args(argv)
    print(json.dumps(describe_plan(not args.test_only, args.focused, args.report_directory,
                                   args.require_satisfied, args.continue_independent), indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
