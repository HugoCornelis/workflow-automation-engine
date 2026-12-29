# Signal-processing verification

[Technical tutorials](README.md) · [Processing architecture](../vigilia-processing-pipelines.md) · [Utilities](../vigilia-processing-utilities.md) · [Publication](../vigilia-processing-publication.md)

## Teaser

Verify eight uniformly spaced samples at 8 Hz through a shared processing graph. One application execution supplies the waveform, Fourier spectrum, statistics, histogram and diagnostic residual. No audio device or external scientific library is required.

Run all marked blocks in order with the [tutorial runner](README.md#run-the-examples). They use the actual checked-in example and source checkout tools, not a mocked publication or a live hardware experiment. Bash, Python 3 and the configured native `vigilia` dependencies are required; no browser, network, encoder, Docker, root privileges or AI account is needed for automated execution.

## 1. Inspect the product knowledge

Read `produce.py`, `reference.csv` and the specification under `vigilia/specifications/` in the [example directory](../../examples/signal-processing/). These are independently maintained product and reference inputs. The specification describes the acquisition, graph nodes, domains and comparison policies. Inspection selects the tagged case without executing it. The typed processing
parameters declare the sample rate assumed by the spectrum calculation,
quantization, histogram bin count and comparison tolerance. They are fixed
defaults bound to individual processing arguments, not controls of the
tested application's sampling rate. The distinct command-definition parameter
`application.amplitude` supplies the peak amplitude to `produce.py --amplitude`.
It defaults to 1, matching the independently specified unit-amplitude reference.

<!-- workflow: id=inspect tags=tutorial,local,ci:smoke,ci:regression -->
```bash
repository=$(cd "$(dirname "$WV_DOCUMENT")/../.." && pwd)
export PATH="$repository/bin:$PATH"
export NEUROSPACES_HARNESS_OPTION_EMAIL=0
unset WV_SIGNAL_FAULT
test ! -e signal-processing
cp -a "$repository/examples/signal-processing" .
cd signal-processing
vigilia --tag-query example --show-domains --reporting-directory inspection
test -s inspection/processing-selection.json
vigilia --tag-query example --show-parameters --reporting-directory parameter-inspection
python3 - <<'PYTHON'
import json
from pathlib import Path
inventory = json.loads(Path('parameter-inspection/processing-parameters.json').read_text())
case, = inventory['cases']
command, = inventory['commands']
assert command['argv'] == ['python3', 'produce.py', '--amplitude', '1']
assert command['parameters']['application']['amplitude']['value'] == 1
params = case['parameters']['processing']
assert params['sample-rate']['value'] == 8 and params['sample-rate']['unit'] == 'Hz'
assert params['histogram-bins']['value'] == 4
PYTHON
test ! -e observed.csv
```
<!-- workflow: end -->

## 2. Derive and independently check the references

The checked-in [signal graph](../../examples/signal-processing/vigilia/specifications/signal.module.yml) removes build metadata and quantizes samples before branching. The reference waveform is a 2 Hz sinusoid of unit amplitude; the population variance is 0.5. The FFT uses a one-sided amplitude spectrum, not a power spectral density. The fault changes one sample from 1 to 0.25, resulting in four failed comparisons. The observed-only residual and its figure consume the spectral comparison artifact and are still produced after mismatch.

<!-- workflow: id=reference tags=tutorial,local,ci:smoke,ci:regression -->
```bash
vigilia --reporting-directory derive-inspection derive --output-directory vigilia
python3 - <<'PYTHON'
from pathlib import Path
import csv
base = Path('vigilia/benchmarks/signal.module/signal-characterization')
with (base / 'spectrum/reference.csv').open() as stream:
    rows = list(csv.DictReader(stream))
assert [float(row['frequency_hz']) for row in rows] == [0, 1, 2, 3, 4]
assert all(abs(float(row['amplitude']) - expected) < 1e-12
           for row, expected in zip(rows, [0, 0, 1, 0, 0]))
with (base / 'statistics/reference.csv').open() as stream:
    stats, = csv.DictReader(stream)
assert float(stats['mean']) == 0 and float(stats['population_variance']) == 0.5
PYTHON
vigilia-validate-processing vigilia --require-snapshots \
    --reference derived-and-generated/signal.module/signal-characterization/processing-provenance.json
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
assert [r['status'] for r in comparisons] == [expected] * 4, comparisons
provenance, = report.rglob('processing-provenance.json')
inspection = json.loads(Path('parameter-inspection/processing-parameters.json').read_text())['cases'][0]
retained = json.loads(provenance.read_text())
assert retained['parameters'] == inspection['parameters']
command, = json.loads(Path('parameter-inspection/processing-parameters.json').read_text())['commands']
execution = records[0]['application_execution']
assert execution['argv'] == command['argv']
assert execution['parameters'] == command['parameters']
assert execution['status'] == 'spawned'
assert retained['application_execution'] == execution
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
export WV_SIGNAL_FAULT=1
verify_run fail failed
python3 - <<'PYTHON'
from pathlib import Path
import json
p, = Path('report-fail').rglob('spectrum-check/reference.json')
result = json.loads(p.read_text())
assert result['verdict'] == 'failed' and result['mismatch_count'] > 0
for name in ('waveform-figure', 'spectrum-figure', 'residual-figure'):
    figure, = Path('report-fail').rglob(f'{name}/reference.svg')
    assert '<svg' in figure.read_text()
PYTHON
printf '\n=== Expected defect detected: 4 comparison(s) failed; evidence verified ===\n'
unset WV_SIGNAL_FAULT
printf '\n=== Tutorial 3/3: recovered behavior (expect PASS) ===\n'
verify_run recovered passed
printf '\n=== Pass / intentional failure / recovery: all expectations satisfied ===\n'
```
<!-- workflow: end -->

The failed run records 4 failed comparisons (`waveform-check, spectrum-check, statistics-check, histogram-check`) within one native assertion. Its evidence is intact, even though its behavior failed verification. The recovered run gets a different report and does not erase the failed run.

## 4. Publish and preserve the diagnostic evidence

The repository publication workflow helper is the implementation behind `automation-workflow documentation publication_dossier`. Invoke it directly in this disposable tutorial so no installed project configuration or launcher in your normal HOME is needed. It generates both the specification manual and the selected processing publication. The checked-in
[presentation profile](../../examples/signal-processing/presentation.json) opens the exact consumed
waveform comparison with both sample curves selected, and opens the retained spectrum artifact with
its amplitude curves selected. This configures initial browser views, not the waveform acquisition,
FFT, tolerance or verdict.

<!-- workflow: id=publication tags=tutorial,local,ci:smoke,ci:regression -->
```bash
python3 "$repository/configured-workflows/publication-workflows.py" dossier \
    --workspace "$PWD" --tag-query example --reference-base vigilia \
    --report report-fail --require-snapshots --interactive \
    --presentation presentation.json --output-directory dossier
vigilia-validate-publication dossier
vigilia-validate-publication dossier --package dossier.zip
python3 - <<'PYTHON'
import json
from pathlib import Path
page = Path('dossier/processing/index.html').read_text()
assert 'Native assertion outcome: failed' in page
assert 'data-vigilia-csv' in page
assert 'Recorded typed application parameters' in page
assert 'application.amplitude' in page
assert page.count('data-vigilia-presentation=') == 2
assert json.loads(Path('dossier/processing/presentation-profile.json').read_text()) == json.loads(Path('presentation.json').read_text())
assert page.count('src="data:image/svg+xml;base64,') == 5
assert Path('dossier/specifications/index.html').is_file()
PYTHON
vigilia-evidence verify report-fail
sha256sum -c reference.sha256
printf '\n=== Tutorial completed successfully; diagnostic publication validated ===\n'
```
<!-- workflow: end -->

The configured waveform comparison and spectrum artifact curve explorers open automatically. Expand other numerical curve explorers, such as the residual CSV artifact, as needed. Change the range or selected curves, then use **Reset plot** to restore the declared initial settings. The interactive horizontal axis is row ordinal, not automatically frequency or simulation time; the static spectrum SVG explicitly uses frequency in Hz. The recorded comparison verdicts do not change when you adjust a view. Publication is read-only and its ZIP package can be independently validated after extraction. The manifest is an integrity inventory, not authentication. Review the retained data and publication before sharing them.

## Retain and explore the result

With the installed automation configuration, the named tutorial workflow retains
its workspace and can open the finished publication:

```bash
automation-workflow documentation tutorial_signal_processing --help
automation-workflow documentation tutorial_signal_processing -- --trusted --show
```

Use `--through inspect`, `--through reference` or `--through verification` to
stop earlier in a fresh workspace. See the [launcher options](README.md#launch-the-processing-tutorials-with-automation-workflow).

Alternatively, use the document processor directly without installing the
`automation-workflow` configuration.

The default document runner removes its workspace. From the repository root, use a fresh directory under your actual HOME to retain the reports and HTML (also useful with Snap-confined browsers):

```bash
workspace=$(mktemp -d "$HOME/vigilia-signal-processing.XXXXXX")
python3 configured-workflows/document-workflows.py execute \
    docs/tutorials/signal-processing-verification.md --tags tutorial --trusted --cwd "$workspace" && \
    printf 'xdg-open %q\n' "$workspace/signal-processing/dossier/index.html"
```

Execute the final printed command to open the result. Browser interaction is optional and is never part of the marked automated blocks. See the [publication workflow reference](../vigilia-processing-publication.md#publication-through-automation-workflow-d7a) for the equivalent native `automation-workflow` operations and multimedia options. Remove the disposable workspace when finished, or preserve its reports under your evidence retention policy.

In the publication, expand the reference and observed processing details to
inspect their recorded typed parameters and argument binding positions.
Reference comparison bindings are correctly shown as not run. The observed
record also displays the exact application argv and its typed amplitude; the
reference does not claim an application startup. The amplitude is not a
presentation control, and changing it does not automatically make the existing
reference applicable. The original
test outcomes remain authoritative; these tables do not rerun or alter the
application. For now, changes to parameter defaults belong in a reviewed
specification and reference derivation, not an interactive override.


The presentation profile is independent of the test specification and inspected
application/processing parameters. Edit a copy of `presentation.json` and
republish into a new directory using the existing immutable report and
reference; no new application execution is needed. See the [D9c profile
contract](../vigilia-processing-publication.md#typed-presentation-parameters-d9c).

## Optional: compare two parameter configurations (D10a)

This supplementary exercise is intentionally separate from the four-stage
tutorial. It demonstrates independent reference identities without changing
the original example or running the application to generate its benchmark.
Use a fresh disposable copy of the example. Starting from the repository root:

```bash
repository=$(git rev-parse --show-toplevel)
export PATH="$repository/bin:$PATH"
export NEUROSPACES_HARNESS_OPTION_EMAIL=0
unset WV_SIGNAL_FAULT
work=$(mktemp -d "$HOME/vigilia-signal-parameter-sets.XXXXXXXX")
cp -a "$repository/examples/signal-processing" "$work/signal"
cd "$work/signal"
cp vigilia/specifications/signal.module.yml "$work/original.module.yml"
```

Run the following function first for unit amplitude, then for half amplitude.
It prepares the specification and independent analytical reference, inspects
the resulting identity, derives and validates its benchmark tree, and then
runs native verification into a fresh report. Half amplitude stays within
the fixed histogram range of the original tutorial.

```bash
verify_configuration() (
    set -e
    label=$1
    amplitude=$2
    python3 - "$work/original.module.yml" "$amplitude" <<'PYTHON'
import sys
from pathlib import Path
original, amplitude = sys.argv[1:]
assert amplitude in ('1', '0.5')
spec = Path(original).read_text()
spec = spec.replace('id: signal-characterization',
                    'id: signal-characterization\n          reference_identity: parameter-set', 1)
spec = spec.replace('default: 1\n          minimum: 0',
                    f'default: {amplitude}\n          minimum: 0', 1)
Path('vigilia/specifications/signal.module.yml').write_text(spec)
# Independent ideal 2 Hz waveform at 8 Hz sampling, not observed.csv.
Path('reference.csv').write_text('build,sample\n' + ''.join(
    f'reference,{float(amplitude) * x}\n' for x in (0, 1, 0, -1, 0, 1, 0, -1)))
PYTHON
    vigilia --show-parameters --reporting-directory "inspect-$label"
    id=$(python3 - "$label" <<'PYTHON'
import json
import sys
from pathlib import Path
case, = json.loads(Path(f'inspect-{sys.argv[1]}/processing-parameters.json').read_text())['cases']
print(case['parameter_set_id'])
PYTHON
    )
    vigilia --reporting-directory "derive-$label" derive --output-directory vigilia
    base="vigilia/parameter-sets/$id"
    vigilia-validate-processing "$base" --require-snapshots \
        --reference derived-and-generated/signal.module/signal-characterization/processing-provenance.json
    vigilia --console-type linear --reporting-directory "report-$label" --output-xml-junit
    vigilia-validate-processing "report-$label" --require-snapshots
    vigilia-evidence seal "report-$label"
    vigilia-evidence verify "report-$label"
    vigilia-publish-processing --reference-base "$base" --report "report-$label" \
        --interactive --output-directory "publication-$label"
    vigilia-validate-publication "publication-$label"
)
verify_configuration unit 1
verify_configuration half 0.5
```

Explore `publication-unit/index.html` and `publication-half/index.html`.
The two pages show different parameter-set identities and amplitudes in their
reference and observed spectra. The first run's benchmark tree and evidence
are not replaced when deriving the second. Changing a parameter without
deriving a corresponding reference causes an execution error, not a
successful verification or fallback to the other set. The publication
controls still change only presentation. No new run is initiated by a web
page. This exercise needs no change to the installed tutorial command; the
targeted native regression is `NativeTests.test_native_indexed_signal_references`
in `ci/tests/test-vigilia-processing.py --native`.

## Optional: invocation overrides (D10b)

This alternative to the D10a exercise changes the application amplitude and
histogram bin count **without editing their default values**. It uses a fresh
copy of the example and enables indexed references once. The existing named
four-stage workflow continues to use its original unit-amplitude example.

From the repository root:

```bash
repository=$(git rev-parse --show-toplevel)
export PATH="$repository/bin:$PATH"
export NEUROSPACES_HARNESS_OPTION_EMAIL=0
unset WV_SIGNAL_FAULT
work=$(mktemp -d "$HOME/vigilia-signal-overrides.XXXXXXXX")
cp -a "$repository/examples/signal-processing" "$work/signal"
cd "$work/signal"
spec=vigilia/specifications/signal.module.yml
python3 - "$spec" <<'PYTHON'
import sys
from pathlib import Path
p = Path(sys.argv[1])
p.write_text(p.read_text().replace('id: signal-characterization',
    'id: signal-characterization\n          reference_identity: parameter-set', 1))
PYTHON
sha256sum "$spec" > "$work/spec.sha256"
```

The independent raw reference must be appropriate to the application
amplitude. The following function creates that analytical reference and uses
the same CLI overrides for inspection, derivation and verification.

```bash
verify_configuration() (
    set -e
    label=$1
    amplitude=$2
    bins=$3
    python3 - "$amplitude" <<'PYTHON'
import sys
from pathlib import Path
amplitude = float(sys.argv[1])
Path('reference.csv').write_text('build,sample\n' + ''.join(
    f'reference,{amplitude * x}\n' for x in (0, 1, 0, -1, 0, 1, 0, -1)))
PYTHON
    parameters=(--module signal.module.yml
        --parameter "application.amplitude=$amplitude"
        --parameter "processing.histogram-bins=$bins")
    vigilia "${parameters[@]}" --reporting-directory "inspect-$label" --show-parameters
    id=$(python3 - "$label" <<'PYTHON'
import json
import sys
from pathlib import Path
case, = json.loads(Path(f'inspect-{sys.argv[1]}/processing-parameters.json').read_text())['cases']
print(case['parameter_set_id'])
PYTHON
    )
    vigilia "${parameters[@]}" --reporting-directory "derive-$label" derive --output-directory vigilia
    base="vigilia/parameter-sets/$id"
    vigilia-validate-processing "$base" --require-snapshots \
        --reference derived-and-generated/signal.module/signal-characterization/processing-provenance.json
    vigilia "${parameters[@]}" --console-type linear --reporting-directory "report-$label" --output-xml-junit
    vigilia-validate-run-metadata "report-$label/run.json"
    vigilia-validate-processing "report-$label" --require-snapshots
    vigilia-evidence seal "report-$label"
    vigilia-evidence verify "report-$label"
    vigilia-publish-processing --reference-base "$base" --report "report-$label" \
        --interactive --output-directory "publication-$label"
    vigilia-validate-publication "publication-$label"
    sha256sum -c "$work/spec.sha256"
)
verify_configuration unit 1 4
verify_configuration half 0.5 8
```

Compare the two `processing-parameters.json` inspections and the
`parameter_overrides` object in each report's `run.json`. Both publication
pages disclose the accepted invocation arguments. The source specification's
hash remains unchanged across both runs. The reference samples are generated
independently; reusing the observed application output as a reference would
not verify the intended waveform.

Try a new value with no matching reference (use a new reporting directory):

```bash
vigilia --module signal.module.yml --parameter application.amplitude=0.75 \
    --reporting-directory missing-reference
```

This is expected to return a nonzero status before starting the tested
application. Do not remove the earlier report directories to retry; choose
fresh output names. To actually verify the new value, first prepare and
review its applicable reference using the same parameters.


## Optional: parameter sweep (D10c)

For a self-contained demonstration that prepares both indexed references and
publishes the passing and faulty sweeps, use the [signal sweep demo](../demos/signal-parameter-sweep.md):

```bash
automation-workflow demo signal_sweep -- --trusted --show
```

The following exercise remains useful for studying the commands individually.

Continue in the disposable D10b exercise workspace after `verify_configuration
unit 1 4` and `verify_configuration half 0.5 8` have independently derived and
validated both reference configurations. The checked-in `sweep.json` declares
these same two named points. No specification edits or reference generation
occur during the sweep. Preview the plan from `$work/signal`:

```bash
cd "$work/signal"
vigilia-sweep plan sweep.json
```

Run the sweep and validate both its integrity and its all-points quality gate:

```bash
vigilia-sweep run sweep.json --trusted --workspace "$work/signal" \
    --output-directory "$work/sweep"
vigilia-sweep validate "$work/sweep"
vigilia-sweep validate "$work/sweep" --require-pass
sha256sum -c "$work/spec.sha256"
```

Both points should pass with distinct native run IDs and parameter-set IDs.
Inspect `$work/sweep/sweep.json`, the separate native reports under `runs/unit`
and `runs/half`, and the corresponding inspection and console logs. The
original D10b reports and publications are not overwritten. To demonstrate
independent verified mismatches, explicitly inject the example's application
fault for a *new* sweep:

```bash
if WV_SIGNAL_FAULT=1 vigilia-sweep run sweep.json --trusted \
        --workspace "$work/signal" --output-directory "$work/sweep-fault"; then
    echo 'Unexpected pass with the injected fault' >&2
    exit 1
else
    test "$?" -eq 1
fi
vigilia-sweep validate "$work/sweep-fault"
python3 - "$work/sweep-fault/sweep.json" <<'PYTHON'
import json, sys
from pathlib import Path
result = json.loads(Path(sys.argv[1]).read_text())
assert result['inspection_gate'] == 'ready'
assert [point['status'] for point in result['points']] == ['failed', 'failed']
PYTHON
```

The integrity validator accepts this correctly retained failed sweep;
`--require-pass` refuses it. An infrastructure error or missing reference is
not a verified mismatch and stops subsequent points.

The source automation configuration offers the same interface from the
repository checkout (using the same retained workspace and fresh destination):

```bash
cd "$repository"
automation-workflow test parameter_sweep_plan "$work/signal/sweep.json"
automation-workflow test parameter_sweep_run "$work/signal/sweep.json" --dry-run -- \
    --trusted --workspace "$work/signal" --output-directory "$work/workflow-sweep"
automation-workflow test parameter_sweep_run "$work/signal/sweep.json" -- \
    --trusted --workspace "$work/signal" --output-directory "$work/workflow-sweep"
automation-workflow test parameter_sweep_validate "$work/workflow-sweep" -- --require-pass
```

See the [parameter sweep contract](../vigilia-processing-pipelines.md#518-d10c-bounded-declarative-parameter-sweeps)
for Cartesian axes, execution limits and evidence semantics.

## Optional: explore retained sweep results (D11)

Continue after the optional D10c exercise, with `$work/sweep` and
`$work/sweep-fault` already finalized. The next commands read those results;
they do not start the signal application or generate reference artifacts.

```bash
vigilia-sweep publish "$work/sweep" --output-directory "$work/sweep-publication" --interactive
vigilia-sweep publish "$work/sweep-fault" --output-directory "$work/fault-publication" --interactive
vigilia-validate-publication "$work/sweep-publication"
vigilia-validate-publication "$work/fault-publication"
xdg-open "$work/sweep-publication/index.html"
```

1. Observe the two original passing outcomes and their distinct native run
   and parameter-set identities.
2. Select `application.amplitude` with the recorded value 1 (the unit
   amplitude point). Select `processing.histogram-bins` with value 4.
   Open its **Processing evidence** link and inspect the waveform, spectrum,
   statistics, exact consumed benchmarks and checkpoint verdicts.
3. Return to the overview. Select amplitude 1 together with eight histogram
   bins. These values occurred separately but that combination was not a
   sweep point. The page explicitly shows no retained matching result.
   It does not launch a new verification or borrow a result from another set.
4. Reset the filters and examine the half-amplitude configuration.
5. Open `$work/fault-publication/index.html`. Both fault points have
   independently verified mismatches. Filtering does not change the original
   failed outcomes.

The same publication is available through the documentation target
(from the repository checkout), using a new destination:

```bash
cd "$repository"
automation-workflow documentation publication_sweep --help
automation-workflow documentation publication_sweep --dry-run -- \
    --sweep "$work/sweep" --output-directory "$work/workflow-sweep-publication" --interactive
automation-workflow documentation publication_sweep -- \
    --sweep "$work/sweep" --output-directory "$work/workflow-sweep-publication" --interactive
automation-workflow documentation publication_package -- \
    --output-directory "$work/workflow-sweep-publication" --archive "$work/sweep-publication.zip"
automation-workflow documentation publication_show -- \
    --output-directory "$work/workflow-sweep-publication"
vigilia-sweep validate "$work/sweep" --require-pass
```

These optional exercises are outside the four default launcher stages, so
the short tutorial remains unchanged. See the
[publication contract](../vigilia-processing-publication.md#interactive-sweep-publication-d11)
for the difference between selecting retained results and authorized new
application execution.

## Optional: approved local execution (D12a)

Continue after the optional D10b exercise (both independent references exist)
or D10c/D11, using the same disposable `$work/signal` project and fresh
destinations outside it. Read the example's code, specification, benchmarks
and sweep plan before approving them. The project must not contain secrets,
symlinks, special files or a Git metadata directory. Do not run the approval
on the entire repository. Ensure the example's fault-injection environment
variable is unset for the normal exercise.

```bash
unset WV_SIGNAL_FAULT
pin=$(vigilia-execute approve "$work/signal/sweep.json" \
    --workspace "$work/signal" --output "$work/execution-approval.json" --trusted)
printf 'Retain approval SHA-256 independently: %s\n' "$pin"
vigilia-execute list "$work/execution-approval.json" --approval-sha256 "$pin"
vigilia-execute request "$work/execution-approval.json" --approval-sha256 "$pin" \
    --point unit --workspace "$work/signal" --output-directory "$work/request-unit" --trusted
vigilia-execute validate "$work/request-unit" --approval-sha256 "$pin" --require-pass
```

Try the other approved point through the source automation configuration.
The dry-run displays the literal invocation without starting the application.

```bash
cd "$repository"
automation-workflow test execution_request --help
automation-workflow test execution_request "$work/execution-approval.json" --dry-run -- \
    --approval-sha256 "$pin" --point half --workspace "$work/signal" \
    --output-directory "$work/request-half" --trusted
automation-workflow test execution_request "$work/execution-approval.json" -- \
    --approval-sha256 "$pin" --point half --workspace "$work/signal" \
    --output-directory "$work/request-half" --trusted
automation-workflow test execution_validate "$work/request-half" -- --approval-sha256 "$pin" --require-pass
vigilia-sweep publish "$work/request-half/sweep" --output-directory "$work/request-publication" --interactive
vigilia-validate-publication "$work/request-publication"
xdg-open "$work/request-publication/index.html"
```

Compare the two request records and the corresponding native run IDs.
They are independent fresh runs, not views of old sweep points. The existing
source workspace and its earlier evidence are not reused as output locations.
An unknown point ID or an incorrect approval digest is refused before execution.
The point catalog is an authorization constraint, not a guarantee of
successful verification. A fresh request never derives its own reference
from the tested application.

The local copy is **not a security sandbox**; execute only trusted code with
a trusted runtime and quiescent project tree. The pin identifies approved
bytes, not an authenticated user. See the
[local execution contract](../vigilia-processing-pipelines.md#520-d12a-approved-local-execution-requests).
This optional exercise does not change the four default launcher stages.
