# Docker image preparation and recovery in `vigilia`

Docker image preparation is infrastructure, not an assertion about the
product under test. A failed preparation must never result in testing an
older container with the same name.

## Normal use

Run the test suite as usual, for example:

```sh
make check
```

For a focused investigation:

```sh
bin/vigilia --console-type linear --output-xml-junit \
    --module 40_workflow-automator/28_command_array_concatenation/summary.yml
```

The declarative Docker harness builds its image from its configured Dockerfile
and the current directory. `vigilia` checks the immutable image ID reported by the
builder against the local image and starts the test container using that ID,
not the mutable image tag. There is no automatic engine-wide image or builder
cache prune during preparation.

Use the announced live transcript and per-attempt Docker logs for diagnosis.
`images-build` creates a unique execution directory beneath the selected report
base; its persistent `.vigilia.lock` sibling is not another run directory.
Do not remove the lock while a process may hold it. Select actual directories
when enumerating `images-build.*`. See [report tools](vigilia-report-tools.md)
for finalized evidence validation.

### Debian and Ubuntu installation

An APT index is fetched in the same Docker RUN instruction as the upgrade or
installation that consumes it. The shared
`vigilia/specifications/dockerfiles/apt-install.sh` helper:

* treats a partial index update as a failure (`APT::Update::Error-Mode=any`);
* uses three APT acquisition retries (`Acquire::Retries=3`);
* uses noninteractive package installation;
* removes package indexes only after the operation succeeds.

A cached complete package-installation layer remains usable; a cache miss
cannot consume the stale index from a separate earlier layer. The example
feature-testing `Dockerfile.source_code` is built from a different workflow
configuration directory, so it implements the same transaction inline instead
of copying a helper outside its Docker build context.

This change does not pin package versions or base image digests. Network
outages, missing packages, incorrect Dockerfiles, package installation script
failures, retired distribution releases, and compiler failures can still
require an operator or specification change.

## Build policies

These options apply to the built-in Dockerfile-based harnesses, including
remote harnesses, and to the `images-build` command.

| CLI option | Environment default | Default |
|---|---|---|
| `--docker-build-cache normal\|no-cache` | `VIGILIA_DOCKER_BUILD_CACHE` | `normal` |
| `--docker-build-recovery apt\|none` | `VIGILIA_DOCKER_BUILD_RECOVERY` | `apt` |
| `--docker-build-pull` / `--no-docker-build-pull` | `VIGILIA_DOCKER_BUILD_PULL` (0/1) | 0 |
| `--docker-build-reuse` / `--no-docker-build-reuse` | `VIGILIA_DOCKER_BUILD_REUSE` (0/1) | 1 |

Explicit CLI values override the corresponding environment values. The
environment form is useful when invoking `vigilia` indirectly through
`make check`, e.g.:

```sh
VIGILIA_DOCKER_BUILD_CACHE=no-cache make check
VIGILIA_DOCKER_BUILD_RECOVERY=none make check
```

The normal policy uses Docker's layer cache. If a normal build fails with a
recognized APT download/index inconsistency (an APT fetch error with HTTP
404, hash mismatch, or unexpected file size), recovery `apt` makes **at most
one** additional build attempt with `--no-cache`. It does not retry general
Docker, compiler or provisioning failures. An initial no-cache build is not
retried. Pull policy is preserved across attempts; `--pull` is not implied by
`--no-cache`.

For example, to explicitly refresh the selected build and its base image:

```sh
bin/vigilia --docker-build-cache no-cache --docker-build-pull \
    --module 40_workflow-automator/28_command_array_concatenation/summary.yml
```

### Equivalent build reuse

Within a single `vigilia` invocation, results of equivalent image build requests
can be reused, including a failed result after its configured recovery attempts.
This avoids repeating the same failing build for numerous modules. The reuse
key includes the Dockerfile and build context paths/content, target image
name, Docker CLI environment and build policies. A successful result is
reused only if the current tag still resolves to its recorded immutable ID.
If context inputs change during a build, its result is not cached.

