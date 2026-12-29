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
| `ci/test.sh`, `bin/workflow-files/local-stage-execution.bash` | Generic scheduling, sequential command execution, exit propagation and logging overlap with the engine's command scheduling and `execute_command_array` API. CI also requires serial stage IDs, sidecars, monotonic timing, failure continuation and finalization even on interruption. The generic command scheduler can schedule commands and propagate a child exit code, but does not establish the CI stage lifecycle contract. | **Phase 5 (first increment):** stage definitions and continuation policy are now in `configured-workflows/ci_stage_plan.py`, and `automation-workflow ci plan` / `ci run` expose the shared process. **Phase 5b:** extract the generic local serial execution lifecycle into the `workflow` distribution. The CI shell retains only its bootstrap, dispatch/recording callbacks and finalization; the existing native scheduler can schedule the shared entry point. |
| `ci/test.sh` preliminary stages; `ci/tests/test-*.py`, `test-cpan-install-strict.sh`, `test-exact-module-selection.sh`, `test-report-counters.sh` | The scripts are assertions about product behavior. The stage inventory previously duplicated which checks to execute. The Python unit tests, shell fixtures and external expectations themselves are not duplicate implementations of product behavior. | **Phase 6:** three suites now use a separate native preliminary library after bootstrap; classification and the remaining direct checks are described below. Keep assertions independent and do not require a functioning tested engine for checks of its prerequisites or recursively invoke the CI harness. |
| `run_harness.sh` | Already delegates actual selection and execution to `bin/vigilia` using `--tags`, `--module` or `--regex-selector`. The CI profile mapping and Automake integration are project-specific policy, not a replacement selector. | Retain this thin bridge until its orchestration can be expressed without changing `make check`, the full profile, or native report semantics. |
| `ci/docker-suite.sh`, `bin/vigilia`, `bin/vigilia-modules` | The wrapper previously duplicated exact-path discovery and its serial command loop. It still owns mutually exclusive selection inputs, per-module isolated runs, one build/install, Docker cleanup, evidence retention and aggregate status. | **Phase 7:** share native module inventory and exact-path validation through a core-Perl companion, and reuse the `workflow` local stage lifecycle. Preserve validation before side effects, separate invocation records, and daemon resource isolation. Do not replace the suite with a single invocation merely to remove code. |
| `ci/install-dependencies.sh`, `.github/workflows/regression-tests.yml`, `.gitlab-ci.yml`, `Makefile.am` | Runner provisioning, system dependency installation and building the tested engine must work when the engine is absent or not functional. Provider scheduling and upload are provider-specific. | Retain bootstrap in the existing build/provisioning interfaces. Later workflows may orchestrate these from a working engine, but must not become the only bootstrap route. |
| `ci/validate-report.pl`, `ci/validate-junit.py`, `ci/validate-run-metadata.py`, `ci/execution_metadata.py` | These consume artifacts and independently reject malformed, inconsistent or unsuccessful results. For instance, JUnit validation recomputes element counts rather than trusting the generator's counters; execution metadata cross-checks separately retained sidecars. | **Retain independent verification.** In phase 8 consider making validators reusable through a generic report interface; do not make generation and acceptance depend on a single unchecked result. |
| `ci/requirements-trace.py`, `ci/assurance-policy.py`, `ci/evidence.py`, `ci/assurance-workflow.py`, `ci/assurance-approval.py`, `ci/ci-artifact-evidence.py` | CI and the explicit assurance preparation/signing/approval workflows invoke the same standalone algorithms. Some ordering overlaps, but CI preserves failed/incomplete reports and seals available evidence, while explicit assurance preparation refuses existing outputs and stops on failed steps. Signing and independent approval have separate trust boundaries. | Reuse the standalone algorithms. In phases 5 and 8 consolidate orchestration only where the contracts agree. Never equate sealing, passing tests or policy satisfaction with independent approval. |
| `configured-workflows/automation-commands-ci.py`, `ci/download-artifacts.py`, `ci/report-analysis.py` | The configured workflows already delegate to reusable standalone utilities (including exit-code propagation). Provider REST/API operations and evidence interpretation are domain algorithms, not replacement workflow scheduling. | Keep these thin adapters. Phase 8 can evaluate generic interfaces without duplicating implementation or weakening archive/revision/seal checks. |

