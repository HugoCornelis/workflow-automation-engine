# Signal parameter sweep and approved execution demonstrations

[Demo catalog](README.md) | [Signal processing tutorial](../tutorials/signal-processing-verification.md)

Launch from the source checkout after installing/updating the automation
configuration:

```bash
automation-workflow demo signal_sweep --help
automation-workflow demo signal_sweep -- --trusted --show
automation-workflow demo approved_execution -- --trusted --point half --show
```

Each invocation creates a fresh retained workspace. Without `--show`, it
prints the publication paths and never opens a browser. Use `--workspace DIR`
to select a new or empty directory with an existing parent. Use `--dry-run`
before the operation's `--` separator to inspect the scheduled launcher.
Execution needs the installed native dependencies, Bash and Python 3, not a
network, Docker, real-time kernel, AI account or browser. Review the
checked-in example and the marked procedures before authorizing normal local
execution: `--trusted` does not provide an OS sandbox.

The two marked sequences share the same preparation. The sweep demonstration
runs `prepare`, `sweeps`, `publish`; the approved execution demonstration
runs `prepare`, `request`. These are alternative sequences, not a single
continuously executed tutorial. Their outputs are separate.

## 1. Prepare independent indexed references

The application generates eight sample values. The named points in the checked-in
plan combine amplitude 1 with four histogram bins (unit), and amplitude 0.5
with eight bins (half). A reference sample sequence is independently calculated
from the declared expected waveform, not copied from the tested application.
The common specification remains unchanged across subsequent runs.

<!-- workflow: id=prepare tags=demo,local -->
```bash
repository=$(cd "$(dirname "$WV_DOCUMENT")/../.." && pwd)
export PATH="$repository/bin:$PATH"
export NEUROSPACES_HARNESS_OPTION_EMAIL=0
unset WV_SIGNAL_FAULT
work=$(pwd -P)
example="$repository/examples/signal-processing"
mkdir -p "$work/signal/vigilia/specifications"
cp "$example"/{produce.py,reference.csv,presentation.json,sweep.json,vigilia.config} "$work/signal/"
cp "$example/vigilia/specifications/signal.module.yml" "$work/signal/vigilia/specifications/"
cd "$work/signal"
spec=vigilia/specifications/signal.module.yml
python3 - "$spec" <<'PYTHON'
import sys
from pathlib import Path
p = Path(sys.argv[1])
text = p.read_text()
needle = 'id: signal-characterization'
assert text.count(needle) == 1
p.write_text(text.replace(needle, needle + '\n          reference_identity: parameter-set', 1))
PYTHON
sha256sum "$spec" > "$work/spec.sha256"
vigilia-sweep plan sweep.json > "$work/expanded-plan.json"
prepare_reference() {
    local label=$1 amplitude=$2 bins=$3 id
    python3 - "$amplitude" <<'PYTHON'
import sys
from pathlib import Path
amplitude = float(sys.argv[1])
Path('reference.csv').write_text('build,sample\n' + ''.join(
    f'reference,{amplitude * x}\n' for x in (0, 1, 0, -1, 0, 1, 0, -1)))
PYTHON
    local parameters=(--module signal.module.yml
        --parameter "application.amplitude=$amplitude"
        --parameter "processing.histogram-bins=$bins")
    vigilia "${parameters[@]}" --reporting-directory "$work/inspect-$label" --show-parameters
    id=$(python3 - "$work/inspect-$label/processing-parameters.json" <<'PYTHON'
import json
import sys
from pathlib import Path
case, = json.loads(Path(sys.argv[1]).read_text())['cases']
print(case['parameter_set_id'])
PYTHON
    )
    vigilia "${parameters[@]}" --reporting-directory "$work/derive-$label" derive --output-directory vigilia
    local base="vigilia/parameter-sets/$id"
    vigilia-validate-processing "$base" --require-snapshots \
        --reference derived-and-generated/signal.module/signal-characterization/processing-provenance.json
    python3 - "$base" "$amplitude" <<'PYTHON'
import csv
import sys
from pathlib import Path
base = Path(sys.argv[1]) / 'benchmarks/signal.module/signal-characterization'
amplitude = float(sys.argv[2])
with (base / 'spectrum/reference.csv').open() as stream:
    spectrum = list(csv.DictReader(stream))
assert [float(row['frequency_hz']) for row in spectrum] == [0, 1, 2, 3, 4]
assert all(abs(float(row['amplitude']) - expected) < 1e-12
           for row, expected in zip(spectrum, [0, 0, amplitude, 0, 0]))
with (base / 'statistics/reference.csv').open() as stream:
    stats, = csv.DictReader(stream)
assert abs(float(stats['mean'])) < 1e-12
assert abs(float(stats['population_variance']) - amplitude ** 2 / 2) < 1e-12
PYTHON
    test ! -e observed.csv
}
prepare_reference unit 1 4
prepare_reference half 0.5 8
sha256sum -c "$work/spec.sha256"
```
<!-- workflow: end -->

## 2. Execute both the passing and deliberately failing sweeps

The first sweep must pass both points. The second runs the same specification
and independently prepared references with the example's explicit fault
injection. Its expected nonzero status is accepted only when the independent
validator confirms complete evidence and both point outcomes are verified
mismatches (not execution errors). The quality gate must reject the failed
sweep. Each point has its own native report.

