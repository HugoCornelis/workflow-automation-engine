# CI verification artifact retrieval

For the full CI/CD component diagram, profiles, provider jobs and evidence
flow, see [CI/CD architecture and operation](../docs/ci-cd-architecture.md).

`python3 ci/download-artifacts.py` uses the GitHub Actions and GitLab REST APIs
rather than guessing the latest archive name. It requires Python 3 and PyYAML
(`sudo apt install python3-yaml` on Ubuntu/Debian). The configuration is in
`configured-workflows/automation-configuration-data/ci_artifacts.yml`.

Commands:

```sh
python3 ci/download-artifacts.py list
python3 ci/download-artifacts.py download
python3 ci/download-artifacts.py download --mode latest
python3 ci/download-artifacts.py download --mode latest-wait --profile docker
python3 ci/download-artifacts.py download --mode latest-wait --profile full --wait-timeout 7200
python3 ci/download-artifacts.py download --mode revision --revision a12a68e575522285dea96bb61a7edff8d315c60d
python3 ci/download-artifacts.py download --provider github --profile smoke
python3 ci/download-artifacts.py verify
python3 ci/download-artifacts.py report
```

`latest-successful` (default) selects the newest *common* completed successful
revision available on both providers. With no profile argument, downloads now
select **`full`**, the authoritative automatic job; older smoke, regression,
and focused Docker artifacts remain available using `--profile`. `latest` considers failed executions too,
provided their artifacts exist. Both select an already completed revision;
they may return an **older** revision if the latest pipelines are still running.

`latest-wait` instead **pins the target revision** to the current source
checkout's `git HEAD` (or to an explicit full 40-character `--revision`), then
polls GitHub and GitLab until the pipelines for that exact revision finish.
It handles pipelines that have not yet started, does not fall back to older
successful runs, and accepts terminal failures so their diagnostic artifacts
can be downloaded. It checks the whole pipeline/workflow, not just the Docker
job. **Push the target revision to the selected CI providers first.** When
using `--run-id`, select exactly one provider; that run's SHA is the target.
Waiting is synchronous and can be interrupted with Ctrl-C; it does not create
a background task. The default timeout is 1800 seconds (30 minutes), with a
15-second polling interval. Override with `--wait-timeout SECONDS` and
`--poll-interval SECONDS` (both only for `latest-wait`). A timeout returns an
error **without downloading archives**. If a completed run has no matching
artifact, selection still fails normally with a diagnostic.

`--revision` in other modes identifies a particular revision; use a full SHA
if possible. `list` prints recent completed runs without downloading anything.
The API listing is limited to the three most recent pages of 100 runs/pipelines
per provider; use `--revision` for older data if it falls within that window.

Successful downloads appear in `ci-artifacts/<full-SHA>/<provider>/<profile>/`,
with an atomic `manifest.json`, `latest.json` pointer, checksums and a combined
`workflow-vigilia-ci-<SHA>.zip`. ZIP validity and the embedded revision in every module `environment.txt`
are checked (a serial Docker suite can produce several). Early failed jobs may contain no `environment.txt`; in that case the
revision is checked only against provider API metadata and the manifest records
`embedded_revision_verified: false`. Already downloaded artifact IDs
are reused. The archives are *not extracted* or executed. `verify` checks
previous downloads without contacting either provider.


### Analyze a specific downloaded selection

`ci results`, `ci failures`, `ci compare`, and `ci timings` normally analyze
the selection named in `ci-artifacts/latest.json`. A provider-only download
changes that pointer, **not** the archives or earlier manifests. To analyze
a prior combined selection without downloading again or changing the pointer,
pass `--manifest PATH` after the `workflow` option separator:

```sh
automation-workflow ci results -- --manifest ci-artifacts/<SHA>/manifest-<ID>.json
automation-workflow ci failures -- --manifest ci-artifacts/<SHA>/manifest-<ID>.json
automation-workflow ci compare -- --manifest ci-artifacts/<SHA>/manifest-<ID>.json
automation-workflow ci timings -- --manifest ci-artifacts/<SHA>/manifest-<ID>.json --top 10
```

