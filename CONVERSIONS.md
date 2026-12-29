# Declarative conversions — adding a domain without touching `vigilia`

This reference describes the sequential conversion and named artifact graph
interfaces. For the domain-neutral architectural model, implementation audit
and remaining development work, see the
[processing architecture and roadmap](docs/vigilia-processing-pipelines.md).

`vigilia` can turn a captured test result into derived artifacts, including a
*benchmark* and an optional renderable artifact, compare
a fresh run against the benchmark within tolerance, and assemble expected/actual
HTML documents — all driven by data in your specifications plus small external
programs. You add a new domain (a new kind of result and figure) **without editing
`bin/vigilia`**: you ship converter programs on `PATH` and declare how they wire
together in a `conversion:` block.

A conversion runs a **chain** of stages (convert → … → benchmark → figure), may be
**compared** against a committed benchmark, and its actual input is **fetched** from
wherever the run produced it. Each piece is declared; the engine stays generic.

## The plugin contract

- A **stage program** takes an input path and `-o <output>` (plus any flags you
  give it) and writes one artifact. It is a bare program name resolved next to
  `vigilia` or on `PATH` — any language.
- A **`benchmark: true`** stage's output is the comparison subject (committed as the
  golden under `benchmarks/<mirror>/<stage>/`).
- A **`render: true`** stage's output is the embeddable artifact for documents.
- A **comparator** takes `--expected`/`--actual` (and whatever tolerance you wire)
  and exits **0 for a match, 1 for a completed mismatch, other statuses for an
  execution error**; its stdout/stderr is the report.

With an explicitly declared comparator argument vector, the engine passes the
comparison policy to the external program without interpreting its domain-specific
keys. The legacy CPU comparator defaults are described below. The legacy singular `compare:` declaration runs after the complete chain.
The optional D3 `comparisons:` list executes named comparison checkpoints as
the chain produces their benchmark subjects; subsequent derivations and an
observed-only diagnostic tail may follow. The optional D4 `graph:` form
extends processing to branching, multi-input and multi-output derivations.

## Reusable processing utilities

The installed `vigilia-process` companion provides CSV column selection,
normalization/quantization, descriptive statistics, histograms, one-sided FFT
amplitudes, strict numerical comparison with residual JSON, residual extraction
and SVG line plots. Its interface is independent of the engine, which continues
to support arbitrary external programs. Use `cmp` for byte-exact comparison.
See the [utility contracts and checked-in signal-processing example](docs/vigilia-processing-utilities.md)
for explicit numerical policies, command examples and migration guidance for
legacy numerical comparisons.

## The `conversion:` block

Declared on a command_test (or shared in a module `summary.yml`):

```yaml
conversion:
  chain:            # the stages, as data (or: type: <name> for a built-in / registered chain)
    - name: cpu-timeline
      program: cpu_trace_2_timeline
      consumes: ftrace          # input domain (checked against the upstream 'produces')
      produces: cpu-timeline    # output domain (used for comparison / typing)
      benchmark: true           # this stage's output is the golden
      args: ["{input}", "-o", "{output}", "--quantise-ms", "{opt.quantise_ms:0.1}"]
    - name: figure
      program: cpu_timeline_2_figure
      consumes: cpu-timeline
      produces: svg
      extension: svg
      render: { media_type: image/svg+xml }
      args: ["{input}", "-o", "{output}"]
  input:  path/to/committed-raw        # the expected source (derive the golden from this)
  options: { quantise_ms: 0.1 }        # free-form; reachable as {opt.*} in args
  actual:                              # where a fresh run's raw lives (for 3-wire compare)
    ssh: "sshpass -p … ssh -p 2222 user@host"   # omit for a local base
    base: /tmp/run-base                          # <base>.trace / <base>.log by default
  compare:                             # CPU compatibility defaults only; generic chains declare program and args
    program: my_compare
    tolerance: { rel: 0.01 }           # opaque to vigilia
    args: ["--expected", "{expected}", "--actual", "{actual}", "--tolerance", "{tolerance_file}"]
```

