# `vigilia` user guide

[Documentation](../README.md) · [Installation](../installation.md) · [`workflow` user guide](workflow.md)

`vigilia` describes what an application is supposed to do and checks that
independently when you run it. This guide uses a local command, plain text
and YAML, with no numerical processing, Docker or AI dependency.

For a generator-first approach, see [native knowledge authoring](knowledge-authoring.md).
The examples below deliberately expose the source format.

## 1. Create a test project

Use a fresh directory, not an existing project. To scaffold a library with a
commented configuration and initial module, review and use:

```bash
vigilia configuration-create --help
vigilia configuration-create greeting demo greeting-template
```

The generated template is a starting point, not a fully specified passing
test. Inspect and replace its example assertions before running it. The
following independent exercise instead creates a minimal complete project
directly, so the expected behavior is explicit.

## 2. Write the first specification

Run the marked blocks together in a fresh directory, or use the
[document runner](../document-workflows.md#operations) with its disposable
HOME and workspace.

<!-- workflow: id=specification tags=tutorial,local,ci:smoke,ci:regression -->
```bash
mkdir -p vigilia/specifications
cat > vigilia.config <<'PERL'
return {
    core_directory => './',
    description => 'Basic greeting verification',
    html_output_directory => './manual-html',
    package => {name => 'greeting', version => 'demo'},
};
PERL
cat > vigilia/specifications/greeting.module.yml <<'YAML'
---
name: greeting.module.yml
description: Greeting product specification
documentation:
  purpose: The greeting command produces the required greeting.
tags: [tutorial, audience:user]
command_definitions:
  - description: Read the greeting
    command: /bin/cat
    arguments: [greeting.txt]
    command_tests:
      - description: Required greeting and successful termination
        read: {exact: hello from workflow}
        exit_code: 0
        timeout: 5
YAML
printf '%s' 'hello from workflow' > greeting.txt
```
<!-- workflow: end -->

The configuration identifies the project and its specification root. The
module contains command definitions, each containing one or more assertions.
The command describes the product operation on which the tests operate.
An expected string must express the requirement, not just the current behavior.

## 3. Inspect and verify

<!-- workflow: id=pass tags=tutorial,local,ci:smoke,ci:regression -->
```bash
vigilia-modules --module greeting.module.yml
vigilia --show-command-tests --reporting-directory inspection
vigilia --module greeting.module.yml --console-type linear \
    --output-xml-junit --reporting-directory report-pass
vigilia-validate-junit report-pass/junit.xml
vigilia-validate-run-metadata report-pass/run.json
```
<!-- workflow: end -->

Inspection does not run the tested command. A standalone module can be selected
by its exact path relative to the specification library. Use `--show-modules`,
`--tags tutorial`, or a Boolean `--tag-query 'tutorial AND audience:user'`
for more selection options; see the [tag guide](../tag-query.md).
Keep separate report directories for distinct invocations; do not use an old
report directory to retain evidence from a new invocation.

The `status` and `multiplexer` consoles show completed runtime assertions and
pending selected assertions in the `Information` row, for example:

```text
Information: 1 test(s) executed, 2 pending; 0 failure(s), 0 error(s) encountered
```

The pending count excludes statically filtered and disabled assertions and
is reduced when a selected assertion completes or is blocked by failed
harness preparation. Blocked assertions are shown separately. With an explicit
context-path filter, the exact pending count is not known before traversal;
the console displays `unknown pending` until traversal finishes. If selected
assertions remain unprocessed at completion, they are identified as not
executed rather than counted as pending. The legacy progress bar, linear
transcript and structured report counters retain their existing semantics.

## 4. Understand the basic assertion types

| Declaration | Meaning |
| --- | --- |
| `read: ready` | Read until literal text occurs in PTY output |
| `read: ['-re', 'error [0-9]+']` | Match a regular expression |
| `read: {exact: ready}` | Compare complete remaining stream at process exit |
| `exit_code: 0` | Check termination status (can expect nonzero) |
| `write: Ada` | Send input and a newline to the application |
| `timeout: 5` | Bound waiting for the assertion |
| `read: {application_output_file: result.txt, expected_output: ready}` | Compare an artifact |

The PTY combines stdout and stderr. Exact output waits for termination, is
not a substring comparison and should be the first and final output assertion.
Do not place a subsequent interactive input step after it.
For interactive prompt/response, regex and file examples, see the
[specification tutorial](../tutorials/vigilia-specification-development.md).

## 5. Detect and diagnose a regression

<!-- workflow: id=regression tags=tutorial,local,ci:smoke,ci:regression -->
```bash
printf '%s' 'unexpected greeting' > greeting.txt
if vigilia --module greeting.module.yml --console-type linear \
    --output-xml-junit --reporting-directory report-fail; then
    echo 'Unexpected success' >&2
    false
else
    test "$?" -eq 1
fi
test -f report-fail/report.yml
```
<!-- workflow: end -->

A failure is a recorded mismatch. An error is an inability to perform a
valid assertion (for example failed acquisition or malformed specification).
The tested application's nonzero exit is not necessarily a failure if that
exit was expected. A valid JUnit XML file can still record failures.
Inspect `report.yml`, `results.jsonl`, `run.json`, optional `junit.xml` and
per-test expected, seen and diff artifacts in the report directory. The default
multiplexer console also writes `linear_log.txt`, a chronological transcript
whose path is announced at startup and completion. Follow it from another
terminal with `tail -f report_workflow-automation-engine/linear_log.txt` (use
your project's actual report directory). Linear and status console test runs
without a transcript do not advertise one. Image preparation retains its own
transcript in every console mode.

Each execution owns its report directory until completion. Use a distinct
`--reporting-directory` for nested or concurrent executions and for specification
inspection (`--show-*`), which also generates a report. `vigilia` refuses a
conflicting active directory rather than deleting its contents. An empty sibling
`*.vigilia.lock` file may remain after the run; it is a coordination file, not a
report artifact, and must not be deleted while processes may be using it. A new
ordinary run may still replace an inactive report, so retain previous evidence
in a separate directory. `report-summaries` and `template-selftest` do not
initialize execution reports or truncate their transcripts. See
[report tools](../vigilia-report-tools.md) and
[run metadata](../vigilia-run-metadata.md).

## 6. Maintain a specification, not just a snapshot of behavior

These native operations are useful when maintaining a declarative
library. See [knowledge authoring](knowledge-authoring.md). Consult the current help before using them on reviewed files.

| Command | Purpose and cautions |
| --- | --- |
| `vigilia configuration-create --help` | Create the initial configuration and module template |
| `vigilia module-create --help` | Add a named file-structured module; `--standalone` selects a single file |
| `vigilia command-add --help` | Add explicit expectations; observation requires `--capture --preview` |
| `vigilia command-update --help` | Propose replacement of one read assertion; `--apply` writes |
| `vigilia command-correct --help` | Propose a replacement from an existing error report; `--apply` writes |
| `vigilia module-update --help` | Reproduce an existing module in file-structured YAML (or requested format) |
| `vigilia module-renumber --help` | Renumber module definitions; review paths and links first |
| `vigilia report-summaries --help` | Locate earlier report summary files |
| `vigilia templates` / `vigilia author --help` | Discover offline patterns or interactively propose a test |
| `vigilia specification-validate --help` / `vigilia command-edit --help` | Check declarative sources or edit and validate |
| `vigilia specification-generate --help` | Optionally request a preview-only AI proposal from independent requirements |

For example, in a different reviewed scaffolded library:

```bash
vigilia module-create basics 'Basic expected behavior'
vigilia command-add basics --command 'printf ready' --description 'Reports readiness' \
    --expect-exact ready --expect-exit-code 0 --preview
```

This creates a file-structured module and previews its first command definition.
Remove `--preview` from `command-add` to write it. `--output-stdout` is also a
JSON preview, not raw YAML. Use `--standalone` with `module-create` if you
prefer the compact format used in the earlier hand-written tutorial.
Only explicit capture executes the external command, and capture always previews. Prefer independently specified `--expect-text`, `--expect-exact` or `--expect-exit-code`. Keep a clean Git
working tree, review diffs, independently establish the requirement and
re-run verification. Never correct a failed specification solely to make
a test pass. Restore the product when the requirement has not changed.

## 7. Generate a simple product user manual

<!-- workflow: id=manual-recover tags=tutorial,local,ci:smoke,ci:regression -->
```bash
vigilia --tag-query 'tutorial AND audience:user' --output-html \
    --output-concise manual --reporting-directory manual-inspection
test -f manual-html/index.html
printf '%s' 'hello from workflow' > greeting.txt
vigilia --module greeting.module.yml --console-type linear \
    --output-xml-junit --reporting-directory report-recovered
```
<!-- workflow: end -->

Open the generated manual in a browser. It contains selected expected behavior,
not proof that the product passed. The manual was generated even while the
product had the defect. To publish LaTeX or PDF, use the optional dependencies
documented in the [specification manual guide](../vigilia-specification-manuals.md).
Review the configuration and select only suitable audience tags.

Continue with [using the two engines together](using-workflow-and-vigilia.md),
the [technical tutorials](../tutorials/README.md) or the
[specification reference](../reference/vigilia-specifications.md).