Use the actual manifest filename printed by `artifacts_download` or found
under `ci-artifacts/<SHA>/`. Absolute paths and paths relative to
`--directory` (such as `<SHA>/manifest.json`) are also accepted, but every
manifest must reside inside the artifact directory and a matching revision
subdirectory. The tool verifies artifact SHA-256 checksums and embedded
revisions before interpreting the native reports; the manifest is never
trusted merely because a path was supplied. `--manifest` cannot be combined
with `timings --last N` for N greater than 1.

The `results` output also records per-run stage exit codes and their archived
log paths. `failures` and `compare` include nonzero stages, even if the native
report is absent or reports zero non-successes. The JSON fields `non_success_count`,
`failure_count` and `execution_error_count` distinguish the aggregate and its
components; diagnostic records are under `diagnostics`. Historical aggregate
`error_count` is interpreted as non-successes, never execution errors.
Unavailable split counts remain `null` (not zero); an absent stage is not evidence that it passed. Expected
negative-probe runs are excluded from this primary-run analysis. Stage log
paths refer to members of the verified provider ZIP, not local extracted files.

## REST authentication

Use a GitHub fine-grained personal access token scoped to the repository with
**Actions: read**; set `GITHUB_TOKEN` (or `GH_TOKEN`). GitLab uses a token with
**read_api** scope; set `GITLAB_TOKEN`. SSH keys do **not** authenticate the
REST APIs. Tokens are read only from the environment, never passed as CLI
arguments or included in the manifest. Tokens must not be committed to Git.

An example using a session-local environment and interactive prompts:

```sh
read -rsp 'GitHub token: ' GITHUB_TOKEN; echo; export GITHUB_TOKEN
read -rsp 'GitLab token: ' GITLAB_TOKEN; echo; export GITLAB_TOKEN
python3 ci/download-artifacts.py list
python3 ci/download-artifacts.py download
unset GITHUB_TOKEN GITLAB_TOKEN
```

A successful `artifacts_inventory` is not proof of artifact-download
permission: public GitHub artifact metadata may be listed without credentials,
while downloading the ZIP requires authorization. If a ZIP download returns
HTTP 401/403, check which token is present without displaying its value:

```sh
for var in GITHUB_TOKEN GH_TOKEN GITLAB_TOKEN; do
    if [ -n "$(printenv "$var")" ]; then
        printf '%s: configured\n' "$var"
    else
        printf '%s: not configured\n' "$var"
    fi
done
```

If `GITHUB_TOKEN` is set, it takes precedence over `GH_TOKEN`; an expired or
underprivileged `GITHUB_TOKEN` can therefore mask a working `GH_TOKEN`.
Download errors distinguish missing credentials, rejected credentials, and
errors from redirected artifact storage. No token, response body, or signed
redirect URL is printed. To diagnose GitLab independently, use
`artifacts_download full -- --provider gitlab --branch master --mode latest`.

The GitHub API artifact download is a short-lived HTTPS redirect; the
implementation does **not** forward credentials to redirected storage hosts.
All network requests time out. HTTP API endpoints are accepted only for
loopback regression tests.

When both providers are requested, the downloader refuses mismatched revisions
and missing profiles. Artifact availability depends on retention and token
permissions. Read-only REST metadata requests are retried for temporary DNS/connection
failures, HTTP 429/5xx responses, and invalid JSON (for example an unexpected
HTML gateway response). There are at most four attempts with 1-, 2- and
4-second backoffs. Warnings identify the provider and request path but never
print an API response body or credentials. Persistent errors still abort the
operation; failed downloads leave the previous `latest.json` selection intact.
A later invocation can continue without corrective action once connectivity
returns. The `latest-wait` mode polls pipeline status until completion, but
does not retry missing or expired artifact archives after pipeline completion;
investigate the run instead.

