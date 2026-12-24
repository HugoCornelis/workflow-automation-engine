# Publishing retained Vigilia processing artifacts (D7)

[Processing architecture](vigilia-processing-pipelines.md) ·
[Conversion declarations](../CONVERSIONS.md) ·
[Processing utilities](vigilia-processing-utilities.md) ·
[Specification manuals](vigilia-specification-manuals.md)

Vigilia distinguishes inspection, rendering and runtime verification. A product
specification manual explains what is required; reference derivation explicitly
creates reference artifacts; runtime verification evaluates observed behavior.
Publication assembles existing records and representations without executing the
application, deriving artifacts again, rerunning comparators, or changing the
source evidence.

## Independent publication command

`vigilia-publish-processing` is installed next to the existing report validators.
It uses Python 3.10+ and the standard library, and loads the sibling processing,
run-metadata and evidence validators. It does not need the Perl/Expect runtime,
a plotting backend or an external rendering service.

```bash
# After explicit reference generation and a completed native verification run:
vigilia-publish-processing \
    --reference-base vigilia \
    --report report-pass \
    --output-directory publication-pass
```

The output is a single, self-contained `publication-pass/index.html`. The final
console line is a shell-quoted `xdg-open` command for this file. The output
folder must not already exist, its parent must exist, and it must be outside
any supplied native report or managed reference artifact tree. This prevents
publication from modifying a sealed evidence inventory. Use a new directory for
a new publication, not a directory inside the report being published.

Supply `--reference-base DIR` alone for a reference-only behavior guide, or
`--report DIR` alone for a verification publication. The reference base is the
output base passed to `vigilia derive`, not the `benchmarks` or
`derived-and-generated` subdirectory. A native report is the directory with
`run.json` and `results.jsonl`, not its `timeline-actual` subdirectory. Both
inputs need not reside in the original working directory. Legacy reports without
D6 processing provenance are readable but contribute no observed processing
cases. Explicitly derive new reference records and run the current engine to
obtain provenance-backed artifacts for old projects.

## What the publication shows

Each case is identified by its exact `conversion.id`/specification mirror, and
artifacts by their declared processing identities within that case. The
publisher never looks for a similar filename in another case. It shows:

- The run identity, status, exit code and recorded source revision, and the
  separate reference derivation status and revision where available.
- Native assertion identity, description, requirement associations and outcome.
- All recorded comparison checkpoints, including `not-run` checkpoints, with
  policy, expected/observed comparison inputs and bounded diagnostic previews.
  The legacy singular comparator is represented by its processing provenance
  step even without `comparison-results.json`.
- Every credited derived artifact in the validated `artifact-index.json`,
  including multiple outputs of a graph node, numerical tables, figures and
  comparison-generated/observed-only artifacts. Reference and observed sides
  appear next to one another by identity, not by guessed semantic equivalence.
- A collapsible processing operation table with outcome, duration and executable
  fingerprint; a graph node table includes dependencies and blocked/not-run
  outcomes where available. Uncredited files from failed nodes are not published.

The source report and its provenance remain authoritative. Publication itself
is not an assertion and does not add verification credit. A successfully
published failed assertion or execution-error record is still a failed assertion
or execution error. The publisher exits 0 when publication succeeds, including
for a valid failed verification; invalid input/evidence or publication IO errors
exit 1 (command-line syntax errors exit 2). A selected case without a linked
runtime processing record is shown as unavailable, not inferred to have passed,
failed or been skipped. A reference-only publication has no runtime verdict.

### Exact consumed benchmark versus separately derived reference

The expected input in a comparison is read only from its D6 retained path
(snapshot or in-place). If it is digest-only, the recorded digest and size are
shown with an explicit omission notice; the original external path is never
followed. `--require-snapshots` refuses records with omitted external inputs.

A supplied reference base may represent a subsequent regeneration or a
completely different source revision. It is an independent derivation record,
not automatically the reference used in the verification run. The publisher
compares the recorded digest and size of each corresponding reference benchmark
against the exact consumed benchmark. A match establishes byte identity of that
benchmark, not identity of the complete reference pipeline or figures. If the
benchmark is missing or differs, the page explicitly says equivalence was not
established; it does not substitute the new reference for the consumed input.
An observed-only diagnostic has no fabricated reference representation.

## Selection and specification manuals

The existing non-executing `vigilia --show-domains` inspector now additionally
writes `processing-selection.json` in its reporting directory. This is a
versioned inventory of the selected conversion cases, their descriptions and
whether an `actual` declaration exists, together with the selected domains.
The JSON manifest expresses `has_actual` as a JSON boolean; the corresponding
`processing_cases` entries in the native YAML report use ordinary integer flags
(`1` or `0`) to remain compatible with the standard YAML serializer. It
uses the same assertion traversal and filters as ordinary specification
inspection, including module, regex, tag and context selectors, and refuses
ambiguous case identities. Use a separate reporting directory for inspection;
`run-tests` recreates its reporting directory. An empty selection is explicitly
empty, never a request to publish the entire evidence library.

