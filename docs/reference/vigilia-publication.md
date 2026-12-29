# Publication, retained experiments and interactive exploration

[Reference index](README.md) · [Processing](vigilia-processing.md) · [Demonstrations](../demos/README.md)

There are three distinct activities: viewing existing product specifications
and evidence, preparing an exact reviewed experiment, and explicitly authorizing
a new application execution. None implies another. A portable static or
interactive HTML publication never authorizes or starts an application.

## Reference map

| Need | Technical contract |
| --- | --- |
| Publish a validated native report | [Independent publication](../vigilia-processing-publication.md#independent-publication-command) |
| Compose specification/evidence dossiers, media and ZIP packages | [Portable multimedia and dossiers](../vigilia-processing-publication.md#portable-multimedia-publication-and-dossiers-d7b) |
| Use interactive tables, curves and media | [Interactive retained views](../vigilia-processing-publication.md#interactive-exploration-of-retained-artifacts-d7c) |
| Configure presentation and understand recorded parameter identities | [Typed presentation parameters](../vigilia-processing-publication.md#typed-presentation-parameters-d9c), [indexed references](../vigilia-processing-publication.md#parameter-indexed-reference-publications-d10a) |
| Explore retained sweeps and sparse matrices | [Sweep publication](../vigilia-processing-publication.md#interactive-sweep-publication-d11), [scale limits](../vigilia-processing-publication.md#scaling-parameter-space-exploration) |
| Index independent retained sources | [Collections](../vigilia-processing-publication.md#collections-of-independent-retained-experiments-d11b) |
| Compare consumed numerical evidence | [Comparative publication](../vigilia-processing-publication.md#comparative-retained-numerical-evidence-d11c) |
| Query a pinned SQLite metadata snapshot | [Indexed retrieval](../vigilia-processing-publication.md#indexed-metadata-retrieval-d11d1) |
| Materialize a selected source detail | [On-demand detail](../vigilia-processing-publication.md#evidence-validated-on-demand-detail-publication-d11d2) |
| Start the local explorer | [Local loopback service](../vigilia-processing-publication.md#local-read-only-collection-explorer-d11d3) |
| Approve exact reviewed configurations | [Approved requests](../vigilia-processing-publication.md#approved-local-execution-requests-d12a) |
| Prepare unauthorized proposals | [Proposal review](../vigilia-processing-publication.md#approved-experiment-proposal-review-d12b1) |
| Explicitly authorize trusted local execution | [Execution contract](../vigilia-processing-publication.md#trusted-local-execution-of-reviewed-proposals-d12b2) |
| Preserve existing evidence and extend a collection | [New epochs](../vigilia-processing-publication.md#explicit-new-collection-epochs-d12b3) |

## Reporting directory ownership in retained sweeps

A native point report has an advisory lock in a persistent sibling file.
Within a sweep, `inspection/POINT.vigilia.lock` and `runs/POINT.vigilia.lock`
may accompany attempted point reports. The independent validator checks their
identity and empty regular-file shape, and the aggregate inventory retains
and hashes them. Do not remove them from sealed evidence or treat them as point
reports. The native report seal excludes its sibling by scope, not by an
exception to the file-inventory rule. See [evidence integrity](../vigilia-evidence-integrity.md).

## Start with a retained example

Run from the checkout after installing the [automation configuration](../installation.md#install-the-repository-automation-configuration):

```bash
automation-workflow demo signal_sweep -- --trusted --show
automation-workflow demo retained_collection -- --trusted --show
automation-workflow documentation collection_serve --help
```

The [retained collection demonstration](../demos/retained-collection.md) gives
the complete preparation, publication, explorer session and authorization
commands. It supplies the retained paths and pins; do not assume arbitrary
`sweep-results` or `collection` directories already exist.

A metadata snapshot describes the reconciled preparation-time records, not
live validation. On-demand detail revalidates the selected original source.
Comparative residuals are descriptive and do not compute a fresh verdict.
Admission of a new request requires an independently reviewed configuration,
pins, explicit trust and separate authorization; a private copy is not an OS
sandbox. New epochs link validated evidence without rewriting original
assertions or changing their outcomes.
