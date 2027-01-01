# Shared CI entry point and reusable test tags

For the deployed provider/job architecture, security boundaries, full-suite
execution and artifact flow, see
[CI/CD architecture and operation](../docs/ci-cd-architecture.md).

## Execution profiles

`vigilia` tags are **generic selection metadata**, not an exclusive CI feature.
The `ci:` namespace identifies runner suitability; existing `manual` tags
remain valid, and `tutorial` (or other topical tags) may later select source
material for documentation conversion.

| Profile | Tag filter | Environment |
| --- | --- | --- |
| `smoke` | `ci:smoke` | No Docker; fast hosted jobs |
| `regression` | `ci:regression` | No Docker; includes smoke plus broader checks |
| `full` | No tag filter | Dedicated disposable runner and Docker daemon |

The full profile is not enabled implicitly in local `ci/test.sh` runs. It
requires `VIGILIA_TEST_PROFILE=full VIGILIA_ALLOW_FULL=1` and a disposable
execution environment. The full CI jobs are the **only automatic jobs on selected trusted branch pushes**.
As a historical baseline, both providers passed 36 modules / 256 enabled
assertions at revision `43bb8aa85c76`; current counts and results must come
from the execution evidence for the revision being evaluated. Do not run the full suite
against a shared Docker daemon; tests reuse container and image names.

After configuring and installing dependencies, run:

```sh
VIGILIA_TEST_PROFILE=smoke ci/test.sh --test-only
VIGILIA_TEST_PROFILE=regression ci/test.sh --test-only
```

For a fresh disposable CI runner, omit `--test-only`:

```sh
ci/install-dependencies.sh
VIGILIA_TEST_PROFILE=smoke ci/test.sh
```

`--test-only` skips Autotools generation, configure, build and installation.
Its correctness depends on using installed software that corresponds to the
checked-out revision.

The old explicit-regex interface remains supported for targeted reruns:

```sh
VIGILIA_REGEX_SELECTOR='20_vigilia/13_inspection_exit_code\.module\.yml$' \
    ci/test.sh --test-only
```

When a profile is selected, `VIGILIA_REGEX_SELECTOR` is optional and defaults
to `.*`. If explicitly provided, the regex and the profile tag are combined
using logical AND; this is useful for narrowing a failing profile run.

The profile names are mappings maintained by `run_harness.sh`, not built-in
constraints on the specification format. `--tags` can also be used for
`manual`, `tutorial`, `security`, subsystem names, or other classifications.

## Keep temporary directories outside evidence

Native execution, publication and sweep commands deliberately refuse to write
inside retained evidence, including beneath ancestor directories with native
report marker files. Copying `run.json`, `results.jsonl` or a manifest directly
into `/tmp` can make unrelated temporary workspaces look like descendants of
an evidence directory. Keep diagnostic copies in a dedicated directory, e.g.:

```sh
export_dir=$(mktemp -d "$HOME/vigilia-diagnostics.XXXXXXXX")
cp -a "$evidence/run_harness.sh.log" "$evidence/report" "$export_dir/"
```

If a diagnostic unexpectedly identifies `/tmp` as protected evidence, inspect
marker files at that level and relocate only confirmed loose diagnostic copies
(or relocate the complete evidence directory as a unit). Do not remove
unidentified files, modify a sealed report, or bypass the protection checks.
Alternatively, use an existing unprotected directory as `TMPDIR` for the
local test run. The report quality gate distinguishes non-success counts,
assertion failures and execution errors; historical reports remain readable.

## Tag hierarchy and documentation

Use the YAML array spelling `tags`, including for individual command tests:

```yaml
name: example.t
tags: [ci:smoke, ci:regression, manual]
command_definitions:
  - description: Fast example included in the manual
    command: /bin/true
    command_tests:
      - description: Exit successfully
        exit_code: 0
  - description: Extra regression command
    tags: [ci:regression]
    command: /bin/true
    command_tests:
      - description: Regression-only assertion
        exit_code: 0
```