```bash
vigilia --tag-query 'manual AND example' --show-domains \
    --reporting-directory processing-inspection

vigilia --tag-query 'manual AND example' --output-html \
    --output-concise extended --output-content-line-limit 0 \
    --reporting-directory manual-inspection

vigilia-publish-processing \
    --selection processing-inspection/processing-selection.json \
    --reference-base vigilia --report report-pass \
    --output-directory publication-selected
```

The manifest is a selection aid, not a source-revision attestation or access
control; a description copied from it is identified as inspection metadata,
not a runtime assertion description. Use the same reviewed specification revision
and selectors for inspection and verification when preparing related documents.
The specification manual and artifact publication are separate HTML documents;
their shared case identities and selection are the connection. In particular,
the publisher does not modify or execute a semantic manual. Automatic combined
HTML/PDF/LaTeX publication and hosted publication are subsequent work.

Alternatively, `--case ID` selects an exact case, and may be repeated. It is
mutually exclusive with `--selection`. Unknown explicit IDs are errors; a case
listed by a selection file may lack artifacts on one or both sides and is
reported as unavailable. With neither selector, publish the union of recorded
cases. Native report integrity is checked for the complete supplied report, even
when only a subset is displayed. Reference validation covers selected reference
records, not every unrelated reference in a library.

## Rendering and integrity boundaries

The publisher reads only recorded artifact locations, verifies D6 provenance and
native run metadata, and checks an existing evidence manifest if present. It
rechecks retained bytes used for each preview against their recorded size and
SHA-256 digest. It refuses invalid, incomplete or tampered processing records
before producing a page. An existing evidence seal is checked for integrity,
not authenticated against a trusted signing key. Use `vigilia-evidence verify`
with the project's required trust policy separately when authentication is
required. Work with finalized, quiescent evidence directories; this is not a
security boundary against malicious concurrent writers.

Declared `render.media_type` takes precedence over extension inference. SVG and
common raster images (PNG, JPEG, GIF, WebP) up to 2 MiB per artifact are embedded
as image data URLs, not raw SVG/HTML markup. The document has a restrictive
Content Security Policy and no scripts or external styles. UTF-8 CSV files up to
64 KiB receive escaped tabular previews (up to 20 data rows and 16 columns).
Recognized UTF-8 text, JSON and HTML source up to 64 KiB are escaped, never
executed. Other media, including PDFs, and larger artifacts display type, size,
digest and an explicit no-preview message; the complete bytes remain in the
source evidence. This avoids silently loading active HTML/PDF content. No
conversion utility is run by the publisher to create a different format.

Literal expanded argv, original host paths and arbitrary supporting files are
not deliberately copied into the default page, although diagnostics, artifact
contents, descriptions and declared policies can themselves contain sensitive
information. Publication selection is not a confidentiality filter. Review the
page and its original artifact contents before distribution. The resulting
HTML is a derived view, not a signed copy of the complete evidence directory.

## Signal processing demonstration

The checked-in [signal example](../examples/signal-processing/) produces two
reference figures, three observed figures (including a residual), four
comparison verdicts and waveform, spectrum, statistics and histogram tables.
After building the current source, use a workspace inside your home directory
so that a confined browser can open the result:

```bash
engine=$(realpath bin/vigilia)
publisher=$(realpath bin/vigilia-publish-processing)
export PATH="$(realpath bin):$PATH"
workspace=$(mktemp -d "$HOME/vigilia-signal.XXXXXX")
cp -a examples/signal-processing/. "$workspace/"
(
    cd "$workspace" || exit
    "$engine" --show-domains --tag-query example --reporting-directory inspection &&
    "$engine" derive --output-directory vigilia &&
    WV_SIGNAL_FAULT=0 "$engine" --console-type linear \
        --reporting-directory report-pass --output-xml-junit &&
    "$publisher" --reference-base vigilia --report report-pass \
        --selection inspection/processing-selection.json \
        --require-snapshots --output-directory publication-pass
)
```

For the controlled mismatch, use `WV_SIGNAL_FAULT=1` with a fresh report and
publish it even though verification returned 1. The native regression verifies
that the four failed comparisons and all five reference/observed figures remain
visible, that no observed-only residual is given an invented reference, and
that the benchmark remains unchanged. See the
[utility reference](vigilia-processing-utilities.md) for the full signal fixture.

The historical `vigilia timelines-document` command is unchanged: it explicitly
regenerates reference artifacts and selects one renderable stage per case using
the legacy interface. It is not a read-only alias for the new publisher; use
`vigilia-publish-processing` for provenance-backed multi-artifact publication.
