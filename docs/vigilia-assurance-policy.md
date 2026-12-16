# Independent assurance policy and claim approval

`requirements-trace.json` is **executable evidence**: it states which assertions
executed and their outcomes. `assurance-assessment.json` is **policy evaluation**:
it measures that evidence against an explicit baseline. Neither document is an
approved safety claim. Approval is a separate, signed, human-authorized action.

## Declarative policy (v1)

`ci/requirements/assurance-policy.json` classifies **every** catalog requirement
as mandatory or optional and specifies a minimum number of mapped tests.
Mandatory requirements must require at least one test. Policies with missing,
unknown, or duplicate requirement IDs are rejected. The execution policy can
require an unfiltered invocation, zero exit code and no infrastructure errors,
and/or demonstrably clean source provenance. Every mapped test must have passed
for its requirement to be considered verified; minimum-test thresholds alone
cannot override failure, skipping or missing execution.

The included policy is an illustrative, **unapproved** project baseline. It
requires all four current catalog requirements but does not require the working
tree to be clean (to support local development). A safety program must review
and formally baseline its own requirements, mappings, minimum coverage, and
execution conditions. One passing integration test can claim several
requirements without proving that their verification methods are adequate.

## Assessment before sealing

```sh
python3 ci/requirements-trace.py generate REPORT \
  --catalog ci/requirements/catalog.json
python3 ci/assurance-policy.py generate REPORT \
  --catalog ci/requirements/catalog.json \
  --policy ci/requirements/assurance-policy.json
python3 ci/assurance-policy.py verify REPORT \
  --catalog ci/requirements/catalog.json \
  --policy ci/requirements/assurance-policy.json
# Explicit, fail-closed assurance quality gate:
python3 ci/assurance-policy.py verify REPORT \
  --catalog ci/requirements/catalog.json \
  --policy ci/requirements/assurance-policy.json --require-satisfied
```

Generation creates **two immutable-by-default report artifacts**:
`assurance-policy.json` (exact policy snapshot) and `assurance-assessment.json`
(deterministic evaluation and SHA-256 bindings). Both are inventoried by the
existing report/CI seals. Independent verification recomputes the assessment
from the catalog, journal, loaded-definition index and run metadata. A trusted
external catalog/policy must be supplied when checking a formal baseline.

The default CI stage generates and structurally verifies the assessment but
does **not** demand policy satisfaction: filtered smoke and regression runs are
valid descriptive evidence. Set `VIGILIA_ASSURANCE_REQUIRE_SATISFIED=1` for an
explicit strict quality gate (normally a correctly scoped complete run).

The evaluator prints `NO CLAIM APPROVAL` intentionally. A satisfied assessment
is never an automatic certification, suitability conclusion, or authorization.

## Independent approval after sealing and evidence signing

See `ci/assurance-approval.py --help`. Approval records are **outside** the
sealed report directory and use a **different Ed25519 key** from evidence
signing. A verifier must independently trust BOTH the evidence signer and the
approver, and independently supply the policy and catalog baselines.

Approvals identify one exact policy, assessment, run, and signed evidence
manifest by SHA-256. A cryptographically valid approval only demonstrates
that the holder of a particular approver key signed that claim. The actual
approver's authority, segregation of duties, key custody, scope of acceptance,
revocation and retention must be managed by the assurance organization.
No signing or approval is performed automatically in a CI job.

Verification covers recorded bytes; it does not establish that the policy is
adequate, that omitted tests are accounted for, or that the runner was trusted.

A development-only example (use **two distinct** disposable keypairs, with a
separately trusted approver public key, and complete/policy-satisfied evidence):