## Phase 4: transitional stage-plan authority

Phase 4 established `stage_definitions()` as the single source in `ci/execution_metadata.py`. Phase 5 relocates that function to `configured-workflows/ci_stage_plan.py`.
It describes the current shared CI process (including preliminary, build,
selection, main test, validation, requirements, assurance and evidence stages).
`stage_plan()` projects the same definition into schema-version-1 execution
metadata. Live `next_stage()` selects the first pending stage with satisfied
prerequisites, in definition order. The local stage execution runtime invokes
the returned argument vector directly, without evaluating shell source.

## Phase 5: configured CI process knowledge

The new configuration module also owns the continuation policy: `select_next()`
chooses an eligible stage based on the independently recorded statuses and the
configured fail-fast/continuation rules. `ci/execution_metadata.py` loads the
configuration only for live initialization and dispatch; its historical
verification logic remains independent. The Bash entry point initially retained
literal argv execution, first nonzero status, stage sidecars, signal traps,
Automake collection and finalization. It no longer decides whether a failed
quality gate or preliminary check should stop further dispatch.

From a working, installed automation configuration, `automation-workflow ci
plan -- --test-only` inspects the prospective process, and `automation-workflow
ci run smoke -- --test-only` schedules the same shared lifecycle. Both the
workflow entry point and the direct bootstrap `ci/test.sh` consume the same
configuration module. CI providers still use the direct entry point so they
can build and test an absent or broken engine. No second CI pipeline or
installed-engine dependency has been introduced. The plan is prospective, not
an execution record; the native `vigilia` selector still owns the selected
specifications within `make check`.

The current native `execute_command_array` scheduling API in `bin/workflow`
can arrange commands and propagate child exit codes (`propagate_exit_code`).
The normal failure handling aborts, or permits failure (`allow_fail` and
`allow_fail_silent`). That alone is not the stage contract: the CI harness
needs to observe every individual outcome, distinguish a passed prerequisite
from a merely completed one, record timestamps and sidecars, continue selected
independent stages, and finalize on interruption. Replacing the serial
runner with an ordinary command array would not establish these properties.

### Phase 5b: reusable local execution lifecycle

The missing mechanism is now a `workflow` runtime component,
[`local-stage-execution.bash`](../bin/workflow-files/local-stage-execution.bash),
with the documented [`workflow_run_local_stages`](workflow-local-stage-execution.md)
API. It is installed as part of the `workflow` distribution and usable from a
checkout without the Perl engine. The dispatcher supplies literal argv, the
start callback prepares and records the stage, and the finish callback records
the observed outcome. The runtime owns the serial execution loop, log and
exit sidecars, earliest failure and refusal to continue after lifecycle errors.
CI uses this API instead of maintaining its own generic loop. The configured
plan retains all selection and failure policy; the recorder retains timing,
validated transitions, and independent historical evidence checks. The caller
retains signal traps, bootstrap and finalization, including Automake collection.

This is deliberately a **local** runtime API, not a new role-aware Perl
scheduler or a second workflow language. The existing engine schedules the
script once with exit propagation (and does not execute it during dry-run).
The ordinary scheduling interfaces already suffice for that delegation. A
remote/concurrent lifecycle API would need a separate contract for transport,
command termination, observed completion and per-role evidence; no such
semantics are claimed here. The runtime is shared with direct bootstrap to
avoid a circular dependency on the installed engine.

The compatibility criteria for phases 4–5 were:

- preserve all 36 stage IDs, ordering, selection reasons and dependency edges
  for the four combinations of build/test-only and ordinary/focused execution.
  Phase 6 explicitly changes the order and dependencies of three stages, but
  retains all IDs and selection counts; see below;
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

## Phase 6: post-bootstrap product knowledge

The new [`ci/preliminary-specifications`](../ci/preliminary-specifications)
`vigilia` library describes three existing suites as executable product knowledge:

| Stage | Independent assertions | Reason for native execution |
| --- | --- | --- |
| `artifact-workflow` | `test-workflow-artifacts.py` | Adapter discovery, argument safety, scheduling and configuration loading. |
| `workflow-python-cache-regression` | `test-workflow-python-cache.py` | Plugin loading and source-change invalidation, including installed-engine integration where available. |
| `report-analysis-regression` | `test-report-analysis.py` | Offline analysis and diagnosis of historical evidence; not the live acceptance of the current run. |

The Python assertions remain intact and independently executable. The native
specification verifies the exit status of the entire suite, not a separate
`vigilia` assertion for each Python unittest. The process plan dispatches each
stage by its existing ID; the specification owns the tested command and its
expected behavior. There is no second direct invocation in the live plan.

The ordinary main library is unchanged. The separate configuration selects
only `ci/preliminary-specifications`, and the default `vigilia.config` never
sees this library, even under the unfiltered full profile. These suites are
independent of the main profile selector. Focused runs skip them as before.

The sixteen remaining direct preliminary stages intentionally retain their
pre-build position in this increment:

- **Bootstrap and orchestration:** CPAN installation, execution metadata and
  shared runtime tests, Docker suite dispatch. They must be testable without
  the native executor and may themselves exercise a stubbed CI lifecycle.
- **Low-level source checks:** native colour, Docker build/network and file
  content. These exercise engine mechanisms or extracted production functions
  using mocks; they remain early checks even on a broken engine.
- **Artifact transport and verification:** artifact download, JUnit, run
  metadata, evidence integrity, CI artifact evidence, key provisioning,
  requirements trace, assurance policy and assurance orchestration. Retain
  these early, independent validation checks; moving them would defer the
  checks of evidence mechanisms until after depending on those mechanisms.

The two direct post-install gates (`module-selection-regression`,
`report-counters`) remain outside the native preliminary library: they verify
selection and report behavior before relying on them for native preliminary
execution. They already use native `vigilia` for their controlled fixtures.

In ordinary runs the three migrated stages execute after build/install (if
requested) and both post-install gates. All must pass before `make-check`.
The stage plan still contains 36 IDs and the same selection counts. The
ordering and dependency changes are intentional: a failed bootstrap or
selection gate now blocks the migrated suites, even with independent
continuation. A failed native preliminary suite stops dispatch by default;
with opt-in continuation the remaining independent native suites can run,
but the main test stage stays blocked. Failure codes are now observed at the
native invocation/validation boundary, not necessarily the Python exit code.