Context hashing includes untracked files and takes a conservative view of
Docker ignore rules: only simple positive exclusions are recognized for the
fingerprint, so unsupported patterns or negated rules may cause unnecessary
rebuilds rather than a false reuse. If context inspection cannot establish a
fingerprint, reuse is disabled for that request. For large or highly dynamic
contexts, `--no-docker-build-reuse` disables the additional hashing and
within-invocation result cache. Docker's own layer cache still applies.

A new invocation starts with no `vigilia` in-memory build results. If a
transient error persists after recovery, fix the cause and start a new
invocation rather than depending upon timing between test modules. Dockerfile
or image-name changes are distinct requests even when their harness identifier
is the same. Custom shell build clauses retain their original semantics during
test execution; the built-in recovery policy cannot safely infer their inputs.

## Prepare images without executing tests

```sh
bin/vigilia images-build \
    --module 40_workflow-automator/28_command_array_concatenation/summary.yml \
    --module 40_workflow-automator/32_specific-features-export-sh/summary.yml
```

Alternatively use the standard global-options-before-command form:

```sh
bin/vigilia --regex-selector '40_workflow-automator/.*specific-features' \
    --docker-build-cache no-cache images-build
```

`images-build` loads the same specification library and applies exact module
selection, regex selection, disabled/error flags and the existing tag filters
(`--tags` or `--tag-query`). It considers both module-level and command-level
Dockerfile harnesses, including remote harnesses. It deliberately does not
execute preparations, reparations, test commands, container launches, network
creation, snapshots, arbitrary custom build commands, or cleanup. As with other
inspection commands, the configuration and legacy executable Perl
specifications must be trusted: loading those files can itself execute Perl
code.

A prebuilt-image harness is skipped because it declares no build. An opaque
custom build or invalid declarative build fails rather than executing unknown
side effects. No matching buildable harness is a nonzero result. Test-output,
test-success-evidence, context-path, randomization and cleanup options are
incompatible with this command.

When two declared builds use the same image tag but different Dockerfiles,
the command reports that the later build replaces the tag. The original
layers can still be useful in the Docker cache. The command does not claim
that incompatible images can simultaneously occupy the same mutable tag.
The normal test run still verifies each requested image.

A fresh image-preparation report is created under an `images-build.*`
subdirectory of the configured reporting directory (by default a separate
`report_<package>-images-build/` tree). An existing test report is not deleted
or replaced. This command warms Docker's cache; a later `vigilia` process
still runs its own build/verification, rather than blindly trusting a tag
prepared in a previous invocation.

### Live output and console modes

`images-build` honors `--console-type` (or its explicit alias `--console`)
with the existing default, `multiplexer`. For example:

```sh
bin/vigilia images-build \
    --module 40_workflow-automator/28_command_array_concatenation/summary.yml \
    --console-type=linear
```

All three modes write a live `linear_log.txt` inside the new
`images-build.*` report directory. Its location is printed before
specification discovery. The console presentation differs:

| Mode | Console | Live transcript |
| ---- | ------- | --------------- |
| `linear` | Full Docker output and `vigilia` messages | Yes |
| `multiplexer` | Status display | Yes |
| `status` | Status display | Yes |

For image preparation, the two status-based modes are intentionally
equivalent because recording a transcript is independent of the display
mode. When redirected to a file or pipe, their console messages are plain
text instead of terminal cursor-control sequences. The status view shows
a bounded, sanitized preview of the latest Docker output; the transcript
and attempt log retain the original output, not merely that preview.
`vigilia` does not replay the full failed Docker output as an error message;
the error references the relevant attempt logs.

Overall progress counts completed image preparation requests (including
reused results and failed requests), not test assertions, successful
builds or percentages of Docker execution time. Prebuilt images are
skipped and excluded from that count. Phase messages identify discovery,
context fingerprinting, build attempts, recovery, immutable ID verification
and evidence recording. During a silent Docker build, a heartbeat provides
the elapsed time after 30 seconds without pipe output. Fingerprinting and
image inspection have phase notices, not fabricated progress percentages.

A Docker build can itself buffer output; streaming cannot display bytes
that Docker has not emitted. The same streaming Docker build engine is
used for normal test preparation. The existing `run-tests` console and
transcript policies remain in force.

