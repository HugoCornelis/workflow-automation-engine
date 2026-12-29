# Publishing retained `vigilia` processing artifacts (D7)

[Processing architecture](vigilia-processing-pipelines.md) ·
[Conversion declarations](../CONVERSIONS.md) ·
[Processing utilities](vigilia-processing-utilities.md) ·
[Specification manuals](vigilia-specification-manuals.md)

`vigilia` distinguishes inspection, rendering and runtime verification. A product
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

By default, the content is a self-contained `publication-pass/index.html`,
accompanied by `publication-manifest.json`. The optional `--media-assets`
mode also retains supported media in a local `assets/` directory. The optional
`--interactive` mode adds browser-local presentation controls to the processing
page. The final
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

## Publication through automation-workflow (D7a)

The `documentation` target composes the installed/source engines and the
independent publisher. From the workflow-vigilia source checkout, use
`--workspace DIR` for a separate, trusted project directory; otherwise the
current working directory is used. All other paths are absolute or relative
to that workspace. The adapter runs the source `bin/vigilia` and
`bin/vigilia-publish-processing`, not an unrelated executable from `PATH`.
The project configuration and specifications must be trusted, even during
inspection: configuration loading is not a security sandbox.

| Operation | Purpose |
| --- | --- |
| `publication_selection` | Inspect selected domains and retain `processing-selection.json` and the native inspection report. |
| `publication_specifications` | Generate a selected HTML specification manual. |
| `publication_reference` | Publish existing reference derivations. |
| `publication_verification` | Publish existing native verification evidence, including valid failed runs. |
| `publication_combined` | Publish existing reference and observed artifacts in one D7 page. |
| `publication_dossier` | Generate a selected specification manual and a processing publication under one index. |
| `publication_sweep` | Publish an overview of finalized parameter sweep evidence and individual verified processing pages. |
| `publication_validate` | Independently validate a portable publication inventory and ordinary local HTML links. |
| `publication_package` | Validate and write a new ZIP archive of the publication. |
| `publication_show` | Open an existing `index.html` with `xdg-open`. |

Every operation requires `--output-directory`; generation requires a new
path with an existing parent, whereas `publication_show`,
`publication_validate` and `publication_package` operate on an existing directory. No publication is implicitly opened during generation. The native HTML
manual uses `--html-output-directory` and a temporary, separate inspection
report; it does not overwrite the project's default HTML or report directories.
Explicit `--reporting-directory` now takes precedence over a configured default.
The workflow helper also refuses output below identifiable native or sweep
evidence directories, including for manual and selection operations.

For example, after deriving reference artifacts and verifying the signal example
in a workspace, run the following from the engine checkout:

```bash
automation-workflow documentation publication_selection -- \
    --workspace "$workspace" --tag-query example --output-directory selection

automation-workflow documentation publication_specifications -- \
    --workspace "$workspace" --tag-query example --output-directory manual

automation-workflow documentation publication_combined -- \
    --workspace "$workspace" --reference-base vigilia --report report-pass \
    --selection selection/processing-selection.json \
    --require-snapshots --output-directory publication

automation-workflow documentation publication_show -- \
    --workspace "$workspace" --output-directory publication
```

The `publication_combined` operation retains its D7a meaning: reference and
observed processing representations in one page, not a specification manual.
Use the D7b `publication_dossier` operation for a shared entry point to both
a manual and a processing publication. For a single invocation
with native selection instead of a retained manifest, pass `--tag-query`,
`--tags`, `--module`, `--regex-selector` or `--select-context-path` to the
reference, verification or combined operation. The helper performs inspection
in a temporary directory, forwards the resulting manifest, and removes only
that temporary directory afterward. These native selectors cannot be combined
with `--selection` or `--case`. A supplied `--config-filename` is for native
inspection, not for rendering retained evidence without a selection. An empty
selection is not widened to the entire library. Without any selector, the
publisher's existing union-of-recorded-cases behavior applies.

```bash
automation-workflow documentation publication_verification --dry-run -- \
    --workspace "$workspace" --report report-pass --output-directory preview
```

Dry-run prints the literal scheduled helper command, with shell-quoted
arguments, and does not create directories or invoke the engines. The helper
passes literal argument vectors to the tools and propagates their exit status.
It does not invoke `derive`, run an application, reseal a report, or implement
another renderer. Successful publication of valid failed evidence remains a
successful publication. Invalid evidence is refused by the existing independent
publisher. The HTML specification workflow uses `extended` conciseness and
unlimited content by default; `--concise manual` and `--content-line-limit N`
are available. `--help` and Bash option completion are provided for each
operation; the underlying helper also supports per-operation `--help`.

The historical `documentation build*` workflows and `workflow builtin manual`
remain unchanged. Integrated process-manual publishing, provider-specific
deployment and controlled interactive media beyond native browser playback
remain later increments. Do not treat a successful local publication as a
signed or confidentiality-reviewed distributable bundle.

## Portable multimedia publication and dossiers (D7b)

### Publish retained multimedia

Use `--media-assets` with `vigilia-publish-processing`, or with the reference,
verification, combined or dossier workflow. This explicitly opts in to copying
retained raster images (PNG, JPEG, GIF, WebP), video (MP4, WebM) and audio
(WAV, Ogg audio, MP3) into a portable publication directory. GIF/WebP animation
uses ordinary browser image rendering. Video and audio use native HTML media
controls, with no autoplay. Without `--interactive`, no publisher-provided
JavaScript is used. Playback depends
on browser codec support and local-file policy. Media types are inferred from
extensions or supplied through `render.media_type`; encoding correctness is
not certified by checking a hash. The existing inline SVG image mode is
unchanged; active SVG markup is not copied into standalone publication files.

Each copied media asset is limited to 256 MiB and stored under
`assets/<sha256>.<extension>`. Identical bytes with the same media type share a
file. The bytes are checked against D6 fingerprints while being copied; digest-only
inputs are not recovered from their original paths. Media larger than the limit
remain in the evidence directory with an explicit omission notice. The limit
is per asset, not a total publication-size limit. The copied files are intact
media, not transcoded approximations. Ordinary inline previews retain their
previous limits. No media generator, transcoder or tested application runs as
part of publication. A separate derivation may generate media using external
programs, with the same artifact/provenance contract as other processing stages.
D7c supplies shared elapsed-time media controls and interactive numerical
previews. Physical time synchronization and typed application parameters
require additional representation contracts (see below and D9–D12).

```bash
vigilia-publish-processing --reference-base vigilia --report report-pass \
    --media-assets --output-directory multimedia-publication
```

### Combine specification and artifact documentation

From the engine checkout, with a prepared example workspace as above:

```bash
automation-workflow documentation publication_dossier -- \
    --workspace "$workspace" --tag-query example \
    --reference-base vigilia --report report-pass \
    --require-snapshots --media-assets --output-directory dossier
```

The dossier requires either an existing reference base or an existing native
report, or both. Its top-level `index.html` links to `specifications/index.html`
and `processing/index.html`. Both are generated with the same native selectors
and configuration. Temporary inspection reports are removed. A new dossier
is refused inside existing evidence or managed reference artifact directories;
failed generation removes the newly created dossier, not the input evidence.
The specification manual uses the same conciseness and content-limit options as
`publication_specifications`. Precomputed `--selection` manifests and explicit
`--case` filters are not accepted here: a processing-case manifest is not a full
specification selection. With no native selector, inspect the whole specification
library. A shared selection is not proof of revision equivalence between a
current manual and historical evidence, and the dossier says so explicitly.

A native manual may contain trusted project-authored HTML from its introduction.
The dossier is not an HTML sanitizer. Review the manual and all media before
sharing, just as for ordinary manual publication. External HTTP(S) and mailto
navigation links are permitted; ordinary embedded resources must be local or
embedded image data URLs. For offline use, package local resources alongside
manuals rather than referring to remote resources.

### Independent publication integrity and packaging

Every new processing publication and dossier has a `publication-manifest.json`
listing relative file paths, sizes and SHA-256 digests. The dossier inventory
includes both subdocuments and the processing subpublication's manifest. This
is a derived publication inventory, not a replacement for the source evidence
seal. Validate it without the original reference or report directory:

