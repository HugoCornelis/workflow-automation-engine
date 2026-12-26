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
vigilia-collection publish collection --source-root "$work" --output-directory collection-publication \
    --interactive --include-source passing --include-source fault --include-source approved-half
vigilia-validate-publication collection-publication --package collection-publication.zip
sha256sum -c source-manifests.sha256
vigilia-collection validate collection --source-root "$work"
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
5. The collection publication includes three independently generated sweep
   publications. A larger collection can publish the overview alone and
   explicitly include only the selected source detail pages in a new
   destination. The source root and each original evidence directory remain
   authoritative; the ZIP is a presentation package, not the source seal.

Read the [collection contract](../vigilia-processing-publication.md#collections-of-independent-retained-experiments-d11b)
for catalog paths, approval pins, relocation, duplicate identity refusal and
the explicit limitations on scale and provenance.
