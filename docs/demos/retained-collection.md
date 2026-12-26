# Collection of independent verification experiments

[Demo catalog](README.md) | [Signal sweep demonstration](signal-parameter-sweep.md)

Launch from the source checkout:

```bash
automation-workflow demo retained_collection --help
automation-workflow demo retained_collection -- --trusted --show
```

The demo prepares two independent sweeps (passing and deliberately failing)
and one approved fresh request using the existing signal demos. It then
indexes the finalized sources, queries them and publishes a collection.
The catalog and original evidence remain distinct from the index. The
collection operations themselves are read-only and do not require trust to
execute project code; the demo needs `--trusted` only to prepare its sources.
Review both procedures first. The retained workspace is never reused.

## Prepare independent sources

<!-- workflow: id=prepare tags=demo,local -->
```bash
repository=$(cd "$(dirname "$WV_DOCUMENT")/../.." && pwd)
export PATH="$repository/bin:$PATH"
work=$(pwd -P)
python3 "$repository/configured-workflows/demo-workflows.py" signal_sweep \
    --trusted --workspace "$work/sweeps"
python3 "$repository/configured-workflows/demo-workflows.py" approved_execution \
    --trusted --point half --workspace "$work/approved"
python3 - "$work" <<'PYTHON'
import json
import sys
from pathlib import Path
root = Path(sys.argv[1])
# Demo convenience only: in operational use retain the approval pin
# independently of the original request evidence.
pin = (root / 'approved/approval.sha256').read_text().strip()
sources = [
    dict(id='passing', kind='sweep', path='sweeps/sweep'),
    dict(id='fault', kind='sweep', path='sweeps/sweep-fault'),
    dict(id='approved-half', kind='request', path='approved/request-half', approval_sha256=pin),
]
(root / 'catalog.json').write_text(json.dumps(dict(schema_version=1, sources=sources), indent=2) + '\n')
PYTHON
```
<!-- workflow: end -->

## Index, query and publish the collection

<!-- workflow: id=collect tags=demo,local -->
```bash
cd "$work"
sha256sum sweeps/sweep/sweep-manifest.json sweeps/sweep-fault/sweep-manifest.json \
    approved/request-half/execution-manifest.json > source-manifests.sha256
vigilia-collection build catalog.json --source-root "$work" --output-directory collection
vigilia-collection validate collection --source-root "$work"
vigilia-collection query collection --source-root "$work" --outcome passed > passing-points.json
vigilia-collection query collection --source-root "$work" --outcome failed > failed-points.json
vigilia-collection query collection --source-root "$work" \
    --parameter application.amplitude number 0.5 '' > half-amplitude-points.json
python3 - <<'PYTHON'
import json
from pathlib import Path
def records(name):
    result = json.loads(Path(name + '-points.json').read_text())
    assert result['matched_points'] == len(result['points'])
    return result['points']
passed, failed, half = records('passing'), records('failed'), records('half-amplitude')
assert len(passed) == 3 and len(failed) == 2 and len(half) == 3
assert {p['source'] for p in half} == {'passing', 'fault', 'approved-half'}
assert len({p['parameter_set_id'] for p in half}) == 1
assert len({p['run_id'] for p in passed + failed}) == 5
PYTHON
# Reconcile once for repeated offline metadata queries. Store the emitted
# pin outside the derived snapshot directory (in production, independently).
vigilia-collection prepare-query collection --source-root "$work" \
    --output-directory query-snapshot > query-snapshot-receipt.json
snapshot_pin=$(python3 -c 'import json; print(json.load(open("query-snapshot-receipt.json"))["snapshot_sha256"])')
vigilia-collection query-index query-snapshot --snapshot-sha256 "$snapshot_pin" \
    --parameter application.amplitude number 0.5 '' --limit 1 --offset 1 > snapshot-half-page.json
vigilia-collection query-index query-snapshot --snapshot-sha256 "$snapshot_pin" \
    --source fault --point half > snapshot-fault-half.json
python3 - <<'PYTHON'
import json
from pathlib import Path
def data(name):
    return json.loads(Path(name + '.json').read_text())
page = data('snapshot-half-page')
assert page['source_validation'] == 'collection-reconciled-at-preparation-only'
assert page['matched_points'] == 3 and page['points'] == data('half-amplitude-points')['points'][1:2]
fault = data('snapshot-fault-half')
assert len(fault['points']) == 1 and fault['points'][0]['status'] == 'failed'
assert fault['index_sha256'] == data('half-amplitude-points')['index_sha256']
PYTHON
# Materialize only the selected fault point, not the rest of the sweep.
# The receipt supplies the independently retained pins in this local demo.
index_pin=$(python3 -c 'import json; print(json.load(open("query-snapshot-receipt.json"))["index_sha256"])')
mkdir detail-cache
vigilia-collection detail collection --source-root "$work" --index-sha256 "$index_pin" \
    --source fault --point half --cache-directory detail-cache --interactive \
    > detail-fault-half-receipt.json
publication_pin=$(python3 -c 'import json; print(json.load(open("detail-fault-half-receipt.json"))["publication_manifest_sha256"])')
vigilia-collection detail collection --source-root "$work" --index-sha256 "$index_pin" \
    --source fault --point half --cache-directory detail-cache --interactive \
    --publication-sha256 "$publication_pin" > detail-fault-half-reused.json
python3 - <<'PYTHON'
import json
from pathlib import Path
initial = json.loads(Path('detail-fault-half-receipt.json').read_text())
reused = json.loads(Path('detail-fault-half-reused.json').read_text())
assert initial['native_outcome'] == 'failed' and not initial['cache_hit'] and reused['cache_hit']
assert initial['source_validation'] == 'selected-source-reconciled-only'
assert dict(initial, cache_hit=True) == reused
PYTHON
detail_path=$(python3 -c 'import json; print(json.load(open("detail-fault-half-receipt.json"))["directory"])')
vigilia-validate-publication "$detail_path" --package detail-fault-half.zip
printf 'On-demand detail publication: %s/index.html\n' "$detail_path"
vigilia-collection publish collection --source-root "$work" --output-directory collection-publication \
    --interactive --include-source passing --include-source fault --include-source approved-half
vigilia-validate-publication collection-publication --package collection-publication.zip
sha256sum -c source-manifests.sha256
vigilia-collection validate collection --source-root "$work"
```
<!-- workflow: end -->