The output directory is ignored by Git and Docker. Do not treat artifacts from
untrusted builds as executable programs. `report` lists manifest metadata;
`verify` checks archived files and checksums, not software correctness.

## `workflow` integration

The target is defined under `configured-workflows`. The following are the
intended operations (use the invocation prefix of your installed automation
workflow command):

```sh
automation-workflow ci artifacts_list
automation-workflow ci artifacts_download latest-successful
automation-workflow ci artifacts_download a12a68e57552
# Wait for this checkout's revision to finish on both CI providers:
automation-workflow ci artifacts_download docker -- --mode latest-wait
# Same, using the positional alias:
automation-workflow ci artifacts_download latest-wait -- --profile docker
automation-workflow ci artifacts_verify
automation-workflow ci artifacts_report
```

By default, the artifact tooling now queries the branch checked out in the
source repository (`git branch --show-current`). A detached HEAD falls back to
`ci_artifacts.branch`; `--branch NAME` always overrides the selection. This
prevents reporting `not-found` for a new `master` commit while silently
querying an old integration branch. `status` preserves its nonzero exit code
for failing or missing runs, and `not-found` means that no API result matched
that SHA on that branch, **not** proof that CI never started.

For investigations of pipelines that have **already finished with failures**,
use `--mode latest` (the default `latest-successful` intentionally omits such
runs). `latest-wait` pins the checked-out HEAD and polls for future or ongoing
executions; do not use it to inspect a different branch or older run.

The `automation-workflow` command-line parser reserves option-looking arguments
for itself. Separate the `workflow` target/operation from the downstream command's
options with `--`:

```text
automation-workflow ci <operation> [positional-selector] -- [downloader options]
```

The separator is consumed by `workflow`; it is **not** passed to
`ci/download-artifacts.py`. It is only needed when forwarding options such as
`--provider`, `--mode`, `--run-id`, `--name`, or `--id`. Bare operations and
positional selectors (for example `artifacts_download docker`) work without it.
When invoking the standalone `python3 ci/download-artifacts.py`, do **not** add
this separator.

The wrapper schedules the standalone Python command using
`execute_command_array`. It does not issue HTTP requests during configuration
loading, and retains dry-run semantics. The current working directory must
be inside the source checkout for `git rev-parse --show-toplevel` to resolve.

## Offline regression tests

The following tests use a loopback HTTP server, mock responses, and disposable
ZIP fixtures. They never contact GitHub/GitLab and do not require API tokens:

```sh
python3 ci/tests/test-download-artifacts.py
python3 ci/tests/test-workflow-artifacts.py
```

The shared `ci/test.sh` executes them before the build and the `vigilia`
regression suite, preserving separate stage logs.

## Flexible job and Docker-pilot selection

The default download profile is `full`, because routine trusted-branch
pipelines no longer repeat the smoke, regression or focused Docker subset.
Use `--profile smoke`, `--profile regression`, or `--profile docker` for
historical or explicitly requested jobs; the provider's latest run may not
contain those artifacts. To investigate completed failing full pipelines, use
`--profile full --mode latest --revision FULL_SHA` or an explicit run ID.
Reserve `latest-wait` for pending executions of a revision that has not yet
finished. Save the failed SHA **before** applying diagnostic patches: once new
commits are created, the checkout's HEAD no longer identifies that old run.

The new `inventory` operation queries the jobs/artifacts available in a
specific completed run. Its output contains the provider-specific IDs,
artifact/job names, status, availability and sizes. It does not download files.

