# Vigilia specification development

[Technical tutorials](README.md) · [Getting started](../../README.md#getting-started-with-vigilia)

## Teaser: product behavior as executable knowledge

A specification can describe an exact output, a pattern, an interactive protocol, an artifact, or an exit status. It can classify verification with tags, and the same test generates native reports and JUnit results. Test specifications describe what is required independently of the workflow that produced the product.

## 1. Create a small product and its specifications

Run the marked exercises with the [tutorial runner](README.md#run-the-examples). Here the product is a small interactive shell program and two other deterministic commands. The YAML library specifies their behavior.

<!-- workflow: id=product tags=tutorial,local,ci:smoke,ci:regression -->
```bash
mkdir -p vigilia/specifications
cat > vigilia.config <<'PERL'
return {
    core_directory => './',
    description => 'Specification tutorial',
    package => {name => 'specification-tutorial', version => 'demo'},
};
PERL
cat > prompt.sh <<'SH'
#!/bin/bash
printf 'Name? '
IFS= read -r name
printf 'Hello %s\n' "$name"
SH
cat > vigilia/specifications/behavior.module.yml <<'YAML'
---
name: behavior.module.yml
description: Product behavior
tags: [tutorial, ci:smoke]
command_definitions:
  - description: Exact deterministic output
    command: /bin/printf
    arguments: ['%s', 'ready']
    command_tests:
      - description: Report readiness
        read: {exact: ready}
        exit_code: 0
        timeout: 5
  - description: Pattern and expected failure
    command: /bin/bash
    arguments: ['-c', 'printf "error 42"; exit 7']
    command_tests:
      - description: A numeric error and the required status
        read: ['-re', 'error [0-9]+']
        exit_code: 7
        timeout: 5
  - description: Interactive protocol
    command: /bin/bash
    arguments: [prompt.sh]
    command_tests:
      - description: Prompt for a name
        read: 'Name? '
        timeout: 5
      - description: Respond to the prompt and verify the greeting
        write: Ada
        read: 'Hello Ada'
        exit_code: 0
        timeout: 5
  - description: Generate an artifact
    command: /bin/bash
    arguments: ['-c', 'printf "%s" artifact > product.txt; printf ready']
    command_tests:
      - description: Wait until the artifact is produced
        read: ready
        timeout: 5
      - description: Verify the file rather than the console output
        read:
          application_output_file: product.txt
          expected_output: artifact
        exit_code: 0
        timeout: 5
YAML
```
<!-- workflow: end -->

Literal `read` searches the pseudo-terminal stream (combined stdout/stderr); `read: ['-re', PATTERN]` matches a regular expression. `read: {exact: ...}` waits for the entire remaining stream and should be the first and final output assertion. `write` sends input followed by a newline. A final `exit_code` assertion waits for process termination. The file comparison uses `application_output_file` and `expected_output`; use `expected_output_file` when maintaining a reference artifact separately.

## 2. Discover, select and execute product knowledge

<!-- workflow: id=verify tags=tutorial,local,ci:smoke,ci:regression -->
```bash
vigilia-modules --module behavior.module.yml
vigilia --tag-query 'tutorial AND ci:smoke' --show-command-tests --reporting-directory inspection
vigilia --module behavior.module.yml --console-type linear --output-xml-junit --reporting-directory report-pass
vigilia-validate-junit report-pass/junit.xml
vigilia-validate-run-metadata report-pass/run.json
python3 - <<'PY'
import xml.etree.ElementTree as ET
cases = ET.parse('report-pass/junit.xml').findall('.//testcase')
assert len(cases) == 6
assert not any(c.find(kind) is not None for c in cases for kind in ('failure', 'error', 'skipped'))
PY
```
<!-- workflow: end -->

An expected nonzero product exit status can be a passing assertion. A structurally valid JUnit file is not necessarily a passing test result. Inspect the generated native results and `junit.xml` to see these distinctions.

## Explore further

- [Module formats](../vigilia-test-module-file-formats.md) and [Boolean tag queries](../tag-query.md) explain library layout and effective tags.
- [Docker preparation](../vigilia-docker-preparation.md) explains controlled harness environments; the [Docker test modules](../../vigilia/specifications/20_vigilia/) contain working examples. Use an isolated daemon for experimentation.
- [Requirements traceability](../vigilia-requirements-trace.md) associates assertions with external requirement identifiers; [report tools](../vigilia-report-tools.md) explain independent validation and evidence sealing.

Continue with the [integrated engineering example](integrated-engineering-example.md) to see how independent verification detects and documents a regression in a compiled application.
