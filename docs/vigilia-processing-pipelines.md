# `vigilia` declarative derivation, comparison and rendering pipelines

Status: architectural design and implementation audit; development roadmap D0–D12 (including D7a–D7c).
The D0–D12 development cycle has been accepted and merged (master
`6474dc1`). The implementation contracts added during that cycle below and the
[processing reference](reference/vigilia-processing.md) describe available
capabilities. Earlier design proposals are retained for historical context, not
as independently supported schema. The original audit is based on the source tree corresponding to
`132f7b1` (branch `vigilia-semantic-rendering`), after semantic manual rendering
and console improvements. See [the existing conversion reference](../CONVERSIONS.md)
for currently available interfaces.

## 1. Purpose and scope

`vigilia` captures executable product knowledge: the expected behavior of an
application, system or component and the procedures for evaluating that behavior.
For many products, a direct comparison of console output or file contents is
sufficient. For others, the meaningful observable is obtained by processing the
application's output or artifacts before comparison. Processing may also be
useful after comparison, for example to visualize discrepancies or produce a
human-readable account of behavior.

A timeline is only one possible derived representation. A frequency spectrum,
statistical distribution, histogram, benchmark table, voltage trace, correlation
matrix, image or state-transition sequence has the same architectural status.
The engine should not privilege a particular physical domain, data format or
application. CPU scheduling is an important existing example, not the definition
of the generic processing infrastructure.

The intent is to generalize and mature existing capabilities, preserving the
current conversion contract wherever practical, rather than introduce a competing
subsystem. The product knowledge base, its reference artifacts, and the processing
programs or references to their versions can be shared and reviewed in Git.
Generated documents and observed artifacts are projections or evidence of that
knowledge, not independent authoritative definitions.

## 2. Operations on product knowledge

Loading and selection are common to inspection, rendering and verification.
Selection is not a fourth operation of the same kind. The three principal
operations are:

| Operation | Purpose |
| --- | --- |
| Inspection | Examine selected specifications, declarations and their structure. |
| Rendering | Generate a human-readable representation of selected specifications and, where requested, associated artifacts. |
| Runtime verification | Execute the tested application, acquire its outputs and evaluate them against the selected specifications. |

Derivation and comparison are infrastructure operations within this model, not
additional peer modes. A derivation can consume an existing reference or observed
artifact without executing the application again. Comparison of previously
recorded outputs is retrospective verification, and must not be described as a
new application run. Rendering an expected artifact is not proof of compliance.
The existing `derive` and `timelines-document` commands are useful explicit entry
points for processing already available data.

Ordinary specification inspection and manual rendering must not execute product
verification, external testers or actual-result comparison pipelines. The recent
inspection-boundary fixes enforce this distinction for external testers and
conversion verification. Explicit reference derivation and optional trusted
figure generation can execute processing programs, as distinct from executing
the product under test. Configuration files, executable specifications and
plugins are trusted inputs, not a sandbox.

## 3. Conceptual processing model

The simplest nontrivial pipeline is:

```text
Application output or artifact
            |
            v
  Optional derivation steps (A)
            |
            v
      Derived artifact <--- Expected/reference artifact
            |
        Comparison
            |-----------------> Verification outcome
            v
  Optional derivation steps (B)
            |
            v
      Further artifacts
```

A comparison may operate on raw data when no derivation is needed. Derivation
steps can include removing volatile fields, numerical rounding or quantization,
normalization, statistical aggregation, binning, filtering or mathematical
transformations. The comparison can be textual, numerical, statistical or use a
project-specific algorithm. Rounding is a transformation of values; tolerance
is a rule for accepting a difference. A comparator may internally round if that
is part of its explicitly declared policy, but this must not be conflated with
an independently preserved rounded artifact.

Both A and B may contain zero or more steps. Each may yield artifacts that are
useful to other applications, whether or not they are verification subjects.
Preservation and rendering are independent of whether an artifact is compared.
For example, the original trace, normalized data and a residual plot can all be
retained even though the comparison uses only one of those representations.

A comparison has two potentially different outputs: its verdict and any
artifacts it produces (a residual, diff, diagnostic table, etc.). A failed
comparison may still produce valid and particularly useful diagnostic artifacts.
Subsequent successful processing must never turn that failed comparison into a
successful verification. Conversely, an optional rendering failure need not
mean that the tested product is incorrect; its own failure must be visible.

### 3.1. Multiple pipelines and shared results

One application run can produce several artifacts, and a single artifact can be
consumed by several processing pipelines. A processing step may also combine
several artifacts. This naturally yields a directed acyclic graph (DAG), of which
a linear chain is a special case. This is a conceptual model, not a requirement
for a graph library, parallel scheduler or a new general-purpose workflow engine.
Deterministic sequential evaluation of explicit dependencies is sufficient at
first. There must be no implicit rerun of an application merely because several
comparisons consume its output.

For example, a sound-processing application may be evaluated in the time and
frequency domains:

```text
Observed audio artifact
          |
       Decode
          |
       Samples --------------------+
          |                        |
  Time normalization              FFT
          |                        |
   Time comparison           Spectral binning
   (reference samples)             |
          |                  Spectrum comparison
      Residual               (reference spectrum)
          |                        |
    Waveform plot            Spectral residual
                                   |
                              Spectrum plot
```

The expected side may be independently derived from committed reference samples,
from an analytical model or from an explicitly adopted benchmark. The expected
and observed inputs need not have identical raw formats or transformation
chains, provided the comparison contract defines compatible representations,
units and interpretation. Neither expected data nor benchmarks may be silently
replaced by observed data during verification.

### 3.2. Responsibilities and terminology

| Concept | Responsibility |
| --- | --- |
| Acquisition | Capture application output or retrieve a named artifact from its execution environment. |
| Artifact | A raw, generated, reference or derived entity with a stable logical identity and representation. |
| Derivation | Transform one or more artifacts into one or more other artifacts. |
| Comparison | Evaluate an explicitly defined relationship between expected and observed artifacts; produce a verdict and optionally artifacts. |
| Processing pipeline | A collection of derivations and comparisons with explicit data dependencies. |
| Preservation | Retain selected artifacts and their provenance for reuse, diagnosis or evidence. |
| Rendering | Derive or present human-readable representations, such as SVG, HTML or tables. |
| Publication | Assemble selected rendered representations into documents. |

Rendering an SVG can be implemented as an ordinary derivation; its distinguishing
feature is intended use, not a separate execution engine. A benchmark is a
reference artifact designated for comparison, not necessarily a timeline or a
performance measurement. `workflow` remains responsible for engineering process
knowledge, such as building and deploying applications and coordinating multiple
project publications. `vigilia`'s processing graph belongs to product knowledge:
it describes how observed behavior is represented and evaluated. Reuse shared
low-level mechanisms where appropriate, without making `vigilia` depend on `workflow`
for its verification semantics or duplicating a general-purpose scheduler.

## 4. Audit of the current implementation

### 4.1. Declarative chains and extension programs

Most of the building blocks already exist. The primary implementation is in
[`bin/vigilia`](../bin/vigilia); the historical numerical and signal comparators
are in [`perl/Neurospaces/Tester.pm`](../perl/Neurospaces/Tester.pm).

| Existing component | Responsibility and current boundary |
| --- | --- |
| `Heterarch::Test::Template` | Flat placeholder interpolation for literal argument vectors, defaults and escaped braces; no general expression language. |
| `_resolve_conversion_object()` | Resolves an inline `conversion.chain`, then a named declarative chain in `global_conversion_chains`, then a legacy Perl package. |
| `Heterarch::Test::Conversion::Declarative::chain()` | Lowers declared stages into the base runner's stage representation, checks names/programs/args and adjacent declared `consumes`/`produces` domains. |
| `Heterarch::Test::Conversion::run()` | Executes sequential external programs, one input and output path per stage, writes descriptors and copies benchmark stages. |
| `Heterarch::Test::Conversion::LinuxCpu` | Existing CPU-specific chain, optionally annotating ftrace, deriving a canonical CPU timeline and generating SVG. |
| `_conversion_fetch()` | Retrieves local or remote artifacts using local copy, SSH or a declared stdout/copy transport. |
| `ct_conversion_verify()` | Acquires observed input, runs a conversion chain, locates a benchmark and compares one derived subject. |
| `_conversion_subject_stage()` | Resolves one explicit subject or the sole benchmark-marked stage. |
| `_conversion_run_captured()` | Captures external comparator stdout/stderr and process wait status. |
| `_conversion_render_stage()` and `harness_command_timelines_document()` | Select one render stage per case and assemble expected/observed HTML views. |
| `Heterarch::Test::Output::Formatter::Figure` and subclasses | Existing additional figure-generation infrastructure, including `Simple` and Hodgkin-Huxley gate examples. |

The currently supported `conversion:` declaration can already contain external
programs in any language, named stages, literal argument arrays, input/output
domain labels, options, output extensions, benchmark and render markers,
explanatory metadata and tags. Stage domain labels check declared compatibility,
not the actual contents or schema of the output. Stage tags are descriptor
metadata, not a general stage-level selection engine. See
[CONVERSIONS.md](../CONVERSIONS.md) for the actual field definitions and examples.

The plugin contract is a strong foundation. Processing programs are located
beside `vigilia` or on `PATH`; they can be independently developed and tested.
`vigilia` need not embed an FFT, statistical package or plotting library. Generic
execution should nevertheless require explicit argument vectors, check process
status and verify declared outputs; legacy shell-based transport remains a
trusted compatibility interface.

### 4.2. Artifact acquisition and preservation

`actual.fetch` supports multiple transfers, with exactly one entry designated as
the input of the sequential chain. Other retrieved files can be used as siblings
or passed through options; they are not yet first-class named dependencies.
The default fetch convention is a trace and log pair. Custom domains should
supply explicit fetch declarations instead of inheriting that CPU convention.

The runner writes outputs under `derived-and-generated/<mirror>/<stage>/` with
`descriptor.yml` files. Descriptors carry descriptions, explanations,
documentation, tags and benchmark metadata. Benchmark stages are also copied
under `benchmarks/<mirror>/<stage>/`. Runtime observed artifacts are currently
placed beneath the reporting directory's `timeline-actual/` subtree, with their
own derived and benchmark copies. Those copies are not adoption of committed
references. The naming and copying policies should become explicit and generic.

This is already useful artifact preservation, but not a full provenance model:
artifacts lack independent stable identifiers, explicit producer/consumer edges,
content validation, complete process metadata and configurable retention. The
outer evidence sealing mechanism hashes regular files in the evidence directory;
this does not by itself establish which processing step produced a file or
whether a stale file was mistaken for a newly generated output.

### 4.3. Comparison mechanisms