### Case and artifact identity

A conversion case has a specification-relative mirror. By default the historical
mapping uses the module path and assertion `name` (or its existing context path,
then `unnamed`). For new specifications, use an explicit `conversion.id`:

```yaml
conversion:
  id: waveform-reference
  # input, chain, actual and compare as above
```

The ID is a single path component containing ASCII letters, digits, dots,
underscores or hyphens, excluding `.` and `..`. It is independent of the human
readable description. Choose distinct IDs within the module. Duplicate mirrors,
including names that collide after historical filename sanitization, are refused
by reference derivation and publication; runtime comparisons refuse ambiguous
identities in the loaded library rather than reusing another assertion's reference.

Each stage's `name` identifies its output within the case. The filename stem is
determined once from the reference source (or explicit `derive --input`), so an
observed acquisition may have a different filename and an intermediate extension
may contain dots without changing downstream artifact identity. A name or ID
change requires explicit review and regeneration of the associated references.
Existing simple names and the historical `derived-and-generated`, `benchmarks`
and `timeline-actual` directory names are retained.

A successful chain writes `derived-and-generated/<mirror>/artifact-index.json`
(version 1) with its case, source path and ordered artifact entries. Each entry
contains `id`, `input` (null for the source, otherwise the preceding stage ID),
`program`, `path`, and where applicable `domain`, `benchmark_path` and `render`.
Artifact and benchmark paths are relative to the output base passed to the
chain, which is the per-case observed workspace for runtime processing. The
source path is recorded as supplied, not a content identity. The index is
published after chain completion (including a controlled checkpoint stop); it
lists completed outputs only, including comparison-generated outputs. A
checkpoint-enabled runtime index also includes `stopped_at_checkpoint` (0 or 1).
It is an inventory of outputs, **not** a passed comparison, authenticity claim
or complete provenance record. A failed derivation may leave partial files
without a completed index. D6 adds a separate [processing provenance record](#processing-provenance-and-retention-d6). The currently
supported publisher resolves known case-specific locations, not arbitrary
recursive filename matches; missing or ambiguous observed artifacts are not
silently substituted with a different case's result.

### Stage fields

| field | meaning |
|-------|---------|
| `name` (required) | stage id; the `derived-and-generated/<mirror>/<name>/` dir and default extension |
| `program` (required) | bare program name (no slashes), resolved next to `vigilia` or on `PATH` |
| `args` (required) | list of template-strings; each element is exactly one argument (no shell) |
| `extension` | output extension (default: `name`) |
| `produces` / `consumes` | output / expected-input **domain** tags; `consumes` must equal the upstream `produces` (a typed pipeline, checked at load) |
| `benchmark` | if true, an eligible comparison subject (copied to `benchmarks/<mirror>/<name>/`) |
| `observed_only` | optional trailing diagnostic stage, executed only in checkpoint-enabled runtime processing, never during reference derivation |
| `input` | optional on the first observed-only stage; names a preceding comparison output rather than the previous derivation |
| `render` | `true` or `{ media_type: <mime> }` — the embeddable artifact for documents |
| `description` / `explanation` / `documentation` / `tags` | descriptor metadata |

Except for the explicit checkpoint continuation and observed-only policies below,
there is **no conditional expression language** in a chain: chains are input-specific (an ftrace chain
and a gap-log chain are separate chains, selected by which the spec names), and
option values are assigned by the chain. Anything needing real logic stays a
built-in Perl package (the deprecated `%global_conversion_type_2_package`).

### Templating (args and `from`/`to`)

Plain interpolation only — no expressions, no conditionals, no iteration:

- `{input}`, `{output}`, `{stem}`, `{mirror}`, `{type}`, `{stage}`, `{ext}`,
  `{produces}`, and `{opt.<key>}` (the conversion's `options`).
- `{opt.key:default}` supplies a default; an unknown placeholder with no default is
  a fatal error (fail loud).
- `{{` and `}}` are literal braces.

### Compare

For the CPU timeline domain, omit `compare` to use the default `cpu_timeline_compare` (`--default-ms` /
`--column-ms` from `tolerance`). For a new domain, `compare.program` and a scalar argument list `compare.args`
are required. The CPU compatibility defaults apply only to the historical
`linux-cpu-timeline` type or `cpu-timeline` comparison subject. Pass tolerance as a file: reference `{tolerance_file}` in `args` and `vigilia` writes
the whole `tolerance:` subtree to a YAML file and substitutes its path — it never
reads the keys. `subject:` selects which stage to compare (default: the benchmark
stage). Context: `{expected}`, `{actual}`, `{tolerance_file}`.

### Ordered comparison checkpoints (D3)

Use `comparisons:` **instead of** the legacy singular `compare:` when the
processing chain needs multiple comparison points or subsequent diagnostics.
The following uses illustrative external programs (not distributed utilities):

```yaml
conversion:
  id: signal-characterization
  input: references/signal.raw
  chain:
    - name: normalized
      program: normalize_signal
      consumes: raw-signal
      produces: normalized-signal
      extension: csv
      benchmark: true
      args: ["{input}", "{output}"]
    - name: spectrum
      program: signal_fft
      consumes: normalized-signal
      produces: frequency-spectrum
      extension: csv
      benchmark: true
      args: ["{input}", "{output}"]
    - name: residual-figure
      observed_only: true
      input: spectral-check
      program: residual_2_figure
      consumes: spectral-residual
      produces: svg
      extension: svg
      render: {media_type: image/svg+xml}
      args: ["{input}", "{output}"]
  actual:
    fetch:
      - {from: generated/signal.raw, to: observed.raw, input: true}
  comparisons:
    - name: sample-check
      subject: normalized
      program: compare_samples
      args: ["{expected}", "{actual}", "{tolerance_file}"]
      tolerance: {absolute: 0.001}
      on_mismatch: continue
    - name: spectral-check
      subject: spectrum
      program: compare_spectra
      args: ["{expected}", "{actual}", "{tolerance_file}", "{output}"]
      tolerance: {relative: 0.01}
      output: {produces: spectral-residual, extension: csv}
      on_mismatch: continue
```

Each named comparison runs immediately after the stage named by `subject`,
which must declare `benchmark: true`. Multiple checkpoints at a single subject
are evaluated in declaration order; checkpoints on distinct subjects follow
chain order regardless of the ordering of the `comparisons:` list. Comparison
names must be distinct from stage names and each other. Generic checkpoint
processing requires explicit acquisition and comparator programs/arguments.
All reference benchmark paths are checked before acquiring the actual input.

A comparator's template context has `{expected}`, `{actual}` and a private
per-comparison `{tolerance_file}` containing its declared tolerance mapping.
If `output` is declared, `{output}` names a fresh artifact which must be produced
as a regular, non-symlink file on both match (0) and mismatch (1). Its identity is
the comparison's `name`. `vigilia` does not interpret the residual or tolerance
semantics. A missing required output is an execution error even when the
comparator returned a valid verdict. Exit 2 or greater, signal or exec failure
remains an execution error. The optional `output.render` metadata is preserved
in the artifact index; direct publication of all such artifacts is D7 work.

The following deterministic continuation policy applies:

| Outcome | Subsequent processing |
| --- | --- |
| Match | Continue with the next comparison or derivation. |
| Mismatch, `on_mismatch: stop` (default) | Stop; native assertion fails. |
| Mismatch, `on_mismatch: continue` | Continue; retain the failed verdict. |
| Acquisition, derivation or comparison error | Stop; native assertion is an error. |

A later match or successful diagnostic does not mask an earlier mismatch. If
later required processing errors, the assertion is an error while the earlier
comparison failure remains in the per-comparison record. The D1 policy of
not starting processing after a failed direct assertion is unchanged.

An ordinary next derivation consumes the preceding derivation's output. A
trailing `observed_only: true` sequence can additionally render observed data
without attempting to generate the corresponding expected diagnostic. Its
first stage may explicitly name a comparison output with `input:` (checked
against `consumes`); without `input:` it uses the preceding derivation. Later
stages follow the ordinary predecessor rule. Observed-only stages cannot be
benchmarks, and reference stages cannot follow the observed-only tail. This
is not yet a general branching or multi-input graph.

`vigilia derive` runs only the reference-compatible chain stages, producing the
reference benchmarks; it never runs the comparison checkpoints or observed-only
steps. The runtime chain reads those existing references. Reference generation
is not benchmark approval. `timelines-document` remains a single-renderable
compatibility publisher; an observed-only selected figure has no expected
counterpart. The D7 [read-only publisher](docs/vigilia-processing-publication.md)
uses recorded artifact identities and supports multiple reference and observed artifacts.

### Named artifact graphs (D4)

For branching or joining, use `conversion.graph` **instead of** `chain` or
singular `compare`. This is an opt-in extension of `conversion:`; existing
inline, registered and built-in chains retain their sequential behavior.
A graph is a list of derivation nodes. Each node has a unique `name`, a bare
`program`, a literal `args` vector, and non-empty `inputs` and `outputs`
mappings. The order of declaration is not the order of execution.

The primary reference remains `conversion.input`. Its artifact ID is reserved
as `source`; declare its representation with `source_domain`. Additional
named reference sources are optional under `sources`; each has an `input` path
and `produces` domain. For runtime, use exactly one `actual.fetch` entry with
`input: true`, plus one entry with `source: <id>` for every additional source.
All acquisition destinations and source bindings are validated before the
first transport. Acquisition is still a common prerequisite: a failed fetch
stops the assertion before any graph nodes run.

A small working example is distributed in
[`examples/processing-graph`](examples/processing-graph/vigilia/specifications/graph.module.yml).
The following excerpt shows its split and join:

```yaml
conversion:
  id: sample-characterization
  input: reference.txt
  source_domain: samples
  sources:
    offset:
      input: reference-offset.txt
      produces: offset
  graph:
    - name: combine
      program: python3
      inputs:
        even: {artifact: even-samples, consumes: sample-subsequence}
        odd: {artifact: odd-samples, consumes: sample-subsequence}
        offset: {artifact: offset, consumes: offset}
      outputs:
        total: {produces: sample-total, extension: txt, benchmark: true}
      args: [processing.py, combine, '{input.even}', '{input.odd}', '{input.offset}', '{output.total}']
    - name: split
      program: python3
      inputs:
        data: {artifact: source, consumes: samples}
      outputs:
        even-samples: {produces: sample-subsequence, extension: txt, benchmark: true}
        odd-samples: {produces: sample-subsequence, extension: txt}
      args: [processing.py, split, '{input.data}', '{output.even-samples}', '{output.odd-samples}']
  actual:
    fetch:
      - {from: observed.txt, to: observed.txt, input: true}
      - {from: observed-offset.txt, to: offset.txt, source: offset}
  comparisons:
    - name: sample-check
      subject: even-samples
      program: python3
      args: [processing.py, residual, '{expected}', '{actual}', '{output}']
      output: {produces: sample-residual, extension: txt}
      on_mismatch: continue
    - name: total-check
      subject: total
      program: cmp
      args: ['{expected}', '{actual}']
  on_error: continue-independent
```

The complete checked-in example also derives a diagnostic from `sample-check`.
Input mapping keys are local port names. The value binds a global artifact ID
and declares its `consumes` domain. Output mapping keys are artifact IDs;
`produces` and `extension` are required, and `benchmark`, `render`,
`description`, `explanation`, `documentation`, and `tags` are optional.
Node names and artifact names are separate namespaces. Source IDs, derivation
output IDs and comparison names must not conflict. Domain checks compare the
exact declared names; they do not prove the contents implement those domains.

Graph node templates provide `{input.<port>}` and `{output.<artifact-id>}`,
`{stem}`, `{mirror}`, `{stage}`, `{type}` (graph) and `{opt.*}`. The stem is
canonical for the case. Each argument remains one literal argument. Templates
and dependencies are validated before processing. Comparators use the D3
context and exit-status contract; a `subject` now names an output artifact
with `benchmark: true`, not necessarily a node. A comparison can still
produce at most one artifact, named after the comparison. A multi-output
node runs once, and all its declared outputs must be regular non-symlink
files before any is made available to consumers. Partial files can remain for
diagnosis but are not credited in the inventory as completed outputs.

`vigilia` validates the complete dependency graph (unknown references, duplicate
identities, cycles, and domain mismatches) before execution. It chooses the
first ready node in declaration order, executing sequentially. Within a node,
outputs are considered in sorted artifact-ID order; checkpoints for a common
subject follow their declaration order. Checkpoints run before any dependent
node. A node may use the same artifact as another node, or join outputs from
several nodes. If it depends on an output of a comparison it must declare
`observed_only: true`. Reference-compatible nodes cannot depend on observed-only
outputs; observed-only nodes may occur anywhere in the graph and cannot create
benchmarks. `derive` processes only reference-compatible nodes and never runs
comparators.

| Condition | Graph behavior |
| --- | --- |
| `on_mismatch: stop` (default per checkpoint) | Stop the whole graph and retain the mismatch. |
| `on_mismatch: continue` | Continue; retain mismatch and validated comparator output. |
| `on_error: stop` (default per graph) | Stop after a derivation or comparator error. |
| `on_error: continue-independent` | Do not publish failed outputs; block consumers of unavailable artifacts, continue runnable nodes and comparisons. |
| Acquisition or index-publication error | Stop; no complete verification credit. |

An errored comparator does not invalidate the already completed derivation
artifact. A branch consuming that artifact may continue; a branch consuming
its missing residual cannot. Aggregate assertion precedence is unchanged:
error over failure over pass; later success cannot erase an earlier verdict.
The D1 boundary still prevents processing after a failed direct assertion.

The existing `artifact-index.json` now additionally records graph `sources`,
node statuses/dependencies, and each completed output's `node` and named
`inputs`. A comparison output keeps its existing comparison metadata. Node
statuses are `running`, `passed`, `error`, `blocked`, `not-run` or `skipped`
(observed-only during reference generation). The graph index status describes
processing, not the native assertion verdict: `completed`, `stopped`, `error`,
or `running` if interrupted. `comparison-results.json` and the native journal
remain the authoritative records of the comparison and assertion outcomes.
This inventory is not yet a full provenance claim. Reference regeneration
can replace previously generated files, but refuses destinations aliasing
known available inputs; it is not transactional across
multiple outputs or benchmark copies. Use a fresh reference output base for
reviewable regeneration and a fresh reporting directory for each observed run.
D6 adds integrity hashes and conservative preservation. Source freshness and transactional reference adoption remain open.
The legacy publisher still selects one renderable output until D7.

To inspect and execute the checked-in example from the repository root, copy
it to an isolated workspace. No additional `vigilia` module or CI stage is
introduced in the project's main specification library:

```bash
engine=$(realpath bin/vigilia)
workspace=$(mktemp -d "$HOME/vigilia-graph.XXXXXX")
cp -a examples/processing-graph/. "$workspace/"
(
    cd "$workspace" || exit 1
    "$engine" --show-domains --reporting-directory inspection &&
    "$engine" derive --output-directory vigilia &&
    "$engine" --console-type linear --reporting-directory report --output-xml-junit
)
find "$workspace/report" -name artifact-index.json -o -name comparison-results.json
```

The application generates two artifacts. The split produces the two sample
subsequences once, the join sums both subsequences and the offset (20), and
the observed-only diagnostic sums the absolute residuals (0 on a match).
The `--show-domains` invocation does not run the application or converters.
Use a new workspace to repeat the run. The example is verified by the native
processing regression; D5 and D8 will introduce more substantial signal and
statistical processing examples.

### Comparison outcomes and processing artifacts

Checkpoint-enabled execution writes `comparison-results.json` in the fresh
per-case observed workspace under `timeline-actual/<mirror>/`. Version 1 has
a `case`, aggregate `status`, and ordered `comparisons` with `name`, `subject`,
`status` (`passed`, `failed`, `error` or `not-run`), and when available the
comparator's `verdict`, raw `wait_status`, captured `diagnostic`, artifact path
and error/reason. The record is initially `running`, updated after completed
checkpoints and finalized after processing stops or completes. A missing record
can mean acquisition or preflight failed before processing started. An
interrupted `running` record is not completed evidence. This supplements rather
than replaces the single native assertion in JUnit and `results.jsonl`.

Each comparison artifact is also included in the completed artifact index with
`kind: comparison`, its subject as `input`, and its declared domain. This is
useful to other applications, but the index is not a seal or a comprehensive
processing journal. D6 adds the separate [processing provenance record](#processing-provenance-and-retention-d6).

### Processing provenance and retention (D6)

Every native runtime conversion that creates its fresh case workspace now
writes `timeline-actual/<case>/processing-provenance.json` relative to the
reporting directory. The native assertion record in `results.jsonl` links to
that file using `processing_provenance`; the case record carries the same
native run ID and assertion ID. The run's existing `run.json` supplies source
revision and executor provenance. Reference derivation (`derive`, including the
reference derivation used by `timelines-document`) writes a separate record at
`derived-and-generated/<case>/processing-provenance.json` relative to its
output base, without a native assertion verdict. Its `source_revision` records
available Git working-tree information for the specification directory; it is
not a claim that externally supplied inputs are committed.

Each record is schema version 1. It is atomically updated before and after each
acquisition, derivation, benchmark copy or comparison operation. It contains:

- case identity, mode, native run/assertion IDs where applicable, working
  directory, start/end epoch timestamps and final case status;
- operation ordinal, identity, kind, literal expanded argument vector and
  resolved executable SHA-256/size when available;
- named declared inputs and outputs, original paths, retained paths, sizes and
  SHA-256 hashes; graph input ports are associated with artifact IDs;
- operation start/end epoch timestamps and monotonic elapsed seconds;
- raw wait status for converter/comparator processes (`status_source: wait`),
  or synthetic 0/512 success/error for acquisition and copy operations
  (`status_source: operation`); comparator verdicts remain distinguishable
  from missing-output or infrastructure errors;
- digests of the completed artifact index and checkpoint report when present.

Reference cases finish as `completed` or `error`; observed cases finish as
`passed`, `failed` or `error`. A case or operation still marked `running` is
partial evidence, never a successful completed verification. A failed
multi-output operation does not credit any output; its partial files can still
exist and remain available for diagnosis. A failure before a case workspace is
created is recorded by the native assertion rather than by a case sidecar.

**Preservation.** All acquired and generated artifacts are retained in place.
For inputs outside the case's processing base, the default is to copy the
consumed bytes into a case-local `processing-snapshots/<sha256>` store. This
includes the exact reference benchmarks consumed during verification, so later
reference regeneration does not change the evidence for an earlier run. Equal
external input contents within one case share a snapshot. All retained paths
are relative to the processing base, even though the recorded argv and original
paths may contain absolute paths.

For large external inputs or where copying them is undesirable, declare:

```yaml
conversion:
  provenance:
    external_inputs: digest-only
    inputs:
      converter-script: processing.py
      calibration: calibration.json
  # remaining conversion declaration ...
```

`external_inputs` accepts `snapshot` (the default) or `digest-only`. The latter
records the digest, size, original path and disposition of external input
bytes without copying them. Inputs already inside the processing base remain
in place. `inputs` is an optional mapping of additional named supporting files,
resolved in the converter's working directory; use it for interpreter scripts,
calibration files, auxiliary configuration and other file dependencies not
represented by the graph. Those files are captured at processing start and
checked before and after each operation. It does not create graph edges or
change the arguments. Executables are fingerprinted, not copied. The built-in
CPU annotation stage also records its existing sibling log as an input.

Declared input or executable changes during processing are execution errors.
The producer checks retained hashes again at case finalization, and records an
integrity error if a previously recorded artifact changed. This protects
against ordinary accidental mutation; it is not an immutable filesystem,
protection against a malicious plugin, or proof of application freshness.
Remote acquisition identifies the transport and records acquired bytes, not a
verified digest of the remote origin. Transport argv and declared acquisition
parameters are retained, so do not pass secrets inline and review evidence
before sharing it.

**Independent validation.** From a report directory's parent:

```bash
vigilia-validate-processing report-pass
vigilia-validate-processing report-pass --require-snapshots
vigilia-evidence seal report-pass
vigilia-evidence verify report-pass
```

The first command validates case-to-assertion identities, operation records,
retained file sizes and hashes, comparison outcomes and links to the artifact
index. The strict snapshot option refuses digest-only external input records.
Neither option follows original external input or executable paths: the
validator checks retained data, not whether today's installed executable
matches the recorded fingerprint. An execution error or behavioral mismatch
can have valid evidence. The processing validator does not replace the native
run-metadata, JUnit or requirements quality gates.

To validate reference derivation separately (substitute the actual case path):

```bash
vigilia-validate-processing vigilia \
    --reference derived-and-generated/signal.module/signal-characterization/processing-provenance.json
```

The existing seal and verification commands invoke the processing validator
as part of native evidence validation, before sealing and when accepting an
existing seal. Historical reports with neither processing links nor records
remain supported. A missing linked record, orphan record, incomplete case,
path traversal, inconsistent identity or altered retained artifact is refused.
The complete seal also covers files outside the processing provenance model.
A seal without a trusted signature does not establish authenticity.

**Limits.** This is a conservative preservation policy, not garbage
collection: D6 does not delete intermediate or diagnostic artifacts, nor
provide selective pruning or transactional multi-artifact reference adoption.
Reference regeneration may overwrite the previous reference case record;
choose a fresh output base when preserving a generation as immutable evidence.
The engine does not discover arbitrary files, shared libraries, interpreter
modules, environment variables, network services or other implicit program
dependencies. Explicit supporting files and the existing run provenance improve
reproducibility without promising a hermetic replay. The hash of an acquired
artifact alone does not establish that it was produced by the current tested
application execution.

### Inspect processing domains

```bash
vigilia --show-domains
vigilia --module audio/summary.yml --show-domains
vigilia --tag-query 'manual AND audio' --show-domains
```

This non-executing inspection lists distinct domain names in alphabetical order
from selected assertions' resolved chains (including reusable and legacy
chains) and comparison outputs. It includes declared `consumes` and resolved
`produces` (which defaults to a declarative stage's name). It does not infer a
raw input domain from a filename or impose a fixed vocabulary. Domain names
are representation contracts; tags classify specifications. Invalid selected
conversion definitions are reported as errors. Use the usual trusted
configuration/specification inputs; inspection is not a sandbox. The ordinary
inspection report includes `processing_domains`; no runtime journal is produced.
Combine the option with selection options, not other output/cleanup modes.

### Typed processing parameters (D9a)

An inline chain or graph can declare `conversion.parameters.processing` and
bind fixed, typed defaults to individual argument entries:

```yaml
parameters:
  processing:
    sample-rate: {type: number, default: 8, minimum: 1, unit: Hz}
# Within a graph node or an explicit comparison's args:
# args: [..., --sample-rate, {parameter: processing.sample-rate}]
```

Run `vigilia --show-parameters --reporting-directory parameter-inspection`
to inspect the selected declarations and their bindings without execution.
The independently validated processing provenance records the effective typed
values, and the publisher displays them without exposing execution controls.
See the [typed parameter contract](docs/vigilia-processing-pipelines.md#513-d9a-typed-processing-parameters)
for all types, bounds, supported binding positions and the reference-applicability
boundary. Application and presentation parameters and runtime overrides are
follow-up work.

### Fetch (the actual, for 3-wire compare)

`actual.fetch` is an ordered list of `{ from, to, input }`; `from`/`to` are
template-strings (`{base}`/`{stem}`/`{mirror}`/`{type}`/`{opt.*}`), `to` is a safe
relative path under the work dir, and exactly one entry is the chain `input`.
For a generic chain this list must be explicit. The legacy CPU compatibility
contract defaults to `{base}.trace` (input) + `{base}.log`. All destinations are
validated before acquisition; absolute paths, traversal, reserved processing
directories, duplicate and overlapping destinations are refused. Transport: an explicit
`actual.transport { mode: stdout|copy, args }` (shell-free, `{from}`/`{to}`), else
the built-in ssh (`actual.ssh`: a string = one shell, a token list = shell-free),
else a local copy.

## Commands

`vigilia` global options precede the subcommand; subcommand options follow it.
For example, use `vigilia --reporting-directory derive-inspection derive
--output-directory vigilia` to keep the derivation's reporting directory separate
from the reference output base. Explicit subcommand `--help` returns zero;
a rejected subcommand option vector returns status 2, even if help is displayed.

- `vigilia derive --output-directory <dir> [modules…]` — run the chain(s) and
  (re)generate benchmarks in place.
- `vigilia run-tests …` — run tests; a `conversion:` with an `actual:` triggers the
  3-wire compare.
- `vigilia-publish-processing --reference-base <dir> --report <report> --output-directory <new-dir>` —
  publish all credited processing artifacts and comparison outcomes from validated records, without execution.
  Use `--case` or the `processing-selection.json` exported by `--show-domains` for selection.
  See [publication contracts and examples](docs/vigilia-processing-publication.md).
- `vigilia timelines-document --output-directory <dir>` — legacy expected/actual HTML
  documents, explicitly regenerating reference artifacts and selecting one renderable stage per case.

The comparator contract distinguishes a completed mismatch (exit 1) from
execution errors (other nonzero exits, launch errors and signals). Conversion
verification is part of the original runtime assertion, after successful direct
checks and before recording its result. An absent `actual` declares reference-only
conversion. Use a fresh reporting directory for actual processing; an existing
per-assertion `timeline-actual` workspace is refused, rather than reused.
Previously generated reference artifacts are not changed by a runtime assertion.
Explicit reference regeneration retains the historical overwrite behavior. The
new index does not establish freshness of pre-existing reference outputs or of
external source captures; use fresh generation directories and review reference
adoption. The current benchmark and rendering commands have their
own specification traversal; do not assume complete parity with native tag
selection. Generate reference benchmarks explicitly in a separate workspace,
review them before adopting them, and do not overwrite committed references
from observed test results. See the [audit](docs/vigilia-processing-pipelines.md#44-lifecycle-graph-and-rendering-gaps)
for these and other current limitations.

## Checklist for a new domain

1. Write the converter program(s): input + `-o output`, any language, on `PATH`.
2. (Optional) a figure program emitting an embeddable artifact; mark its stage
   `render`.
3. (Optional) a comparator: `--expected`/`--actual`, exit 0/1/other as above.
4. Declare the `conversion:` chain (and `compare:` / `actual:`) in your spec.
5. `vigilia derive` to produce the committed benchmark; commit raw + benchmark.

No change to `bin/vigilia` is required.
