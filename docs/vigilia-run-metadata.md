# `vigilia` run metadata (`run.json`, schema version 1)

Every execution-mode `vigilia` run creates a `run.json` file in the same
reporting directory as `results.jsonl` and `report.yml`. This file describes
**one run**, not one command test. The result journal remains the authoritative
record of individual test outcomes; JUnit XML remains a derived CI interface.
Spec-only inspections and documentation exporters do not create `run.json`.

## Lifecycle and failure semantics

`run.json` is written atomically when the result recorder opens, before module
loading. Its initial `status` is `Running` and its `finished_at`, `exit_code`
and `result_counts` are JSON `null`. After the result journal has been closed,
optional JUnit XML has been generated, and the native YAML report has been
written, `vigilia` replaces `run.json` atomically with a finalized record.

A killed process that never reaches finalization leaves the initial `Running`
record; the validator **rejects** it as completed evidence. Normal user
interruptions (`SIGINT`) and caught fatal errors attempt to finalize with
`Interrupted` and `Died` respectively. A reporting failure uses
`ReportingError`. These statuses have nonzero exit codes. A `Finished` status
means the execution reached normal termination, **not** that all tests passed:
`exit_code` and `result_counts` must be inspected separately.

Atomic replacement prevents a partially written JSON document from being
mistaken for a valid one. It does **not** provide durability against sudden
power loss, authenticity, remote attestation, or cryptographic tamper
resistance. Those properties require separate work.

### Console terminology and legacy report counters

A behavioral mismatch is a **failure**; an execution or processing problem
preventing successful verification is an **error**. The console uses `Failure`
and `Error` diagnostic labels, separate failure/error counts in the linear and
live status summaries, and a `Last Issue` field in the progress layout. A
completed runtime assertion has the same outcome in its diagnostic and its
structured result record. Disabled or blocked assertions can have `skipped`
records; excluded specifications are outside the execution selection. An
interrupted run is not a successful completed run.

New native YAML reports use `global.non_success_count` for the aggregate of
`global.failure_count` (assertion failures) and `global.execution_error_count`
(execution errors, including infrastructure diagnostics). The ambiguous
historical `global.error_count` is no longer written. Historical reports are
read using that field as the aggregate, never as the execution-error count;
if the split is absent, its values are unknown. Existing evidence is not
rewritten. Consumers should migrate before interpreting newly generated reports.
Diagnostic IDs, legacy error directories and `errors.error_reports` remain
unchanged; entries carry an `outcome` field (`failed` or `error`). The journal
and `run.json` remain the authoritative per-assertion execution record,
including skips.
The console split follows the existing runtime outcome classification; it does
not redefine every historical direct assertion's comparison semantics.

## Version 1 structure

The example values below are illustrative:

```json
{
  "schema_version": 1,
  "run_id": "1797276942-12345",
  "producer": {"name": "vigilia"},
  "status": "Finished",
  "started_at": "2026-12-14T16:35:42Z",
  "finished_at": "2026-12-14T16:40:53Z",
  "exit_code": 0,
  "result_counts": {
    "journal_records": 263,
    "passed": 258,
    "failed": 0,
    "skipped": 5,
    "error": 0,
    "infrastructure_errors": 0
  },
  "artifacts": {
    "results_jsonl": "results.jsonl",
    "report_yml": "report.yml",
    "junit_xml": "junit.xml"
  }
}
```

- `schema_version` is the integer **1**. A validator must reject unknown major
  versions instead of guessing their semantics.
- `run_id` is the same identifier written on each `results.jsonl` record.
- `producer.name` identifies the recorder's top-level application.
- `started_at` and `finished_at` are UTC timestamps in RFC 3339 format. They
  describe **recorder lifetime**, not necessarily the complete CI job.
- `status` retains the native run lifecycle: `Running`, `Finished`,
  `Interrupted`, `Died`, or `ReportingError`.
- `exit_code` is the intended process exit code after recording/reporting
  failures have been accounted for. It is `null` until finalization.
- `result_counts.journal_records` counts all journal events. The `passed`,
  `failed`, `skipped`, and `error` fields count events by status; `error`
  **includes** infrastructure errors. `infrastructure_errors` is a subset of
  `error`, not an additional number of test cases. The counts are `null` until
  finalization, because an abruptly interrupted journal may contain later
  events than the initial metadata record.
- `artifacts` contains relative filenames that actually exist. `results_jsonl`
  is always present; `report_yml` and `junit_xml` are recorded if generated.
  Optional success evidence is referenced by individual journal records.

`source` records Git repository name, HEAD revision, optional branch, and the
working-tree dirty state (tracked and untracked changes). It never includes
remote URLs or the names of changed files. For a non-Git workspace it records
`status: unavailable` and an explanatory reason. The snapshot is taken when
the test recorder starts: changes made **during** the run are not reflected.

`executor` records SHA-256 digests and resolved paths for the actual `vigilia`
script and loaded `Neurospaces::Tester::{ResultRecorder,JUnit,Provenance}` modules, and the
Docker provenance module when loaded. When
any required file is unreadable, `status: unavailable` includes a reason.
The hashes identify bytes, but are **not** an attestation of their provenance.
The verifier validates hash formats but cannot independently re-hash executable
files from an archived result without separately preserved binaries.

Requirement IDs, digital signatures, and a chain of trust are separate
assurance milestones and are not implicit claims made by `run.json` v1.

## Docker provenance (execution-time observations)

`environment.docker.resources` is an array of observations made when a Docker
harness prepares its container. Each observation contains the harness ID,
configured image and container names, observation time, **actual immutable
container ID**, and **image ID** returned by `docker container inspect`.
Images committed by the `docker-snapshot` command have separate
`image_snapshot` observations. Optional registry `repository_digests` are
recorded when available; locally built images frequently have none.

An inspection or preparation failure creates an explicit `unavailable`
observation and a reason. These records are written atomically while the run
is in progress, rather than only when it finishes. If the process is killed,
its `run.json` retains the last observed resources but the run remains marked
`Running` and cannot be accepted as completed evidence.

No container environment variables, mounts, Docker credentials, or raw inspect
JSON are stored. Image tags and names are **informational**; only the
immutable ID identifies the image's content. Container IDs identify container
instances but not the complete runtime configuration. Modifications to the
container filesystem (for example installing the software under test after
container creation) are not reflected in the original image ID. External Docker actions
that do not go through the `vigilia` harness are not automatically captured.

The default validator accepts missing Docker resources for non-Docker runs.
Assurance profiles can require at least one successful resource observation:

```sh
vigilia-validate-run-metadata --require-source-executor \
    --require-docker-provenance report_workflow-automation-engine/run.json
```

This policy verifies presence and well-formedness of identity records; it does
not independently authenticate the Docker daemon or attest image contents.

## Verification

```sh
vigilia-validate-run-metadata report_workflow-automation-engine/run.json
```

The validator uses Python's standard library. It checks the metadata schema,
run state and timestamps, relative artifact paths, shared `run_id`, and
agreement of `result_counts` with the append-only journal. It accepts a
finalized **failed** run as valid evidence, but rejects unfinished or internally
inconsistent evidence. It does not validate the native YAML report or JUnit
XML; those have separate validators.

The installed validator is also available as `bin/vigilia-validate-run-metadata`
in a source checkout. See [independent report tools](vigilia-report-tools.md).

`ci/test.sh` runs this validator as the `validate-run-metadata` stage, along
with `validate-report` and `validate-junit`.