Native assertions already support literal and exact output, regex and general
Expect arguments, literal alternatives, file content, shell-generated expected
output, object methods, external testers and exit status. The historical
`Heterarch::Test::CommandTest::Interactive::_prepare_run()` also processes a
`shell` clause before comparison. These mechanisms should remain available for
simple specifications; a pipeline must not be mandatory for a direct assertion.

`Neurospaces::Tester::Comparators::numerical()` implements the historical text
and numeric fallback. It extracts numbers and compares text after whitespace
removal. Numeric differences are accepted up to approximately 0.1% of the first
value. It also shifts leading entries to align unequal-length sequences. The
intended shift bound is suspect: counters initialized to five are incremented
while the rejection condition checks whether they are negative. Establish the
actual compatibility contract with targeted tests before changing this behavior.
New numerical comparison policies should not silently discard unmatched values.

A declarative conversion can supply a comparator program and argument templates
using `{expected}`, `{actual}` and `{tolerance_file}`. `vigilia` can pass a YAML
policy without interpreting its domain-specific keys. The legacy default is
`cpu_timeline_compare` with millisecond tolerance flags. This should remain a
CPU-specific compatibility default, not the implicit comparator for arbitrary
representations. D1 establishes a comparator exit-status contract: 0 means
match, 1 means a completed behavioral mismatch, and any other exit status,
launch failure or signal means a processing error. External comparator plugins
must distinguish these outcomes; programs that historically used other nonzero
codes for mismatches need to adapt. The CPU comparator reports malformed input
and invocation errors with exit 2.

### 4.4. Lifecycle, graph and rendering gaps

D1 moves `ct_conversion_verify()` from the command-definition traversal into
`ct_run_complete()`, after the direct output and optional exit-status checks
and before error reporting, recording, context release and completion counting.
A required derived comparison now contributes to the same assertion's outcome
and duration. A mismatch is a failed assertion, not a passed assertion followed
by a separate infrastructure event. Acquisition, conversion and comparator
execution failures are errors associated with the assertion. A direct assertion
failure prevents the conversion from running; continuing independent diagnostic
steps after a failed direct assertion remains outside D3; D3 allows continuation
after a derived comparison mismatch. Inspection,
rendering, excluded and disabled assertions do not initiate actual processing.

The original runner uses a single `current_input` variable and executes the
entire chain before comparing one subject. D3 retains this legacy contract and
adds ordered comparison checkpoints with optional produced artifacts and a
linear observed-only diagnostic tail. D4 adds an opt-in artifact graph with
explicit typed dependencies, multiple source bindings, multiple outputs and
a deterministic scheduler. The existing sequential runner remains supported.

The expected/observed HTML publisher already embeds several media types (SVG,
raster images, HTML and PDF), but chooses the first render-marked stage. D2
removed recursive filename fallback; D3 preserves the observed-only rendering
boundary. Multiple rendered outputs and explicit producer identities are still
needed.
`derive` and `timelines-document` walk conversion cases using their own traversal;
selection and effective tag semantics should be audited against ordinary native
selection before using them for publication. Reference derivation is explicit,
but the adoption of newly derived benchmark files needs a distinct reviewable
operation. Do not equate generation of references with approval of references.

### 4.5. CPU scheduling baseline and naming

The existing domain utilities are `ftrace_2_annotated`, `cpu_trace_2_timeline`,
`cpu_timeline_compare` and `cpu_timeline_2_figure`. The first preprocesses traces,
the second emits a canonical tabular representation, the third compares it with
tolerances, and the fourth produces a graphical view. See the
[CPU timeline format](cpu_trace_2_timeline.md).

The audited self-tests give the following baseline (executed directly against
the reconstructed tree; not a native end-to-end conversion test):

| Utility | Result |
| --- | --- |
| `ftrace_2_annotated --selftest` | Pass: header, ordering, annotation. |
| `cpu_trace_2_timeline --selftest` | D0 correction: gap-log, legacy release-event and scheduler period-event fixtures pass. |
| `cpu_timeline_compare --selftest` | Pass: identical, within and outside tolerance. |
| `cpu_timeline_2_figure --selftest` | Pass: Gantt and gap bar figures. |

The original failing ftrace fixture used `setup_new_rt_entity` events while the
parser recognized `arinc653_*` statistic events for period boundaries. D0 accepts
both explicit input dialects with the existing numeric field layout and tests
both using the same synthetic release and scheduling intervals. A release-only
trace still cannot establish recurring period boundaries: this change does not
invent them. Validation against real multi-period recordings remains necessary
when maturing the CPU adapter in D5.

Use domain-neutral terminology in generic interfaces, descriptors, internal
variables, diagnostics, output locations and format identifiers. The current
converter emits `# timeline v1`, not `# arinc653-timeline v1`. ARINC 653 remains
relevant when documenting the concrete source dialect, test application or
literal trace-event names. Do not rename external event tokens or break existing
input data merely to change terminology. Isolate dialect-specific parsing in the
appropriate adapter; introduce explicit format versions or compatibility aliases
where needed. Existing `linux-cpu-timeline`, `timeline-actual` and
`timelines-document` interfaces deserve migration/compatibility decisions, not
uncoordinated renaming. CPU timelines are still an appropriate domain name.

## 5. Target contracts and design decisions

The following contracts are proposed. They are acceptance criteria for the
subsequent implementation phases, not current public API guarantees.

### 5.1. Artifacts and dependencies

Use stable logical names scoped to a specification/run, distinct from physical
paths and content hashes. Every declared output has a unique producer, and a
consumer refers to a named output or an explicit source. A source may be captured
stdout, a file in a harness, a local reference or an explicitly supplied artifact.
Validate the graph before executing any of its programs: missing references,
cycles, duplicate producers, incompatible declared representations, unsafe
paths, malformed arguments and ambiguous outputs must be rejected. Paths must
not escape their allocated workspace. Use fresh per-run/stage locations; reject
missing declared output even on successful process exit. Empty artifacts are
valid where the comparison contract permits them. Preserve deterministic order
for independent nodes initially; parallelism is not a requirement.

### 5.2. Comparison and continuation

A comparison consumes declared actual and reference artifacts, a comparison
policy and optionally additional input data. It yields an unambiguous verdict,
and can publish one or more diagnostic artifacts. Define status conventions at
the external program boundary; do not assume all existing comparators already
implement a new exit-code protocol. Explicitly classify a mismatch as an
assertion failure and a failed acquisition, missing required output or execution
failure as an error. Reconcile outcomes with native `passed`, `failed`, `error`
and skipped/not-run semantics without inflating the selected assertion count.

| Prior outcome | Proposed continuation behavior |
| --- | --- |
| Derivation succeeded | Run dependent operations when inputs are available. |
| Derivation failed | Block consumers of missing outputs; retain valid diagnostics. |
| Comparison passed | Continue declared subsequent operations. |
| Comparison mismatch | Preserve failure; permit declared diagnostic/rendering steps consuming available artifacts. |
| Comparator failed to execute | Preserve error; run only operations whose dependencies and policy allow it. |
| Independent branch | May continue subject to explicit policy, without hiding earlier failures. |

Specify whether an output is required for verification or optional for
presentation. Optional presentation failure must be reported separately; a
required processing failure must not be masked. Preserve mismatch versus error
and partial outcomes, including cancellation. Do not finalize a passed native
assertion before its required comparison results are known.

### 5.3. Numerical semantics

Make comparison policy explicit, including absolute/relative tolerances,
reference scale, rounding rules, units, ordering/alignment, missing data,
non-finite values, empty inputs and shape/length differences. For statistical
comparison specify the statistic, bin edges or sampling assumptions and the
acceptance criterion. Numerical rounding and transformations can be independently
materialized or embedded in a documented comparator policy. Preserve the raw
artifact where useful for review. Avoid changing legacy comparison defaults
until compatibility tests and migration guidance exist.

### 5.4. Evidence and publication

Associate preserved outputs with source and producer identifiers, specification
context and revision, command and parameters, program identity, timing, outcome
and hashes. Record acquisition, derivation and comparison failures even when
no output is produced. Required artifacts and outcomes must be recorded before
native evidence is finalized; integrate with the existing result journal,
JUnit, requirements traceability and independent sealing/verification. Maintain
schema compatibility or introduce explicitly versioned records. A content hash
supports integrity, not truth of a numerical transformation or authenticity
without additional trust evidence. Define retention policies for large inputs and
intermediates; retain the identity and disposition of deliberately omitted data.

Rendering can produce expected-behavior documents from references or observed
behavior documents from a particular run. Render multiple artifacts, including
residuals and tables, with explicit identities and media types; avoid ambiguous
filename searching. Use the same specification and tag selection for different
publication audiences. Keep observed artifacts distinct from normative product
knowledge. Publication is not access control; review untrusted/active content,
SVG/HTML, credentials, personal data and confidential artifacts before publishing.
See [specification manuals](vigilia-specification-manuals.md) and
[evidence integrity](vigilia-evidence-integrity.md).

### 5.5. Illustrative target declaration (not implemented syntax)

The example below describes desired capabilities, not a schema to adopt as-is.
Evaluate extending `conversion:` and lowering legacy chains to the common model
before introducing any new top-level key. Explicit named inputs and outputs,
comparisons at arbitrary dependency positions and diagnostic continuation are
the essential properties; final field names are deliberately undecided.

```yaml
# Design sketch only; not a runnable Vigilia specification.
processing:
  inputs:
    waveform: { application_output_file: generated/audio.wav }
    reference_samples: { reference_file: references/samples.csv }
    reference_spectrum: { reference_file: references/spectrum.csv }
  steps:
    - name: decode
      program: audio_decode
      inputs: [waveform]
      outputs: [samples]
    - name: time-domain-comparison
      compare:
        actual: samples
        expected: reference_samples
        tolerance: { absolute: 0.001 }
      outputs: [time_residual]
    - name: frequency-transform
      program: audio_fft
      inputs: [samples]
      outputs: [spectrum]
    - name: frequency-domain-comparison
      compare:
        actual: spectrum
        expected: reference_spectrum
        tolerance: { relative: 0.01 }
      outputs: [spectral_residual]
    - name: residual-figure
      program: spectrum_2_figure
      inputs: [spectral_residual]
      outputs: [residual.svg]
      render: { media_type: image/svg+xml }
      # Continuation after a mismatch must be explicit in the final contract.
```

### 5.6. D1 compatibility and artifact freshness

The existing `conversion` declaration, single subject, benchmark paths and
publisher-compatible `timeline-actual` layout are retained. The observed
processing workspace must not exist before a required comparison: use a fresh
reporting directory for each run. This deliberately refuses to overwrite an
older observed workspace, including a partial interrupted one. Each fetched
artifact and stage output must be a regular file; a converter that returns zero
without producing its declared output is an assertion error. Runtime stages
refuse existing outputs. Reference regeneration retains the existing overwrite
behavior; comprehensive artifact provenance, atomic stage publication and retention
remain D6 work. The tested application is still responsible for generating its declared
source artifact in the appropriate execution context. A fresh derived workspace
alone cannot establish that an external source artifact belongs to the current
application invocation.