```sh
# Inspect most recent completed runs, including failed Docker pilots.
automation-workflow ci artifacts_inventory -- --provider github --mode latest
automation-workflow ci artifacts_inventory -- --provider gitlab --mode latest

# Download both Docker pilot artifacts at the latest completed common revision,
# whether the jobs passed or failed. This may be an older revision.
automation-workflow ci artifacts_download docker -- --mode latest

# Wait for the current HEAD on both providers (including failed pipelines),
# then retrieve the Docker evidence; never silently choose an older revision.
automation-workflow ci artifacts_download docker -- --mode latest-wait

# Set the wait timeout (seconds) and poll interval (seconds).
automation-workflow ci artifacts_download docker -- --mode latest-wait --wait-timeout 3600 --poll-interval 20

# Explicit revision (full SHA): usable even from another checkout's HEAD.
automation-workflow ci artifacts_download docker -- --mode latest-wait --revision "$(git rev-parse HEAD)"

# Select one provider and one profile.
automation-workflow ci artifacts_download docker -- --provider github --mode latest

# Select a specific GitHub run and artifact ID (from inventory).
automation-workflow ci artifacts_inventory -- --provider github --run-id 123456789
automation-workflow ci artifacts_download -- --provider github --run-id 123456789 --id 987654321

# Select a specific GitLab pipeline and job ID (from inventory).
automation-workflow ci artifacts_inventory -- --provider gitlab --run-id 123456789
automation-workflow ci artifacts_download -- --provider gitlab --run-id 123456789 --id 987654321

# Name patterns are applied to GitHub artifact names / GitLab job names.
automation-workflow ci artifacts_download -- --mode latest --name '*docker-pilot*'

# All available ZIP artifacts in the selected completed run(s).
automation-workflow ci artifacts_download all -- --mode latest

automation-workflow ci artifacts_verify
automation-workflow ci artifacts_report
```

The standalone `python3 ci/download-artifacts.py` supports identical options.
New CI archives include a full `ci-results/` SHA-256 inventory, covering logs,
execution environments and all nested reports. The downloader validates this
seal automatically when present. To refuse legacy archives without an outer
seal, use `automation-workflow ci artifacts_verify -- --require-ci-seal`.
To authenticate a signed archive, additionally supply `--ci-public-key` with
an independently trusted Ed25519 public key. See
[complete CI evidence](CI-EVIDENCE.md) for signing and verification examples.
Use only one of `--profile` (repeatable), `--name` (repeatable), `--id`
(repeatable), or `--all`. `--id` requires one `--provider` and `--run-id`;
`--run-id` refers to a **GitHub Actions workflow run** or a **GitLab
pipeline**, not to a GitLab job. For an individual GitLab job use `--id`.
A named profile may be `smoke`, `regression`, `docker` or `full`. The names for these
profiles are customizable under `github.artifact_names` and `gitlab.job_names`
in the YAML configuration. `--all` has a safety limit of 50 archives per run.

Custom selections of the same source revision use separate `manifest-*.json`
and `workflow-vigilia-ci-*-*.zip` filenames, so retrieving one failed Docker
job does not overwrite an existing smoke/regression evidence bundle. The
`latest.json` pointer follows the most recently completed download; `verify`
and `report` operate on that selection.

When a failed job has no `environment.txt`, the archive can still be retained
and verified for ZIP integrity and checksum, but its revision is only
corroborated by the CI provider's authenticated API; the manifest records
this distinction. `inventory` may report `available: false` for jobs that
produced no artifacts. In that case inspect the job log in the provider UI.

Find the most recently produced combined archive for sharing:

```sh
python3 - <<'PY'
import json
from pathlib import Path
root = Path('ci-artifacts')
pointer = json.loads((root / 'latest.json').read_text())
print(root / pointer['bundle'])
PY
```

## Unfiltered full knowledge-base profile

The separate `full` CI jobs run **one unfiltered `vigilia` invocation** with
`VIGILIA_TEST_PROFILE=full` and `VIGILIA_ALLOW_FULL=1`, using the same module
selection as plain `bin/vigilia` on a suitably provisioned machine. Unlike
`ci/docker-suite.modules`, the full profile is **not a maintained test list**:
new specifications are discovered automatically. The full invocation keeps
ordering/side effects between the `20_preparation` and
`25_preparation_checker` modules and image creation dependencies intact.

