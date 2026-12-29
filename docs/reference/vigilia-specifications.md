# `vigilia` specification language reference

[Configuration](vigilia-configuration.md) · [Basic guide](../user-guide/vigilia.md)

This field guide consolidates common native specification semantics and directs
advanced fields to their tested contracts. It is not a new YAML schema;
historical Perl modules can use executable extension classes. Use current
native help and the linked fixtures when extending a specification.

## Library formats and identity

- `*.module.yml`: complete YAML mapping with inline command_definitions.
- `MODULE/summary.yml` and `MODULE/command_definitions/*.yml`: file-structured
  module with command definitions in separate files.
- `*.t`: executable Perl module; not YAML.

New modules created by `module-create` default to file-structured YAML;
`--standalone` opts into the single-file format. See [format rules](../vigilia-test-module-file-formats.md)
and [knowledge authoring](../user-guide/knowledge-authoring.md). The module's name
is its specification-relative identity. Inspect it using `vigilia-modules`
and select it with `vigilia --module PATH`; regex and tag selectors are
distinct. [Existing specification modules](../../vigilia/specifications/)
are examples, not necessarily safe to execute on your own host.

## Module fields

| Field | Role |
| --- | --- |
| `name` | Module identity |
| `description` | Short human-readable purpose |
| `documentation.purpose`, `documentation.explanation` | Prose for product manuals |
| `comment` | Explanatory source text |
| `command_definitions` | Ordered commands and their assertions |
| `tags` | Classification/inherited selection |
| `harnessing` | Execution environment and lifecycle |
| `numerical_compare` | Numerical comparison setting |

For disabled/error declarations and legacy interfaces check existing fixtures
and the current dispatcher; `module-create` creates a minimal module rather
than the former disabled example declarations. `vigilia templates` lists
authoring patterns; the [versioned authoring schema](vigilia-authoring.schema.json)
covers a declarative subset of this reference. A validator pass is not a
guarantee of test correctness. A disabled assertion does not count as a verified result.

## Command fields

| Field | Role |
| --- | --- |
| `description`, `comment` | Purpose and explanation |
| `command` | Command under test |
| `arguments` | Separate argument list, important for literal transport |
| `command_tests` | Ordered assertions about this command's execution |
| `tags` | Classification for selection |
| `command_user` | User in supported harness contexts |
| `class` | Perl extension class, not an ordinary default command requirement |
| `numerical_compare` | Numerical comparison policy |
| `harnessing` | Command-specific harness when applicable |
| `parameters.application` | Typed application argument bindings in supported processing cases |

See [typed application parameters](../vigilia-processing-pipelines.md#514-d9b-typed-application-parameters)
and the [signal specification](../../examples/signal-processing/vigilia/specifications/signal.module.yml).
The optional parameter overrides have explicit supported-case restrictions;
do not assume arbitrary legacy command templates support them.

## Command test fields

| Field | Role |
| --- | --- |
| `description`, `comment` | State the expected behavior and supporting context |
| `read` | Literal, regex, exact, file or other supported comparison form |
| `write` | Send input, with newline |
| `wait` | Optional delay |
| `timeout` | Bound wait for observed result |
| `exit_code` | Required process exit (0..255); waits for termination |
| `tester` | Additional test command when declared |
| `white_space` | Explicit output whitespace transformation; e.g. line-ending conversion |
| `tags` | Classification |
| `disabled` | Declared disabled test; no passing assertion credit |
| `requirements` | Requirement IDs for traceability |
| `conversion` | Declarative processing or comparison contract |
| `figure` | Figure declaration in applicable rendering/processing contracts |

A simple output assertion is a literal substring search in the combined PTY
stream. A scalar beginning with a hyphen is still literal, not an Expect option.
`read: ['-re', PATTERN]` enables regex. `read: {exact: TEXT}` waits for
termination and compares the complete remaining stream without approximate
numerical conversion. Put exact output and exit-code checks at the end of
the corresponding process lifecycle; use literal/regex for prompts.
See [exact and exit status rationale](../vigilia-exit-code-exact-output-design.md)
and [the inspection/exit-code fixture](../../vigilia/specifications/20_vigilia/13_inspection_exit_code.module.yml).

File comparisons can use a read mapping, e.g.:

```yaml
read:
  application_output_file: result.txt
  expected_output_file: reference.txt
exit_code: 0
```

Alternatively use `expected_output` for a literal expectation. Ensure the
file was freshly produced, compare it in the correct context and retain
evidence. The [specification tutorial](../tutorials/vigilia-specification-development.md)
runs literal, pattern, interactive and artifact checks. For explicit
quantization/tolerance or derived comparisons use the [processing reference](vigilia-processing.md).

## Harnesses, preparation and cleanup

Harnessing prepares the execution environment, rather than describing an
assertion about the product. Module- and command-scoped Docker harnesses
use a class declaration with identifier and type; its docker properties
describe image/container, Dockerfile and applicable user. Do not start
the general fixture suite against shared infrastructure.

Use [Docker preparation](../vigilia-docker-preparation.md) for precise
configuration, cache/recovery, identity and lifecycle options. See
[preparation](../../vigilia/specifications/20_vigilia/20_preparation.t),
[preparation checker](../../vigilia/specifications/20_vigilia/25_preparation_checker.t)
and [Docker fixtures](../../vigilia/specifications/20_vigilia/30_docker.t)
for executable extension mechanisms. A failed preparation blocks affected
assertions; do not credit omitted or infrastructure-failed tests.
Clean up only resources owned by the reviewed harness.

## Selection, reporting and documentation

Tags are available at module, command and test level. Untagged children
inherit selection; consult the exact [Boolean tag rules](../tag-query.md).
Reports distinguish selected and executed counts (see [counter contract](../vigilia-report-counters.md)).
An expected nonzero status can pass; mismatch, execution error and not-run
are distinct outcomes. `--output-xml-junit` produces JUnit from native
results. Independent validation confirms structure/integrity; not all valid
reports pass. [Report tools](../vigilia-report-tools.md), [JUnit](../vigilia-junit.md)
and [run metadata](../vigilia-run-metadata.md) describe their contracts.

Use [specification manuals](../vigilia-specification-manuals.md) for
inspection and selected HTML/LaTeX/PDF output. [Requirements traceability](../vigilia-requirements-trace.md)
covers the exact requirements field, and evidence integrity and approval
are separate from specification semantics.

For the historical rationale behind combining output and exit-code checks, see [exit-code and exact-output design](../vigilia-exit-code-exact-output-design.md).