### 5.7. D2 implementation: domain-neutral artifact contract

The existing sequential chain and external converter interface remain the public
interface. `Neurospaces::Tester::Processing` now owns shared case identities,
validated paths, stage artifact paths and index publication. `conversion.id`
provides an optional explicit case identifier without requiring a description or
name change; legacy case mirrors continue to work. Ambiguous case identities
in the loaded library are rejected instead of crediting a comparison against
another case's benchmark. New stage outputs are identified by their case and
stage ID, and the reference-source stem is used consistently for reference and
observed outputs, even when the acquired source filename or intermediate file
extension differs.

A versioned artifact index identifies each completed stage, its predecessor,
producing program, representation domain and derived/benchmark paths. It is
published after successful chain completion. It is not a stage execution journal,
content-addressed identity, comparison verdict or integrity seal. Complete
acquisition/processing provenance, retention and independent validation are
D6 objectives. Reference regeneration still permits overwriting existing
outputs, so an index alone does not establish freshness. Runtime processing
retains D1's fresh-workspace refusal behavior.

Generic comparisons and acquisition now require explicit `compare.program`,
`compare.args` and `actual.fetch`. Legacy CPU transport and comparison defaults
remain available for the historical CPU type/subject; the default trace/log
fetch and numerical tolerance flag mapping are isolated in the CPU class.
No CPU-specific input naming is required for a new domain. All fetch destinations
are validated before transport. The publisher uses only known case-specific
paths and refuses ambiguous matches; there is no recursive search for similarly
named artifacts from other cases. The legacy `timelines-document` command and
`timeline-actual` layout remain compatibility interfaces pending D7.

The D2 regression fixtures cover differing observed filenames, compound
extensions, explicit case identities, sanitized-name collisions, unsafe and
overlapping fetch destinations, generic contract refusal, publication lookup
and legacy CPU chain execution. D3 introduces comparison points and their
outcomes inside the chain; D4 extends the current predecessor relation to
general named dependencies and multiple inputs and outputs. No graph syntax,
new scheduling policy or new numerical algorithm was introduced in D2.

