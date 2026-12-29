# `vigilia` structured results, success evidence, and JUnit XML

## Architecture

`vigilia` records the final outcome of each executed **command_test** in an
incremental `results.jsonl` journal in its reporting directory. A command
with both an output assertion and an exit-code assertion is *one* test case.
The outcome is recorded after the optional exit-code check, not when output
matching first returns. The test-specification HTML, LaTeX and PDF converters
are **not** used to infer the result of a running test.

The native `report.yml` still contains aggregate counters and its existing
information, and the original per-error diagnostic directories remain. The
journal is a separate, additive artifact; it does not change `report.yml`
into a test-result database. Console modes are presentation choices and do
not determine or duplicate the journal events.

The journal is written with Perl's built-in `JSON::PP`, one JSON object per
line. Each record includes `run_id`, `kind`, `id`, `module`, `classname`,
`name` and `status`. A `test` record also has a specification-derived
`command_definition_path`, `command_index` and `test_index`. A completed
test can also include `description`, `command_description`, `duration`
(seconds), diagnostics and known exit-code fields. Each infrastructure error
is a separate `infrastructure_error` event. An interrupted or abruptly killed
process may leave a readable prefix of the journal; a complete JUnit file is
only guaranteed for runs that reach normal report finalization (including
handled SIGINT/fatal errors).

The identity is derived from the module name, command-definition path (or its
ordinal for legacy formats), and position of the command test in the loaded
definition. It is independent of test selection, execution counter values and
randomized module order. Reordering *tests within a definition* or moving a
definition changes positional identities. Duplicate identities cause the
JUnit exporter to fail rather than silently misattribute results.

## Independent JUnit validation

```sh
vigilia-validate-junit report_workflow-automation-engine/junit.xml
```

This checks the native `vigilia` XML layout, testcase identities and declared
counts independently of report generation. A structurally valid report with
failed tests is still valid XML evidence; this command is not a passing-test
quality gate. See [independent report tools](vigilia-report-tools.md).

## Command-line options

To run tests and produce a JUnit report alongside the native report:

```sh
vigilia --output-xml-junit --console-type linear
```

To additionally preserve evidence for every successful command test:

```sh
vigilia --output-xml-junit --report-success-directories
```

Both switches are independent. `results.jsonl` is generated for actual test
execution even without either option. The default **does not** create success
directories or JUnit XML. Both switches require execution mode and cannot be
combined with the specification-only HTML/LaTeX/PDF output converters.

### Report layout

```text
report_<package>/
  report.yml
  results.jsonl                  # always recorded during execution
  junit.xml                      # only with --output-xml-junit
  000-Example-failure/           # existing failure reporting, unchanged
    000_summary.yml
    010_expected.txt
    020_seen.txt
    ...
  successes/                     # only with --report-success-directories
    000001-Example-success/
      000_summary.json
      010_expected.txt           # when comparison evidence is available
      020_seen.txt               # when comparison evidence is available
      025_before_match.txt       # optional unmatched prefix from Expect
```

A success manifest contains the test identity and outcome plus paths and
SHA-256 hashes of all available evidence files. It does not invent an
observed value or comparison diff for a test type that does not supply one.
For an Expect-based successful match, `seen` is the matched string rather
than the `before_match` prefix; the latter is preserved separately when
available. These strings are evidence of the asserted interaction, **not
necessarily the complete stdout stream**. Some tests expose no
expected/observed data; their manifest is still created.
The files are stored as bytes (UTF-8 when originally held in Perl as Unicode
characters). A test's `duration` measures its executor and final assertions;
module/command preparation and reparation are tracked separately.

These directories support further review of successful tests, including
safety-critical use cases, but **do not themselves provide tamper-proof
certification evidence**. Integrity for archived bundles, timestamps,
provenance, access control, and cryptographic signatures remain separate
requirements. Observed output may contain secrets or private information;
manage access to success evidence accordingly.

## Outcome semantics

| Condition | Journal result | JUnit mapping |
| --- | --- | --- |
| Completed assertion(s) all pass | `test` / `passed` | `<testcase/>` |
| Output or exit-code assertion fails | `test` / `failed` | `<failure>` |
| Expected or observed file cannot be read | `test` / `error` | `<error>` |
| Selected command test explicitly disabled | `test` / `skipped` | `<skipped>` |
| Test itself marked with an error flag | `test` / `error` | `<error>` |
| Preparation, cleanup or infrastructure failure | `infrastructure_error` / `error` | Synthetic `<testcase><error>` |
| Unselected test | No event | No JUnit testcase |
| Entire disabled module/command | Native disabled reporting | No fabricated skipped assertions |
| A run terminates before completion | Completed events retained; incomplete run status | Extra `<error>` on handled termination |

An unreadable file used in a command-test comparison is recorded as **one**
execution error for that test, not as a separate infrastructure event followed
by a derivative output mismatch. If both files are missing, their read errors
are combined into one test outcome. A successfully read but unequal pair of
files remains a normal assertion failure. Numeric-approximation logic cannot
turn a read error into a passing result.

A test's assertion failure is not counted twice as a synthetic infrastructure
error. A cleanup error does not retroactively change a completed assertion's
result, but the error still fails the overall `vigilia` run. JUnit's result
counters include synthetic infrastructure cases and therefore need not equal
`report.yml`'s legacy command-test counter. Likewise, a skipped command test
is not an executed command test.

The JUnit exporter validates the journal's run IDs and rejects duplicate
identities, malformed JSON, unknown statuses and other malformed records.
Writing uses a temporary XML file followed by an atomic rename; a failed
conversion never silently produces a success report. XML 1.0-invalid control
characters are removed, while normal XML markup characters are escaped.
If conversion fails when requested, `vigilia` returns a nonzero exit code.
The original execution error status remains authoritative.

## CI integration

The shared CI invocation in `run_harness.sh` enables `--output-xml-junit`.
Each `ci/test.sh` run uses a fresh report directory. Its validation step
checks that the XML is well formed, its suite/test counts agree, each case has
a unique `(classname, name)` pair, and at least one case was reported. This
validation checks **report consistency**, not whether all tests passed: the
existing native Vigilia/Automake quality gates remain authoritative.

* GitHub Actions uploads the complete `ci-results/` directory, including
  `junit.xml` when test execution reached the reporting stage. GitHub does
  not automatically show a dedicated JUnit results view from the XML alone.
* GitLab CI uploads the same artifacts and additionally declares a JUnit
  report with `artifacts:reports:junit`. This enables GitLab's native test
  report and merge request comparison UI.
* Focused Docker modules each have a separate CI invocation and separate
  `junit.xml`; report files are not concatenated across runs.
* If provisioning fails before `vigilia` starts, `junit.xml` may be absent.
  The CI job still fails and archives its available build/provisioning logs.

Run the dependency-light exporter/validator regression tests locally:

```sh
python3 ci/tests/test-junit-report.py
```

These exercise JUnit parsing and success evidence without containers or
YAML/Expect modules. They do not replace the full end-to-end `vigilia`
regression suite, which requires the project's normal Perl dependencies.