The module must explicitly match a requested tag. Untagged children inherit
their selected parent's tags. Explicit child tags restrict selection at that
level; they do **not** automatically union with parent tags. Multiple `--tags`
options are alternatives (OR). Duplicate requested tags are harmless. Only
`tags` is valid, and its value must be a YAML array. The removed singular `tag`
key is rejected with an error, even without a tag filter.

Inspection and documentation output also honor these tags; for example:

```sh
bin/vigilia --tags manual --show-command-tests
bin/vigilia --tags tutorial --show-modules
```

These commands perform selection without executing tested commands. Tags
select the source material; conversion into a complete manual or tutorial
with ordering, narrative and cross-references is a separate concern.
Selecting a tag does not itself guarantee that its module contains
publication-ready content.

## Build and installation

The full CI entry point runs autogen, configure, make, `sudo make install`,
and make check. It explicitly sets `CPAN_INSTALL_STRICT_TESTS=1` **inside**
the elevated installation environment. Bundled CPAN `make test` failures
therefore stop installation rather than being logged as warnings. Outside
CI, ordinary installations retain their permissive behaviour. Modules
already installed at the required version are skipped and not retested.

Never run untrusted project code with elevated access on a shared host.
Run only one job at a time per checkout and system installation.

## Strict CPAN test regression

In non-focused mode, the shared CI stage plan runs
`ci/tests/test-cpan-install-strict.sh` before build or installation. See
[execution metadata](EXECUTION.md) for the authoritative stage plan and
execution semantics. It uses a temporary fixture tarball and mocked `make` and
`sudo` commands; it does not install packages, access the network, or modify
the host. It covers default warning behavior, explicit strict/permissive
settings, a successful test run, and failing build, test, and install steps.
The `cpan-regression.log` and `.exit-code.txt` files are retained in the
run evidence. This smoke test also runs with `--test-only`.

## Native preliminary regression library

Four preliminary regression stages execute through native `vigilia` after
build/install and the direct selector and report-counter gates. The remaining
bootstrap and independent validator regressions still run directly before
build. The native suites run once per ordinary CI invocation; they are not
part of the main smoke, regression or unfiltered full specification library,
and focused runs skip them. They remain prerequisites of `make-check`.

To inspect the separate library without running tests:

```sh
bin/vigilia --config-filename ./ci/preliminary-vigilia.config \
    --tags ci:preliminary --show-command-tests
```

To exercise a single suite and apply the existing independent report validators
without invoking the full CI lifecycle (run from the checkout root):

```sh
root=$(mktemp -d)
bash ci/run-preliminary-specification.sh artifact-workflow "$root/artifact-workflow"
bash ci/run-preliminary-specification.sh knowledge-authoring-regression "$root/knowledge-authoring-regression"
bash ci/run-preliminary-specification.sh workflow-export-sh-regression "$root/workflow-export-sh-regression"
bash ci/run-preliminary-specification.sh workflow-python-cache-regression "$root/workflow-python-cache-regression"
bash ci/run-preliminary-specification.sh report-analysis-regression "$root/report-analysis-regression"
```

The authoritative native stage inventory is `NATIVE_PRELIMINARY` in
`configured-workflows/ci_stage_plan.py`; the commands above are examples for
the current revision. Use a new report directory for each invocation. The original Python test
suites remain independently runnable for diagnosis. One native assertion
represents each suite; the detailed unittest output remains in the stage log.
Each successful native stage must also pass the existing report, JUnit and run
metadata validators. Failed or incomplete native reports are retained.

The stage IDs are unchanged, but their new dependency on the installed engine
means earlier bootstrap/selection failures block their execution. If a native
preliminary stage itself fails, `--continue-independent` permits the other
eligible native preliminary stages to run, but cannot unblock `make-check`.