The 22-module serial Docker suite remains a separate, previously validated
regression. Full CI results may fail on the first attempts if older fixtures
need maintenance; those are real failures and do not cause assertions to be
silently skipped.

To retrieve full-suite artifacts (including failed jobs):

```sh
automation-workflow ci artifacts_download full -- --mode latest-wait --wait-timeout 7200
automation-workflow ci artifacts_verify
automation-workflow ci artifacts_report
```

The default download profiles **remain** smoke and regression. A full run can
take longer than the downloader's default 30-minute polling timeout; set
`--wait-timeout` accordingly. Both providers upload full-suite evidence on
failure. Only the trusted integration branch runs the privileged full jobs.

## Read archived CI logs

`ci logs` is a read-only operation over locally downloaded artifacts. It
verifies the selected manifest and archives before listing or reading logs;
it does not require a valid native report and does not extract ZIP members.

```sh
automation-workflow ci logs
automation-workflow ci logs github report-counters
automation-workflow ci logs gitlab make-check
automation-workflow ci logs github run_harness.sh.log -- --contains '*** Error' --tail 200
```

The first command lists archived log paths, sizes, provider, profile and
archive identity. Select a provider and exact stage stem, basename or full
archive member path to obtain JSON containing a text excerpt. All matching
runs are retained (including serial Docker runs), rather than choosing an
arbitrary log. The default is the last 100 lines/fragments; `--tail` accepts
1..2000. `--contains` searches the entire log for literal text and returns
matching fragments by default. Add `--context N` (0..100) to include adjacent
fragments before and after each match; overlapping windows are merged.
`--tail` bounds the combined matching and context fragments, so older
windows may be truncated. Each excerpt is bounded to
64 KiB of original bytes, with a truncation flag; UTF-8 decoding replaces
invalid bytes. Expected negative-probe logs are excluded. Archived log text
is untrusted data and may contain sensitive information: review before sharing.

Use `--manifest PATH` to pin a historical selection without modifying
`latest.json`, `--profile docker` for Docker runs, `--require-ci-seal` to
require an outer seal, or `--ci-public-key PATH` to require its signature
against a trusted public key. An ordinary archive checksum is not proof of
authenticity. The standalone command is `python3 ci/report-analysis.py logs`.

## Retrieve failure logs

```sh
automation-workflow ci failure_logs
automation-workflow ci failure_logs -- --provider github --tail 200
automation-workflow ci failure_logs -- --manifest ci-artifacts/FULL_SHA/manifest-ID.json
```

This returns the failed stages, native assertion details, and associated
bounded log excerpts. For a failed `make-check` or native assertion, it also
looks for `run_harness.sh.log` and `test-suite.log` in the same run; it first correlates native report error IDs and messages with the harness's
`*** Error <id>: <message>` and `*** Failure <id>: <message>` diagnostics. By default, ten adjacent fragments
on either side are included (`--context N` overrides this). Matched and
unmatched assertion IDs describe the complete searched log, not necessarily
all the retained fragments. If no anchors match, generic `*** Error` or `*** Failure` matches
or the tail are returned as explicitly unattributed context; expected errors
may occur there. `--contains TEXT` overrides assertion correlation. Adjacent
log text is contextual evidence, not proof of causal attribution. Missing expected logs are explicitly listed. For failures with
no recorded failing stage, available bootstrap/run logs are labelled as
unattributed context, not evidence of a particular cause. Expected negative
probes are excluded. A successful selection returns an empty failure list.
Within a run, identical nonempty native harness excerpts (including their
selection and truncation metadata) are displayed once. `also_in` records the
alternate log path and original byte size; this does not assert that the full
logs are identical. Distinct excerpts are retained, and `ci logs` still lists
and reads each original member independently.

## Consolidated offline diagnostics

```sh
automation-workflow ci diagnose
automation-workflow ci diagnose -- --manifest ci-artifacts/FAILED_SHA/manifest-ID.json
automation-workflow ci diagnose -- --baseline-manifest ci-artifacts/GOOD_SHA/manifest-ID.json
automation-workflow ci diagnose -- --provider github --no-baseline --tail 200
```