```bash
vigilia-validate-publication "$workspace/dossier"

automation-workflow documentation publication_validate -- \
    --workspace "$workspace" --output-directory dossier

automation-workflow documentation publication_package -- \
    --workspace "$workspace" --output-directory dossier --archive dossier.zip
```

The ZIP contains the publication at its root, including the manifest. The
archive must be new and outside the publication and native evidence directories.
The package operation checks the inventory and rechecks file digests while
writing. Extract into a fresh directory, then run `vigilia-validate-publication`
on the extracted directory before viewing or redistributing it. No original
processing snapshots or complete evidence inventories are copied merely because
a publication is packaged. The original evidence remains authoritative.

An existing standalone HTML specification manual has no automatic manifest
(its legacy rendering behavior remains unchanged). If its ordinary resources
are portable, explicitly inventory it once:

```bash
vigilia-validate-publication "$workspace/manual" --create-manifest
```

This explicit operation refuses an existing manifest. It records current bytes;
it does not establish that the manual was produced by `vigilia` or authenticated.
The independent validator rejects missing, additional or modified files,
symlinks, special files, and missing/escaping local `href`, `src` and `poster`
references in HTML documents. External navigational links are not fetched.
Fragment targets, CSS `url()` references, script-generated links, `srcset`,
media codec compatibility and accessibility are not checked. It is not a
browser emulator, a content-security scanner or a signature verifier. Do not
regenerate an inventory to conceal changes. Work with finalized, quiescent
publication directories; concurrent hostile changes are outside the contract.

The final printed browser command opens the top-level index. For environments
where local-file media playback is restricted, use an approved static HTTP
hosting environment. Deployment itself is not performed by these operations.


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
The specification manual and artifact publication remain separate HTML documents;
D7b can generate a dossier with shared navigation and native selectors. The
publisher itself does not modify or execute a semantic manual. Combined
PDF/LaTeX and hosted publication remain subsequent work.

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
Content Security Policy and no scripts by default or external styles. UTF-8 CSV
files up to 64 KiB receive escaped tabular previews (up to 20 data rows and 16
columns; `--interactive` raises the row limit to 1000).
Recognized UTF-8 text, JSON and HTML source up to 64 KiB are escaped, never
executed. By default, other media, including PDFs, and larger artifacts display type,
size, digest and an explicit no-preview message; the complete bytes remain in the
source evidence. The D7b `--media-assets` option extends previewable raster,
audio and video media as described above; PDFs remain metadata-only. This avoids silently loading active HTML/PDF content. No
conversion utility is run by the publisher to create a different format.

Literal expanded argv, original host paths and arbitrary supporting files are
not deliberately copied into the default page, although diagnostics, artifact
contents, descriptions and declared policies can themselves contain sensitive
information. Publication selection is not a confidentiality filter. Review the
page and its original artifact contents before distribution. The resulting
HTML is a derived view, not a signed copy of the complete evidence directory.

## Interactive exploration of retained artifacts (D7c)

Explicitly opt in using `--interactive` with the standalone publisher or the
`publication_reference`, `publication_verification`, `publication_combined`
or `publication_dossier` workflow. The specification portion of a dossier is
unchanged. Static publication remains the default; with JavaScript disabled,
the interactive page still contains the original escaped tables, images,
media controls and verification outcomes.

```bash
vigilia-publish-processing --reference-base vigilia --report report-fail \
    --interactive --media-assets --output-directory interactive-publication
```

From the source checkout, to publish a selected dossier:

```bash
automation-workflow documentation publication_dossier -- \
    --workspace "$workspace" --tag-query example \
    --reference-base vigilia --report report-fail \
    --require-snapshots --interactive --media-assets \
    --output-directory interactive-dossier
```

### Table and curve controls

CSV previews with at most 64 KiB of retained bytes are eligible; interactive
mode displays at most 1000 data rows and 16 columns. Larger files are not
silently sampled or fetched from original paths. Filtering operates on the
visible preview columns using a case-insensitive substring match. Sort by a
column in either direction: a completely finite numeric column sorts numerically;
other columns sort as text. Reset restores the original order and visibility.
These are view operations, not data transformations.

Each reference/observed or consumed-benchmark/observed pair containing at
least one entirely finite numeric column has an expandable curve explorer.
Choose columns using checkboxes, enter inclusive first and last preview row
ordinals, page the row window forward or backward, or reset the view. Curves
use the **original row ordinals**, independently of the table's sort/filter
state. The x-axis is not inferred to represent physical time or frequency.
Columns can have different dimensions and units; select compatible curves.
Each pair is independent, and a separately generated reference is never
substituted for the exact consumed benchmark. An observed-only residual can
be explored without inventing a reference counterpart. No interpolation or
residual computation is performed in the browser. The graph is a presentation
of the retained preview, not a new verification or a claim of sample alignment.

### Shared media controls

With `--media-assets`, a pair containing one video on each side or one audio
recording on each side offers shared seek, play, pause, playback-rate and reset
controls. Enter an elapsed position in seconds within both decoded durations;
metadata must be loaded. Shared play seeks both recordings to the requested
position and asks both browser players to start at the selected rate. It stops
both on completion of either during shared playback. Individual native controls
remain available. This is best-effort shared playback, not frame-accurate
synchronization: the browser may introduce drift, and elapsed media time is
not necessarily application or simulation time. GIF/WebP images retain their
native image-animation behavior without a shared seek API. A future explicit
coordinate/time mapping is required for a common physical-time cursor spanning
plots, tables and movies. Codec support and local-file policy remain relevant.

### Read-only and trust boundaries

The processing publisher includes only one fixed, publisher-owned script,
whose exact SHA-256 hash is authorized by the page's Content Security Policy.
The script creates DOM nodes and text rather than evaluating artifact markup
or accepting commands. It does not access the network, submit forms, change
comparison policies or invoke applications. `--interactive` changes only the
publication; it does not change run metadata, processing evidence or verdicts.
The script is part of the hashed `index.html` in the publication inventory.
All existing media and confidentiality limitations continue to apply. A dossier
can contain separately rendered, trusted project-authored manual content;
its inventory is not a content sanitizer or signature authentication mechanism.

The controls are transient presentation state. D9c adds optional, typed initial
defaults and retains the profile in the publication. They do not declare or bind
application parameters. D10c supports bounded native parameter sweeps; D11
adds comparative retained-point publication. Authorized browser-initiated
execution remains a separate D12 increment.

### Acceptance checks

The standard regression suite needs no browser dependency. On Ubuntu 22.04 LTS,
a dedicated virtual environment and Playwright's matching Chromium distribution
avoid depending on the system Chromium/Snap package. Install these optional
requirements from a normal terminal, not from an automated tutorial:

```bash
sudo apt update
sudo apt install python3-venv python3-pip libatomic1
python3 -m venv "$HOME/.venvs/vigilia-browser"
source "$HOME/.venvs/vigilia-browser/bin/activate"
python -m pip install --upgrade pip
python -m pip install playwright
python -m playwright install --with-deps chromium
```

From the repository root, invoke the dedicated virtual environment's Python
directly for the optional DOM checks. This works even after `deactivate`;
using the system Python instead can cause `ModuleNotFoundError: playwright`.
Unset the executable override to select Playwright's own browser:

```bash
unset WV_PUBLICATION_CHROMIUM
WV_PUBLICATION_BROWSER=1 \
    "$HOME/.venvs/vigilia-browser/bin/python" ci/tests/test-vigilia-processing.py \
    PublicationTests.test_interactive_tables_curves_and_static_fallback \
    PublicationTests.test_typed_presentation_defaults_and_reset \
    PublicationTests.test_portable_media_assets_relocate_and_package
```

