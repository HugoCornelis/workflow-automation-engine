# Statistical verification

[Technical tutorials](README.md) · [Processing architecture](../vigilia-processing-pipelines.md) · [Utilities](../vigilia-processing-utilities.md) · [Publication](../vigilia-processing-publication.md)

## Teaser

Verify a synthetic service-latency distribution without requiring individual samples to match in order. Separate filtering and quantization from statistical comparison, and explore the recorded distribution and discrepancy in an interactive publication.

Run all marked blocks in order with the [tutorial runner](README.md#run-the-examples). They use the actual checked-in example and source checkout tools, not a mocked publication or a live hardware experiment. Bash, Python 3 and the configured native `vigilia` dependencies are required; no browser, network, encoder, Docker, root privileges or AI account is needed for automated execution.

## 1. Inspect the product knowledge

Read `produce.py`, `reference.csv` and the specification under `vigilia/specifications/` in the [example directory](../../examples/statistical-processing/). These are independently maintained product and reference inputs. The specification describes the acquisition, graph nodes, domains and comparison policies. Inspection selects the tagged case without executing it.

<!-- workflow: id=inspect tags=tutorial,local,ci:smoke,ci:regression -->
```bash
repository=$(cd "$(dirname "$WV_DOCUMENT")/../.." && pwd)
export PATH="$repository/bin:$PATH"
export NEUROSPACES_HARNESS_OPTION_EMAIL=0
unset WV_STATISTICS_FAULT
test ! -e statistical-processing
cp -a "$repository/examples/statistical-processing" .
cd statistical-processing
vigilia --tag-query example --show-domains --reporting-directory inspection
test -s inspection/processing-selection.json
test ! -e observed.csv
```
<!-- workflow: end -->

## 2. Derive and independently check the references

The reference values are 1, 2, 2 and 3 ms, with mean 2 ms and population variance 0.5 ms². The graph removes build metadata, quantizes values to 0.1 ms, then branches into descriptive statistics and a four-bin histogram over [0, 4]. Bins are left-closed/right-open except for the final bin, which includes the upper endpoint. The expected counts are 0, 1, 2, 1. The application defect replaces one 2 ms sample with 4 ms, changing the mean to 2.5, variance to 1.25 and counts to 0, 1, 1, 2. Statistics use an absolute tolerance of 0.01 for each numeric field (illustrative, not a recommended uniform physical-unit policy); the histogram uses exact comparison. Neither comparison proves equality of the complete distributions or an application SLA. The observed-only residual displays differences in the statistical fields.

<!-- workflow: id=reference tags=tutorial,local,ci:smoke,ci:regression -->
```bash
vigilia --reporting-directory derive-inspection derive --output-directory vigilia
python3 - <<'PYTHON'
from pathlib import Path
import csv
base = Path('vigilia/benchmarks/statistics.module/latency-characterization')
with (base / 'statistics/reference.csv').open() as stream:
    row, = csv.DictReader(stream)
assert float(row['mean']) == 2 and float(row['population_variance']) == 0.5
with (base / 'histogram/reference.csv').open() as stream:
    assert [float(row['count']) for row in csv.DictReader(stream)] == [0, 1, 2, 1]
PYTHON
vigilia-validate-processing vigilia --require-snapshots \
    --reference derived-and-generated/statistics.module/latency-characterization/processing-provenance.json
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
assert [r['status'] for r in comparisons] == [expected] * 2, comparisons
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
export WV_STATISTICS_FAULT=1
verify_run fail failed
python3 - <<'PYTHON'
from pathlib import Path
import csv
p, = Path('report-fail').rglob('statistics-residual/reference.csv')
with p.open() as stream:
    row, = csv.DictReader(stream)
assert float(row['mean']) == 0.5 and float(row['population_variance']) == 0.75
p, = (p for p in Path('report-fail').rglob('histogram/reference.csv')
      if 'derived-and-generated' in p.parts)
with p.open() as stream:
    assert [float(row['count']) for row in csv.DictReader(stream)] == [0, 1, 1, 2]
PYTHON
printf '\n=== Expected defect detected: 2 comparison(s) failed; evidence verified ===\n'
unset WV_STATISTICS_FAULT
printf '\n=== Tutorial 3/3: recovered behavior (expect PASS) ===\n'
verify_run recovered passed
printf '\n=== Pass / intentional failure / recovery: all expectations satisfied ===\n'
```
<!-- workflow: end -->

The failed run records 2 failed comparisons (`statistics-check, histogram-check`) within one native assertion. Its evidence is intact, even though its behavior failed verification. The recovered run gets a different report and does not erase the failed run.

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

Filter and sort the histogram preview, inspect the statistical fields and compare the expected and observed curves. The statistical fields have different physical dimensions; the automatic row-ordinal explorer is a presentation aid, not a substitute for a dimensionally meaningful statistical plot. Publication is read-only and its ZIP package can be independently validated after extraction. The manifest is an integrity inventory, not authentication. Review the retained data and publication before sharing them.

## Retain and explore the result

With the installed automation configuration, the named tutorial workflow retains
its workspace and can open the finished publication:

```bash
automation-workflow documentation tutorial_statistical_verification --help
automation-workflow documentation tutorial_statistical_verification -- --trusted --show
```

Use `--through inspect`, `--through reference` or `--through verification` to
stop earlier in a fresh workspace. See the [launcher options](README.md#launch-the-processing-tutorials-with-automation-workflow).

Alternatively, use the document processor directly without installing the
`automation-workflow` configuration.

The default document runner removes its workspace. From the repository root, use a fresh directory under your actual HOME to retain the reports and HTML (also useful with Snap-confined browsers):

```bash
workspace=$(mktemp -d "$HOME/vigilia-statistical-processing.XXXXXX")
python3 configured-workflows/document-workflows.py execute \
    docs/tutorials/statistical-verification.md --tags tutorial --trusted --cwd "$workspace" && \
    printf 'xdg-open %q\n' "$workspace/statistical-processing/publication/index.html"
```

Execute the final printed command to open the result. Browser interaction is optional and is never part of the marked automated blocks. See the [publication workflow reference](../vigilia-processing-publication.md#publication-through-automation-workflow-d7a) for the equivalent native `automation-workflow` operations and multimedia options. Remove the disposable workspace when finished, or preserve its reports under your evidence retention policy.