## Compare independent retained numerical inputs

The next stage uses the same three half-amplitude points, including a
verified mismatch. The spectrum has an explicit frequency coordinate;
the waveform has only sample row ordinals, not an independently measured
time axis. Neither view changes the native comparison verdict.

<!-- workflow: id=compare tags=demo,local -->
```bash
cd "$work"
points=(--point passing half --point fault half --point approved-half half)
vigilia-collection compare collection --source-root "$work" --output-directory waveform-comparison \
    "${points[@]}" --checkpoint waveform-check --domain normalized-waveform \
    --row-index --y-column sample --interactive
vigilia-collection compare collection --source-root "$work" --output-directory spectrum-comparison \
    "${points[@]}" --checkpoint spectrum-check --domain amplitude-spectrum \
    --x-column frequency_hz --x-unit Hz --y-column amplitude --interactive
vigilia-validate-publication waveform-comparison --package waveform-comparison.zip
vigilia-validate-publication spectrum-comparison --package spectrum-comparison.zip
sha256sum -c source-manifests.sha256
vigilia-collection validate collection --source-root "$work"
```
<!-- workflow: end -->

## Extend the collection with one fresh reviewed observation

The original collection has five observations. This stage explicitly prepares,
reviews (as part of the trusted demo), submits and validates the half-amplitude
proposal, and admits the new version-2 request into a **separate** collection
epoch with six observations. The previous index and snapshot remain intact.

