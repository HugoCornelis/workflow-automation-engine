# CI engine integration audit

This audit follows the native configuration installation change and the component
responsibilities in [CI/CD architecture](ci-cd-architecture.md#component-responsibilities).
It distinguishes duplicated knowledge from intentional orchestration, bootstrap,
and independent verification. It is an incremental migration plan, not a claim
that the engines already implement every mechanism needed by the CI harness.

## Findings and ownership

| Source | Finding | Intended owner / action |
| --- | --- | --- |
| `vigilia/specifications/20_vigilia/60_evidence_workflows.bash`, `61_assurance_orchestration.bash`, `ci/tests/install-automation-configuration.sh`, `ci/tests/test-document-workflows.py` | Previous manual installation inventories duplicated `workflow` configuration installation. The shared fixture now copies disposable sources and delegates installation, including engine selection, to the native builtin. | **Resolved in phases 1–2.** Fixtures own isolation; `workflow builtin configuration_install` owns installed links and the configured command inventory. |
| `ci/test.sh`, `ci/execution_metadata.py` | Previously, Bash enumerated stages, conditionals and command arguments, while the metadata module independently described the ordered stage/dependency graph. Drift could make a run impossible to record or incorrectly characterize its omissions. | **Phase 4:** one live stage definition supplies commands, selection, dependencies and failure-policy groups. The evidence schema and independent validation of historical records remain unchanged. |
| `ci/test.sh` (`run_step`, dispatch loop, `collect`) | Generic scheduling, sequential command execution, exit propagation and logging overlap with the engine's command scheduling and `execute_command_array` API. CI also requires serial stage IDs, sidecars, monotonic timing, failure continuation and finalization even on interruption. Existing engine APIs have not been established to provide that whole contract. | **Phase 5:** migrate project-specific orchestration to a workflow configuration after specifying/validating the execution contract. Retain the minimal bootstrap and evidence lifecycle boundary; avoid creating another general execution engine. |
| `ci/test.sh` preliminary stages; `ci/tests/test-*.py`, `test-cpan-install-strict.sh`, `test-exact-module-selection.sh`, `test-report-counters.sh` | The scripts are assertions about product behavior. The stage inventory previously duplicated which checks to execute. The Python unit tests, shell fixtures and external expectations themselves are not duplicate implementations of product behavior. | **Phase 6:** classify checks as bootstrap, installed-engine integration, or ordinary regression. Represent eligible checks as `vigilia` specifications, retaining the actual independent assertions. Do not require a functioning tested engine for checks of its prerequisites or introduce recursive invocation of the CI harness. |
| `run_harness.sh` | Already delegates actual selection and execution to `bin/vigilia` using `--tags`, `--module` or `--regex-selector`. The CI profile mapping and Automake integration are project-specific policy, not a replacement selector. | Retain this thin bridge until its orchestration can be expressed without changing `make check`, the full profile, or native report semantics. |
| `ci/docker-suite.sh`, `bin/vigilia` | The wrapper validates module paths and duplicates some exact-module selection checks. It also owns mutually exclusive selection inputs, per-module isolated runs, one build/install, Docker cleanup, evidence retention and aggregate status. The native `--module` selector is repeatable, but one multi-module run does not necessarily give the same isolation. | **Phase 7:** investigate reuse of native nonexecuting selection/inspection before dispatch. Preserve validation of the whole input before side effects, stricter input restrictions where needed, separate invocation records, and daemon resource isolation. Do not replace the suite with a single invocation merely to remove code. |
| `ci/install-dependencies.sh`, `.github/workflows/regression-tests.yml`, `.gitlab-ci.yml`, `Makefile.am` | Runner provisioning, system dependency installation and building the tested engine must work when the engine is absent or not functional. Provider scheduling and upload are provider-specific. | Retain bootstrap in the existing build/provisioning interfaces. Later workflows may orchestrate these from a working engine, but must not become the only bootstrap route. |
| `ci/validate-report.pl`, `ci/validate-junit.py`, `ci/validate-run-metadata.py`, `ci/execution_metadata.py` | These consume artifacts and independently reject malformed, inconsistent or unsuccessful results. For instance, JUnit validation recomputes element counts rather than trusting the generator's counters; execution metadata cross-checks separately retained sidecars. | **Retain independent verification.** In phase 8 consider making validators reusable through a generic report interface; do not make generation and acceptance depend on a single unchecked result. |
| `ci/requirements-trace.py`, `ci/assurance-policy.py`, `ci/evidence.py`, `ci/assurance-workflow.py`, `ci/assurance-approval.py`, `ci/ci-artifact-evidence.py` | CI and the explicit assurance preparation/signing/approval workflows invoke the same standalone algorithms. Some ordering overlaps, but CI preserves failed/incomplete reports and seals available evidence, while explicit assurance preparation refuses existing outputs and stops on failed steps. Signing and independent approval have separate trust boundaries. | Reuse the standalone algorithms. In phases 5 and 8 consolidate orchestration only where the contracts agree. Never equate sealing, passing tests or policy satisfaction with independent approval. |
| `configured-workflows/automation-commands-ci.py`, `ci/download-artifacts.py`, `ci/report-analysis.py` | The configured workflows already delegate to reusable standalone utilities (including exit-code propagation). Provider REST/API operations and evidence interpretation are domain algorithms, not replacement workflow scheduling. | Keep these thin adapters. Phase 8 can evaluate generic interfaces without duplicating implementation or weakening archive/revision/seal checks. |

## Phase 4: transitional stage-plan authority

The single source is `stage_definitions()` in `ci/execution_metadata.py`.
It describes the current shared CI process (including preliminary, build,
selection, main test, validation, requirements, assurance and evidence stages).
`stage_plan()` projects the same definition into schema-version-1 execution
metadata. Live `next_stage()` selects the first pending stage with satisfied
prerequisites, in definition order. The Bash entry point invokes the returned
argument vector directly, without evaluating shell source.

The Bash harness still owns the fail-fast/continuation policy, report-directory
setup, stage stdout/stderr and exit sidecars, signals and collection. This is a
transitional design that requires only the existing Bash/Python bootstrap, not
an installed `workflow` engine. Phase 5 should move project-specific process
knowledge into a workflow configuration when the engine can satisfy the full
execution and evidence contract. Do not independently maintain a second plan
while making that transition.

The compatibility criteria are:

- preserve all 36 stage IDs, ordering, selection reasons and dependency edges
  for the four combinations of build/test-only and ordinary/focused execution;
- preserve fail-fast quality gates, opt-in preliminary continuation, earliest
  nonzero status, and independent post-test validation and sealing;
- keep a failed/incomplete run distinguishable from a successful run; a failure
  of the live recorder or dispatcher stops further dispatch;
- preserve the existing public CI environment variables and provider entry points;
- retain historical schema-version-1 record and sidecar validation independently
  of the live plan; do not require old artifacts to contain today's stage IDs;
- keep verification of evidence and approval independent of process scheduling.

The execution recorder tests exercise the real shell entry point with stubbed
commands, including signals, failure priorities, literal path arguments and
strict assurance verification. The local smoke/regression profiles and hosted
full profiles remain the integration gates for the real commands.

## Subsequent work

Phase 5 should first inventory the precise engine APIs needed for the stage
lifecycle and verify their failure, timing and signal behavior. Phase 6 should
then decide which preliminary checks can be run by `vigilia` after bootstrap,
without running tests twice. Phases 7 and 8 should preserve the isolation and
independence boundaries described above.

Phase 9 remains a separate investigation of command implementation symlinks in
`~/.local/bin/` and `~/bin/`. `_init_workflow_filenames_configured()` and
`_init_workflow_filenames_found()` in `bin/workflow` are distinct paths to audit.
Test loading, discovery, upgrades, renaming, removal, completion, direct use and
compatibility with both bin-directory conventions before deciding whether links
can be removed. The project launcher and configuration link must be treated
separately. No command-file symlink semantics are changed by this audit.