```sh
# Report must first be generated, trace/policy assessed, sealed, and signed.
# Neither tool below is invoked from CI/test.sh.
mkdir -m 700 /tmp/my-assurance-approvals
python3 ci/assurance-approval.py issue report_workflow-automation-engine \
  /tmp/my-assurance-approvals \
  --trusted-policy ci/requirements/assurance-policy.json \
  --trusted-catalog ci/requirements/catalog.json \
  --evidence-public-key /trusted/evidence-signer-public.pem \
  --approver-private-key /secure/independent-reviewer-private.pem \
  --approver-public-key /trusted/independent-reviewer-public.pem \
  --approver-id independent.reviewer \
  --scope 'Approved for precisely the referenced requirements and run'
python3 ci/assurance-approval.py verify report_workflow-automation-engine \
  /tmp/my-assurance-approvals \
  --trusted-policy ci/requirements/assurance-policy.json \
  --trusted-catalog ci/requirements/catalog.json \
  --evidence-public-key /trusted/evidence-signer-public.pem \
  --approver-public-key /trusted/independent-reviewer-public.pem
```

The approval files are `assurance-approval.json` and
`assurance-approval.sig`. They must **never** be added to the already-sealed
report directory. A separate approval archive/retention policy is needed;
subsequent updates to the test evidence invalidate approval verification.
The issue command refuses incomplete policy satisfaction, stale or unsigned
report evidence, a changed baseline, reused signing/approval keys, and
accidental overwrites. The verifier authenticates the approval against the
**externally supplied** approver key and repeats the complete evidence and
policy checks. This is a technical approval attestation, not a substitute for
organizational authority or independent review of test adequacy.

## Explicit automation-workflow orchestration

The three operations below are **separate trust boundaries**, not a single
automatic promotion from passing tests to an approved claim. They require a
previously completed `vigilia` run, and all input baselines and keys are passed
explicitly. They can be used without GitHub/GitLab. The workflow adapter only
schedules the Python orchestrator, allowing inspection and completion without
loading or using private keys.

```sh
# 1. Prepare once, *before* sealing: independent trace verification, policy
# assessment, optional strict policy gate, and SHA-256 integrity verification.
automation-workflow ci assurance_prepare -- \
  report_workflow-automation-engine \
  --catalog ci/requirements/catalog.json \
  --policy ci/requirements/assurance-policy.json --require-satisfied

# 2. Sign with a separately controlled evidence-signing key. This repeats the
# independent checks. It does NOT approve an assurance claim.
automation-workflow ci assurance_sign -- \
  report_workflow-automation-engine \
  --catalog ci/requirements/catalog.json \
  --policy ci/requirements/assurance-policy.json \
  --private-key /secure/evidence-private.pem \
  --public-key /trusted/evidence-public.pem --require-satisfied

# 3. A separate, authorized reviewer explicitly issues an approval OUTSIDE the
# sealed evidence report, using a distinct approver key.
mkdir -m 700 /tmp/example-approvals
automation-workflow ci assurance_approve -- \
  report_workflow-automation-engine /tmp/example-approvals \
  --trusted-catalog ci/requirements/catalog.json \
  --trusted-policy ci/requirements/assurance-policy.json \
  --evidence-public-key /trusted/evidence-public.pem \
  --approver-private-key /secure/reviewer-private.pem \
  --approver-public-key /trusted/reviewer-public.pem \
  --approver-id reviewer.example \
  --scope 'Approved for precisely the referenced run and requirements' \
  --confirm-approval
```

The tool fails closed on existing or partial output: it **does not retry or
silently overwrite** a trace, assessment, manifest, signature, or approval.
If a stage fails after producing preliminary files, preserve that directory
for diagnostics and start a fresh test/report run. By default a prepared report
may have an unsatisfied policy verdict, because failed executions still require
integrity evidence. Use `--require-satisfied` for a strict assurance gate; no
unsatisfied report can be *approved* regardless of that flag.

The reviewer must establish trust in the signer and reviewer public keys
*outside* the evidence archive and decide whether the evidence is adequate.
`--confirm-approval` is a deliberate issuance guard, not an authorization
mechanism. The signed record must be independently verified and governed under
an organizational approval policy. It never indicates regulatory certification.
