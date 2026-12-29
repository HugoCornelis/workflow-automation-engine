# `vigilia` specification development

[Technical tutorials](README.md) · [Getting started](../../README.md#getting-started-with-vigilia)

## Teaser: product behavior as executable knowledge

A specification can describe an exact output, a pattern, an interactive protocol, an artifact, or an exit status. It can classify verification with tags, and the same test generates native reports and JUnit results. Test specifications describe what is required independently of the workflow that produced the product.

## 1. Create a small product and its specifications

Run the marked exercises with the [tutorial runner](README.md#run-the-examples). Here the product is a small interactive shell program and two other deterministic commands. The YAML library specifies their behavior. The specifications, configuration and
any reference artifacts can be shared as a Git repository and reviewed together.
This exercise writes a compact standalone YAML module explicitly to teach the
native language. New modules created by `vigilia module-create` instead use
file-structured YAML by default. In a separate configured library, try the
following optional authoring exercise:

```bash
vigilia module-create readiness 'Readiness contract'
vigilia command-add readiness --command 'printf ready' --description 'Reports readiness' \
    --expect-exact ready --expect-exit-code 0 --preview
```

Review the proposed command definition before removing `--preview` to write it.
Then validate `vigilia/specifications/readiness/summary.yml` (adjust for a custom
library path) with `vigilia specification-validate`. Use `--standalone` at module
creation to generate a single YAML file instead. See
[knowledge authoring](../user-guide/knowledge-authoring.md) for more patterns.

<!-- workflow: id=product tags=tutorial,local,ci:smoke,ci:regression -->
```bash
mkdir -p vigilia/specifications
cat > vigilia.config <<'PERL'
return {
    core_directory => './',
    description => 'Specification tutorial',
    html_output_directory => './manual-html',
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
documentation:
  purpose: Specify the behavior of a small command-line product.
  explanation: The interactive program asks for a name and then greets its user.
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
    tags: [manual, ci:smoke]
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
# Extract a manual from the public-facing subset, without running any tests.
vigilia --tag-query 'manual AND tutorial' --output-html --output-concise manual --reporting-directory manual-inspection
perl -MYAML::PP -e '
    my $report = YAML::PP::LoadFile(shift);
    my $counters = $report->{global}{test_counters};
    die "Unexpected documentation selection\n" unless $counters->{selected_totals}{command_test} == 2;
    die "Documentation executed tests\n" unless $counters->{executed_totals}{command_test} == 0;
' manual-inspection/report.yml
python3 - <<'PYMANUAL'
from pathlib import Path
root = Path('manual-html')
assert (root / 'index.html').is_file()
pages = list((root / 'modules').glob('*/index.html'))
assert len(pages) == 1
page = pages[0].read_text()
assert 'Specify the behavior of a small command-line product.' in page
assert 'Hello Ada' in page
assert 'The input to the application is:' in page
assert 'Required exit status:' in page
assert 'Declared timeout (seconds):' in page
assert 'Generate an artifact' not in page
PYMANUAL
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

## 3. Extract a product specification manual

The preceding exercise generated `manual-html/index.html` and a page for the selected module **before** executing the product. The module's `documentation.purpose` and `documentation.explanation` provide explanatory prose; descriptions, commands and assertions supply the technical content. The `manual` tag on the interactive command selects its two assertions for publication. The command keeps its `ci:smoke` tag, and the Boolean `tutorial AND ci:smoke` selection still includes all six assertions. The HTML index counts the two selected assertions, not the six executed assertions in `report-pass/`. The `manual-inspection/` report records the publication selection (zero executed assertions), while the generated pages live in `manual-html/`. Publication is independent of test execution. Audience tags (for example,
`audience:user` and `audience:developer`) allow different manuals to be generated
from the same assertions, rather than maintaining parallel specification trees.

To generate the corresponding LaTeX source or PDF from the same selection, use the following optional commands in the tutorial workspace (PDF generation requires a working LaTeX installation and its dependencies):

```bash
vigilia --tag-query 'manual AND tutorial' --output-latex --output-concise manual --reporting-directory manual-latex
vigilia --tag-query 'manual AND tutorial' --output-pdf --output-concise manual --reporting-directory manual-pdf
```

To retain and inspect the HTML manual, run the tutorial from the repository root
with a fresh, existing workspace:

```bash
workspace=$(mktemp -d "$HOME/vigilia-manual.XXXXXX")
python3 configured-workflows/document-workflows.py execute \
    docs/tutorials/vigilia-specification-development.md \
    --tags tutorial --cwd "$workspace" --trusted &&
    test -f "$workspace/manual-html/index.html" &&
    printf 'xdg-open %q\n' "$workspace/manual-html/index.html"
```

`vigilia` prints an `xdg-open` command as soon as the manual is generated, before
the product verification in this exercise. The final `printf` repeats the
shell-quoted command after all tutorial assertions and report checks succeed,
so it can be copied directly from the end of the console output. Run it or
open the absolute path in your browser (for example, with Ctrl+O).
If `xdg-open` fails to handle local files, the browser's own file opener avoids
relying on desktop file associations. A visible directory under your home also
avoids private `/tmp` namespaces used by some confined browsers (such as Snap
packages). Without `--cwd`, the processor removes
its temporary workspace after the exercise.

The HTML output directory is configured in `vigilia.config`; the LaTeX and PDF files are written under the reporting directories. Use `--output-concise extended` for a less abbreviated view. See the [specification manual guide](../vigilia-specification-manuals.md) for publication and verification boundaries. The examples create a draft description of expected behavior, not a test result.

## Explore further

- [Module formats](../vigilia-test-module-file-formats.md) and [Boolean tag queries](../tag-query.md) explain library layout and effective tags.
- [Docker preparation](../vigilia-docker-preparation.md) explains controlled harness environments; the [Docker test modules](../../vigilia/specifications/20_vigilia/) contain working examples. Use an isolated daemon for experimentation.
- [Requirements traceability](../vigilia-requirements-trace.md) associates assertions with external requirement identifiers; [report tools](../vigilia-report-tools.md) explain independent validation and evidence sealing.

Continue with the [integrated engineering example](integrated-engineering-example.md) to see how independent verification detects and documents a regression in a compiled application.