The table test uses the exact generated HTML and CSP. The multimedia DOM test
uses the same script and real asset bytes, substituting data URLs only in its
isolated test page. Add `WV_PUBLICATION_BROWSER_LOCAL_MEDIA=1` to exercise the
original package's local media URLs directly on a browser that permits local
file navigation. Neither test sends media to a remote host. For manual acceptance,
open an interactive signal dossier, select expected/observed curves, sort a
numerical column, filter rows, zoom/pan, reset and check that recorded verdicts
remain unchanged. Open a dossier containing media and check shared seek/playback
in the browser used for deployment. Use `deactivate` when finished with the
virtual environment. Set `WV_PUBLICATION_CHROMIUM` only to deliberately select
a different installed Chromium executable. See the [Playwright Python browser
installation reference](https://playwright.dev/python/docs/browsers).

## Typed processing parameters (D9a)

When reference or observed processing provenance contains typed parameters,
each side's processing details include a read-only table of values, types,
units, constraints and their declared argument bindings. It identifies
bindings whose corresponding operation was recorded and those not run. The
publisher neither executes a tool nor reinterprets the parameter declaration.
Different or missing parameter records across the two sides are flagged; the
exact consumed benchmarks and the native assertion outcome remain unchanged.

These are not executable controls. Application execution records are described
below (D9b); selecting alternative verified configurations and executing new
ones require the D10–D12 contracts.
See the [typed processing contract](vigilia-processing-pipelines.md#513-d9a-typed-processing-parameters).

## Signal processing demonstration

For the full pass/fault/recovery lifecycle, including the specification manual,
interactive dossier, validation and packaging, see the executable
[signal-processing tutorial](tutorials/signal-processing-verification.md).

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

### Recorded application parameters (D9b)

An observed processing record can also include the typed values and argv
of the command that started the application. The publication displays these
separately from processing parameters. They describe the recorded local spawn
and do not prove that the application interpreted the values as intended.
This information is not synthesized for reference-only publications. There
are no interactive overrides: the reference may not apply to a different
application parameter set. See the [D9b contract](vigilia-processing-pipelines.md#514-d9b-typed-application-parameters).


## Typed presentation parameters (D9c)

A separate JSON profile supplies defaults to the fixed publisher-owned controls.
For example, the following profile opens the exact benchmark/observed waveform
comparison in the signal example and selects numerical column 1 on each
available side:

```json
{
  "schema_version": 1,
  "views": [
    {
      "case": "signal.module/signal-characterization",
      "comparison": "waveform-check",
      "presentation": {
        "plot-open": true,
        "plot-column": 1,
        "plot-first-row": 1,
        "plot-last-row": 8
      }
    }
  ]
}
```

Each view specifies an exact case and exactly one `artifact` or `comparison`
identity. These target different pairs: an artifact pairs separate reference
derivation and observed/diagnostic output, whereas a comparison pairs the
exact expected benchmark and observed input consumed by that checkpoint.
A profile can include both kinds. No wildcard, expression, script or
application/processing parameter is accepted. A profile is limited to 128
views and 256 KiB. Duplicate settings or view identities are rejected.

The types and bounds are defined by the publisher, rather than user-supplied
type annotations. Values under each view's `presentation` object are defaults:

| Setting (prefix `presentation.`) | JSON type | Accepted values and meaning |
| --- | --- | --- |
| `table-filter` | string | At most 256 characters without ASCII control characters; applies to each available CSV table. |
| `table-sort-column` | integer | 0 = original order; 1–16 = one-based preview column, present in every available table. |
| `table-sort-order` | enum string | `ascending` or `descending`. |
| `plot-column` | integer | 1–16; initially select all numerical curves from this column on available sides. Does not imply matching units. |
| `plot-first-row`, `plot-last-row` | integer | Inclusive one-based original preview ordinals, within available numeric curves and the 1000-row cap. |
| `plot-open` | boolean | Initially expand the curve explorer when true. |
| `playback-seconds` | number | 0–86400; initialize the shared requested elapsed-seconds field, not automatic playback or seek. |
| `playback-speed` | number | 0.5, 1, 1.5 or 2; initialize the shared playback speed field. |

Fields not supplied retain the existing inferred defaults. A configured
view must have compatible retained previews: unknown/unselected identities,
missing CSVs, invalid columns or row ranges, or a missing same-kind player
pair cause publication to fail without leaving a partial destination.
For a partial failed run, omit settings that require unavailable previews or
publish without a profile. Media defaults require `--media-assets` and two
video or two audio players. Actual duration and decoder availability are
checked in the browser on explicit playback/seek/reset; there is no autoplay.
The row axis is always preview ordinal, not verified time or frequency
alignment. A selected column can have different units across sides.

Use the supplied example profile in a completed signal workspace:

```bash
vigilia-publish-processing --report report-fail --reference-base vigilia \
    --interactive --presentation presentation.json \
    --output-directory configured-publication
```

Or, from the source checkout, use the workflow with the working directory
containing the retained report, reference base and profile:

```bash
automation-workflow documentation publication_dossier -- \
    --workspace /path/to/retained/signal-processing \
    --report report-fail --reference-base vigilia --tag-query example \
    --interactive --presentation presentation.json --output-directory configured-dossier
```

`publication_reference`, `publication_verification`, `publication_combined`
and `publication_dossier` pass the same profile to the native publisher. The
option requires explicit `--interactive`. Relative profile paths in workflows
are relative to `--workspace`; direct publisher paths are relative to its working
directory.

The accepted profile is copied as normalized JSON to
`presentation-profile.json` alongside the processing index and included in
the portable publication manifest/ZIP. Each configured pair displays its
declared defaults as escaped text even with JavaScript disabled. The fixed
CSP-authorized browser script reads validated data attributes and initializes
the existing controls. **Reset table**, **Reset plot** and **Reset playback**
restore the configured values; reset plot does not collapse an opened panel.
Interactive changes are transient, not writes to this profile or to the
source report. No network request or executable action is introduced.

## Parameter-indexed reference publications (D10a)

For an indexed case, `--reference-base` accepts the particular set directory,
not its multi-set parent. For example, after resolving the ID via
`vigilia --show-parameters`, use:

```bash
vigilia-publish-processing --reference-base "vigilia/parameter-sets/$id" \
    --report "report-$id" --interactive --output-directory "publication-$id"
```

The same directory can be passed to the existing publication workflows.
An observed report alone is sufficient to publish the exact comparison inputs
retained in its snapshots. Reference/application parameter plans and observed
application executions are labelled differently; a reference plan does not
claim an application was run. A different separately supplied reference
identity is explicitly disclosed, including when artifact bytes happen to
match. There is no multi-set selector or execution button yet. See the
[parameter-indexed reference contract](vigilia-processing-pipelines.md#516-d10a-parameter-indexed-reference-identity).

## Invocation parameter overrides (D10b)

The processing publisher reads the accepted invocation plan in the native
`run.json` after validating the native processing report. For its selected
case it displays the canonical explicitly overridden arguments, alongside the
effective application and processing records and the parameter-set identity.
This disclosure is read-only and does not change the execution status or
reference selection. Use the existing publication workflows with the new
report directory and the appropriate indexed reference base; no additional
publication option is necessary. Values may be sensitive, so review them
before distributing the publication. See the [invocation override contract](vigilia-processing-pipelines.md#517-d10b-explicit-invocation-time-parameter-overrides).

## Retained sweep evidence (D10c)

`vigilia-sweep` executes independent indexed verification runs and retains an
aggregate inventory. After `vigilia-sweep validate SWEEP_DIRECTORY`, existing
publication workflows can publish each sealed native report individually from
`SWEEP_DIRECTORY/runs/POINT_ID`, using its exact parameter-set identity.
Publish into a new directory **outside** the sweep so its retained inventory
remains valid. No aggregate navigation or browser-triggered execution is
introduced in D10c. See the [declarative sweep contract](vigilia-processing-pipelines.md#518-d10c-bounded-declarative-parameter-sweeps).


## Interactive sweep publication (D11)

Publish a finalized sweep outside its evidence directory, with optional
browser-local controls. No project configuration, live specification or
reference tree is required, even for a relocated sweep.

```bash
vigilia-sweep publish sweep-results --output-directory sweep-publication --interactive
vigilia-validate-publication sweep-publication
vigilia-validate-publication sweep-publication --package sweep-publication.zip
xdg-open sweep-publication/index.html
```

Use the equivalent source automation operations from the checkout (relative
paths are resolved against `--workspace`):

```bash
automation-workflow documentation publication_sweep -- \
    --workspace /path/to/retained-workspace --sweep sweep-results \
    --output-directory sweep-publication --interactive
automation-workflow documentation publication_validate -- \
    --workspace /path/to/retained-workspace --output-directory sweep-publication
automation-workflow documentation publication_package -- \
    --workspace /path/to/retained-workspace --output-directory sweep-publication \
    --archive sweep-publication.zip
automation-workflow documentation publication_show -- \
    --workspace /path/to/retained-workspace --output-directory sweep-publication
```

`publication_sweep` accepts `--media-assets` to include retained video/audio
and raster media in each verified point's detail page. It does not accept
specification selectors, reference substitutions, `--trusted`, or invocation
parameter overrides. The input is the complete, independently validated
aggregate and the page always includes every planned point. Default output is
static; `--interactive` adds the retained-point explorer described below
and the existing detail-page presentation controls. It does not open a browser implicitly.
The configured workflow supports help, completion and literal dry-run.

Try selecting a typed application parameter and a typed processing parameter
together. The choices reflect the accepted inspections, not an arbitrary
slider range; an unrecorded combination shows an explicit absence of a retained
result. A point can have accepted values but be unexecuted or unverified.
Inspect its distinct inspection and verification statuses. Only verified
passes or mismatches have a processing detail link. Reset removes the filters;
the table display settings are retained.
The fixed original totals never change. Select a detail page to inspect its
own run ID, processing artifacts and consumed benchmarks; use its back link
to return to the overview.

Publication of an intact failed or refused sweep can succeed; use
`vigilia-sweep validate sweep-results --require-pass` separately to enforce
the all-points quality gate. The portable publication manifest does not replace
the source sweep manifest or authenticate it. Retained artifacts and values can
contain sensitive information. See the [D11 contract](vigilia-processing-pipelines.md#519-d11-interactive-selection-of-retained-parameter-configurations).

Optional browser regression (using the browser environment described above):

```bash
unset WV_PUBLICATION_CHROMIUM
WV_PUBLICATION_BROWSER=1 "$HOME/.venvs/vigilia-browser/bin/python" \
    ci/tests/test-vigilia-processing.py \
    SweepTests.test_sweep_publication_retained_values_and_static_fallback \
    SweepTests.test_sweep_explorer_pagination_ranges_facets_and_sparse_matrix
```

## Approved local execution requests (D12a)

Retained sweep filters do not start a new run. To request a fresh evaluation
of an exact reviewed point, use the separate `vigilia-execute` operator CLI or
its `automation-workflow test execution_*` wrappers. The operator reviews a
catalog and dedicated project, independently retains the printed approval
digest, explicitly authorizes a request, and retains the returned native
evidence in a new directory. No browser server or execution button is
introduced at this stage.

After validating the request with its independently retained pin, publish its
nested sweep to a **new** destination:

```bash
vigilia-execute validate request-unit --approval-sha256 "$pin"
vigilia-sweep publish request-unit/sweep --output-directory request-publication --interactive
vigilia-validate-publication request-publication
```

This publication is read-only and shows the verified result of that request,
not a new run or proof of the identity of the operator. Validate the entire
request separately to verify its approval/point links and use `--require-pass`
when enforcing a passing quality gate. The original approval, prior
publications and native reports are not modified.

See the [local execution contract](vigilia-processing-pipelines.md#520-d12a-approved-local-execution-requests)
for staging, authorization and trust limitations.

## Collections of independent retained experiments (D11b)

The collection index relates independently finalized sweeps and approved
local execution requests. A collection is not a native report, a new
assertion, an authorization catalog or a composite quality gate. It can
contain repeat observations at the same effective parameter set, passing
and failing observations, refused inspections and unexecuted points.
The original native run IDs, source outcomes and approval boundaries
remain independent.

### Explicit catalog and source root

Create a JSON catalog with schema version 1. Paths are relative to one
explicit retained source root, not to the catalog or current working
directory. For example, after running the signal sweep and approved
execution demonstrations into sibling directories under a common root:

```json
{
  "schema_version": 1,
  "sources": [
    {"id": "passing", "kind": "sweep", "path": "sweeps/sweep"},
    {"id": "fault", "kind": "sweep", "path": "sweeps/sweep-fault"},
    {
      "id": "approved-half",
      "kind": "request",
      "path": "approved/request-half",
      "approval_sha256": "REPLACE_WITH_INDEPENDENTLY_RETAINED_64_HEX_DIGEST"
    }
  ]
}
```

Replace the placeholder with the independently retained operator pin,
not merely a digest copied from an untrusted request. For the deterministic
demo, the pin is retained by the demo in `approved/approval.sha256`. A
request source must identify the request envelope, not its nested sweep.
A digest is not a signature or user authentication; collection validation
does not independently authorize additional execution.

Every source ID is distinct, case-insensitively, with the same safe token
syntax as sweep point IDs. The source paths must be regular directories
without symlink components below the declared root. Absolute, escaping,
duplicate and overlapping paths, sources nested inside other evidence
envelopes, duplicate source or nested sweep manifest digests, duplicate
request IDs and duplicate native run IDs are refused. Repeating an
experiment at the same parameter-set identity is legitimate when it has
its own independent run identity.

### Build, reconcile and query

```bash
root=/path/to/retained-experiments
vigilia-collection build "$root/catalog.json" --source-root "$root" \
    --output-directory "$root/collection"
vigilia-collection validate "$root/collection" --source-root "$root"
vigilia-collection query "$root/collection" --source-root "$root" \
    --outcome failed --limit 25
vigilia-collection query "$root/collection" --source-root "$root" \
    --parameter application.amplitude number 0.5 '' --limit 10 --offset 0
```

The build produces a new directory containing only canonical
`collection-index.json`. It embeds the input catalog, source and nested
sweep manifest hashes, original source counts, gates and exit codes,
request identifiers and approval pins, and one record per planned point.
Each point retains requested overrides, accepted effective typed
arguments and units, inspection/verification statuses and exits, case,
parameter-set and native run IDs, and the native seal digest when available.
An unaccepted inspection has no effective values. No source evidence,
application project or reference material is copied into the index.

Validation reconstructs the complete index from the embedded catalog and
the original retained sources. It delegates to the existing independent
sweep and request validators and compares canonical bytes. The entire
collection may be relocated by moving its source root (preserving relative
paths) and the index independently, and passing the new root. Neither
original application sources nor the original catalog pathname are needed.
A changed, missing or tampered source refuses validation. A valid failed
or interrupted source may still belong to an integrity-valid collection.
Use the appropriate native or sweep/request quality gate separately.

Queries always reconcile the complete index first. They support exact
source ID, original verification outcome, case-insensitive substring
search, exact typed argument predicates (repeat for AND; supply the unit,
or an empty argument for unitless parameters), offset and a limit of
1–256 rows (default 50). Source and point order follow the original
catalog and sweep order. Output JSON reports the matching record count,
offset, limit, index hash and selected point records. Zero matches is
a successful empty selection, not failed verification. Exact values are
not converted between units, types, cases or different literal argument
identities; the index does not establish cross-domain comparability.

To extend a collection, explicitly update a **new or separately maintained
catalog** and build a new index destination. No implicit recursive
discovery, in-place update or source execution occurs. The index is not
signed: if a party replaces the entire index and catalog together, retain
its expected digest separately if that substitution must be detected.

### Publish a portable overview

```bash
vigilia-collection publish "$root/collection" --source-root "$root" \
    --output-directory "$root/collection-publication" --interactive \
    --include-source passing --include-source approved-half
vigilia-validate-publication "$root/collection-publication"
vigilia-validate-publication "$root/collection-publication" \
    --package "$root/collection-publication.zip"
xdg-open "$root/collection-publication/index.html"
```

Default publication contains the independent source summaries and point
index only. Each repeated `--include-source ID` chooses a source whose
native sweep publication is generated, reusing D11a and its detail
controls. Requests retain their approval and request metadata in the
collection summary; their nested sweeps provide the detail pages.
Only independently verified passes/mismatches have processing evidence
links. Other outcomes remain explicit; verified points whose source was
not included are marked as such, with no broken or external file link.
Use the browser's back navigation to return from a native source view.

The overview is static by default. With `--interactive` it supports local
search, source and outcome filters, and paging of matching points
(10, 25/default, 50, 100 or all). All rows remain available with scripting
disabled. A fixed CSP-hashed script does not use a network, run commands
or perform application execution. Each source’s original summary is
unchanged by filtering. `--media-assets` requires at least one included
source. The whole package is independently inventoried, including its
included source publications. Its manifest verifies the portable
presentation, not the original source or authority to execute it.

Use these equivalent configuration operations:

```bash
automation-workflow documentation collection_build "$root/catalog.json" -- \
    --source-root "$root" --output-directory "$root/collection"
automation-workflow documentation collection_validate "$root/collection" -- --source-root "$root"
automation-workflow documentation collection_query "$root/collection" -- \
    --source-root "$root" --outcome passed
automation-workflow documentation collection_publish "$root/collection" -- \
    --source-root "$root" --output-directory "$root/collection-publication" \
    --interactive --include-source passing
```

Use new destinations when repeating the example operations. The existing
`publication_validate`, `publication_package` and `publication_show`
operations also work on collection publications. The
[retained collection demo](demos/retained-collection.md) prepares and
publishes the three independent sources in a fresh workspace:

```bash
automation-workflow demo retained_collection -- --trusted --show
```

### Scope and remaining scale limitations

D11b admits at most 64 source envelopes of at most 64 points each,
a 32 MiB canonical index, and at most eight explicitly included source
publications at a time. Individual sweeps keep their existing limits.
The index and its source reconciliation are intentionally local and
bounded; each query revalidates original artifacts. This avoids
trusting a stale index but does not yet provide database-backed
interactive query latency, lazy artifact retrieval or incremental
validation. The overview keeps all index rows in HTML, and selected
detail pages are generated eagerly. A later locally served index may
load details on demand after checking each referenced source.

Use quiescent sources. Reconciliation checks source bytes against their
manifests, and publication checks the index and sources again after
rendering. These checks are not a concurrent-write sandbox or signature
authentication. Existing output directories and destinations inside
native evidence, sweep/request evidence, collection indexes and
publications are refused. Review retained parameter values and artifacts
before distribution.


## Comparative retained numerical evidence (D11c)

A comparative publication deliberately selects a small set of exact
`SOURCE POINT` pairs from a reconciled D11b collection, rather than loading
all source artifacts. Each selected native run must have reached the same
named comparison checkpoint and have a completed passing or failing native
assertion. Both comparison inputs must be retained in full. Only the exact
consumed benchmark is used: a separately generated reference is never
substituted. The original source reports are unchanged.

For example, after running `automation-workflow demo retained_collection --
--trusted`, use the printed retained workspace as the source root:

```bash
automation-workflow documentation collection_compare "$work/collection" -- \
    --source-root "$work" --output-directory "$work/another-spectrum-comparison" \
    --point passing half --point fault half --point approved-half half \
    --checkpoint spectrum-check --domain amplitude-spectrum \
    --x-column frequency_hz --x-unit Hz --y-column amplitude --interactive
vigilia-validate-publication "$work/another-spectrum-comparison"
```

The same options work with `vigilia-collection compare`. Use a new output
directory; the command reconciles the complete collection before and after
reading the selected native evidence. It does not execute the tested
application or rerun native comparators. It creates a portable static
`index.html`, exact decimal values and provenance references in
`comparison.json`, and an independently validated publication inventory.
The optional fixed browser script only shows or hides whole series and
resets visibility. Static HTML shows all selected series.

Compatibility is intentionally restrictive:

* The same module, processing case, checkpoint, subject and recorded domain,
  with the same CSV header and complete retained numerical input, are required.
  Each selected point must have its own original native identity.
* All effective typed parameter names, types, units and arguments must agree,
  except literal arguments of explicitly repeated `--vary-parameter NAME`
  selections. A varied parameter must exist on every selected point. This
  is not a claim that different application revisions or declared reference
  contracts are scientifically equivalent; examine their independent native
  evidence.
* Use `--x-column NAME` for exactly equal, strictly increasing numerical
  coordinates, or `--row-index` explicitly for equal row counts and zero-based
  row ordinal alignment. The latter is not physical time. Additional
  `--match-column NAME` selections require exact numerical equality at every
  row. No interpolation, time synchronization, resampling, unit conversion
  or tolerance-based alignment is implied. For a histogram choose both
  bin edges (e.g. lower edge as x, upper edge as a match column).
* `--y-column NAME` selects one common numerical value column. For a one-row
  statistics table select a statistic and use row-index alignment; results
  are displayed as points, not a continuous curve. Axis unit labels are
  explicit analyst annotations; the CSV itself does not establish dimensional
  compatibility. Review units and domain interpretation before use.
* Choose 2–8 distinct points; each input may contain at most 512 KiB, 1024
  data rows and 128 named columns, with at most 16 selected columns. Non-finite
  or excessively large/precise decimals, malformed tables, missing data,
  duplicate column names and incompatible coordinates are refused rather
  than truncated.

The chart draws consumed expected as dashed/open points and observed as
solid/filled points, plus a separate descriptive observed-minus-expected
residual. Its axis positions are display approximations; the JSON retains
exact selected decimal values and differences. The existing native
checkpoint and assertion outcomes, including mismatches, are displayed
without reinterpretation. Residual magnitude alone is **not** a new
verification verdict.

This is a bounded offline comparative view, not a general scientific
visualization engine, dimensional schema or server-backed query service.
Future extensions may add declared coordinate/unit semantics, domain-specific
comparative distributions, explicit alignment and derived presentation
policies, and on-demand selection of very large datasets. Those additions
must preserve applicability and evidence boundaries.

## Indexed metadata retrieval (D11d.1)

A live `vigilia-collection query` still reconciles the complete collection
against the original source evidence on every invocation. Repeated browsing
need not repeat that potentially expensive artifact scan. Prepare an
independent, pinned SQLite **query snapshot** from an already built
collection:

```bash
vigilia-collection prepare-query collection --source-root "$work" \
    --output-directory "$work/query-snapshot" > "$work/query-snapshot-receipt.json"
pin=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["snapshot_sha256"])' \
    "$work/query-snapshot-receipt.json")
vigilia-collection query-index "$work/query-snapshot" --snapshot-sha256 "$pin" \
    --outcome passed --parameter application.amplitude number 0.5 '' --limit 10
```

Here `collection` is the canonical collection directory (use an explicit
path if necessary) and `$work` is its source root. The receipt is kept
outside the snapshot directory. Retain the pin independently in real
operational use; the adjacent receipt in the demo is for convenience only.

The corresponding workflow operations are:

```bash
automation-workflow documentation collection_prepare_query "$work/collection" -- \
    --source-root "$work" --output-directory "$work/another-query-snapshot"
automation-workflow documentation collection_query_index "$work/query-snapshot" -- \
    --snapshot-sha256 "$pin" --source fault --point half
```

Preparation validates the original collection before and after creating a
new, separately stored database. It records the collection index digest,
snapshot byte digest, source count and point count in the printed JSON
receipt. Existing directories are refused; the operation never amends the
collection or evidence. The SQLite database is a derived metadata artifact,
not a new native report, manifest, or publication. It needs no additional
Python package, database server or application execution.

Querying the snapshot uses indexes for exact source, outcome, native run
ID, effective parameter-set ID and exact typed parameter matching. Use
`--source ID --point ID` to retrieve one exact retained point, or use
`--run-id ID` and `--parameter-set-id SHA256` for independent identity
queries. `--search` is a case-folded substring search, not a full-text
index. Repeated typed parameters are ANDed; they compare the recorded
literal argument, type and unit without numeric coercion. Results retain
the original collection's source/point order across pages; `--offset`
and `--limit` select a page of at most 256 records, with the original match
count. Missing exact source/point identities are refused. A query with
no matching filter values is valid and returns zero results.

**Freshness and trust boundaries.** Every response explicitly carries
`source_validation: collection-reconciled-at-preparation-only`, the
collection index digest and the snapshot digest. The source tree need not
even be present for a query. This means the result is historical metadata:
it does not assert that original evidence remains available or unmodified.
The byte pin is checked before and after reads; wrong pins, changed bytes,
unexpected files (including journals), symlinks at the snapshot or DB
path and unsupported database formats are refused. The local operator
must retain the pin independently and use a quiescent tree. A pin is not
a digital signature or a proof that a database was produced by `vigilia`.

When original evidence changes or a newer collection is required, build
a new independently reconciled collection and prepare a new snapshot,
retaining its new pin. There is no automatic refresh, implicit trust
upgrade, or use of the cache to authorize execution or validate original
evidence. Continue to use the live `validate`, `query`, `publish` and
`compare` operations for their existing evidence-backed contracts.

D11d.1 supports the current collection limits (up to 64 sources with up to
64 points each, subject to the 32 MiB canonical index limit). The derived
database has a separate 128 MiB byte limit. Each CLI query still streams
the bounded database twice to verify its byte pin; it avoids rescanning
potentially much larger native evidence trees, but does not yet provide
sublinear end-to-end retrieval or an incremental refresh service.
The maximum-cardinality SQL query tests use synthetic metadata to exercise
pagination and exact matching without fabricating native evidence claims.

## Evidence-validated on-demand detail publication (D11d.2)

The indexed query identifies retained points without reading original
evidence. To inspect one point's numerical inputs, comparisons, native
verdict and retained artifacts, use `vigilia-collection detail` or
`automation-workflow documentation collection_detail`. This operation
takes the **collection index** SHA-256 pin, not the SQLite snapshot pin.
It needs the original evidence of the selected source. It independently
reconciles the **whole selected sweep or approved request envelope**
(including the request approval pin) with the exact source record in the
pinned collection, both before and after preparation or retrieval. It
does not read the other source directories or claim that they remain
valid. Use `vigilia-collection validate` for full collection reconciliation.

The operation accepts one exact source/point identity with a completed
native pass or mismatch. It does not convert an error, timeout,
interruption or not-run record into a completed comparison. It creates
one ordinary, portable processing publication with a `detail.json`
binding and a publication inventory. Native outcomes and consumed
benchmark bytes are unchanged, including when a mismatch is published.
No application, comparator or reference derivation is started.
`--interactive` enables the existing browser-local views, and
`--media-assets` explicitly includes eligible retained media.

For example, use the workspace of a completed retained collection demo
(see [the executable demo](demos/retained-collection.md)). Set `work` to
its absolute path. Create a fresh dedicated cache directory outside
evidence, indexes, query snapshots and publications:

```bash
mkdir "$work/exploration-detail-cache"
index_pin=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["index_sha256"])' "$work/query-snapshot-receipt.json")
automation-workflow documentation collection_detail "$work/collection" -- \
    --source-root "$work" --index-sha256 "$index_pin" --source fault --point half \
    --cache-directory "$work/exploration-detail-cache" --interactive \
    > "$work/detail-receipt.json"
publication_pin=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["publication_manifest_sha256"])' "$work/detail-receipt.json")
detail_path=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["directory"])' "$work/detail-receipt.json")
vigilia-validate-publication "$detail_path"
xdg-open "$detail_path/index.html"
```

A newly generated entry reports `cache_hit: false`. Retain its manifest
pin independently. Repeat the same operation with the same options and
`--publication-sha256 "$publication_pin"` to retrieve it without
rendering again. The resulting receipt reports `cache_hit: true`, with
the same cache key, native run identity and publication manifest digest.
For example:

```bash
automation-workflow documentation collection_detail "$work/collection" -- \
    --source-root "$work" --index-sha256 "$index_pin" --source fault --point half \
    --cache-directory "$work/exploration-detail-cache" --interactive \
    --publication-sha256 "$publication_pin" > "$work/detail-reused.json"
```

The demo also creates, reuses, validates and packages an entry itself
in its own `detail-cache`; the example above uses a separate directory.

The cache key is a digest of a canonical binding that includes the
collection index, source and native manifests, exact point and effective
typed parameters, request pin where applicable, presentation options,
renderer tool bytes and Python version. A different collection epoch,
point, tool implementation or presentation mode therefore has a
different key. It is not a digest of the publication bytes. The separate
publication-manifest pin binds the publication inventory, including the
binding and HTML. An existing entry without a separately retained pin,
a changed entry (even with a regenerated manifest), a missing entry
requested with a reuse pin, or a changed selected source is refused.
No entry is silently replaced. An unsuccessful new preparation removes
only its newly created output directory.

Both pins are integrity anchors, not signatures or authorization. The
local operator is responsible for retaining the pins independently, using
a quiescent tree and protecting the cache directory. Cache management and
eviction are manual; there is no automatic freshness upgrade, execution
interface, server or claim of point-only evidence scanning. The same
relative source catalog and pinned collection can be used after
relocation. The ordinary publication validator checks the resulting
portable files; it is not a replacement for live selected-source
reconciliation.

## Local read-only collection explorer (D11d.3)

The portable HTML publications continue to work offline. For larger
collections, `vigilia-collection serve` (or
`automation-workflow documentation collection_serve`) connects the
pinned SQLite snapshot to on-demand publication generation. The launch
arguments specify the existing collection directory, source root, query
snapshot directory, independently retained collection and snapshot byte
pins, and a **new** dedicated output directory. No browser request can
select a filesystem path, executable, project or arbitrary command. In
the default read-only mode there is no execution authorization.

The command binds exclusively to IPv4 loopback (`127.0.0.1`), chooses
an available port by default, prints a private random session URL and
runs in the foreground until Ctrl-C. Open that exact URL in a local
browser. See the [retained collection demonstration](demos/retained-collection.md#optional-local-browser-explorer)
for a complete invocation and worked exploration.

### Query and publication contracts

* Each page reads the preparation-time snapshot with its byte pin; it
  does not scan source evidence. Rows are limited to 10, 25 or 50. Search
  is case-insensitive; exact source, outcome, native run, point and
  parameter-set identity filters and up to three exact typed argument
  filters (AND) are available. Pagination preserves the filters. An
  empty result is not a request to execute the application.
* Opening a completed point submits a POST request and uses the existing
  D11d.2 selected-source reconciliation. The original pass or mismatch
  is retained. A previously materialized point uses the manifest pin
  held in session memory, revalidating the selected source before reuse.
* Compare 2–8 distinct completed observations selected on the current
  page. Explicitly specify the checkpoint, domain, value column,
  row-ordinal or coordinate alignment and any additional match columns
  or varied parameters. The D11c comparison contract, including full
  collection reconciliation, applies. The result is a separate
  descriptive publication with independent original verdicts.
* The generated portable detail and comparison packages are retained
  in the new output directory. Each generated or reused result displays
  its publication manifest pin. A subsequent GET of package files
  checks the in-memory manifest pin, exact directory inventory and the
  fingerprint of the requested file. This is a byte check of a
  previously generated view, not a fresh source validation. Request
  the detail again for fresh selected-source reconciliation.
* Metadata remains browsable if source evidence becomes unavailable;
  requesting affected details or comparisons refuses inconsistent
  evidence instead of returning stale cached verdicts as current.

### Local trust and resource boundary

This is a trusted single-operator, serial HTTP service, not a network
deployment, authenticated multi-user application or OS sandbox. The
private URL is a bearer capability; keep it private, do not forward or
proxy the listener, and stop the process when finished. Strict loopback
Host checks prevent DNS rebinding; POST requests require the exact
same Origin and the session path; absent, null and foreign Origins are
refused for POST. Cross-site requests are refused. Responses use
`Cache-Control: no-store`. The form-bearing metadata overview uses
`Referrer-Policy: same-origin` so genuine same-origin HTML form
submissions retain their Origin without disclosing the private session
URL to other origins. Other responses retain `no-referrer`. No CORS
access, external assets or arbitrary directory serving is enabled.
HTML forms are server-rendered, without a JavaScript framework. Only
explicitly registered and manifest-pinned HTML/JSON publication files
are served.

The operator controls all input and output trees and must keep them
quiescent during validation. No evidence is written, changed or refreshed.
The server admits at most 16 new publications by default
(`--max-publications 1..64`), with at most 32 MiB retained per
publication; oversized new packages are removed. A reused detail does
not consume an additional slot. These are retained-output limits, not
hard limits on temporary rendering memory, CPU or disk I/O. There is
a 16 KiB HTTP form limit, a bounded HTML query response and a five-second
idle socket timeout; a slow or lengthy validation blocks other requests.
Media assets are not served in this increment; use the existing
portable publication workflows for retained video/audio. Comparisons
are not cached, and selection does not persist across pages.

The cache pins are retained separately in process memory, not learned
from preexisting files. Stopping the service leaves the validated
publication directories available for ordinary validation and packaging.
A restart requires a new output directory; no automatic adoption,
eviction or refresh of prior-session packages is performed. Retain the
displayed manifest pin independently if a detail must later be reused
through the CLI. This service does not provide any code execution
endpoint, generate reference artifacts, invoke comparators, or calculate
new verification verdicts in the default read-only mode. D12b.1 adds
optional preparation and review. Execution is a separate, explicitly
trusted-local mode (D12b.2), described below.

## Approved experiment proposal review (D12b.1)

A local operator can explicitly provision the explorer with all three
options:

* `--execution-approval APPROVAL.json`: the previously reviewed D12a catalog
  and workspace inventory;
* `--execution-approval-sha256 PIN`: the independently retained SHA-256 pin;
* `--execution-workspace DIRECTORY`: the reviewed dedicated workspace.

If any option is present all three are required. The server verifies the
approval and the workspace inventory at startup, and again for every
proposal. The output must be outside the reviewed workspace. With none of
these options the preparation link and routes are unavailable. The
original read-only explorer retains its behavior.

**Prepare approved experiment** lists at most 64 exact points from the
approved plan. Select a point and submit **Review proposal**. Only the exact
point ID crosses the form boundary; the service supplies every other
constraint from the pinned approval. Unknown or repeated point IDs,
additional form fields, foreign/missing Origin and altered approval or
workspace bytes are refused. No configuration is loaded or interpreted;
the parameter strings are the requested literal arguments, not newly
inspected effective parameter values.

The same review operation is available offline:

```bash
vigilia-execute prepare APPROVAL.json --approval-sha256 PIN \
    --point POINT --workspace DIRECTORY
# or equivalently:
automation-workflow test execution_prepare APPROVAL.json -- \
    --approval-sha256 PIN --point POINT --workspace DIRECTORY
```

The canonical JSON record has kind `vigilia-local-execution-proposal`,
schema version 1, status `prepared-not-authorized`, and
`execution_authorized: false`. It includes the approval SHA-256, canonical
workspace inventory SHA-256, exact point ID, bounded one-point plan and
canonical plan SHA-256. The review page shows a readable, HTML-escaped
representation and the canonical JSON byte digest. The download serves
the exact canonical bytes used for that digest, not a fresh calculation; retain the digest independently. Only the most recent
review is available in session memory, and a new review replaces it.
The record has no authority to run anything; it is not a signature, a
live validation, a job or evidence of application behavior. No proposal
file is written by the server, no queue is created, and no reference
derivation, native inspection, comparison or application execution takes
place. The existing loopback, bearer URL and same-origin protections
remain unchanged. A reviewed workspace must remain quiescent during
inventory checks.

D12b.2 requires separate explicit authorization and fresh validation before
execution. D12b.3 integrates new separately retained evidence without
altering earlier collection epochs. Static exported HTML remains unable to
start applications.

## Trusted local execution of reviewed proposals (D12b.2)

The CLI accepts the downloaded canonical proposal only with an independent
proposal byte pin, independent approval byte pin, reviewed workspace,
new destination and explicit `--trusted` authorization:

```bash
vigilia-execute submit APPROVAL.json --approval-sha256 APPROVAL_PIN \
    --proposal PROPOSAL.json --proposal-sha256 PROPOSAL_PIN \
    --workspace DIRECTORY --output-directory NEW_REQUEST --trusted
vigilia-execute validate NEW_REQUEST --approval-sha256 APPROVAL_PIN \
    --proposal-sha256 PROPOSAL_PIN
```

The same commands are available through `automation-workflow test
execution_submit` and `execution_validate`. The submission operation
has no arbitrary parameter, command, timeout or project selection options.
Reconstruction from the pinned approval must reproduce the exact canonical
proposal bytes before staging. The existing execution broker checks the
workspace inventory and copies only the reviewed files into a fresh private
workspace. It rechecks the approval and workspace before invoking the
native sweep. The proposal stays `prepared-not-authorized`: the execution
decision is a separate record.

With all three preparation options, the local collection explorer can
additionally be started with **both** `--execution-trusted` and
`--execution-output-directory NEW_DIRECTORY`. The new private request
directory is separate from the new session publication directory and all
protected evidence, collections and the approved workspace. Use
`--max-executions N` (1..8, default 1) to limit admissions. Without the
explicit execution options, the execution routes are absent. Review alone
never consumes an admission or invokes the application.

The review page displays the proposal digest and one explicit confirmation
checkbox and button. The browser POST carries only the server-generated
one-use review nonce, the exact proposal digest and confirmation. A fresh
review replaces the nonce even when the proposal bytes are identical.
Wrong, missing, stale or consumed values and extra fields are refused.
The existing private loopback bearer URL, exact Host/Origin checks and
same-origin form policy still apply. The session URL is a sensitive local
capability, not user authentication. Whoever can use that capability can
confirm a reviewed point. Do not share it or proxy the service.

Admission consumes the nonce and an attempt slot before staging, including
an admitted request whose workspace later fails reconciliation. Execution
is synchronous and serial; there is no queue or concurrent execution.
The native sweep uses the declared timeout separately for inspection and
verification (each at most 600 seconds under the approved plan). Mismatch,
failure, timeout and interruption are retained with their actual native
status rather than translated into a pass. A lost browser response does
not cancel or replay a request; return to **Execution requests** to inspect
the session status. The list distinguishes refused admissions, incomplete
outputs and independently validated retained results. Status history lives
in session memory; retained request evidence remains on disk after shutdown.
Ctrl-C while a native child is running uses the existing native interruption
and process-group cleanup path; after finalization stop the service with
Ctrl-C if necessary.

Version-2 request envelopes contain the unchanged `proposal.json`,
`approval.json`, `request.json`, nested `sweep/` and
`execution-manifest.json`. Alongside the original request identity and
sweep status, the request record contains `proposal_sha256` and
`authorization` (`explicit-cli-trust` or
`local-explorer-confirmation`). Independent validation reconstructs the
proposal from the retained approval and checks its byte digest, selected
point, plan and native sweep. Optional independently retained proposal
and approval pins establish matches to the reviewed inputs. The authorization
field records the broker's mode, not a signature, authenticated operator
identity or proof of human consent. Version-1 requests remain supported.
Use `--require-pass` separately to require a passing native outcome.
Incomplete directories are not valid request sources.

This is a **trusted local operator interface, not a sandbox**. The private
workspace copy, serial admission and process-group timeout bound the
normal lifecycle, not malicious code. No hard CPU, memory, disk, process
or network quotas are imposed; a locally executed project has the
operator's privileges and may access resources outside the copy. Review
the project, checkout, toolchain and environment before starting the
trusted session, and keep the relevant directories quiescent. Do not use
this capability for untrusted projects, shared or hosted services.
Such uses require independently enforced OS isolation and authentication.
Only the explicitly provisioned point catalog is reachable, not arbitrary
browser-supplied code or filesystem paths.

The original collection and query snapshot are **not** changed or
automatically refreshed. New validated request envelopes may be inspected
using the existing CLI and are eligible for a separately declared new
collection; the explicit integrated new-epoch workflow is described below.

## Explicit new collection epochs (D12b.3)

A retained request is not automatically part of the collection that was
open when it was made. A separately authorized extension admits one or
more explicitly selected, independently pinned version-2 request envelopes.
The operation does not execute the application or regenerate reference
benchmarks.

```bash
vigilia-collection extend collection --source-root "$work" \
    --index-sha256 "$index_pin" \
    --request fresh-half epoch-request "$approval_pin" "$proposal_pin" "$request_pin" \
    --output-directory extended-epoch
```

All source paths are relative to the same catalog source root. The five
arguments of each repeated `--request` are the new source ID, request
directory, approval pin, proposal pin and request manifest pin.
The full expanded catalog is independently reconciled; original source
records and catalog entries must reproduce the pinned parent index as
an exact canonical prefix. Duplicate source paths, aliases, envelope
identities, request identities and native run identities are refused;
the existing collection source and size limits apply. Version-1 requests
remain readable in original collections but are not new epoch admissions.
A complete retained request may record a mismatch, error, timeout or
not-run outcome; admission is not a quality gate.

The new exclusive output directory contains:

* `collection/collection-index.json`: the normal version-1 collection index,
  usable by all existing query, publication, detail and comparison operations.
* `query-snapshot/collection-query.sqlite3`: a newly reconciled metadata
  snapshot bound to the new index; queries remain preparation-time metadata.
* `collection-epoch-receipt.json`: canonical version-1 epoch receipt binding
  the parent index digest and source count, new index and snapshot digests,
  new source/point counts, and each admitted request's path, IDs, outcome,
  approval, proposal and manifest pins, and available native identities.
  The command prints the receipt with the additional `receipt_sha256`
  field. Retain this digest independently; it is not a signature.

```bash
vigilia-collection validate-epoch extended-epoch --source-root "$work" \
    --receipt-sha256 "$epoch_pin"
```

Validation rechecks the pinned canonical receipt against the independently
reconciled expanded index and its reconstructed parent prefix, and checks
the pinned query snapshot bytes and bound metadata. The parent directory
need not be present for that check. It does not claim that a parent pin
or receipt was signed or that host files cannot change concurrently.
As with other retained evidence tools, use quiescent source trees and
independently retained pins. The epoch directory is protected from nested
publication or evidence output. Repeated extensions can use a previous
epoch's collection index as their parent; never overwrite it.

The session option `--epoch-output-directory` requires trusted execution
provisioning with a separate request output directory within the catalog
source root. After the broker has validated at least one request, select
the desired retained requests on **Execution requests**. The browser
submits only exact retained request IDs; the service supplies paths and
pins from its own session state. A successful epoch is created at most
once per session, and the original explorer does not switch indexes.
A fresh, read-only explorer command with the new index and snapshot pins
is displayed. Its selected detail and comparative publications remain
evidence-based; they do not compute new verification verdicts.

The [retained collection demonstration](demos/retained-collection.md)
creates a fresh half-amplitude request and a six-observation epoch in
addition to the original five-observation collection. It packages the
new overview and four-run waveform comparison and documents independent
validation and manual browser interaction.

## Scaling parameter-space exploration

### Bounded retained-point explorer (D11a)

The portable overview still contains every retained point in its static HTML
and eagerly generates a native detail page for each independently verified
pass or mismatch. With `--interactive`, the following tools make that bounded
collection easier to explore:

* Search across the point rows (including evidence identities), filter by
  verification outcome and combine exact typed parameter facets. Each exact
  choice reports the number of matches with the other filters applied,
  excluding its own exact and range restrictions. Zero-count choices remain
  selectable to expose absent combinations.
* Use inclusive minimum and maximum filters for parameters with multiple
  compatible numeric values of the same type and unit. Bounds come from the
  retained values, not arbitrary new inputs. Numeric ordering uses exact
  decimal ranks assigned at publication time; exact choices still distinguish
  different recorded argument literals. No unit conversion is implied.
* Sort by retained order, point ID, outcome or effective parameter. Missing
  effective values stay last for parameter sorting. Navigate pages of
  5, 10 (default), 25, 50 or all matching points. Reset filters leaves the
  sort and page-size choices unchanged.
* Open **Explore outcome matrix** and select two different effective
  parameters for the axes. Axis choices are narrowed by their own exact and
  range filters. Other filters affect point visibility, not whether an
  accepted coordinate originally existed. Cells distinguish `No accepted
  point`, filtered-out points, and each individual recorded outcome, including
  not-run, error, timeout and interruption. Mixed outcomes at the same
  coordinate remain individually identifiable. Only verified points have
  links to their native processing detail pages. Points with missing accepted
  coordinates remain in the table rather than being assigned fabricated
  coordinates. If more than 256 cells would be displayed, narrow the axes
  or choose another projection.

The matrix is a categorical outcome projection, not a numerical heatmap,
surface fit or aggregate verification verdict. Pagination limits the
displayed rows, not the retained source or the size of the static document.
All controls work locally without a service, and disabling JavaScript
reveals the complete table in retained order with its existing links.

The execution plan still limits a sweep to at most 64 points; increasing
that bound alone does not solve navigation, execution cost or evidence
storage problems.

The product of axis cardinalities is the number of configurations in an
unconstrained Cartesian grid. For 20, 10, 15 and 5 values on four axes, that
is 15,000 points. A computationally expensive application may require a
bounded experimental design long before the browser reaches its limits.
Prefer explicit named sets or bounded grids today. Review independent
references for applicable configurations and keep each sweep's native reports
and its aggregate identity intact.

Further work should distinguish three axes of scalability:

* Planning: constrained combinations, reviewed sampling/experimental designs,
  incremental exploration, and bounded admission. A set of observed points
  is not evidence that the full parameter space was covered. Any sampling or
  selection policy must itself be recorded.
* Presentation: D11c supplies bounded waveform/spectrum and selected numerical-column overlays for explicitly aligned retained observations. Broader distribution views and semantic units/alignment remain follow-up work.
* Storage and rendering: D11d.1 supplies an independently pinned, indexed metadata snapshot; D11d.2 supplies selected-source-validated lazy single-point detail loading. D11d.3 connects both to a bounded loopback-only browser service, with explicit comparative selection. Do not copy all heavy media
  into the overview or merge independent assertions into one synthetic report.

Any future quantitative heatmap must distinguish verified passing points, verified mismatches,
execution errors, refused/not-run points and combinations never present in
the catalog. Multiple observations at one projected coordinate must either
remain individually inspectable or use an explicitly described aggregation;
do not silently choose the nearest value or interpolate a verification
verdict. A range filter restricts the observed points; it never creates
a new configuration or changes original totals. Comparative plots need
compatible domains, units and reference identities and must disclose any
resampling rather than imply equivalence.

Retain two complementary publication modes:

* Portable, offline HTML and archives for bounded experiments, documentation,
  reviews and evidence sharing, with a meaningful static fallback.
* Locally served indexed collections for larger experiments, with
  pagination and on-demand artifact retrieval. A collection relates sealed
  sweeps and requests; it does not change their original outcomes, run IDs
  or approval boundaries. The index must be independently reconcilable to the
  source evidence and cannot substitute for validating it.

A read-only index and larger-scale presentation are independent of
browser-triggered execution. New configurations require an explicit D12
authorization request, applicable independently prepared references, job and
resource limits, and fresh native verification evidence. Do not raise the
current sweep cap, add network capabilities to static HTML, or automatically
expand an approved catalog merely to support a more capable viewer.

The [demo target](demos/README.md) provides the small deterministic reference
example for these invariants. It teaches the difference between selecting
observed values, combining values that were never verified together, and
explicitly starting a separate approved execution. The demo also illustrates the bounded two-axis outcome matrix. D11b adds bounded
indexed collections with selective detail publication; D11c adds bounded explicit numerical overlays. Larger served collections and richer semantic alignment remain follow-up work.
