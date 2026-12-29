# Structured CI execution metadata

`configured-workflows/ci_stage_plan.py` defines the live CI stage plan and
continuation policy; `ci/execution_metadata.py` records and independently
validates execution metadata. The shared workflow
[local stage runtime](../docs/workflow-local-stage-execution.md) owns serial
command execution, stage sidecars and first-failure exit status. `ci/test.sh`
provides bootstrap, dispatch/recording callbacks and collection. Each
invocation has a fresh `run.*` directory and will record a versioned `ci-execution.json` alongside the existing
stage logs, `*.exit-code.txt`, overall `exit-code.txt` and native report.
This describes the shared harness, not provider job wall time: dependency
installation outside `test.sh`, Docker suite dispatch, upload and outer sealing
are not stages of this record. Each Docker module invocation has its own record.

## Shared live stage plan

`stage_definitions()` is the single source of stage IDs, command argument
vectors, selection rules, dependency edges and failure-policy groups.
`stage_plan()` projects that definition into the execution record on `init`.
The internal `next` action reads the live record and consults the configured
`select_next()` policy, returning the first eligible pending stage (group,
stage ID and argv) as NUL-delimited fields. The CI dispatch callback decodes
these fields and passes the stage ID and argv to the local runtime, which
executes the argument vector without `eval`; paths containing spaces or shell
metacharacters remain literal arguments. There is no second command inventory
or dependency graph in `ci/test.sh`.

The preliminary group retains opt-in continuation, the build and selection
checks retain fail-fast behavior, and post-test stages retain independent
validation and sealing and first-failure exit priority. A recorder or dispatch
failure stops further dispatch, since the live record can no longer be trusted
to select stages. This does not turn an ordinary assertion failure into an
orchestration failure. Automake log collection and finalization still run on exit.

The phase-6 native preliminary stages retain their IDs and preliminary failure
policy but execute after the two selection/report gates. Their dependency
edges prevent them from running after a failed bootstrap, even with opt-in
continuation. Each stage has a separate native report under
`preliminary-reports/<stage>/`; the main report and assurance pipeline use
`report/` only. See [native preliminary regressions](README.md#native-preliminary-regression-library).

Historical evidence readers validate recorded stage IDs and dependencies as
recorded; they do not compare a historical run to the current live plan.
Historical readers do not import the current process plan. The internal dispatch
protocol is not a public interface. To inspect the prospective plan without
executing any stages, use:

```sh
python3 configured-workflows/ci_stage_plan.py --test-only --focused
# Alternatively, using an installed automation configuration:
automation-workflow ci plan -- --test-only --focused
```

The flags explicitly describe a prospective plan (not the caller's current
selection environment). `--continue-independent` and `--require-satisfied`
inspect the corresponding continuation policy and strict assurance command;
`--report-directory PATH` substitutes a path for the report placeholder.
The plan does not assert which `vigilia` modules will be selected or which stages
will succeed. To start the actual lifecycle from a working engine:

```sh
automation-workflow ci run smoke -- --test-only
```

The adapter schedules the same `ci/test.sh`; it does not duplicate its bootstrap
or evidence collection and never authorizes a full run implicitly. See the
[CI engine integration audit](../docs/ci-engine-integration-audit.md) for the
local stage lifecycle migration and the remaining architectural boundaries.

## Schema version 1

A JSON object contains `schema_version`, `revision` (checkout SHA), `provider`
(github, gitlab or local), `profile` (full, regression, smoke or explicit),
`selection` (regex, exact module, build, focused, continuation policy),
`finalized`, `exit_code`, `started_at`, `finished_at`, `duration_ns`,
`monotonic_start_ns`, `monotonic_end_ns`, and an ordered `stages` array. Stage
records contain `stage` (unique stable ID), `selected`, `selection_reason`,
`dependencies` (earlier stage IDs with `passed` or `finished` conditions),
`status`, `reason`, `exit_code`, `log` (relative basename), and the same timing
fields. No arbitrary environment, command arguments, or credentials are captured.
Selectors are the existing explicit test selection, not shell commands.

| State | Meaning |
| --- | --- |
| pending | Selected, not started; live snapshot only |
| running | Started, outcome not yet recorded; live snapshot only |
| passed / failed | Completed with zero / nonzero exit code |
| skipped | Explicitly excluded by build/focused selection |
| blocked | Selected, but prerequisite outcome prevents execution |
| not-run | Selected, never started (e.g. fail-fast gate or interruption) |
| cancelled | Started but no completed outcome was recorded at finalization |

`missing-evidence` is an analyst-side condition, not an execution outcome.
An absent record in a legacy archive is unknown, not a passed or blocked stage.
An unfinalized snapshot is incomplete even if all observed exit codes are zero.
No success is inferred from log text. The finalized record and sidecars must
agree. A successful finalized run requires all selected stages to pass;
nonzero overall status can also reflect collection or orchestration failure.

The writer atomically replaces its JSON snapshot on each transition. A single
harness invocation owns it; concurrent writers are unsupported. UTC timestamps
are for correlation; elapsed durations come from the host monotonic clock
(including the recorder boundary overhead), not wall-clock subtraction. On
SIGINT/SIGTERM the shell attempts finalization with a nonzero exit status;
SIGKILL or loss of the host can leave an incomplete snapshot. No fabricated
finish time or duration is assigned to an interrupted stage.

Dependencies distinguish success prerequisites from stages which require only
completion (e.g. validate the native report even when make check fails). The
ordered plan is acyclic; build stages excluded by --test-only are external
prerequisites, not claimed successes. Focused mode excludes preliminary and
module-selection/counter regression tests. Default fail-fast behavior remains.
An explicit continuation option may run independent preliminary regression
checks serially after one fails, but never proceeds through the failed quality
gate into build or main testing. It preserves the first nonzero status.

Metadata is finalized after Automake evidence collection and before provider
outer sealing. It is not inserted into the already sealed native report.
The outer inventory hashes it like other evidence; the schema and recorded
sidecars are also checked when present. Old archives remain valid. A seal
is integrity evidence, not proof of execution completeness or independent
approval. Analysis validates the metadata against the selected revision and
sidecars and does not silently fall back when a present record is invalid.

## Opt-in continuation

`ci/test.sh --continue-independent` (or `VIGILIA_CONTINUE_INDEPENDENT=1`)
continues the independent preliminary regression group serially. The default
remains fail-fast. A failure prevents crossing the quality gate into build or
main `vigilia` execution; the first nonzero exit code remains the overall result.
An execution-recording failure stops the group immediately. Post-test evidence
collection and the existing make-check/report-validation exit priorities remain
unchanged. This option does not run blocked stages or relax assurance policy.