<!-- workflow: id=epoch tags=demo,local -->
```bash
cd "$work"
approval_pin=$(cat approved/approval.sha256)
vigilia-execute prepare approved/approval.json --approval-sha256 "$approval_pin" \
    --point half --workspace approved/signal > epoch-proposal.json
proposal_pin=$(sha256sum epoch-proposal.json | cut -d' ' -f1)
cat epoch-proposal.json
vigilia-execute submit approved/approval.json --approval-sha256 "$approval_pin" \
    --proposal epoch-proposal.json --proposal-sha256 "$proposal_pin" \
    --workspace approved/signal --output-directory epoch-request --trusted
vigilia-execute validate epoch-request --approval-sha256 "$approval_pin" \
    --proposal-sha256 "$proposal_pin" --require-pass
request_pin=$(sha256sum epoch-request/execution-manifest.json | cut -d' ' -f1)
vigilia-collection extend collection --source-root "$work" --index-sha256 "$index_pin" \
    --request fresh-half epoch-request "$approval_pin" "$proposal_pin" "$request_pin" \
    --output-directory extended-epoch > extended-epoch-receipt.json
epoch_pin=$(python3 -c 'import json; print(json.load(open("extended-epoch-receipt.json"))["receipt_sha256"])')
vigilia-collection validate-epoch extended-epoch --source-root "$work" --receipt-sha256 "$epoch_pin"
vigilia-collection publish extended-epoch/collection --source-root "$work" \
    --output-directory epoch-publication --include-source fresh-half --interactive
vigilia-collection compare extended-epoch/collection --source-root "$work" \
    --point passing half --point fault half --point approved-half half --point fresh-half half \
    --checkpoint waveform-check --domain normalized-waveform --row-index --y-column sample \
    --interactive --output-directory epoch-comparison
vigilia-validate-publication epoch-publication --package epoch-publication.zip
vigilia-validate-publication epoch-comparison --package epoch-comparison.zip
sha256sum -c source-manifests.sha256
vigilia-collection validate collection --source-root "$work"
python3 - <<'PYTHON'
import json
from pathlib import Path
epoch = json.loads(Path('extended-epoch-receipt.json').read_text())
old = json.loads(Path('query-snapshot-receipt.json').read_text())
assert epoch['parent_index_sha256'] == old['index_sha256']
assert old['point_count'] == 5 and epoch['point_count'] == 6
data = json.loads(Path('epoch-comparison/comparison.json').read_text())
assert [s['native_outcome'] for s in data['series']] == ['passed', 'failed', 'passed', 'passed']
assert len({s['run_id'] for s in data['series']}) == 4
assert len({s['parameter_set_id'] for s in data['series']}) == 1
PYTHON
```
<!-- workflow: end -->

## Explore

1. Inspect the independent source summaries: two original passes, two
   verified mismatches and one independently approved passing request.
   These are not assertions of one native test run.
2. Select the fault source or the failed verification outcome. Open a
   processing detail page and inspect the original comparison evidence.
3. Reset the filters. Compare the three records with amplitude 0.5:
   identical effective parameter-set identity does not mean identical native
   run identity or identical verdict.
4. Open `passing-points.json`, `failed-points.json` and
   `half-amplitude-points.json` to see the same indexed selection as structured
   data. Queries are bounded; absence of a match does not imply failure.
   The independently pinned SQLite snapshot in `query-snapshot/` also
   supports repeated queries without reopening any source artifact.
   `snapshot-half-page.json` contains one page of the three matching
   points; `snapshot-fault-half.json` selects one exact source/point.
   These describe metadata *at preparation time*, not a fresh validation.
   Next inspect `detail-fault-half-receipt.json` and
   `detail-fault-half-reused.json`. The first identifies a freshly
   published single fault observation; the second has the same cache and
   manifest identity and `cache_hit: true`. Both independently reconcile
   only the selected source. Open the receipt's directory/index.html
   and inspect the native verdict and the selected-source binding.
5. The collection publication includes three independently generated sweep
   publications. A larger collection can publish the overview alone and
   explicitly include only the selected source detail pages in a new
   destination. The source root and each original evidence directory remain
   authoritative; the ZIP is a presentation package, not the source seal.

6. Open `waveform-comparison/index.html` and `spectrum-comparison/index.html`.
   Inspect consumed expected (dashed) and observed (solid) traces and
   the descriptive observed-minus-expected residual. Hide either passing
   series to isolate the fault, then reset. Axis ranges stay fixed. Download
   `comparison.json` for full decimal values and independent identities.
   You can also compare unit and half points by expressly allowing both
   `application.amplitude` and `processing.histogram-bins` to vary.
   Comparing histograms with different bin edges is refused if the edges
   are selected as alignment columns.

7. Open `epoch-publication/index.html` and `epoch-comparison/index.html`.
   Inspect the four half-amplitude observations: same parameter-set identity,
   four native run IDs and independently recorded verdicts. The fresh source
   has proposal, approval and manifest pins in `extended-epoch-receipt.json`.
   The original collection still has five observations; the new epoch has six.