Live logs must not enter the Docker build context, where a growing file
could change the build inputs or invalidate reuse. `vigilia` refuses a
Docker build if its live report directory lies inside the context and
cannot be shown to be excluded by the supported, conservative
`.dockerignore` rules (including Dockerfile-specific ignore files).
The standard repository excludes its `report_*/` directories already.
For other projects or custom report directories, choose a directory
outside the context (for example `--reporting-directory /tmp/vigilia-reports`)
or an explicit directory exclusion. Complex patterns, particularly
negated rules, may require choosing an external report directory.

## Infrastructure failure and blocked results

If a module or command harness fails to prepare:

1. `vigilia` records one infrastructure error for that failed preparation.
2. It does not make the failed harness active and does not execute its
   dependent commands/assertions (or call a successful-harness reparer for it).
3. Selected descendants that cannot run are marked **blocked**. The report
   distinguishes them from assertions that ran and failed. Disabled and
   selection-excluded descendants are not counted as blocked.
4. Independent modules and commands may continue; the overall exit code is
   nonzero even if their assertions pass.

An existing container may remain available for manual diagnosis after a
failed image build; it is not used as a fallback. `vigilia` cannot infer hidden
dependencies between separate specifications that refer to external state.
Run suites sharing fixed container names on an isolated Docker daemon,
serially, as before.

The native `report.yml` contains `blocked_preparations` and
`global.test_counters.blocked_totals` alongside the existing counters.
Processed/executed counters do not include blocked assertions. In
`results.jsonl`, an assertion blocked by preparation has
`status: "skipped"`, `blocked: 1` and a reason identifying the failed scope.
This keeps the existing result-journal schema and maps cleanly to the JUnit
`<skipped>` element. The separate infrastructure error maps to JUnit
`<error>`; it does not become an assertion failure or passing test. A
blocked assertion cannot satisfy a requirement coverage claim.

## Build evidence

The Docker build records in `report.yml` and (for test execution)
`run.json.environment.docker.builds` identify the module/scope, harness,
Dockerfile digest, configured tag, policies, immutable image ID on success,
completion status, and whether the result was reused. The actual attempts
record their raw exit/wait status, start time, duration, cache/pull flags,
and the reason for a recovery transition. Each completed attempt has a
relative log reference and SHA-256 digest/byte count under `docker-builds/`.
While an attempt is running, its bytes are flushed incrementally to a
private `build-NNNNNN-attempt-NN.log.partial` file. Finalization checks
the digest and byte count against the captured output and publishes the
corresponding `.log` without overwriting an existing log. The finalized
file is referenced by structured build evidence. Neither a `.partial`
file nor an orphaned log alone establishes a finalized build or test result.
A reused result references its earlier build ID rather than inventing a
second attempt or log. Failed preparation resource provenance stays
unavailable; `vigilia` does not inspect a stale container to stand in for it.

The independent `ci/validate-run-metadata.py` validator checks this optional
extension to the existing run.json schema and the attempt log digests. An
unrecovered build failure cannot produce valid successful run metadata.
Image-only preparation writes native build evidence, not a results journal,
JUnit report or successful test-run attestation. An interruption before a
build completes can leave a partial log and live transcript for diagnosis,
but may leave no finalized build record and is not successful execution
evidence. The logs are flushed to the filesystem as output arrives, not
guaranteed durable against a power failure. Build logs may contain paths or sensitive information
printed by Dockerfiles; review them before sharing.

## Regression tests

Docker build recovery and gating can be checked without a Docker daemon:

```sh
python3 ci/tests/test-docker-build.py
python3 ci/tests/test-docker-network.py
python3 ci/tests/test-run-metadata.py
```

The build regression also exercises the actual `vigilia` CLI with a fake Docker
executable when its normal Perl application dependencies are installed. Run
the usual Docker-backed tests on the target machine to validate package
installation and actual container behavior.

The Docker build test suite also uses gated fake subprocesses to verify
that transcripts, partial attempt logs, and console previews are observable
before the subprocess is released to finish. It checks recovery across split
output, idle heartbeats, interrupted and tampered logs, context exclusions,
and all three reporting modes. Full entry-point integration tests require
`vigilia`'s normal Perl application dependencies.