Reports are stored at `run.*/preliminary-reports/<stage>/`, with `report.yml`,
`junit.xml`, `run.json` and `results.jsonl` when generated. They are included
in the hosted outer evidence inventory, not the main `report/` seal or main
report counters. The current provider-specific JUnit publication paths have
not changed; visualization of these additional reports is deferred.

## Focused Docker module suite (opt-in)

`ci/docker-suite.modules` is intentionally **empty**. The full CI job already
executes the entire knowledge base. Use `ci/docker-suite.sh` only for an
explicitly selected investigation, by passing one or more `--module PATH`
arguments, setting `VIGILIA_DOCKER_MODULES` to comma-separated paths, or
setting `VIGILIA_DOCKER_MODULES_FILE` to an alternative newline-delimited file.
A missing selection is an error: the focused job must never silently report
success without running tests. The same specifications remain in the full
suite; neither list nor tag assignment affects full discovery.

Use `bin/vigilia-modules` to list exact-selectable paths, or repeat `--module
PATH` with that command to validate the entire selection without loading the
executor. It shares `vigilia`'s discovery and exact-path validation, including
before the bundled engine dependencies are installed. For configuration-aware
inspection use `bin/vigilia --show-modules`.

The focused runner delegates selection to that companion and serial execution
to the `workflow` local stage runtime. It isolates each module's evidence and
continues after ordinary failures; it uses `ci/test.sh` as its quality gate. GitHub
provides focused runs via the manual **Run workflow** input; GitLab provides
a manual Docker job in a manually started pipeline. On routine trusted pushes,
only `full` runs. GitHub retains a single regression job on pull requests
as a non-Docker check. See `docs/ci-docker-pilot.md` for examples.

## Evidence and exit status

Each invocation creates a fresh `ci-results/run.XXXXXX/` directory, or one
under `CI_RESULTS_DIR` if supplied. Use an absolute external results directory
or the default excluded directory; do not put evidence into other paths in
Docker build contexts. Keep the whole run directory as a CI artifact even
on failure. Review reports and logs before sharing them; they may contain
command output or sensitive data. The script does not upload artifacts.

- `environment.txt`: revision, OS, selector and build mode.
- `<stage>.log` and `<stage>.exit-code.txt`: complete output and status per stage.
- `report/report.yml` and any native assertion diagnostics.
- Automake's `run_harness.sh.log`, `.trs` and `test-suite.log` (when produced).
- `exit-code.txt`: overall exit status for normally terminated invocations.

Success requires both a successful `make check` and a valid native report
with `global.status: Finished`, a positive executed command-test count and
zero errors. A failed `make check` retains its original status; a missing or
invalid report also prevents success. On failure after `make check` starts,
CI prints the paths of available native diagnostic files. The report gate
lists up to 20 native diagnostic IDs and module names and, when available,
the separate assertion-failure and execution-error counts. It does not print
command output or diffs. For detailed diagnosis, examine the current run's
`run_harness.sh.log` and `report/report.yml` or select unsuccessful records
from `report/results.jsonl`; the stage-level `make-check.log` alone may not
identify the failing tests. Hard kills or runner loss may prevent final
evidence collection. CI platform artifact upload is configured separately.

The hosted jobs also seal the **entire** `ci-results/` tree after final
Docker/dependency diagnostics and before artifact upload. The outer seal covers
job-level logs outside each `run.*/report/` directory. For independent ZIP
verification and optional Ed25519 signatures, see
[complete CI evidence](CI-EVIDENCE.md). The single-report seal remains intact.

## Full-suite safety and execution

The unfiltered `full` profile is the **authoritative automatic CI job on
trusted `master` and `ci/regression-integration` pushes**, not an extension of
the smoke/regression matrix. Both providers have executed it successfully.
Some specifications use fixed container names, shared images and cleanup
operations; use an isolated, disposable runner and a dedicated Docker daemon,
never a shared workstation. See
[CI/CD architecture](../docs/ci-cd-architecture.md) and
[execution prerequisites](../docs/test-specification-prerequisites.md).

See [structured execution metadata](EXECUTION.md) for the shared harness record.