<!-- workflow: id=sweeps tags=demo,local -->
```bash
vigilia-sweep run sweep.json --trusted --workspace "$work/signal" \
    --output-directory "$work/sweep"
vigilia-sweep validate "$work/sweep" --require-pass
if WV_SIGNAL_FAULT=1 vigilia-sweep run sweep.json --trusted \
        --workspace "$work/signal" --output-directory "$work/sweep-fault"; then
    echo 'Unexpected pass with injected fault' >&2
    exit 1
else
    test "$?" -eq 1
fi
vigilia-sweep validate "$work/sweep-fault"
if vigilia-sweep validate "$work/sweep-fault" --require-pass; then
    echo 'Failed sweep unexpectedly passed the quality gate' >&2
    exit 1
else
    test "$?" -eq 1
fi
python3 - "$work" <<'PYTHON'
import json
import sys
from pathlib import Path
work = Path(sys.argv[1])
run_ids = []
for name, verdict in [('sweep', 'passed'), ('sweep-fault', 'failed')]:
    result = json.loads((work / name / 'sweep.json').read_text())
    assert result['inspection_gate'] == 'ready'
    assert [row['id'] for row in result['points']] == ['unit', 'half']
    assert [row['status'] for row in result['points']] == [verdict, verdict]
    ids = [row['run_id'] for row in result['points']]
    assert all(ids)
    run_ids.extend(ids)
assert len(set(run_ids)) == 4
PYTHON
sha256sum -c "$work/spec.sha256"
```
<!-- workflow: end -->

## 3. Publish and explore the retained results

The publisher validates, reads and packages each retained sweep without
changing the original evidence or rerunning the application. The resulting
HTML pages are portable and work offline.

<!-- workflow: id=publish tags=demo,local -->
```bash
cd "$work"
sha256sum sweep/sweep-manifest.json sweep-fault/sweep-manifest.json > sweep-manifests.sha256
for name in sweep sweep-fault; do
    vigilia-sweep publish "$name" --output-directory "$name-publication" --interactive
    vigilia-validate-publication "$name-publication"
    vigilia-validate-publication "$name-publication" --package "$name-publication.zip"
done
sha256sum -c sweep-manifests.sha256
vigilia-sweep validate sweep --require-pass
vigilia-sweep validate sweep-fault
```
<!-- workflow: end -->

### Five exploration steps

1. Open `sweep-publication/index.html`. Observe the two original passing
   outcomes and distinct native run and parameter-set identities.
2. Select `application.amplitude` with recorded value 1 (unit), and
   `processing.histogram-bins` with value 4. Follow **Processing evidence**:
   inspect the waveform, spectrum, statistics, exact consumed reference
   artifacts and checkpoint verdicts.
3. Return to the overview. Select amplitude 1 and eight histogram bins. Both
   values occurred separately, but that combination was never a sweep point.
   Observe the explicit absence of a retained result: no verification is
   fabricated, borrowed, interpolated or started.
4. Reset the filters. Select the half-amplitude configuration (0.5 and eight
   bins), and compare its independent native detail page with the unit point.
5. Open `sweep-fault-publication/index.html`. Both fault points have
   independently verified mismatches. Filtering does not change original
   totals or verdicts, and an integrity-valid failed report does not pass
   the quality gate.

### Explore the parameter space (D11a)

Reset the filters and open **Explore outcome matrix**. Set the horizontal
parameter to `application.amplitude` and the vertical parameter to
`processing.histogram-bins`. The two accepted coordinates show distinct
points with links to their own evidence (two passes in the passing sweep,
two mismatches in the fault sweep). The other two cells say **No accepted
point**, not failed or passed. Select an outcome filter to see the difference
between a filtered-out existing point and an absent coordinate.

Try searching for `half`, sorting by amplitude, or limiting the amplitude
range using the retained minimum and maximum choices. The facet counts
describe the current selection, not the original verification totals. Larger
retained sweeps use pagination and a bounded matrix; the full source table
remains available without JavaScript.

The ZIP files contain each publication's validated inventory. They are
presentation packages, not replacements for the separate source evidence.
Neither the HTML selectors nor the ZIP archive initiates application
execution.

## 4. Alternative sequence: explicitly approve and request a fresh run

Start a fresh workspace using the approved execution demo instead of the
sweep sequence. After preparation, fingerprint the reviewed project and
catalog, list the approved points and request only one exact point. The
demo stores the printed approval digest for convenience in its workspace;
in an operational context retain the trusted digest independently. This
is a local operator interface, not a signature, user identity or sandbox.

<!-- workflow: id=request tags=demo,local -->
```bash
point=${WV_DEMO_POINT:-unit}
case "$point" in unit|half) ;; *) exit 2 ;; esac
pin=$(vigilia-execute approve sweep.json --workspace "$work/signal" \
    --output "$work/approval.json" --trusted)
printf '%s\n' "$pin" > "$work/approval.sha256"
vigilia-execute list "$work/approval.json" --approval-sha256 "$pin"
vigilia-execute request "$work/approval.json" --approval-sha256 "$pin" \
    --point "$point" --workspace "$work/signal" \
    --output-directory "$work/request-$point" --trusted
vigilia-execute validate "$work/request-$point" --approval-sha256 "$pin" --require-pass
test ! -e observed.csv
sha256sum -c "$work/spec.sha256"
after=$(vigilia-execute approve sweep.json --workspace "$work/signal" \
    --output "$work/approval-after.json" --trusted)
test "$after" = "$pin"
vigilia-sweep publish "$work/request-$point/sweep" \
    --output-directory "$work/request-publication" --interactive
vigilia-validate-publication "$work/request-publication" --package "$work/request-publication.zip"
```
<!-- workflow: end -->

Inspect the request UUID, selected point, approval and nested native run.
The unchanged approval digest demonstrates that the staged request did not
modify the reviewed project. The publication displays that new independent
run. It does not expose a browser execution button.

To learn how each operation works, see the [processing pipeline
contract](../vigilia-processing-pipelines.md) and [publication
guide](../vigilia-processing-publication.md).
