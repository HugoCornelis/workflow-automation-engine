# Integrated engineering example

[Technical tutorials](README.md) · [Report tools](../vigilia-report-tools.md)

## Teaser: a small but complete engineering lifecycle

Build a C application through a Python workflow, specify its required behavior with `vigilia`, introduce a regression, inspect its structured evidence, and recover. The build procedure and the expected behavior are maintained independently and can be shared in Git alongside the product, with changes reviewed against the same source revision.

Run the marked blocks with the [tutorial runner](README.md#run-the-examples). This exercise additionally needs a C compiler (`cc`) and the installed generic report tools. No network, root access or container is required.

## 1. Capture the build process

<!-- workflow: id=build tags=tutorial,local,ci:smoke,ci:regression -->
```bash
workflow builtin project_start wv-integrated
workflow builtin configuration_install -- --commands --no-bash-completion --engine-path "$(command -v workflow)"
export PATH="$HOME/.local/bin:$HOME/bin:$PATH"
wv-integrated-workflow builtin target_add build 'Compile the demonstration product' -- --install-commands-python
cat > greeting.c <<'C'
#include <stdio.h>
int main(void) {
    fputs("hello", stdout);
    return 0;
}
C
cat > wv-integrated-commands-build.py <<'PY'
def build_compile(argv):
    execute_command_array(['mkdir -p build', 'cc -Wall -Wextra -o build/greeting greeting.c'],
                          {'propagate_exit_code': 1})

def build_compile_help(command, argv):
    return 'Compile the C greeting application.'

def build_compile_completor(command, argv, analysis):
    return {}
PY
wv-integrated-workflow build compile --help
wv-integrated-workflow build compile --dry-run
test ! -e build/greeting
wv-integrated-workflow build compile
test -x build/greeting
```
<!-- workflow: end -->

## 2. Capture the product knowledge

<!-- workflow: id=specification tags=tutorial,local,ci:smoke,ci:regression -->
```bash
mkdir -p vigilia/specifications
cat > vigilia.config <<'PERL'
return {core_directory => './', description => 'Compiled greeting product', package => {name => 'c-greeting', version => 'demo'}};
PERL
cat > vigilia/specifications/greeting.module.yml <<'YAML'
---
name: greeting.module.yml
description: Greeting behavior
tags: [tutorial, ci:regression]
command_definitions:
  - description: Execute the compiled application
    command: ./build/greeting
    command_tests:
      - description: The application greets and exits successfully
        read: {exact: hello}
        exit_code: 0
        timeout: 5
YAML
vigilia --show-command-tests --reporting-directory inspection
vigilia --console-type linear --output-xml-junit --reporting-directory report-pass
vigilia-validate-junit report-pass/junit.xml
vigilia-validate-run-metadata report-pass/run.json
```
<!-- workflow: end -->

## 3. Introduce and diagnose a regression

Change the product, not the specification. Rebuild through the same procedure, then retain the failing report in a separate directory.

<!-- workflow: id=regression tags=tutorial,local,ci:smoke,ci:regression -->
```bash
cp greeting.c greeting.original.c
sed -i 's/"hello"/"goodbye"/' greeting.c
wv-integrated-workflow build compile
if vigilia --console-type linear --output-xml-junit --reporting-directory report-fail; then
    echo 'Unexpected successful verification' >&2
    exit 1
else
    test "$?" -eq 1
fi
vigilia-validate-junit report-fail/junit.xml
vigilia-validate-run-metadata report-fail/run.json
python3 - <<'PY'
import xml.etree.ElementTree as ET
cases = ET.parse('report-fail/junit.xml').findall('.//testcase')
assert len(cases) == 1 and cases[0].find('failure') is not None
assert cases[0].find('error') is None and cases[0].find('skipped') is None
import json
record, = [json.loads(line) for line in open('report-fail/results.jsonl')]
assert record['status'] == 'failed' and record['actual_exit_code'] == 0
assert 'does not exactly match the expected output' in record['error']
PY
```
<!-- workflow: end -->

A valid failing report is valuable evidence. Inspect `report-fail/results.jsonl`, `report-fail/report.yml` and the recorded diagnostics to locate the failed assertion. The validator checks report consistency, not whether the product passed.

## 4. Recover and seal the observed evidence

<!-- workflow: id=recovery tags=tutorial,local,ci:smoke,ci:regression -->
```bash
cp greeting.original.c greeting.c
wv-integrated-workflow build compile
vigilia --console-type linear --output-xml-junit --reporting-directory report-recovered
vigilia-validate-junit report-recovered/junit.xml
vigilia-validate-run-metadata report-recovered/run.json
vigilia-evidence seal report-recovered
vigilia-evidence verify report-recovered
```
<!-- workflow: end -->

The unsigned seal verifies the recorded file inventory and detects modification; it does not establish authenticity, tool qualification or assurance approval. See [evidence integrity](../vigilia-evidence-integrity.md) for signing and independent trust, and [CI architecture](../ci-cd-architecture.md) for a larger application of the same approach.

The workflow configuration and test specification are the reusable engineering knowledge; build artifacts and observed evidence are separate outputs. Keep the two knowledge bases in version control and preserve the evidence under an appropriate retention policy.