See [the current conversion reference](../CONVERSIONS.md#case-and-artifact-identity).

### 5.8. D3 implementation: ordered comparison checkpoints and domain inspection

D3 extends the existing sequential contract rather than replacing it with a
second pipeline language. The new `conversion.comparisons` list names
comparison checkpoints, each associated with a reference benchmark stage.
The singular `compare` contract retains its end-of-chain semantics; the two
forms cannot be combined. Resolution validates comparison names, subjects,
programs, argument vectors, policies and any output domain before processing.
Reference benchmarks are checked before acquisition. Checkpoints run in stage
order (declaration order at the same stage). Reference derivation executes no
comparators.

A comparator may produce one named artifact through `{output}`. Successful
match or mismatch must provide this declared output. Its identity is the
comparison name and its domain is explicit. Subsequent ordinary derivations
continue from the previous derivation, or a trailing `observed_only` sequence
can consume a comparison output as its first input. Such a tail is excluded
from expected derivation, and cannot produce reference benchmarks. This permits
post-comparison diagnostic generation without implementing unrestricted graph
dependencies in the sequential form. D4 implements general branching and
multi-input/output stages using the opt-in graph form.

`on_mismatch: stop` is the conservative default; `continue` explicitly permits
later derivations, comparisons and diagnostics. Errors stop the sequential
pipeline. A later successful comparison never erases a failure. A later
execution error determines the aggregate assertion's `error` outcome, but the
prior failed comparison is retained. The native assertion is still recorded
exactly once under the D1 lifecycle. The original acquisition and reference
freshness limitations remain; D4 adds independent branch continuation for graphs.

The per-case `comparison-results.json` records individual checkpoint outcomes
and diagnostics, including not-run checkpoints, and a final aggregate status.
It is updated after each checkpoint so that a later converter failure does not
erase an earlier verdict. The artifact index contains completed outputs and
records controlled checkpoint stops. A converter failure may leave partial
artifacts without a finalized artifact index. These are additional structured
records, not an independently validated provenance or integrity claim; D6 will
complete that boundary. The historical publisher remains single-renderable
until D7, so an observed-only figure has no expected counterpart.

`--show-domains` uses the ordinary non-executing assertion traversal and
resolves inline, reusable and built-in chains. It lists unique input and output
representation domains, including comparison-produced domains, in sorted
order, using the native selection rules. This promotes deliberate domain
vocabularies across the Git-shareable specification library without conflating
representation domains with classification tags. It generates an inspection
report, not a verification journal. Selection and rendering do not run the
application or processing programs.

The D3 fixture exercises two comparisons with a shared linear chain and an
observed-only SVG diagnostic, matches, mismatch continuation and stop, a later
match after failure, a later converter/comparator error, missing comparison
output, invalid declarations and domain inspection. It also retains the legacy
CPU and single-comparison fixtures. See the [ordered checkpoint
reference](../CONVERSIONS.md#ordered-comparison-checkpoints-d3) for the actual
syntax and [domain inspection](../CONVERSIONS.md#inspect-processing-domains).

### 5.9. D4 implementation: explicit artifact graphs

The optional `conversion.graph` form declares nodes with named input ports
and output artifacts. The graph planner lives in `Neurospaces::Tester::Processing`;
the graph conversion adapter reuses the established comparator callback, artifact
paths and native assertion lifecycle. Existing `chain`, registered chains and
built-in CPU conversions remain compatible. The graph is opt-in rather than an
implicit reinterpretation of sequential chains. See the [D4 reference and
runnable example](../CONVERSIONS.md#named-artifact-graphs-d4).

Source and output IDs share a representation namespace; node names identify
execution units. Each input names its upstream artifact and domain. The primary
reference has ID `source`; additional named references bind to declared runtime
fetch destinations. The planner validates identities, shapes, domains, templates,
reference/observed boundaries and acyclicity before invoking any processing
programs. A stable topological order runs the first ready node in declaration
order. Outputs from a successful node are available to multiple consumers;
all declared outputs are validated before exposing any of them to the graph.
Checkpoints operate on benchmark output identities, not execution-unit names.
Reference-only derivation skips observed-only nodes and comparators.

A failed node or comparator can stop processing (default) or, with the explicit
`on_error: continue-independent` graph policy, allow independent work to finish.
Missing required outputs block consumers; a completed behavioral mismatch
retains its declared residual and follows `on_mismatch`. The native assertion
remains a single outcome with error precedence and all earlier mismatches
retained. A comparator is still a D3 checkpoint with one optional residual;
D4 does not add arbitrary multi-output comparators or parallel execution.
The common acquisition phase remains fail-fast, and a direct assertion failure
still prevents processing. Explicit dependency semantics concern artifacts,
not untracked side effects of trusted external applications.

The graph inventory records source bindings, node dependencies and statuses,
and artifact inputs and producer identities. It is updated incrementally;
partial outputs of a failed node are not credited as available. This is not a
transactional reference-adoption mechanism, a hash-based provenance record or a
sandbox. All output and reference paths should be treated as trusted workspace
paths. D6 will address integrity, reproducibility and retention. The old HTML
publisher continues to select only one renderable output until D7.

The checked-in standalone sample graph exercises a split producing two
artifacts, a join consuming both and an additional source, checkpoints and
an observed-only residual summary. Its specification can be inspected with
`--show-domains` without generating or executing the application. The native
processing regression additionally covers out-of-order declarations, cycles,
unknown and incompatible inputs, duplicate artifacts, missing source bindings,
invalid template references, failure propagation and successful independent
branches. This extends the D0–D3 compatibility fixtures rather than replacing
them. D5 introduces a signal/statistical example; D8 will develop the tutorials.

### 5.10. D5: representative domain-neutral utilities

The standalone `vigilia-process` application uses the existing graph and
comparator contracts without changing `bin/vigilia`. See the
[utility reference](vigilia-processing-utilities.md) for precise file formats,
finite-value requirements, rounding, statistical binning, one-sided FFT
normalization, tolerances, comparison JSON, residual extraction and SVG
rendering. Numeric comparisons use explicitly aligned rows and columns and
symmetric absolute/relative tolerances; shape mismatch is a failed verdict,
invalid numeric input is an error. Reference and observed derivations remain
separate. The checked-in signal example combines time, frequency and statistical
branches, exact histogram comparison and diagnostic rendering after comparison.
Independent algorithm oracles and native pass/mismatch/recovery tests are part
of the existing processing module. The legacy numerical fallback is
characterized, not silently changed; its unbounded leading-record alignment
requires a compatibility migration before altering defaults. The CPU comparator
now rejects malformed/non-finite values and invalid tolerance parameters.
Real multi-period CPU recordings, large-scale streaming, and richer scientific
algorithms remain outside this increment. D6 adds processing provenance and
conservative retention; D7 will generalize publication of multiple figures.

### 5.11. D6: processing provenance and retained artifact integrity

Each processing case now has a versioned `processing-provenance.json` record
with operation identities, literal expanded argv, executable fingerprints,
input/output SHA-256 and sizes, monotonic durations and independent outcomes.
Observed records carry native run and assertion identities and are linked from
`results.jsonl`; the run metadata supplies the revision/executor context.
Reference records are separate and do not claim a runtime verification result.
External reference/input files are snapshotted by content digest by default;
`conversion.provenance.external_inputs: digest-only` is an explicit storage
trade-off. `conversion.provenance.inputs` names additional supporting files
such as interpreter scripts and calibration data. Acquired and derived files
are retained in place; partial outputs are not credited as completed artifacts.

The independent `vigilia-validate-processing` companion checks retained
bytes, native assertion links, operation outcomes and the artifact/checkpoint
indexes. `vigilia-evidence seal` and `verify` invoke it before accepting a
native report. A valid mismatch or execution error is valid evidence, not
verification success. Interrupted/incomplete cases remain diagnostic records
and are refused as finalized processing evidence. The optional
`--require-snapshots` policy refuses digest-only external input records.
Historical reports without processing links/records remain compatible.

See the [implemented processing provenance contract](../CONVERSIONS.md#processing-provenance-and-retention-d6).
This increment does not establish hermetic reproducibility, remote origin
attestation, application-artifact freshness, selective intermediate pruning,
or transactional reference adoption. Explicit declared inputs are checked,
not discovered from arbitrary plugins. Snapshot omission is recorded, not
silently inferred. Preserve a new reference output base for immutable
reference generations. Review retained argv, input files and diagnostics for
confidentiality before publication or distribution.

### 5.12. D7: publication of existing processing evidence

`vigilia-publish-processing` is a standalone, standard-library HTML publisher.
It consumes D6 processing records and their linked artifact inventories rather
than traversing application execution or rerunning the conversion chain. It
validates native report and reference provenance, checks a present evidence
manifest, and rechecks the bytes read for previews. A valid failed or errored
assertion can be published without changing its verification credit.

All recorded artifact identities are presented per case, with multiple
reference/observed images, escaped tabular and textual previews, comparison
verdicts, diagnostic outputs and operation/graph dependency tables. Comparison
inputs use the exact retained expected and observed bytes (or an explicit
retention omission). A separately derived reference is identified as such and
its benchmark digest is compared to the consumed benchmark, never substituted.
Uncredited or missing outputs are not inferred from filenames.

The native `--show-domains` inspection additionally writes a selection manifest
with the case identities and domains selected by the native filters. The new
publisher accepts that manifest or explicit case identities; specification
manuals remain non-executing and can use the same selectors. The publisher
produces a separate, self-contained HTML document. It does not merge manuals,
render arbitrary active HTML/PDF, authenticate a signature, implement hosting,
or prune the evidence. The legacy `timelines-document` command retains its
reference-regenerating, single-renderable behavior rather than becoming an
incompatible alias. See [the publication reference](vigilia-processing-publication.md)
for commands, preview bounds, integrity and confidentiality boundaries.

### 5.13. D9a: typed processing parameters

The first increment of D9 introduces a case-scoped, typed parameter contract
for inline chains and artifact graphs. It deliberately starts with processing
arguments, not execution of a new application configuration. The default is
the effective value; no command-line or browser override is accepted yet.

```yaml
conversion:
  # existing id/input/graph or chain/actual/comparisons fields
  parameters:
    processing:
      sample-rate:
        type: number
        default: 8
        minimum: 1
        unit: Hz
        description: Sample rate assumed by the spectrum calculation
      histogram-bins:
        type: integer
        default: 4
        minimum: 1
        maximum: 64
  graph:
    - name: spectrum
      program: vigilia-process
      inputs:
        data: {artifact: source, consumes: numeric-samples}
      outputs:
        spectrum: {produces: amplitude-spectrum, extension: csv, benchmark: true}
      args: [spectrum, --input, '{input.data}', --output, '{output.spectrum}',
             --column, sample, --sample-rate, {parameter: processing.sample-rate}]
    # Another node binds processing.histogram-bins to its --bins argument.
```

This is an excerpt, not a complete graph. See the [signal example](../examples/signal-processing/vigilia/specifications/signal.module.yml)
for the complete executable declaration.

| Type | Default / constraints | Argument representation |
| --- | --- | --- |
| `integer` | Integral numeric scalar, safe integer range ±(2^53−1); optional inclusive `minimum` and `maximum` | Decimal integer |
| `number` | Finite numeric scalar, native numeric precision; optional inclusive bounds | Finite JSON number syntax |
| `boolean` | `true` or `false` (0/1 also accepted for Perl YAML compatibility) | Literal `true` or `false` |
| `string` | Scalar text; no control characters | Literal text, including an empty string |
| `enum` | Scalar text from a nonempty, deduplicated `choices` list | Literal selected choice |

Each parameter requires a `type` and `default`. Optional `unit` and
`description` are descriptive, not unit conversions. Names start with an
ASCII letter and then contain letters, digits, underscores or hyphens.
Numeric bounds apply only to numeric types; choices only to enums. Unknown
fields, namespaces, parameter names, unused declarations, unsupported types
and invalid defaults are rejected. Numeric overflow and underflow to zero
are rejected. Values are interpreted according to their declared type after
YAML scalar loading; quote text that must preserve its lexical spelling.
Do not declare credentials or other secrets as parameter values.

A mapping `{parameter: processing.NAME}` is permitted in an inline graph or
chain stage's `args` list, or in an explicit `comparisons[].args` list. It
binds exactly one argv entry. A parameter may be bound more than once. Existing
scalar argument templates continue to work; a bound value containing curly
braces is literal, never a new template. No shell is introduced and the
original specification is not mutated. A parameter cannot select an executable,
artifact identity, engine-managed acquisition path or template expression.
The chosen trusted program still interprets its own argument values. Legacy `compare.args`
does not support parameter bindings: use explicit comparison checkpoints.
Named reusable chains and builtin conversion packages retain their untyped
contracts in this increment. Validation happens before processing acquisition,
not before startup of the tested application; the ordinary runtime command and
direct assertion lifecycle are unchanged.

Inspect selected declarations without starting the tested application or
processing utilities:

```bash
vigilia --tag-query example --show-parameters --reporting-directory parameter-inspection
python3 -m json.tool parameter-inspection/processing-parameters.json
```

The version-1 JSON inventory contains case identities in `cases`, command identities in
`commands` (D9b), typed effective values,
optional metadata/constraints and argument binding positions, using full argv
indices (index 0 is the program). It is inspection output, not runtime
evidence. Cases without parameters are omitted; an empty selection emits an
empty list; invalid selected declarations invalidate a previous inventory.
Use a separate reporting directory. This option follows ordinary module/tag
selection, and is mutually exclusive with `--show-domains` and other output
formats. Configuration and specification sources must be trusted.

Parameterized reference and observed processing provenance retain the same
declaration-derived values and planned binding positions. The independent
validator checks types, constraints, binding uniqueness and consistency with
the executed steps' exact argv. A planned binding does not establish that its
operation ran: reference processing omits comparison and observed-only
steps, and an error or mismatch may leave downstream steps unexecuted.
Older provenance records remain readable. The publisher displays values
and recorded/not-run bindings separately for reference and observed records.
If their parameter records differ or one is absent, it warns without changing
the native verdict or substituting a separately derived artifact for the
exact consumed benchmark.

**Boundary:** this does not establish that a parameter set is applicable to
a committed benchmark. If a default changes, review its effect on the
reference and comparison policy before adopting a newly derived benchmark.
There is not yet a runtime override, parameter-indexed reference identity,
or sweep. In particular `processing.sample-rate` controls the spectrum
calculation; it does not change the application's sampling rate. D9c addresses
presentation parameters without changing verification credit.
D10 introduces parameter-indexed reference and run identities before exposing
arbitrary new parameter sets to execution. D11–D12 will implement retained
configuration selection and authorized interactive runs respectively.

### 5.14. D9b: typed application parameters

Application parameters belong to a **command definition**, outside its individual
assertions and distinct from `conversion.parameters.processing`. For example:

```yaml
command: python3
arguments: [produce.py, --amplitude, {parameter: application.amplitude}]
parameters:
  application:
    amplitude:
      type: number
      default: 1
      minimum: 0
      maximum: 10
      description: Peak amplitude of the generated signal
command_tests:
  - description: Application completes successfully
    exit_code: 0
```

The types, constraints and metadata follow D9a. Exactly one argv entry is
replaced per binding, with no interpolation or shell joining. Repeated
bindings and empty string arguments are retained. The executable itself is a
single literal token (a bare executable name or a simple path). Use
`arguments` for all arguments; existing unparameterized command strings keep
their existing behavior. The application still interprets its own argv:
parameter typing is not a sandbox and does not establish that the application
honored a value. Do not retain secrets in parameter declarations; the actual
argv and effective values are evidence and may be published.

D9b supports direct local Expect execution of trusted specifications only.
Class/code commands, command users, command recycling on parameterized
commands, active harnesses (including Docker) and trace wrappers are not
supported for typed application arguments. Those paths need their own
argv-preserving transport contract. A subsequent unparameterized command
cannot recycle a parameterized process. Selected invalid declarations or
failed startup produce assertion errors, without running direct assertions
or acquiring processing artifacts for that command. Existing harness
preparation precedes this command-start check; this is not a validation
barrier for unrelated preparation clauses.

`--show-parameters` now emits both the existing `cases` inventory and
`commands`, a list of selected command identities, planned argv and typed
application values, even for commands containing no conversion. Inspection
does not start the application. It describes declarations, not the
availability of a runtime transport. Invalid selected declarations invalidate
the inventory; excluded commands are not inspected.

Each executed assertion of a successfully started parameterized command
retains an `application_execution` record in `results.jsonl`, with the exact
argv, parameter values and binding positions, transport `local-expect` and
status `spawned`. The latter records Expect's successful spawn, not successful
application termination. Observed processing provenance copies the assertion's
record, which the processing validator cross-checks against the journal.
The run metadata validator checks the record even for assertions without
processing. Reference derivation does not start the application and never
claims this execution record. The processing publication displays observed
application arguments and typed values separately from processing parameters.

This increment deliberately retains fixed defaults. A changed application
parameter can invalidate a committed reference, even if the processing
parameters are identical. Reference applicability, independent parameter-set
identities, overrides and sweeps belong to D10; presentation parameters and
selection controls must not modify evidence or create verification credit.

### 5.15. D9c: typed presentation parameters

Presentation parameters configure browser-local exploration of retained
previews. They do not enter command definitions, derivations, comparisons,
native assertion results or reference identity. Their declarations belong to a
separate, versioned JSON publication profile rather than to executable product
knowledge. `--show-parameters` continues to inspect only application and
processing declarations in specifications.

`vigilia-publish-processing --interactive --presentation FILE` and the
equivalent documentation publication workflows accept a profile that selects
exact case/artifact or case/comparison pairs. The publisher defines a bounded
typed vocabulary for table filtering and sorting, numerical curve selection
and row range, panel opening, and shared playback settings. No profile can
supply a script, executable, argument template, URL or new data source.
The publisher refuses unknown or duplicate selectors, invalid values and
defaults incompatible with available previews. Without a profile the previous
interactive and static defaults remain unchanged.

The profile is preserved in the publication inventory, not appended to evidence.
The page displays declared defaults and changes only the initial browser state;
reset restores configured defaults. These defaults may be revised and
republished without a new verification run. Browser changes are transient,
and a shared media seek still requires an explicit action and valid durations.
The exact consumed benchmark, derived reference and observed artifact views
remain distinct. See the [D9c profile contract](vigilia-processing-publication.md#typed-presentation-parameters-d9c)
for the schema, constraints and examples.

D10 will introduce independent parameter-set identities and bounded execution
of new application/processing configurations. Neither presentation defaults nor
interactive controls can establish that a different configuration was verified.

### 5.16. D10a: parameter-indexed reference identity

Opt in per assertion with `conversion.reference_identity: parameter-set`.
This requires an inline chain or graph, explicit comparison checkpoints, at
least one typed application or processing parameter, and snapshot provenance.
Legacy specifications retain their historical reference and observed paths.
No runtime override or sweep is introduced yet: the effective values still
come from the declarations. Presentation parameters are excluded.

The case identity remains the existing module/conversion identity. A second,
independent identity is a SHA-256 digest of the literal typed arguments:
start with the ASCII bytes `vigilia-parameter-set-v1\n` (newline), then, sorted
by namespace and name, append the namespace, name, declared type and canonical
argument for each effective parameter. Each field is UTF-8 encoded and framed
as its ASCII byte length, colon, then the bytes themselves. This avoids
ambiguity from delimiters, locale, Unicode, JSON numeric serialization and
mapping order. The hash identifies the declared effective configuration, not
a revision, an application's compliance with its arguments, a complete
experiment definition or a mathematical proof of reference applicability.
Constraints, descriptive metadata, literal non-parameter arguments and
binding locations do not enter the digest. The reference applicability
record additionally requires equality of the complete recorded parameter
declarations/bindings and planned application argv with the observed plan.

`vigilia --show-parameters` includes `parameter_set_id` for selected indexed
cases, including an application-only case (whose processing map is empty).
Inspection does not start commands. For an explicit derive output base
`BASE`, the indexed reference is derived beneath:

```text
BASE/parameter-sets/<parameter_set_id>/
    benchmarks/<case>/<artifact>/<file>
    derived-and-generated/<case>/processing-provenance.json
    derived-and-generated/<case>/...
```

Derive into the parent of the specifications directory (normally `vigilia`)
to make this reference available for native verification, or into a fresh
candidate base for independent review. An existing indexed case (including
a partial derivation) is refused, rather than overwritten; derive again
into a new base when reviewing a new revision or recovering a failed derive.
The reference raw input is still independently supplied by the specification
author, not generated from the observed application output. The reference
journal includes the declared application plan, not an application execution
record. Validate the reference with the ordinary processing validator using
`BASE/parameter-sets/<parameter_set_id>` as its base and review its inputs,
benchmark values and revision before adopting the reference. Retain the
reference journal with the benchmark bytes; full validation of the reference
also needs the derived artifacts and snapshots.

Native verification looks **only** in the matching parameter-set root for
the assertion's case, never in the legacy benchmark directory or in another
configuration. It requires a completed reference record with the matching
identity, case, declarations and planned application argv (when typed). Each
required benchmark must match its recorded reference output fingerprint,
before acquisition and again against the captured comparator input before
launch. A missing, incomplete, incompatible or changed reference is an
execution error, not a comparison mismatch or pass. This happens in the
processing lifecycle after the application has started and direct assertions
have succeeded; it is not an application execution permission barrier.
The reference journal is retained as a declared input named
`parameter-reference` (reserved for indexed cases); digest-only policies
are refused. The existing assertion identity, native outcome and report
directory are unchanged. Use a fresh report directory for each run.

The observed processing validator independently recomputes the identity and
checks the retained reference declaration and the exact fingerprints of
benchmarks consumed by successful or mismatched comparisons, without
opening the original reference tree. The retained journal is a link to
reference applicability, **not** a substitute for validating the complete
reference tree before adoption or for independently trusted evidence. Neither
a digest nor a directory name authenticates a reference. A trusted curator
must still review the reference acquisition, static graph/comparator policy,
application version and undeclared/environmental inputs. There is no
transactional adoption, automatic generation of a new trusted reference or
automatic selection across different parameter-set roots in this increment.

Use `vigilia-publish-processing --reference-base BASE/parameter-sets/ID`
to supply a specific separately retained reference. The publisher discloses
reference and observed identities and the reference's declared application
plan. If identities differ, it warns without substituting the separate
reference for the captured benchmark or changing the native outcome. The
legacy timeline-documentation command does not support indexed references.
See the optional [signal parameter-set exercise](tutorials/signal-processing-verification.md#optional-compare-two-parameter-configurations-d10a).
D10b will add authorized invocation-time overrides; D10c will bound and record
multiple such runs. No browser execution or arbitrary parameter sweep is
available in D10a.

### 5.17. D10b: explicit invocation-time parameter overrides

The repeatable global option `--parameter namespace.NAME=VALUE` applies
to a run-local copy of the selected declaration. It does not edit the
specification, the committed reference, or earlier reports. Use
`application.NAME` or `processing.NAME`; presentation settings remain a
separate publication profile. Split at the first equals sign. Values are
literal UTF-8 argument data, not YAML, JSON, shell expressions, paths to
specifications or template expressions. Quote shell arguments as usual;
`--parameter 'application.label=a=b'` retains the second equals sign,
and `--parameter application.label=` supplies an empty string. Numeric
values use the existing finite numeric syntax and constraints, boolean
values use true/false (also 0/1), and enum values must be declared choices.
The original default must itself be valid. Unknown, duplicate or unbound
parameters and unsupported targets are refused.

D10b intentionally requires exactly one explicit `--module`, containing
one enabled direct local command and one enabled assertion with an explicit
`conversion.id`, `reference_identity: parameter-set` and actual acquisition.
It supports both application and processing overrides, including cases with
only one typed namespace. It rejects class commands, recycling, command
users, harnessing, preparation/reparation, tracing, extra tag/context/regex
selection, module merges, custom output formats and specification dumps.
The exact module path is relative to the configured specification directory.
Do not place secrets in arguments. Specifications and project configuration
remain trusted executable engineering knowledge; this is not a sandbox.

Each override invocation requires a new explicit `--reporting-directory`
whose parent already exists. The directory is reserved atomically and the
normal run-tests cleanup is bypassed. Subsequent invocations cannot erase
or reuse this report; choose a fresh name even after a refused invocation.

For example, after opting the signal example into indexed references:

```bash
vigilia --module signal.module.yml \
    --parameter application.amplitude=0.5 \
    --parameter processing.histogram-bins=8 \
    --reporting-directory inspect-half --show-parameters
```

This inspection resolves the effective values and parameter-set identity
without a tested application or processing execution. It does not require a
matching reference. First independently prepare the raw half-amplitude
reference; then derive into a candidate output base or, for the disposable
example, into its `vigilia` tree:

```bash
vigilia --module signal.module.yml \
    --parameter application.amplitude=0.5 \
    --parameter processing.histogram-bins=8 \
    --reporting-directory derive-half derive --output-directory vigilia
```

The global options must precede `derive`. Override derivation accepts an
explicit output directory and specification mode only (not the explicit
single-conversion mode). Review the independently derived reference and
validate the full indexed reference tree before using it. Derivation still
does not run the application to generate its benchmark.

```bash
vigilia --module signal.module.yml \
    --parameter application.amplitude=0.5 \
    --parameter processing.histogram-bins=8 \
    --reporting-directory report-half --output-xml-junit
```

Unlike D10a's default-value verification, an override runtime invocation
checks applicability **before** entering the test execution context. It
requires the matching completed reference journal, identical recorded
effective declarations/planned application arguments and matching benchmark
fingerprints. These checks are repeated at the native processing boundary;
a changed reference or wrong comparator input cannot earn verification
credit. A preflight refusal is a nonzero invocation/infrastructure outcome,
not a fabricated failed assertion. Trusted configuration loading and its
environment initialization retain their existing semantics and can have
side effects before this boundary. It is not a general authorization layer.

The accepted canonical override arguments, case and parameter-set ID are
written in `parameter_overrides` in the native `run.json`. The selection
scope is explicitly filtered (module and parameter_overrides), preventing
a changed-configuration run from being interpreted as an unfiltered
coverage run. The ordinary run identity, assertion journal, typed
application execution, processing provenance and exact benchmark snapshots
remain authoritative evidence. Inspection and derive retain their accepted
plan in `parameter-overrides.json` in their own reporting directory, without
claiming a runtime result. The run metadata validator checks the invocation
plan/selection and available native application records; the processing
validator cross-checks the case, identity and every override argument
against the observed typed records. A successful override run must have
its single linked passing processing record. The publication displays the
accepted override arguments for the selected case, with no change to the
read-only browser controls. An invocation plan alone does not establish
that the application ran or honored any value.

The previous default-only path is unchanged. The new
[invocation override exercise](tutorials/signal-processing-verification.md#optional-invocation-overrides-d10b)
demonstrates the same specification with different effective configurations.
Multiple commands/cases, parameter sweeps, automatic reference adoption,
parallel execution and browser-initiated runtime execution remain outside
D10b.

### 5.18. D10c: bounded declarative parameter sweeps

A sweep is a process over **one exact indexed verification case**, not a new
assertion type. The installed `vigilia-sweep` command delegates every point to
the D10b native invocation interface. It does not derive or adopt references,
modify a specification, change presentation parameters, execute arbitrary
commands from a plan, or combine passing assertions from different runs into
one native coverage result.

A version 1 JSON plan contains `schema_version: 1`, `module` (an exact path
relative to the configured specification directory), and exactly one of
`sets` or `axes`. All parameter values are JSON **strings** representing the
literal D10b CLI argument. Native declarations determine their types and
bounds; a JSON number is not an implicit argument conversion. For example:

```json
{
  "schema_version": 1,
  "module": "signal.module.yml",
  "max_runs": 2,
  "timeout_seconds": 60,
  "on_mismatch": "continue",
  "require_snapshots": true,
  "sets": [
    {"id": "unit", "parameters": {"application.amplitude": "1", "processing.histogram-bins": "4"}},
    {"id": "half", "parameters": {"application.amplitude": "0.5", "processing.histogram-bins": "8"}}
  ]
}
```

Named sets execute in declared list order. Alternatively, replace `sets` with
`"axes": {"application.amplitude": ["1", "0.5"], "processing.histogram-bins": ["4", "8"]}`
and increase `max_runs` to 4. The Cartesian product orders parameter names
lexicographically and values in each declared list order; point identities
are `point-0001`, `point-0002`, etc. No zip, range expression, random sampling,
automatic benchmark generation or interpolation exists. Every effective
configuration needs an applicable independent reference.

Optional keys are `max_runs` (default 16, hard maximum 64),
`timeout_seconds` (default 120, integer 1–600 per native inspection or
verification invocation), `on_mismatch` (`continue` by default, or `stop`),
`require_snapshots` (default false; require all retained input snapshots when
validating runtime processing), and `config_filename` (a relative filename
inside the trusted workspace, otherwise `vigilia`'s normal configuration).
Module/configuration path components use ASCII letters, numbers, dots,
underscores and hyphens, with no traversal. Named point IDs use up to 63 ASCII
letters, numbers, underscores and hyphens, starting with a letter/number;
case-insensitive duplicates are refused. Plans are at most 1 MiB, each point
contains at most 32 overrides and each argument at most 4096 UTF-8 bytes.
Duplicate JSON keys, malformed shape, unqualified names, duplicate literal
sets, presentation parameters and excessive expansion are refused before any
project configuration is loaded. CLI-equivalent numeric spellings are
accepted when the native canonical value represents the same decimal value;
lossy numeric spellings are refused rather than silently quantized.

```bash
vigilia-sweep plan sweep.json
vigilia-sweep run sweep.json --trusted --workspace . --output-directory sweep-results
vigilia-sweep validate sweep-results
vigilia-sweep validate sweep-results --require-pass
```

`plan` only expands the JSON; it does not inspect declarations or run project
code. `run` requires explicit `--trusted` because loading `vigilia` configuration
can execute trusted engineering code, even when inspecting parameters. The
output directory must be new, have an existing parent and be outside previous
native/sweep evidence. A valid declarative input plan named `sweep.json`
does not by itself mark its source directory as evidence. Aggregate result
records, native and sweep manifests, and incomplete sweep directories with
the retained plan and runner-created layout remain protected. An unsafe or
unrecognized `sweep.json` in an ancestor directory is conservatively refused.
Relative output paths are relative to the invocation working directory,
not `--workspace`. The ordinary native execution and
configuration boundaries still apply even though the runner itself uses
literal argument vectors and no shell.

All points first undergo native `--show-parameters` inspection in distinct
report directories. The runner reconciles the accepted override plan with the
typed parameter inventory, recomputes the effective identity using the
processing validator, and checks requested versus accepted literal/canonical
values. All inspections must succeed, describe the same case and have unique
effective parameter-set IDs. Otherwise **no tested application is started**.
The inspected values are not proof of execution or reference applicability.
Each subsequent native D10b run independently preflights its indexed reference
before starting that point's application. A missing reference at a later point
does not retroactively invalidate earlier verified points; it stops remaining
execution. There is no sweep-wide reference derivation or automatic adoption.

Execution is deliberately sequential, in one trusted project workspace, with
separate native run IDs, reporting directories and process groups. The native
application can still produce ordinary workspace side effects. The runner
captures combined output into a separate log for each inspection/verification,
and uses the configured wall-clock timeout to terminate its process group.
An interrupt during a child invocation terminates that group, preserves partial
logs, and stops execution. This is a bounded orchestration interface, not a
sandbox: it does not impose disk, memory, CPU or network quotas, control
detached processes or guarantee cleanup of project-created resources. An
abrupt termination outside normal finalization leaves partial files, not a
valid finalized sweep; start a fresh sweep directory rather than resuming it.

The `sweep.json` result records every planned point, the inspection exit and
status, accepted case/parameter-set identity and arguments, the separate native
verification exit, native run ID (if validated) and verdict. The inspection
gate (`ready`/`refused`) and separate inspection and verification counts make
it explicit whether runtime verification occurred. `passed` requires a single
linked passing processing assertion, matched invocation plan and inspected
typed declarations/application argv, native metadata, JUnit and verified
evidence seal. `failed` means a corresponding **verified
processing mismatch**, not an arbitrary nonzero application exit. `error`,
`timeout`, `interrupted` and `not-run` are never credited. `on_mismatch: continue`
permits subsequent independent points after a verified mismatch; `stop`
blocks them. Errors and timeouts always stop verification. The sweep command
returns 0 only if every point passed, 1 for refusal or a nonpassing sweep, and
130 for a handled interruption during a child invocation. It does not assign
new requirement or native assertion identities to the aggregate.

A typical retained sweep has this layout:

```text
sweep-results/
  plan.json                  canonical retained source plan
  inspection/<point>/        native parameter inspection reports
  inspection/<point>.vigilia.lock  optional native coordination sidecar
  runs/<point>/              independent native verification reports
  runs/<point>.vigilia.lock        optional native coordination sidecar
  logs/<point>.inspect.log   inspection console transcript
  logs/<point>.run.log       verification console transcript
  sweep.json                 aggregate plan/identity/outcome reconciliation
  sweep-manifest.json        sorted SHA-256 inventory of all retained files
```

Native reports with a validated invocation and completed evidence are sealed
using `vigilia-evidence`; partial/refused reports that cannot be sealed remain
retained only as diagnostics. `sweep-manifest.json` uses the native evidence
inventory, hashing and atomic-write utilities to cover every retained regular
file (including each nested native evidence manifest). Empty native report
lock sidecars are allowed only for attempted points, remain covered by the
outer inventory, and do not count as report directories. Older sweeps without
sidecars remain valid. Symlinks and special files are refused. The independently callable `validate` recomputes the outer
inventory, re-expands the retained plan, rechecks inspections, inner native
seals, application/processing identities, JUnit and point outcomes, and
reconciles ordering and stop/continue gates. It does not consult the project or
rerun the tested application, so a finalized sweep is relocatable. Valid
failed or refused evidence returns 0 from `validate`; `--require-pass` is the
separate all-points quality gate. The inventory is unsigned and does not by
itself establish authorship, authenticity or completeness of a parameter
space. The reports remain separate, not a fabricated merged verification run.
Do not change or reseal nested files after finalizing the aggregate.

The [signal example](tutorials/signal-processing-verification.md#optional-parameter-sweep-d10c)
includes a two-point plan. The same operations are exposed through the source
`automation-workflow test` target (`parameter_sweep_plan`,
`parameter_sweep_run`, `parameter_sweep_validate`), with help, completion,
literal dry-run and native exit propagation. D11 consumes this portable
aggregate for comparative publications and retained parameter navigation;
D12 remains a separate authorized live execution design.

### 5.19. D11: interactive selection of retained parameter configurations

A sweep publication is a new presentation, not a new verification or
combined native report. `vigilia-sweep publish` independently validates the
finalized sweep and its linked native evidence before generating a page.
It can publish a valid failed, refused or interrupted sweep, without
turning its nonpassing outcome into a passing quality gate.

```bash
vigilia-sweep publish sweep-results --output-directory sweep-publication --interactive
vigilia-validate-publication sweep-publication
vigilia-validate-publication sweep-publication --package sweep-publication.zip
```

All planned points remain visible in the static table. The original totals,
inspection gate, module, mismatch policy, sweep exit status and SHA-256 of
the source sweep manifest are shown independently of interactive filters.
For every point the page distinguishes requested literal overrides, effective
typed values from an accepted inspection (including unchanged defaults),
inspection status, verification outcome and the available parameter-set and
native run identities. An inspection is not proof of execution or application
behaviour. A point without an accepted inspection has no effective values
to select. Only verified passes and verified mismatches link to independent
native processing pages, including their exact consumed benchmarks and
retained observed artifacts. Missing, errored, timed-out, interrupted and
not-run points are not credited with verification.

The optional `--interactive` mode adds exact discrete selectors for effective
typed values and recorded outcomes, together with a reset button. All selectors
combine by AND. Values are matched by type and recorded canonical argument,
not floating-point browser conversions. A combination absent from the retained
points explicitly has no retained result: no interpolation, nearest-neighbour
fallback, new simulation, reference adoption or comparator re-evaluation is
performed. Filters never alter the source totals or the recorded verdict.
The native detail pages reuse the D7 publisher and its browser-local controls;
`--media-assets` optionally copies supported media into those pages' local
asset directories. No cross-point resampling or overlay is implied.

The output has a new overview `index.html`, separate
`points/POINT_ID/index.html` pages (with optional media sidecars) for verified
points, and a publication manifest. The overview remains navigable with
JavaScript disabled. The fixed script is authorized by its CSP hash. There
are no forms, network requests, configuration loading, or application
invocations. The publisher checks the source evidence again after rendering,
refuses existing output or nested native/sweep evidence destinations, and
removes its own new output on failure. As with other publications, use a
quiescent retained source; these checks are not a concurrent-write sandbox.
The publication manifest is separate from the sweep seal and is not an
authentication or quality gate. Review parameter values and artifacts before
sharing; publication is not access control.

The same operation is available as
`automation-workflow documentation publication_sweep` (see the
[publication guide](vigilia-processing-publication.md#interactive-sweep-publication-d11)).
The [optional signal exercise](tutorials/signal-processing-verification.md#optional-explore-retained-sweep-results-d11)
uses the two already retained sweeps. Browser-triggered execution, if desired,
requires the distinct D12 authorized execution contract.

#### D11a: bounded faceted exploration and outcome projection

The optional sweep explorer adds case-insensitive row search, contextual
exact typed facets, compatible numeric ranges, sorting and pagination.
Numeric ranges use publisher-calculated decimal ranks, not JavaScript
floating-point parsing; unit/type-incompatible values retain exact
selection only. The table keeps all planned rows, including missing
effective values, and the original source totals and verdicts are immutable.

A two-axis outcome matrix projects accepted effective values, distinguishing
absent accepted coordinates, filtered-out existing points, and individual
recorded outcomes. Multiple points at the same coordinate stay separate;
there is no synthetic verdict. The full table remains available without
JavaScript. The matrix refuses projections above 256 cells until the user
narrows the axes. Verified detail links are copied from the original table,
not constructed from filter input.

D11a does not change planning, parameter-set selection, approvals, execution
or evidence validation. The 64-point sweep cap remains. D11b adds the separate multi-sweep index;
lazy detail retrieval and domain-compatible comparative numerical plots
remain future contracts. See the [bounded explorer guide](vigilia-processing-publication.md#bounded-retained-point-explorer-d11a).

#### D11b: independent retained experiment collections

A collection explicitly catalogs finalized sweeps and complete approved
execution request envelopes under one relocatable source root. The
catalog requires the independently retained approval pin for every request.
The canonical collection index records source and nested sweep manifest
digests, request identity, independent source outcomes, and original point
identities and typed effective arguments. It refuses overlapping sources,
duplicate manifest, request and native run identities, unvalidated source
trees and inconsistent indexes. Repeat observations of an effective
parameter set are permitted as separate independent native runs.

`vigilia-collection build|validate|query|publish` and the corresponding
`automation-workflow documentation collection_*` wrappers delegate to
the existing validators and publishers without starting application code.
Every query revalidates the index against the original evidence. The
portable overview can include a bounded, explicitly selected subset of
source publications. A collection is neither a fresh run nor a composite
quality gate. The original source reports and seals remain authoritative.
The 64-source/32 MiB index limits and eight-source detail-publication cap
bound this local increment; the 64-point execution cap is unchanged.

See the [collection guide](vigilia-processing-publication.md#collections-of-independent-retained-experiments-d11b)
and `automation-workflow demo retained_collection`. Database-backed
search, on-demand validated detail retrieval, comparative numerical views
and a separately authorized execution service remain distinct increments.

#### D11c: comparative retained numerical evidence

Build a portable comparison of 2–8 explicitly selected completed checkpoints
from the validated collection. Match the module, case, subject domain, common
numerical schema, explicit coordinates and non-varied typed parameters.
Read only complete retained expected/observed inputs, preserve exact decimal
values and display descriptive residuals independently of original native
verdicts. The source evidence, collection index and native comparison policy
remain unchanged. Browser visibility controls are presentation only. See the
[comparative publication contract](vigilia-processing-publication.md#comparative-retained-numerical-evidence-d11c)
and the extended retained-collection demo.

### 5.20. D12a: approved local execution requests

D11 is deliberately read-only. D12a adds a local operator interface, not a
web service. It accepts a reviewed, bounded catalog of points, pins the
dedicated project's contents, and executes exactly one named point in a new
private copy. The publication cannot authorize or start a request.

Use a small disposable project directory containing the reviewed application,
`vigilia` configuration, specifications, indexed benchmarks, and their reference
records. Review both the code and the plan (including its timeout and every
effective input). The plan must explicitly set `require_snapshots: true`.
References must already have been independently derived; approval does not
create benchmarks or guarantee that a point has an applicable reference.

```bash
pin=$(vigilia-execute approve /path/to/project/sweep.json \
    --workspace /path/to/project --output /path/to/approval.json --trusted)
vigilia-execute list /path/to/approval.json --approval-sha256 "$pin"
vigilia-execute request /path/to/approval.json --approval-sha256 "$pin" \
    --point unit --workspace /path/to/project \
    --output-directory /path/to/request-unit --trusted
vigilia-execute validate /path/to/request-unit --approval-sha256 "$pin" --require-pass
```

The canonical approval JSON contains the bounded sweep plan and the sorted
workspace inventory: relative directory paths (including empty directories),
file paths, SHA-256 digests, byte sizes and executable flags. The operator
retains its SHA-256 digest independently. Approval and listing do not load
the project configuration or execute the application. The catalog can use
named sets or the existing bounded axes expansion. The approved input is
limited to 64 MiB of regular files, 2048 entries, paths of at most 512 UTF-8
bytes and at most 32 components. Symlinks, special files, control characters
in paths and .git entries are refused; do not approve a whole source checkout,
home directory, or secret-containing workspace.

Request execution requires both the independently retained digest and explicit
`--trusted`, and accepts only an exact catalog point ID, not arbitrary
commands, module selectors or parameter overrides. It refuses pre-existing
destinations or destinations inside the approved tree or retained evidence.
It creates a temporary private workspace copy, verifies the copied inventory
and rechecks the source, then delegates to the single-point native sweep
runner. The copy preserves bytes and executable intent, with owner-only
permissions and no dependency on the original project for retained
validation. Inspection and verification each use the existing bounded
child timeout and typed parameter/reference matching. The staging copy is
removed on normal completion and on handled exceptions. A second request
even for the same point has a fresh native run and request identity.

```text
request-unit/
  approval.json             exact approved catalog and workspace inventory
  request.json              request UUID, approval digest, point ID, sweep exit
  sweep/                    one-point sweep and nested native evidence
  execution-manifest.json   sorted SHA-256 inventory of retained request files
```

A finalized request supports read-only validation without the original
project. The validator checks the complete outer inventory, exact approved
point plan, native sweep validation and exit agreement. Match the retained
operator pin with `--approval-sha256`; without it, validation is integrity
only. A finalized nonpassing outcome is valid evidence, but
`--require-pass` rejects it as a quality gate. An unexpectedly incomplete
request is not valid and must never be resumed or written over. Normal
exceptions retain partial diagnostics and an incomplete marker; a hard
kill or power loss can leave temporary staging or incomplete output without
a marker. Do not treat either as completed evidence.

**Trust and isolation boundary.** The SHA-256 pin identifies reviewed bytes;
it is not a signature, an authenticated identity or server-side access
control. All commands run with the local operator's permissions. The copied
workspace is staging isolation for cooperative trusted code, not an OS
sandbox. External files, installed tools, environment variables, network
access and detached processes are not contained or pinned by this inventory.
Neither the source inventory checks nor the copy prevent malicious trusted
code from writing outside the copy or using external resources. Use a
quiescent reviewed project, a trusted checkout/toolchain/environment and
no concurrent writers. The input limits and child timeout do not impose
CPU, memory, disk, process or network quotas. The approval and evidence
contain project filenames, digests and typed values; review before sharing.

The `automation-workflow test execution_approve`, `execution_list`,
`execution_request` and `execution_validate` operations delegate to the
same native CLI, preserve exit statuses and provide help, completion and
literal dry-run. A separately validated request's nested sweep can be
published with D11. See the [signal tutorial exercise](tutorials/signal-processing-verification.md#optional-approved-local-execution-d12a).

D12a passed the 30 focused evidence/processing/publication tests, 14 workflow
tests, both native integration tests, the installed adapter test, eight
tutorial inventories, installation and the smoke profile at `e4bfa21`.

The [demo target](demos/README.md) introduces process knowledge, product
knowledge and the verified publication lifecycle through reusable reviewed
procedures, with the target documentation and operation help included by
`automation-workflow builtin manual demo`. The signal sweep demonstration
prepares its independent indexed references, runs passing and faulty
sweeps and produces two read-only publications. A separate demo requests
an approved point from a fresh workspace. All original native evidence
remains independent. The demo increment at `af7c07d` passed 19 focused
configuration tests, the installed adapter and native demo tests, installation,
manual generation, direct demonstration exploration and the smoke profile.

The [scaling roadmap](vigilia-processing-publication.md#scaling-parameter-space-exploration)
distinguishes the bounded multidimensional D11a explorer and D11b
collection index and D11c comparative publication from D11d indexed metadata retrieval, on-demand detail publication and broader domain-specific visualization. It is not a request to increase the sweep execution cap or bypass
reviewed reference applicability.

D12b.1 introduces explicitly provisioned browser review of a pinned approved
point without execution. D12b.2 adds a separate explicit trusted-local
authorization step: a CLI submission with independent proposal and approval
pins, or a separately enabled loopback session and one-shot confirmation of
the latest proposal. The request broker reconstructs the proposal rather
than trusting client plan fields, stages a fresh private workspace and
retains a version-2 request envelope binding the proposal to the native
sweep. The original D12a version-1 envelopes remain valid. The service runs
one request at a time, admits at most eight attempts per session (default
one), and uses the existing approved per-invocation timeout. This is
explicitly trusted local execution, not OS-level sandboxing. Authentication,
hard resource quotas and OS-level isolation are prerequisites for any
future untrusted or hosted execution service. Static publications remain
unable to initiate a run. D12b.3 provides explicit new collection epochs
for retained proposal-bound requests. Reconcile the entire expanded catalog
against original evidence and preserve the pinned parent as an exact prefix.
Generate a new independent query snapshot and epoch receipt, and optionally
admit selected validated session requests through the browser. The current
session and all earlier index and snapshot bytes remain unchanged.


## 6. Implementation roadmap D0–D12

This is the next high-priority development cycle. The initial documentation and
static audit are recorded here. D0's baseline fixture and ftrace correction
and D1's lifecycle changes passed local native acceptance, including all 19
processing tests, the `19_processing_pipelines.module.yml` regression and both
local CI profiles on `b2a8cf0`. Hosted full-profile validation remains outstanding.
D2 passed local native acceptance at `f436e21` (29 processing tests, help,
console and report analysis tests, installation and both local CI profiles).
D3 passed local native acceptance at `da0933e` (44 processing tests, native
inspection and help, installation and both local CI profiles). D4 passed local
native acceptance at `dc63ea6` (60 processing tests, native inspection,
installation and both local CI profiles). D5 passed local acceptance at
`190fc33` (18 utility tests, 61 processing tests, 30 help assertions,
installation and both CI profiles). D6 passed local native acceptance at `7334042` (73 processing tests,
12 console regressions, installation and both local CI profiles), after the
isolated domain-inspection fixture correction. Selective intermediate pruning and
transactional reference adoption remain follow-up work.
D7 supplies a domain-neutral, read-only HTML publication command and native
selection export. The corrective serialization change at `0897cbe` passed
all 82 native processing tests and both local CI profiles. D7a adds native
publication workflows under the existing documentation target. The D7a
correction at `78a1240` passed the targeted option-processing, native graph and
installed-configuration tests, installation and the local smoke profile.
D7b extends these workflows with a dossier that combines a specification manual
and retained processing publication through a common index, optional copied
multimedia assets and independent publication inventories, validation and ZIP
packaging. D7b passed local acceptance at `a9d69d0` (7 workflow tests, 13
publication/domain tests, installed-configuration integration, 33 help tests,
installation and smoke). At D7b, local multimedia playback was still pending.
The manifest covers publication
bytes and ordinary local HTML links, not authenticity or full content safety.
Media encoding remains separate from the publisher's read-only artifact
contract. D7c adds opt-in browser-local presentation controls: bounded CSV
sort/filter, per-pair numeric curve selection and ordinal range zoom/pan, and
shared elapsed-media-time seek/play/rate/pause/reset for same-kind pairs. The
static default is retained; the interactive page authorizes only the fixed
publisher-owned script by its CSP hash. These controls do not establish
semantic coordinate alignment, typed parameter binding or new verification
credit. Frame-accurate synchronization and a common physical-time coordinate
are follow-up work requiring explicit representation metadata. D7c passed local
native acceptance at `47de3d9` (15 publication/domain tests, seven workflow tests,
installed-configuration integration, help tests, installation and smoke). The
optional browser tests subsequently passed using Playwright-managed Chromium,
including actual local media playback; browser acceptance remains separate
from the mandatory smoke gate. D8 adds
three executable tutorials for deterministic CPU gap logs, signal processing
and statistical measurements. Each checks independent reference values, native
pass/fault/recovery outcomes, checkpoint verdicts, reference hashes, sealed
evidence and portable publication. The signal example generates a combined
specification and processing dossier. D8 passed local acceptance at `b6e1b33`
(all eight tutorial inventories, the three new native tutorial executions,
installation and smoke). A subsequent usability increment exposes the three
processing exercises as named `automation-workflow` tutorial operations, with
retained workspaces, ordered stage-prefix selection, help and optional browser
opening. D8a passed local acceptance at `d6e20d3` (four launcher tests,
installed-configuration integration, all 26 marked blocks across eight
tutorials, a complete signal tutorial through its configured workflow, and
smoke). Their marked Markdown remains the executable source of truth. See the
[tutorial launcher guide](tutorials/README.md#launch-the-processing-tutorials-with-automation-workflow) and
[publication workflow reference](vigilia-processing-publication.md#publication-through-automation-workflow-d7a).

D10c passed 40 focused tests, 12 workflow adapter tests, installed
configuration integration and the tutorial inventories. The sweep-output guard
correction at `bc20633` passed all six sweep tests, both native sweep/override
integration tests and the smoke profile. D11 passed the focused processing and
workflow tests, native and installed adapter integration, the eight tutorial
inventories, the opt-in Chromium test, installation and the smoke profile at
`4413ed7`. D11 extends publication only, without changing the parameter
identity or native execution contract. D11a passed 32 focused processing,
19 configuration and two Chromium tests, demo/manual generation,
installation and smoke at `fae5d1b`; the previous full native suite also passed.

D10b passed all 35 focused processing/publication tests, all 21 run metadata tests,
three native signal integration tests, eight tutorial inventories and installation.
The dispatcher-fixture correction at `5e88a25` passed all 35 Docker regression
tests and the smoke profile. D10a passed the 32 targeted parameter/publication/domain tests, both native
signal integration tests, the eight tutorial inventory checks, installation
and the smoke profile at `e837364`. D9a–D9c passed the targeted parameter, native, publication and workflow tests
and smoke profiles on the user's checkout. The full `vigilia` suite before
D9c passed 299 assertions, and the locator correction at `b532cd0` passed
all three opt-in Chromium tests. Browser validation remains separate from
the smoke profile.

D11b passed local acceptance at `a52c0c3`: 36 focused processing tests,
21 configured workflow tests, installed adapter integration, two Chromium
tests, native collection demo, installation, manual generation, direct
exploration and smoke. D11c passed local acceptance at `a21bdf4`: 38
focused processing tests, 21 workflow tests, installed integration,
native collection demo, actual Chromium interaction, installation, manual
generation, direct comparative exploration, and smoke. Intentional
mismatches and refusal tests did not cause test failures. D11d.1 passed local
acceptance at `13106cc`: 40 focused processing tests, 21 configured workflow
tests, installed integration, native collection demo, installation, manual
generation, direct indexed query exploration and smoke. D11d.2 passed
local acceptance at `daf6edf`: 41 processing tests, 21 configured workflow
tests, installed integration, native collection demo, actual Chromium
interaction, installation, manual generation, direct pinned cache reuse
and smoke. D11d.3 adds a bounded loopback-only browser service for
historical indexed queries and evidence-validated selected publications. It
passed local acceptance at `d99b7bc`: 43 focused processing tests, configured
workflow tests, installed and native demo integration, actual Chromium form
submissions, installation and smoke. D12a and the demo target have passed local
acceptance. D12b.1 passed local acceptance at `6051639`: 45 processing tests,
21 workflow tests, both Chromium tests, installed configuration and native
collection demo, installation, manual generation and smoke. D12b.2 passed
local acceptance at `a1524d8`: focused processing and workflow tests, real
Chromium, native demo and installed configuration tests, installation, manual
generation and smoke. D12b.3 passed local acceptance at `341aa29`: 49 focused processing tests,
21 configured workflow tests, real Chromium, installed configuration and
native collection demo tests, demo manual generation and smoke (exit 0).
Merged master `6474dc1` has the identical source tree, completing the planned
D0–D12 development cycle. See the [merged-source documentation audit](design/documentation-audit-6474dc1.md).
Further scalability, usability, hard isolation and release qualification are
separate follow-up work; the current local trusted execution boundary is
unchanged.

Each increment should be delivered as reviewable Git commits with targeted
unit/native tests and local smoke acceptance. The regression and full profiles
remain unchanged and should be used at substantial merge/release milestones,
when modifying coverage outside smoke, and for relevant hosted checks. The
similarity of previous failure results does not make the coverage identical.
Keep compatibility fixtures throughout the migration.

| Phase | Objective | Acceptance criteria |
| --- | --- | --- |
| D0 | Baseline audit and stabilization | Inventory public/legacy contracts; correct ftrace fixture/parser on justified semantics; verify converter and template self-tests; native domain-neutral chain from reference derivation through comparison and publication; test malformed declarations, missing artifacts and selection boundaries. |
| D1 | Integrate verification lifecycle | Required conversions/comparisons complete before assertion recording and context release; passed/failed/error distinguished; journal, JUnit, counters and requirements agree; runtime only; preserve existing direct assertions and interruption semantics. |
| D2 | Generalize conversion contract | Domain-neutral identifiers and diagnostics; isolate CPU-specific defaults; explicit artifact identity and validated stage declarations; retain existing chain syntax and compatibility names; consider extracting generic Perl module with installed/source parity. |
| D3 | Comparisons and post-comparison derivations | Multiple comparison points, structured verdicts and optional comparison artifacts; continuation after mismatch and blocking after unavailable input; deterministic behavior and no verdict masking. |
| D4 | Branching and multi-input processing | Explicit named dependencies and multiple inputs/outputs, validation before execution, shared results from one application run, deterministic order and independent branch outcomes. |
| D5 | Reusable transformations and comparators | Representative filtering, quantization, statistics/binning, mathematical transforms and textual/numerical comparison with explicit policy; independent utility tests; legacy numerical comparator audit and migration plan. |
| D6 | Preservation, provenance and reproducibility | Named artifacts and stage outcomes tied to current run/revision, hashes, retention and failure metadata; integrate independent validators and sealing without conflating integrity with correctness. |
| D7 | Generalized rendering and publication | Multiple expected/observed/diagnostic representations, explicit media types and artifact lookup; domain-neutral read-only publication interface alongside the unchanged legacy command; align selection with native tag queries and semantic manuals. |
| D7a | Publication process orchestration | Native documentation workflows with help, completion, literal dry-run, selected specification/manual and retained artifact publication; preserve read-only evidence and explicit destinations. |
| D7b | Combined publications and multimedia | Portable publication directories, shared specification/artifact navigation, validated media assets and video/audio/animation playback; publication manifests, link validation and explicit packaging/deployment boundaries. |
| D7c | Interactive retained-evidence exploration | Browser-local filtering/sorting, curve selection, zoom/pan and shared elapsed-time playback controls, without invoking the application; preserve static fallback, integrity and the original verdict. Semantic time alignment requires explicit coordinate metadata. |
| D8 | Tutorials and end-to-end demonstrations | Executable, tagged CPU scheduling, signal/audio and statistical examples; positive, negative and recovery cases; demonstrate shared inputs, multiple comparisons, post-comparison artifacts and publication. |
| D9a | Typed processing parameters | Case-scoped processing declarations, fixed defaults, constrained scalar values, literal argv binding, non-executing inspection, retained reference/observed provenance and read-only publication. |
| D9b | Typed application parameters | Command-definition scope, fixed defaults, direct local argv binding, non-executing inspection, assertion and observed processing evidence. |
| D9c | Typed presentation parameters | Versioned profile of bounded typed defaults for exact retained views, static disclosure, browser-local reset and publication inventory; separate from verification and application execution. |
| D10a | Parameter-indexed references | Stable effective typed argument identity, independent reference roots, explicit opt-in, validated applicability records and no cross-configuration fallback. |
| D10b | Explicit parameter overrides | Validate selected overrides against declarations and applicable references; fresh run identities and literal argv; no implicit change of benchmark. |
| D10c | Parameter-space verification | Bounded explicit parameter sets and sweeps, independent run records, resource limits and reproducible aggregate evidence. |
| D11 | Interactive parameter selection | Controls selecting already recorded parameter configurations, with no fabricated result for untested values; verified evidence remains immutable. |
| D11a | Bounded sweep explorer | Contextual facets, exact numeric ranges, searchable sortable paginated retained rows, and sparse two-axis outcome matrix; no execution or evidence change. |
| D11b | Retained experiment collections | Explicit relative catalog, independently reconciled source/point identities, approved request pins, bounded structured queries and selective portable detail publication. |
| D11c | Comparative retained numerical evidence | Explicit bounded point selection, exact retained comparison inputs, checked coordinates and parameter variations, static and interactive overlays and descriptive residuals, unchanged native outcomes. |
| D11d.1 | Indexed metadata retrieval | Separate pinned SQLite query snapshot, exact typed/identity filters and bounded pagination; historical metadata, never live verification. |
| D11d.2 | Evidence-validated on-demand detail publication | Reconcile the selected source envelope against the pinned index; render one completed native point or reuse an independently pinned publication inventory. No claim about other sources or new verdicts. |
| D11d.3 | Read-only local interactive exploration | Loopback-only, session-bound indexed queries, exact typed filters, bounded detail and comparative publications; in-memory cache pins, explicit resource ceilings and no application execution. |
| D12a | Approved local execution requests | Explicit trust, independently pinned catalog and workspace, exact point selection, fresh private copy, bounded native execution and separate retained evidence. No network service. |
| D12b.1 | Approved experiment proposal preparation | Explicit optional operator provisioning; verify the approval pin and workspace, select one catalog point, review and download canonical proposal bytes. No execution or authorization. |
| D12b.2 | Explicitly authorized controlled execution | Independently revalidate proposal, approval and workspace; explicit trusted-local submission or one-shot browser confirmation, serial bounded admissions and native timeouts, private staging and version-2 evidence. No arbitrary commands from published HTML; not an OS sandbox. |
| D12b.3 | New evidence integration | Reconcile separately retained execution results and add them to a new collection/query epoch with explicit provenance; preserve old evidence and verdicts. |

D0–D2 establish correctness and compatibility boundaries; D3–D4 extend the
processing model; D5–D8 mature its usable applications. D9–D12 extend the
product knowledge contract beyond publication. A presentation setting does not
alter a recorded verdict; changing a comparison policy requires a new identifiable
verification record, and changing application parameters may require a new
execution and an applicable parameter-indexed, analytical or invariant-based
reference. Exploratory execution without an applicable reference does not earn
verification credit. Provenance hooks and
artifact identity must be considered from D1/D2 onward, even though comprehensive
preservation and evidence integration are D6. Avoid implementing parallelism,
a new plugin language, an unrestricted expression evaluator or a second generic
engineering orchestration engine as prerequisites.

### 6.1. Representative end-to-end acceptance fixtures

| Fixture | What it demonstrates |
| --- | --- |
| CPU scheduling | Current trace dialects and gap-log inputs, canonical timeline, quantization/tolerance distinction, SVG publication, backward compatibility. |
| Audio/signal processing | One application result, decoded samples and frequency transform, independent comparisons in both domains, diagnostic residuals after mismatch. |
| Statistical data | Filtering volatile fields, statistics and binning, policy-controlled numerical comparison, graphical or tabular rendering and retained intermediate artifacts. |

The [CPU scheduling tutorial](tutorials/cpu-scheduling-verification.md),
[signal processing tutorial](tutorials/signal-processing-verification.md) and
[statistical tutorial](tutorials/statistical-verification.md) execute these
contracts directly from marked documentation. Their synthetic inputs demonstrate
the processing model, not validation of physical devices or scheduler guarantees.

Use deterministic synthetic input for baseline tests, and version representative
real input fixtures where redistribution is appropriate. Positive and negative
cases should cover comparator mismatch, missing inputs, converter execution
failure, malformed outputs, stale output rejection, dependency blocking, optional
render failure, cancellation and tag exclusion. Runtime assertions, selected
manual counts and observed-artifact publications must remain distinguishable.
The offline utility self-tests are necessary but not sufficient: the native
specification must exercise the complete lifecycle and independent report checks.

## 7. Relationship to the wider development plan

This cycle supersedes the narrower timeline-maturation initiative. After it,
continue provider-independent automated publication of process and product
manuals, native workflow tagging and Boolean selection, tag-selected process
manuals, provider JUnit visualization/documentation links and the native `workflow`
execution lifecycle API. Those projects remain distinct; D7 prepares the product
artifact side of publication without requiring a hosting-provider integration.
The [CI integration audit](ci-engine-integration-audit.md) records the broader
roadmap. The current local smoke/regression results for the preceding console
changes are not hosted full-profile validation or evidence that D0–D8 have been
implemented.
