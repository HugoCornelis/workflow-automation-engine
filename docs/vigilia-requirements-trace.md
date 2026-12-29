# Requirements-to-test traceability (evidence schema v1)

`vigilia` requirements are **explicit claims attached to individual executable
`command_tests`**. They are not inherited from the module or command: a setup
step must not accidentally count as a verification assertion. For example:

```yaml
command_tests:
  - description: Does the signed report reject an untrusted public key?
    exit_code: 0
    requirements:
      - WV-ASSURE-REPORT-001
```

IDs use uppercase ASCII letters/digits and separators (`-`, `.`, `_`), with at
least one separator. Duplicate, malformed, or non-array links fail before
execution. IDs are **not** tests or evidence by themselves: they declare a
reviewable relation between a requirement and an assertion. A passing test is
not a substitute for reviewing the quality of that relation.

## Evidence files

* `requirements-index.json`: produced by `ResultRecorder` from *loaded*
  definitions, including linked assertions excluded by `--tags` or
  `--tag-query`. It records the stable test identities, requirement links and
  `run_id`. Definitions not loaded by `--module` or a regex selector do not
  appear; the report therefore describes the **scope of that invocation**, not
  necessarily the entire repository's requirements coverage.
* `results.jsonl`: includes the declared requirements for each executed linked
  test, along with the usual test ID, status and evidence pointers.
* `requirements-catalog.json`: a byte-for-byte snapshot of the supplied
  independent catalog (`ci/requirements/catalog.json` by default).
* `requirements-trace.json`: one deterministic record per catalog requirement,
  linked test IDs and outcomes, run identity, Git revision when available,
  and SHA-256 hashes of `run.json`, journal, index and catalog.

The report is generated **after** the run is finalized, **before** evidence
sealing and optional signing. It is included in both the inner report seal and
outer CI-artifact seal. Trace verification checks journal consistency as well
as exact bytes of the generated report. An independently supplied catalog can
be required for verification to prevent silently substituting requirements.

## Commands

```sh
python3 ci/requirements-trace.py generate report_workflow-automation-engine \
  --catalog ci/requirements/catalog.json
python3 ci/requirements-trace.py verify report_workflow-automation-engine \
  --catalog ci/requirements/catalog.json
# Only appropriate for a FULL and properly scoped assurance run:
python3 ci/requirements-trace.py verify report_workflow-automation-engine \
  --catalog ci/requirements/catalog.json --require-all-verified
```

The generator refuses to overwrite an existing trace or catalog snapshot. Use
an unsealed, fresh reporting directory. The validator is read-only.

## Conservative interpretation

* `verified` — every *loaded* linked test executed and passed, run finished
  with exit code zero and no infrastructure errors.
* `failed` / `error` — at least one linked assertion failed / errored.
* `skipped` — a linked assertion was skipped; not evidence of verification.
* `not_executed` — a loaded link was not present in the journal. This can be
  normal for an intentionally partial CI profile.
* `unmapped` — the requirement has no links among the *loaded* definitions.
* `blocked` — all linked tests passed, but the run itself did not succeed.

A successful **structural** validation means the report faithfully represents
its inputs, not that any requirement is verified. `--require-all-verified`
adds an optional policy gate, requiring an explicitly **unfiltered** invocation,
successful completion and *all* requirements verified. An omitted or unknown
selection scope fails closed. Even unfiltered selection does not prove that the
approved catalog and test library are complete. It cannot establish that the specifications are
adequate, that omitted modules were considered, or that trace links were
independently reviewed. Requirements catalog approval, baseline governance,
coverage of the intended test scope, independent reviewers, and trusted
signature verification are separate assurance activities.

The default local CI quality gate generates and checks the trace but does not
require coverage of requirements intentionally excluded by the `smoke` profile.