The native bridge retains a dedicated report directory for each invocation.
It accepts success only after the existing report, JUnit and journal validators
succeed. These reports do not participate in the main report's counters or
requirements/assurance evaluation; hosted outer artifact sealing inventories
all their files. See [CI usage](../ci/README.md#native-preliminary-regression-library).

## Phase 7: focused Docker selection and execution

The regular native selector used a shell `find` inventory and its own exact
path checks, while the Docker wrapper independently checked suffixes, paths,
existence and duplicates. `workflow` completion independently scanned the tree.
The new core-only `Neurospaces::Tester::ModuleSelection` module owns filesystem
inventory, relative names, path syntax and exact membership. `bin/vigilia`
uses this module both when validating its exact options and when discovering
its configured specification directory. `bin/vigilia-modules` exposes that
same inventory without loading the engine or evaluating configuration or test
code; the `workflow` completion adapter also consumes it. Core Perl is already
available when the Docker pilot starts, but `Data::Transformator` and other
bundled dependencies of `bin/vigilia` may not be installed until the first
CI build/install stage. Invoking full native inspection at that point would
break bootstrap. Tags, specification validation and command selection remain
with the native engine, not the companion.

The companion lists exact-selectable paths by default and validates an entire
explicit request before emitting it in request order. The native engine
retains its sorted library order for multi-module execution. Discovery no
longer invokes a shell, accepts regular files (including links to files),
does not descend symlink directories, and fails on traversal errors. Canonical
relative exact paths reject dot or dot-dot components, repeated slashes,
unsupported suffixes, unsafe characters and duplicates. A `..` sequence
inside an ordinary component (not a parent traversal) is now accepted by
the Docker wrapper just as it is by native exact selection.

`ci/docker-suite.sh` retains explicit selection-source policy and rejects an
empty selection before any side effects. It delegates the complete selection
to the companion before creating results directories, checking Docker or
building. It then uses `workflow_run_local_stages` for the serial loop and
observed outcome sidecars. Its callbacks own Docker cleanup, diagnostic
collection and summary rows; the nested CI harness retains the build,
execution, independent validation and evidence contract. Each module has a
separate native run; the first builds unless `--test-only` and subsequent
modules use `--test-only`. Ordinary failures continue, while incomplete
lifecycle recording fails closed. The outer aggregate remains 0 for all
successful modules, 1 for any failed module, and 2 for invalid selection,
unavailable Docker or incomplete lifecycle. Interrupted suites retain logs
and do not manufacture completed statuses. No provider or full-profile
selection changes are made. See [Docker pilot](ci-docker-pilot.md#exact-path-selection).

A future generic native isolated-module invocation could generalize this
pattern to other projects, but Docker resource lifecycle and CI evidence
collection are currently project-specific. It would require explicit policy
for the isolation boundary and evidence aggregation; no such generalization
is claimed in this phase.

## Phase 8: independently reusable native report tools

The JUnit validator, run metadata/journal validator and report-level evidence
sealer/signer/verifier are independent consumers of native `vigilia` artifacts.
They now reside in three installed `vigilia-*` companions under `bin/`, with
thin compatibility entry points at the previous `ci/*.py` paths. The same
implementation serves CI, other projects and offline reviewers, without a
working test executor, Git checkout or provider credentials. The existing
CI stage commands and Python import interfaces remain compatible. The report
schemas, signature formats, validation rules and exit statuses are unchanged.

The native YAML acceptance gate requires a finished run with positive test
coverage and zero errors; that is a CI quality policy, not equivalent to
structural JUnit or journal validation. Keep it separate. The provider-aware
archive downloader, cross-provider report diagnostics, outer CI evidence,
stage graph validation, key provisioning restrictions, requirements catalogue,
assurance orchestration and independent approval stay in the CI/assurance
layer. Their trust or project-specific contracts do not belong in the test
executor. The native report integrity algorithm remains reusable by those
consumers without a second implementation. See [independent report tools](vigilia-report-tools.md).

## Phase 9: command implementation link investigation

The installed project launcher (`<project>-workflow`) and configuration
locator (`<project>-configuration`) still form the normal installed project
interface. The latter resolves to the source directory in
`FieldProject::_init_get_field_project_configuration()`. Normal `workflow`
loading in `_workflow_operations_initialize()` uses
`_init_workflow_filenames_configured('true-paths')`, resolving the registered
filenames against that **source directory**, not the user bin directory.
The configuration may expose either `workflow_filenames` or the legacy
`command_filenames` key. The latter is also normalized in
`operation_filenames_file_read()` (including its legacy YAML filename
fallback); whether a particular old project loads its legacy YAML file is
still the responsibility of that project's configuration loader.

The call-site audit in `bin/workflow` establishes the following boundaries:

| Capability | Source of information / dependency |
| --- | --- |
| Native configuration and plugin loading | Launcher/locator and registered source paths; Python and Perl loaders read the source files. |
| Shell workflows | Source `-commands-data` directory; not user-bin implementation links. |
| Help, target and operation completion | Loaded operations and source configuration. |
| Project discovery | `workflow_project_list_generate()` lists `*workflow` in both user bin directories. |
| File completion and known filenames | `_completor_workflow_filename_completions()` and `builtin_workflow_filenames_known()` read the source registry. |
| Editing, adding, renaming or removing implementation files | Source directory and registry. Individual maintenance does not require or update legacy links. |
| Configuration archive | `builtin_configuration_archive()` traverses the source directory. |
| Installation | `_install_script_symbolic_link_to_commands_configured()` creates legacy links from the registry; the locator uses `_init_workflow_filenames_found('full-paths-configuration')`. Its command-file scan has no other current caller. |
| Whole-project rename | `builtin_project_rename()` historically removed registered user-bin entries and installed new links. This is the remaining native lifecycle dependency. |
| External scripts and direct invocation | Not discoverable exhaustively from this repository; a user may rely on a legacy implementation link or an old engine. |

Phases 9a and 9b established the source-based layout and added explicit
`--no-implementation-links` support. Following successful native integration
validation, phase 9c makes this layout the default. `--implementation-links`
explicitly requests the old layout; existing links are never removed by
installation. Whole-project rename preserves a verified legacy installation
by explicitly requesting implementation links when registered, owned links
were present; otherwise it does not create them. The link-free launcher/locator
pair retains its selected engine. Stale/unregistered links and foreign entries
are not swept up automatically. The installer continues to use its existing
bin-directory selection rule.

The disposable automation configuration and generated-project regressions
now exercise the new default, including Perl, Python and shell operations,
help, completion, editing, archive, file maintenance, upgrade and project
rename under both user bin conventions. Installer output assertions reflect
the new layout, with an explicit legacy rename fixture and explicit-engine
regression retaining coverage for the compatibility option. External scripts
and older engine versions may still depend on implementation links.
See [installation options](installation.md#optional-implementation-links).

Phase 9d adds the separate builtin `configuration_implementation_links_cleanup`.
It previews by default and requires `--apply` for mutation; global dry-run is
always non-destructive. The cleanup policy intentionally requires stronger
ownership evidence than simple filename matching: a registered basename, an
existing regular source, a direct link to that source, and a direct matching
configuration locator in the same canonical user bin directory. It checks both
supported bin directories and rejects redirected directories. It rechecks the
link's target and filesystem identity immediately before unlinking. This is a
local maintenance operation, not a workflow command array or an atomic
transaction. It must not be used concurrently with directory modifications.
Dangling, unregistered, foreign and chained links, source files, launchers,
locators, regular files and directories remain untouched. Existing external
consumers are not discoverable exhaustively; review the preview before applying.
The [installation guide](installation.md#explicit-cleanup-of-legacy-implementation-links)
documents the migration and compatibility restoration procedure.

## Subsequent work

The technical programming tutorials can be developed on the same branch,
using verified examples and linking them from the README. Legacy link cleanup is available only as an explicit operation; no automatic deletion is planned.

### Deferred development cycles

- **Next high-priority development cycle: declarative derivation, comparison and
  rendering pipelines (D0–D8).** See the [architectural audit and plan](vigilia-processing-pipelines.md).
  Stabilize the existing conversion infrastructure, integrate comparisons into
  the native assertion lifecycle, and extend the model to named artifacts,
  multiple comparisons, post-comparison derivations and branching dependencies.
  Mature reusable numerical/statistical transformations, provenance and
  publication using representative CPU scheduling, signal processing and
  statistical fixtures. CPU timelines are one domain-specific application.
- The semantic specification manual renderers and interactive console changes
  have been validated locally. Continue with complete, tag-selected publication
  views without executing product tests. Investigate native workflow operation
  tags and shared Boolean query semantics for process manuals after the processing
  pipeline development cycle.
- Automate revision-matched publication of process and product manuals through CI.
  Include the help specifications for installed companion commands and evidence
  subcommands, verify generated links and output inventories, isolate audience
  output directories, and review publication content before deployment.

- Investigate a builtin `workflow` lifecycle API based on the verified local
  runtime contract. Evaluate roles, transport completion, interruption,
  timing, callbacks, concurrency and exit propagation; keep a bootstrap path
  that does not require the engine under test. Do not replace the current
  runtime in this development cycle.
- Investigate GitHub and GitLab JUnit visualization and native test reporting,
  including secure publication of main and preliminary reports, failed-job
  visibility, stable links from project documentation and navigation to the
  matching revision and run evidence. Provider UI features, permissions and
  retention must be verified before choosing a publication mechanism. Do not
  treat provider presentation as the independent assurance evidence.
