# Author executable knowledge from scratch

[Technical tutorials](README.md) · [Authoring guide](../user-guide/knowledge-authoring.md)

**Goal:** produce a greeting artifact with `workflow`, independently verify it
with `vigilia`, investigate an intentional regression, reject an inappropriate
expectation change, recover and seal the resulting evidence. No AI, Docker,
remote host or privileged operation is needed after installation.

From the source checkout after [installation](../installation.md), run the
whole reviewed exercise in a disposable HOME and working directory:

```bash
python3 configured-workflows/document-workflows.py execute \
    docs/tutorials/knowledge-authoring.md --tags tutorial --trusted
```

To retain the workspace, add `--cwd` with a fresh existing empty directory.
The runner's HOME and launcher links remain temporary. Alternatively, execute
all marked blocks in order in the same Bash shell in a fresh directory with a
disposable HOME. `--trusted` authorizes normal shell execution; it is not a
sandbox. The commands below use the installed matching engines. The JSON
plans contain source paths and proposed contents; keep them private if they
include sensitive source.

## 1. Set up the project and independent requirement

<!-- workflow: id=project-setup tags=tutorial,local,ci:smoke,ci:regression -->
```bash
workflow builtin project_start wv-author-demo
workflow builtin configuration_install -- --commands --no-bash-completion \
    --engine-path "$(command -v workflow)"
export PATH="$HOME/.local/bin:$HOME/bin:$PATH"
mkdir -p vigilia/specifications
cat > vigilia.config <<'PERL'
return {
    core_directory => './',
    description => 'Native authoring tutorial',
    package => {name => 'author-demo', version => 'demo'},
};
PERL
cat > requirements.md <<'REQ'
# Independent requirement
REQ-GREETING: greeting.txt must contain exactly the UTF-8 bytes "ready",
without a terminating newline. Reading the artifact must exit with status 0.
REQ
wv-author-demo-workflow builtin workflow_templates
vigilia templates
```
<!-- workflow: end -->

The requirement is established before the product is generated. The scaffold
already supplies the local `examples_sh` target; use it for the new operation.

## 2. Preview and create process knowledge

<!-- workflow: id=workflow-preview tags=tutorial,local,ci:smoke,ci:regression -->
```bash
script=wv-author-demo-commands-data/examples_sh/readiness.sh
wv-author-demo-workflow builtin workflow_add examples_sh readiness -- \
    --template shell --command "printf '%s' ready > greeting.txt" \
    --description 'Produce the greeting artifact' --preview > workflow-plan.json
cat workflow-plan.json
test ! -e "$script"
test ! -e greeting.txt
```
<!-- workflow: end -->

Inspect the proposed source before accepting it. The next block explicitly
repeats the reviewed command without `--preview`; it does not import the plan
as an executable file.

<!-- workflow: id=workflow-create tags=tutorial,local,ci:smoke,ci:regression -->
```bash
wv-author-demo-workflow builtin workflow_add examples_sh readiness -- \
    --template shell --command "printf '%s' ready > greeting.txt" \
    --description 'Produce the greeting artifact'
test -x "$script"
cat "$script"
test ! -e greeting.txt
```
<!-- workflow: end -->

<!-- workflow: id=workflow-validate tags=tutorial,local,ci:smoke,ci:regression -->
```bash
wv-author-demo-workflow builtin workflow_validate -- "$script"
wv-author-demo-workflow examples_sh readiness --dry-run
test ! -e greeting.txt
```
<!-- workflow: end -->

Validation checks the source, not the product. A shell operation is discovered
by its filename; its comment is not a native help handler. For Python/Perl
help and completion see the [extension tutorial](workflow-extension-programming.md).

<!-- workflow: id=workflow-execute tags=tutorial,local,ci:smoke,ci:regression -->
```bash
wv-author-demo-workflow examples_sh readiness
test -f greeting.txt
cat greeting.txt
printf '\n'
```
<!-- workflow: end -->

The product is now present. Its correctness is not inferred from its creation.

## 3. Preview and create independent product knowledge

<!-- workflow: id=specification-preview tags=tutorial,local,ci:smoke,ci:regression -->
```bash
vigilia module-create greeting 'Greeting contract' --preview > module-plan.json
cat module-plan.json
test ! -e vigilia/specifications/greeting
```
<!-- workflow: end -->

<!-- workflow: id=specification-create tags=tutorial,local,ci:smoke,ci:regression -->
```bash
vigilia module-create greeting 'Greeting contract'
module=vigilia/specifications/greeting
spec="$module/command_definitions/100_greeting-is-ready.yml"
command='cat greeting.txt'
vigilia command-add greeting --command "$command" \
    --description 'Greeting is ready' --template exact-output \
    --expect-exact ready --expect-exit-code 0 --timeout 5 \
    --requirement REQ-GREETING --preview > assertion-plan.json
cat assertion-plan.json
test ! -e "$spec"
vigilia command-add greeting --command "$command" \
    --description 'Greeting is ready' --template exact-output \
    --expect-exact ready --expect-exit-code 0 --timeout 5 \
    --requirement REQ-GREETING
test -f "$module/summary.yml"
test -f "$spec"
cat "$spec"
```
<!-- workflow: end -->