The JSON result includes provider/run identity, archive verification status,
outer CI seal and trusted signature status, native report counters, recorded
stage exit codes, failed assertions, bounded diagnostic logs and the slowest
assertion groups. Missing providers are identified explicitly. The command
never modifies the artifact selection or contacts a provider. Exit zero
means the diagnostic operation completed, not that CI passed: check the
`assessment`, `failures` and evidence status. Existing `ci status` remains the
provider-status check.

By default, the comparison baseline is the nearest locally downloaded
successful first-parent ancestor of the selected revision, requiring the same
profile and requested providers, finished native reports, zero native errors
and recorded zero overall exit codes. Search is bounded to 1000 ancestors
and 50 manifests. Invalid or incomplete candidates are reported and skipped.
A baseline is unavailable if the relevant source history/artifacts are
missing. Supply `--baseline-manifest PATH` to select an explicit verified
successful revision instead (invalid explicit selections fail); use
`--no-baseline` to disable discovery. Download time is not used to infer
commit chronology. The per-provider deltas aggregate native report counts and
elapsed durations; in multi-run suites these are sums, not job wall-clock
measurements. Differences are observations, not proof of regressions or
performance anomalies. The current command does not invent timing data for
stages without recorded durations, or infer missing stage dependencies.

As for `logs` and `failure_logs`, `--require-ci-seal` requires an outer seal
and `--ci-public-key PATH` authenticates every selected manifest's archives
against a supplied trusted key (including the baseline, if used). A signature
without a trusted key is reported as present-unverified. None of these
operations approves a safety claim or implies complete test coverage.

### Interactive presentation and export

JSON remains the default. All seven report-analysis operations (`results`,
`failures`, `compare`, `timings`, `logs`, `failure_logs`, `diagnose`) accept
`--output FILE` to write their output to a new file without printing its
contents. The `logs`, `failure_logs` and `diagnose` operations also accept
`--format text` for multiline terminal output and `--summary` to omit excerpts
and verbose stage/timing details. The other four operations export JSON only.
For example:

```sh
automation-workflow ci diagnose -- --format text --summary
automation-workflow ci failure_logs -- --format text
automation-workflow ci diagnose -- --output /tmp/diagnosis.json
automation-workflow ci timings -- --top 36 --output /tmp/timings.json
automation-workflow ci compare -- --output /tmp/comparison.json
```

Summary mode retains failure assertions, failed stages, evidence status and
comparisons, but does not read log excerpts; it cannot be combined with
`--contains`. Output files are created with owner-only permissions (subject
to umask), outside the downloaded artifact directory, and existing paths are
not overwritten. Text output escapes control characters except newlines and
tabs; logs remain untrusted and may contain sensitive material. JSON remains
suitable for machine consumption. No evidence or selection is modified.

### Structured stage timing and outcomes

New shared harness runs include `ci-execution.json` in the outer evidence
inventory. `ci results` exposes the recorded stage plan, outcomes, dependency
conditions and timings. `ci failures` and `ci failure_logs` separate failed
stages from blocked, not-run, cancelled and live/unfinalized stages.
`ci diagnose -- --format text --summary` includes state counts. Historical
archives without the record expose `stage_source: legacy-exit-codes` and do
not infer unobserved stages or timing values.

`ci timings -- --top 10` reports both the slowest native modules (assertion
seconds) and the slowest completed shared harness stages (monotonic seconds).
`ci compare` adds cross-provider stage timings; `ci diagnose` compares stage
measurements with its chosen baseline. Stage timing deltas require equal,
fully timed run and selection coverage; missing timing is null, not zero. Selection, runner
hardware, Docker cache state and other environment differences can affect
these observations. Neither duration is the provider's end-to-end job time.
See [execution metadata](EXECUTION.md) for the scope of the record.
