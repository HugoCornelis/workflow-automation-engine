# CPU scheduling verification

[Technical tutorials](README.md) · [Processing architecture](../vigilia-processing-pipelines.md) · [Utilities](../vigilia-processing-utilities.md) · [Publication](../vigilia-processing-publication.md)

## Teaser

Use a synthetic scheduler gap log to distinguish trace normalization, quantization and tolerance-based verification. This exercise does not measure host scheduling latency or demonstrate real-time guarantees. The recorded test options are fixture metadata, not settings applied to the host kernel.

Run all marked blocks in order with the [tutorial runner](README.md#run-the-examples). They use the actual checked-in example and source checkout tools, not a mocked publication or a live hardware experiment. Bash, Python 3 and the configured native `vigilia` dependencies are required; no browser, network, encoder, Docker, root privileges or AI account is needed for automated execution.

## 1. Inspect the product knowledge

Read `produce.py`, `reference.gaplog` and the specification under `vigilia/specifications/` in the [example directory](../../examples/cpu-scheduling/). These are independently maintained product and reference inputs. The specification describes the acquisition, graph nodes, domains and comparison policies. Inspection selects the tagged case without executing it.

<!-- workflow: id=inspect tags=tutorial,local,ci:smoke,ci:regression -->
```bash
repository=$(cd "$(dirname "$WV_DOCUMENT")/../.." && pwd)
export PATH="$repository/bin:$PATH"
export NEUROSPACES_HARNESS_OPTION_EMAIL=0
unset WV_CPU_FAULT
test ! -e cpu-scheduling
cp -a "$repository/examples/cpu-scheduling" .
cd cpu-scheduling
vigilia --tag-query example --show-domains --reporting-directory inspection
test -s inspection/processing-selection.json
test ! -e observed.log
```
<!-- workflow: end -->

## 2. Derive and independently check the references

The reference contains two execution gaps of 15.120 and 15.130 ms. The nominal application emits 15.140 and 15.130 ms with a different volatile sample timestamp. The graph derives a canonical timeline, quantized at 0.01 ms, and compares it using a separate absolute tolerance of 0.05 ms. The first observed gap therefore passes despite differing from the reference. The injected defect changes it to 16.120 ms, beyond tolerance. The comparison checkpoint continues after a mismatch so both timeline figures remain available. Read the [CPU timeline format](../cpu_trace_2_timeline.md) for the ftrace and gap-log dialects; real measurements require a separately qualified acquisition procedure.

<!-- workflow: id=reference tags=tutorial,local,ci:smoke,ci:regression -->
```bash
vigilia --reporting-directory derive-inspection derive --output-directory vigilia
python3 - <<'PYTHON'
from pathlib import Path
p = Path('vigilia/benchmarks/cpu.module/gap-characterization/timeline/reference.timeline')
rows = [line.split() for line in p.read_text().splitlines() if not line.startswith('#')]
assert rows == [['0', '15.120'], ['1', '15.130']], rows
PYTHON
vigilia-validate-processing vigilia --require-snapshots \
    --reference derived-and-generated/cpu.module/gap-characterization/processing-provenance.json
find vigilia/benchmarks -type f -print0 | sort -z | xargs -0 sha256sum > reference.sha256
test -s reference.sha256
```
<!-- workflow: end -->

The derived benchmark is not an automatically accepted measurement of the tested application. Here the reference input is separately specified, and the calculations above independently check its expected numerical properties. In a real project, review the reference and its applicability before adopting it.

## 3. Verify, inject a defect, and recover

Use three separate native runs. The helper below checks the actual assertion and each checkpoint, rather than accepting an exit code alone. A legitimate mismatch must not be mistaken for an execution error. **The second run is intentionally failed:** expect `vigilia` to print failure diagnostics and return 1, but the tutorial must continue only if the expected mismatch, zero execution errors and evidence integrity have all been confirmed. The reference checksums must remain unchanged.

<!-- workflow: id=verification tags=tutorial,local,ci:smoke,ci:regression -->
```bash
verify_run() {
    local label=$1 expected=$2 rc=0 wanted=0
    if [[ "$expected" == failed ]]; then wanted=1; fi
    vigilia --console-type linear --reporting-directory "report-$label" \
        --output-xml-junit || rc=$?
    test "$rc" -eq "$wanted"
    python3 - "report-$label" "$expected" <<'PYTHON'
import json
from pathlib import Path
import sys
import xml.etree.ElementTree as ET
report, expected = Path(sys.argv[1]), sys.argv[2]
records = [json.loads(line) for line in (report / 'results.jsonl').read_text().splitlines()]
assert [r['status'] for r in records] == [expected], records
xml = ET.parse(report / 'junit.xml').getroot()
assert (xml.get('tests'), xml.get('failures'), xml.get('errors')) == (
    '1', str(int(expected == 'failed')), '0')
checkpoint, = report.rglob('comparison-results.json')
comparisons = json.loads(checkpoint.read_text())['comparisons']
assert [r['status'] for r in comparisons] == [expected] * 1, comparisons
PYTHON
    vigilia-validate-junit "report-$label/junit.xml"
    vigilia-validate-run-metadata "report-$label/run.json"
    vigilia-validate-processing "report-$label" --require-snapshots
    vigilia-evidence seal "report-$label"
    vigilia-evidence verify "report-$label"
    sha256sum -c reference.sha256
}
printf '\n=== Tutorial 1/3: nominal behavior (expect PASS) ===\n'
verify_run pass passed
printf '\n=== Tutorial 2/3: intentional defect (expect FAIL, not ERROR) ===\n'
export WV_CPU_FAULT=1
verify_run fail failed
python3 - <<'PYTHON'
from pathlib import Path
p, = (p for p in Path('report-fail').rglob('timeline/reference.timeline')
      if 'derived-and-generated' in p.parts)
rows = [line.split() for line in p.read_text().splitlines() if not line.startswith('#')]
assert float(rows[0][1]) == 16.12, rows
figure, = Path('report-fail').rglob('timeline-figure/reference.svg')
assert '<svg' in figure.read_text()
PYTHON
printf '\n=== Expected defect detected: 1 comparison(s) failed; evidence verified ===\n'
unset WV_CPU_FAULT
printf '\n=== Tutorial 3/3: recovered behavior (expect PASS) ===\n'
verify_run recovered passed
printf '\n=== Pass / intentional failure / recovery: all expectations satisfied ===\n'
```
<!-- workflow: end -->

The failed run records 1 failed comparison (`gap-check`) within one native assertion. Its evidence is intact, even though its behavior failed verification. The recovered run gets a different report and does not erase the failed run.

## 4. Publish and preserve the diagnostic evidence

<!-- workflow: id=publication tags=tutorial,local,ci:smoke,ci:regression -->
```bash
vigilia-publish-processing --reference-base vigilia --report report-fail \
    --selection inspection/processing-selection.json --require-snapshots \
    --interactive --output-directory publication
vigilia-validate-publication publication
vigilia-validate-publication publication --package publication.zip
grep -F 'Native assertion outcome: failed' publication/index.html >/dev/null
vigilia-evidence verify report-fail
sha256sum -c reference.sha256
printf '\n=== Tutorial completed successfully; diagnostic publication validated ===\n'
```
<!-- workflow: end -->

Compare the expected and observed gap diagrams and the `gap-check` verdict. The normalized gap log is whitespace-separated timeline text, not CSV; its SVG remains a static graphical artifact. Publication is read-only and its ZIP package can be independently validated after extraction. The manifest is an integrity inventory, not authentication. Review the retained data and publication before sharing them.

## Retain and explore the result

With the installed automation configuration, the named tutorial workflow retains
its workspace and can open the finished publication:

```bash
automation-workflow documentation tutorial_cpu_scheduling --help
automation-workflow documentation tutorial_cpu_scheduling -- --trusted --show
```

Use `--through inspect`, `--through reference` or `--through verification` to
stop earlier in a fresh workspace. See the [launcher options](README.md#launch-the-processing-tutorials-with-automation-workflow).

Alternatively, use the document processor directly without installing the
`automation-workflow` configuration.

The default document runner removes its workspace. From the repository root, use a fresh directory under your actual HOME to retain the reports and HTML (also useful with Snap-confined browsers):

```bash
workspace=$(mktemp -d "$HOME/vigilia-cpu-scheduling.XXXXXX")
python3 configured-workflows/document-workflows.py execute \
    docs/tutorials/cpu-scheduling-verification.md --tags tutorial --trusted --cwd "$workspace" && \
    printf 'xdg-open %q\n' "$workspace/cpu-scheduling/publication/index.html"
```

Execute the final printed command to open the result. Browser interaction is optional and is never part of the marked automated blocks. See the [publication workflow reference](../vigilia-processing-publication.md#publication-through-automation-workflow-d7a) for the equivalent native `automation-workflow` operations and multimedia options. Remove the disposable workspace when finished, or preserve its reports under your evidence retention policy.