Read the [collection contract](../vigilia-processing-publication.md#collections-of-independent-retained-experiments-d11b)
for catalog paths, approval pins, relocation, duplicate identity refusal and
the explicit limitations on scale and provenance.

## Optional local browser explorer

The demonstration above prepares all inputs for the D11d.3 read-only
local explorer. It does not start a long-lived service automatically.
From the source checkout, set `work` to the absolute path of the retained
demo workspace. The two pins from the earlier preparation receipt are
used here for convenience; retain both independently in operational use.

```bash
index_pin=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["index_sha256"])' "$work/query-snapshot-receipt.json")
snapshot_pin=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["snapshot_sha256"])' "$work/query-snapshot-receipt.json")
automation-workflow documentation collection_serve "$work/collection" -- \
    --source-root "$work" --index-sha256 "$index_pin" \
    --query-snapshot "$work/query-snapshot" --snapshot-sha256 "$snapshot_pin" \
    --output-directory "$work/explorer-session"
```

Open the private `http://127.0.0.1:PORT/SESSION/` URL printed by the
command in a browser on the same machine. The output directory must not
exist; a repeated launch needs a different new directory. No application
execution authorization is needed for this read-only operation.

1. Search for half-amplitude observations: enter exact parameter
   `application.amplitude`, type `number`, argument `0.5`, empty unit;
   submit Search. Three independently retained observations match.
2. Select outcome `failed` and submit Search. Open the fault half point.
   Follow **Open retained publication** to inspect the original failed
   verdict and consumed comparison inputs. Return to the Explorer and
   request the same point again; the result says **Reused pinned publication**.
   The selected source is independently revalidated on both requests.
3. Return to the Explorer, filter for the three half-amplitude observations
   again, and select all three checkboxes. Enter checkpoint `waveform-check`,
   domain `normalized-waveform`, Y column `sample` and alignment
   **Row ordinal**, leaving X column and other optional fields empty.
   Submit **Publish comparison** and open the result. Inspect the
   independent native outcomes and descriptive residuals.
4. Repeat for checkpoint `spectrum-check`, domain `amplitude-spectrum`,
   Y column `amplitude`, alignment **Coordinate column**, X column
   `frequency_hz`, leaving other optional fields empty (or use `Hz` as
   an analyst X-axis unit label). See the exact comparison fields in the
   executable procedure above.
5. Stop the service with Ctrl-C. The publications remain in
   `explorer-session/`; the original collection and evidence are unchanged.

This is a local trusted-operator capability, not a hosted service.
Do not share the private session URL or open a remote listener.
Publication pins are kept in process memory during the session; retain
a displayed pin independently for later CLI reuse. See the
[local explorer contract](../vigilia-processing-publication.md#local-read-only-collection-explorer-d11d3)
for resource limits and evidence semantics.

## Optional approved experiment preparation

The demonstration already retains a reviewed D12a catalog and workspace
in `approved/`. To explore D12b.1, stop the previous explorer and start a
new session with the three explicit preparation options. As above, set
`work`, `index_pin` and `snapshot_pin` first. The demo retains the approval
pin in a file for convenience; in operational use retain it independently.

```bash
approval_pin=$(cat "$work/approved/approval.sha256")
automation-workflow documentation collection_serve "$work/collection" -- \
    --source-root "$work" --index-sha256 "$index_pin" \
    --query-snapshot "$work/query-snapshot" --snapshot-sha256 "$snapshot_pin" \
    --output-directory "$work/explorer-review-$(date +%Y%m%d-%H%M%S)-$$" \
    --execution-approval "$work/approved/approval.json" \
    --execution-approval-sha256 "$approval_pin" \
    --execution-workspace "$work/approved/signal"
```

1. Open the private URL and follow **Prepare approved experiment**.
2. Inspect the two reviewed point IDs and their requested argument strings.
3. Choose `unit` and click **Review proposal**. Inspect the selected
   one-point plan, approval, workspace inventory and plan digests, and the
   explicit **Prepared, not authorized** status.
4. Save the proposal JSON if desired, and retain its displayed digest.
   Use the other point to prepare a different proposal; the prior session
   download is replaced.
5. Return to the collection. All historical observations and independent
   outcomes are unchanged: you have prepared a proposal, not a run.
6. Stop the service with Ctrl-C. With only preparation options, there is
   no execution button.

The same proposal can be prepared from the CLI without starting a browser:

```bash
automation-workflow test execution_prepare "$work/approved/approval.json" -- \
    --approval-sha256 "$approval_pin" --point unit \
    --workspace "$work/approved/signal"
```

See the [proposal contract](../vigilia-processing-publication.md#approved-experiment-proposal-review-d12b1)
for the scope of its integrity checks and what the record does not authorize.

## Optional explicitly authorized execution

After the previous preparation-only exercise, restart with the same
independently retained pins, but explicitly enable trusted local execution
and a new separate evidence directory. Review the project before doing so.
The browser is a local bearer-capability interface, not authentication or
a sandbox.

```bash
session_id="$(date +%Y%m%d-%H%M%S)-$$"
requests="$work/explorer-requests-$session_id"
automation-workflow documentation collection_serve "$work/collection" -- \
    --source-root "$work" --index-sha256 "$index_pin" \
    --query-snapshot "$work/query-snapshot" --snapshot-sha256 "$snapshot_pin" \
    --output-directory "$work/explorer-publications-$session_id" \
    --execution-approval "$work/approved/approval.json" \
    --execution-approval-sha256 "$approval_pin" \
    --execution-workspace "$work/approved/signal" \
    --execution-trusted --execution-output-directory "$requests" \
    --max-executions 2 \
    --epoch-output-directory "$work/explorer-epoch-$session_id"
```

1. Open the private printed URL and prepare `unit`. Confirm that the
   proposal is still **Prepared, not authorized** and that no request
   evidence directory exists yet inside the new request root.
2. Review the proposal and retain its displayed digest independently.
   Only if you agree, check **I authorize local execution of this exact
   reviewed proposal** and select **Authorize and execute**.
3. Wait for the synchronous request to return. The **Execution requests**
   page shows its independent request ID, available native run and parameter-set
   identities, native outcome, exit status, evidence path, proposal and manifest digest. A completed mismatch
   remains a mismatch; completion does not mean passing verification.
4. Return to the original collection. Its five historic observations and
   old native identities are unchanged. Reloading the result or resubmitting
   the same review does not repeat the run. Prepare and confirm `half`
   separately to use the second admission.
5. On **Execution requests**, select one or both retained requests and click
   **Create collection epoch**. This option is present only with an explicitly
   provisioned new epoch destination. No application is executed in this step.
   The new receipt shows the ancestry and lists independently admitted requests.
   Retain its digest, and copy the new read-only explorer command shown there.
6. Stop the service with Ctrl-C. Run the new explorer command and filter by
   `application.amplitude`, type `number`, argument `0.5`, empty unit. Select
   the earlier and freshly executed half-amplitude observations to compare
   their waveforms with the fields in the read-only example above.
7. Independently validate the new request
   with the displayed proposal pin (substitute the actual digest):

```bash
proposal_pin=YOUR_RETAINED_PROPOSAL_SHA256
automation-workflow test execution_validate "$requests/request-0001" -- \
    --approval-sha256 "$approval_pin" --proposal-sha256 "$proposal_pin" --require-pass
```

An equivalent offline sequence is to prepare a new proposal JSON file,
retain its digest independently, then explicitly submit it. Choose a new
request directory:

```bash
proposal="$work/proposal-unit-$session_id.json"
automation-workflow test execution_prepare "$work/approved/approval.json" -- \
    --approval-sha256 "$approval_pin" --workspace "$work/approved/signal" \
    --point unit > "$proposal"
proposal_pin=$(sha256sum "$proposal" | cut -d' ' -f1)
# Review the file and approve the exact proposal before submission.
cat "$proposal"
automation-workflow test execution_submit "$work/approved/approval.json" -- \
    --approval-sha256 "$approval_pin" --proposal "$proposal" \
    --proposal-sha256 "$proposal_pin" --workspace "$work/approved/signal" \
    --output-directory "$work/submitted-$session_id" --trusted
```

See the [trusted execution contract](../vigilia-processing-publication.md#trusted-local-execution-of-reviewed-proposals-d12b2).
The original collection is not updated by this operation.

To inspect the newly created epoch independently, use the displayed receipt pin:

```bash
epoch_pin=YOUR_RETAINED_EPOCH_RECEIPT_SHA256
automation-workflow documentation collection_validate_epoch \
    "$work/explorer-epoch-$session_id" -- --source-root "$work" \
    --receipt-sha256 "$epoch_pin"
```

If you did not enable epoch creation in the session, you can still admit a
completed version-2 request using the CLI. Use the independently retained
approval, proposal and request manifest SHA-256 pins, not arbitrary paths
entered by a browser:

```bash
request_pin=YOUR_RETAINED_REQUEST_MANIFEST_SHA256
automation-workflow documentation collection_extend "$work/collection" -- \
    --source-root "$work" --index-sha256 "$index_pin" \
    --request fresh-unit "explorer-requests-$session_id/request-0001" \
    "$approval_pin" "$proposal_pin" "$request_pin" \
    --output-directory "$work/epoch-$session_id"
```

The root-relative request path may contain spaces when quoted. A new epoch
does not replace the original index or query snapshot. Both remain independently
usable; the new receipt binds the reconstructed parent prefix and new pins.