The expectation comes from `requirements.md`, not `cat` output. File-structured
YAML is the default; `--standalone` selects a single file instead. The
requirement identifier is an association, not proof of coverage or approval.

<!-- workflow: id=specification-validate tags=tutorial,local,ci:smoke,ci:regression -->
```bash
vigilia specification-validate "$module/summary.yml"
vigilia --module greeting/summary.yml --show-command-tests \
    --console-type linear --reporting-directory inspection
```
<!-- workflow: end -->

The inspection report is separate from execution. Review the generated YAML
and the command selection before proceeding.

## 4. Verify, diagnose and review

<!-- workflow: id=verification-pass tags=tutorial,local,ci:smoke,ci:regression -->
```bash
vigilia --module greeting/summary.yml --console-type linear \
    --output-xml-junit --reporting-directory report-pass
vigilia-validate-junit report-pass/junit.xml
vigilia-validate-run-metadata report-pass/run.json
cp "$spec" accepted-spec.yml
```
<!-- workflow: end -->

Introduce a fault in the process (not the specification), then rerun the
producer and verify the defect. An unexpected successful test is an error in
the tutorial itself.

<!-- workflow: id=verification-fail tags=tutorial,local,ci:smoke,ci:regression -->
```bash
cp "$script" accepted-script.sh
sed -i 's/ready/wrong/' "$script"
wv-author-demo-workflow examples_sh readiness
if vigilia --module greeting/summary.yml --console-type linear \
    --output-xml-junit --reporting-directory report-fail; then
    echo 'Unexpected success' >&2
    false
else
    test "$?" -eq 1
fi
vigilia-validate-junit report-fail/junit.xml
vigilia-validate-run-metadata report-fail/run.json
python3 - <<'PYFAIL'
import xml.etree.ElementTree as ET
cases = ET.parse('report-fail/junit.xml').findall('.//testcase')
assert len(cases) == 1
assert cases[0].find('failure') is not None
assert cases[0].find('error') is None
PYFAIL
cmp "$spec" accepted-spec.yml
```
<!-- workflow: end -->

A valid failure report is useful evidence. Inspect the diagnostic directory
with expected, seen and difference files. The following preview illustrates
how a proposed change could make the defective product pass. Reject it because
the independent requirement has not changed.

<!-- workflow: id=review-correction tags=tutorial,local,ci:smoke,ci:regression -->
```bash
failure_summary=$(find report-fail -name 000_summary.yml -print)
test -f "$failure_summary"
error_dir=$(dirname "$failure_summary")
cat "$error_dir/010_expected.txt" "$error_dir/020_seen.txt"
vigilia command-correct "$error_dir" > correction-plan.json
cat correction-plan.json
vigilia command-update greeting "$command" --expect-exact wrong > replacement-plan.json
cmp "$spec" accepted-spec.yml
```
<!-- workflow: end -->

Both commands preview by default; neither has `--apply`. Review plans and
source in Git before accepting any authorized requirement change. Here we
reject both plans. Restore the approved procedure instead.

<!-- workflow: id=verification-recover tags=tutorial,local,ci:smoke,ci:regression -->
```bash
cat accepted-script.sh > "$script"
wv-author-demo-workflow examples_sh readiness
cmp "$spec" accepted-spec.yml
vigilia --module greeting/summary.yml --console-type multiplexer \
    --output-xml-junit --reporting-directory report-recovered
```
<!-- workflow: end -->

## 5. Retain independently checkable evidence

<!-- workflow: id=evidence-publish tags=tutorial,local,ci:smoke,ci:regression -->
```bash
vigilia-validate-junit report-recovered/junit.xml
vigilia-validate-run-metadata report-recovered/run.json
python3 - <<'PY'
from pathlib import Path
import xml.etree.ElementTree as ET
for name in ('report-pass', 'report-recovered'):
    cases = ET.parse(f'{name}/junit.xml').findall('.//testcase')
    assert len(cases) == 1
    assert not any(cases[0].find(k) is not None for k in ('failure', 'error', 'skipped'))
log = Path('report-recovered/linear_log.txt').read_bytes()
assert log and b'\x00' not in log
PY
for report in report-pass report-fail report-recovered; do
    vigilia-evidence seal "$report"
    vigilia-evidence verify "$report"
done
```
<!-- workflow: end -->

Three separately retained executions are now validated and sealed. A seal
checks file integrity, not approval, scientific correctness or a passing
quality gate. The intentionally failed run remains failed. The evidence
is ready for independent inspection or transfer; no formal approval or
signature has been created. See the [evidence guide](../vigilia-evidence-integrity.md)
and [assurance policy](../vigilia-assurance-policy.md) for further review.

Share the reviewed configuration, requirement and specification in Git; keep
plans, transient products and report directories separate from the source
commit. Generate manuals or publish retained results using the
[specification tutorial](vigilia-specification-development.md) and
[publication reference](../reference/vigilia-publication.md).
