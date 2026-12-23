# Declarative conversions — adding a domain without touching vigilia

This reference describes the currently implemented sequential conversion interface.
For the domain-neutral architectural model, implementation audit, and proposed
branching derivation/comparison/renderer pipelines, see the
[processing architecture and roadmap](docs/vigilia-processing-pipelines.md).
The proposed graph features are not yet part of this interface.

vigilia can turn a captured test result into derived artifacts, including a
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
keys. The legacy CPU comparator defaults are described below. The entire chain
currently runs before its single runtime comparison; post-comparison steps and
branching are development objectives.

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
published after the chain succeeds, before comparison; it is an inventory of
outputs, **not** a passed comparison, authenticity claim or complete provenance
record. Hashes, retention and stage-level evidence are D6 work. The currently
supported publisher resolves known case-specific locations, not arbitrary
recursive filename matches; missing or ambiguous observed artifacts are not
silently substituted with a different case's result.

### Stage fields

| field | meaning |
|-------|---------|
| `name` (required) | stage id; the `derived-and-generated/<mirror>/<name>/` dir and default extension |
| `program` (required) | bare program name (no slashes), resolved next to vigilia or on `PATH` |
| `args` (required) | list of template-strings; each element is exactly one argument (no shell) |
| `extension` | output extension (default: `name`) |
| `produces` / `consumes` | output / expected-input **domain** tags; `consumes` must equal the upstream `produces` (a typed pipeline, checked at load) |
| `benchmark` | if true, the comparison subject (copied to `benchmarks/<mirror>/<name>/`) |
| `render` | `true` or `{ media_type: <mime> }` — the embeddable artifact for documents |
| `description` / `explanation` / `documentation` / `tags` | descriptor metadata |

There is **no conditional** in a chain: chains are input-specific (an ftrace chain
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
`linux-cpu-timeline` type or `cpu-timeline` comparison subject. Pass tolerance as a file: reference `{tolerance_file}` in `args` and vigilia writes
the whole `tolerance:` subtree to a YAML file and substitutes its path — it never
reads the keys. `subject:` selects which stage to compare (default: the benchmark
stage). Context: `{expected}`, `{actual}`, `{tolerance_file}`.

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

- `vigilia derive --output-directory <dir> [modules…]` — run the chain(s) and
  (re)generate benchmarks in place.
- `vigilia run-tests …` — run tests; a `conversion:` with an `actual:` triggers the
  3-wire compare.
- `vigilia timelines-document --output-directory <dir>` — write expected/actual HTML
  documents, embedding each case's render artifact by its media type.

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
