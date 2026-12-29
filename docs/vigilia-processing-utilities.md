# Reusable processing utilities

`vigilia-process` is a standalone Python 3.10+ standard-library application
for small, deterministic CSV-based processing and numerical comparison tasks.
It is installed alongside `vigilia` and can also be executed directly from
`bin/`. It does not import the `vigilia` engine or require NumPy, SciPy, a plotting
backend, a display server, or a YAML parser. `vigilia` orchestrates its use in
[declarative processing chains and graphs](../CONVERSIONS.md) just as it
orchestrates other external applications. Existing CPU-specific utilities and
user-supplied converters remain supported.

## File and execution contract

All input/output arguments are literal file paths, not shell expressions.
Every transformation accepts `--input FILE --output FILE`; `compare` instead
accepts `--expected FILE --actual FILE --output FILE`. Output directories must
already exist. A complete output is written to a temporary file in its target
directory and replaced atomically. An existing regular output may be replaced;
source aliases (including hard links to an input), final output symlinks and
non-regular output files are refused. On a handled processing error the previous
output, if any, is preserved. The engine's fresh-workspace policy, not the mere
presence of a file, distinguishes current verification evidence. These checks
are not a sandbox or concurrency guarantee.

CSV input is UTF-8, comma-delimited, with a header of distinct nonempty column
names and at least one rectangular data row. CSV quoting is supported. Except
for `select`, numeric CSV operations require finite binary64 values in every
column. Malformed files, missing columns, invalid parameters and unrepresentable
numeric results cause execution errors. Numeric output uses round-trip decimal
representations, LF line endings and canonical zero. No missing-value imputation,
automatic row alignment or silent removal of non-finite values is performed.
Use `select` explicitly to remove volatile or textual columns before numeric
processing. Files are loaded into memory; these utilities are not intended as
large-scale streaming or arbitrary-precision scientific computing tools.

Exit status is **0** for a completed transformation or matching comparison,
**1** only for a completed comparison mismatch, and **2** for invalid input,
invocation or processing errors. A signal is not a verdict. The output of a
completed comparison exists for either verdict, including structural mismatches.

## Transformations

Run `vigilia-process --help` and `vigilia-process <command> --help` for the
command interfaces. The help pages are included in the native help specifications.

| Subcommand | Representation and operation |
| --- | --- |
| `select` | CSV → CSV: select named columns in explicitly declared order; textual fields are retained if selected. |
| `normalize` | Numeric CSV → numeric CSV: scale, offset and optional quantization of all columns or a selected column. |
| `statistics` | Numeric CSV → one CSV row: count, mean, population variance, minimum, maximum of one column. |
| `histogram` | Numeric CSV → CSV bin boundaries and counts, with an explicit interval. |
| `spectrum` | Uniformly sampled numeric series → one-sided amplitude spectrum CSV. |
| `compare` | Two numeric CSVs → JSON comparison verdict and aligned numerical residual, when defined. |
| `residual` | Comparison JSON → numeric CSV of aligned residuals. |
| `plot` | Numeric CSV → SVG line plot, with a selected horizontal column or implicit row index. |

### Filtering, rounding and statistics

```bash
vigilia-process select --input raw.csv --output samples.csv --columns sample
vigilia-process normalize --input samples.csv --output rounded.csv --quantum 0.001
vigilia-process statistics --input rounded.csv --output stats.csv --column sample
vigilia-process histogram --input rounded.csv --output bins.csv \
    --column sample --lower -1 --upper 1 --bins 4
```

`normalize` applies `scale*x + offset` in binary64, then optionally rounds to
an integer multiple of `quantum`. Quantization uses the decimal spelling of
that floating-point result and of the positive quantum, with exact rational
round-to-nearest/ties-to-even. Zero disables quantization. It is not a numerical
comparison tolerance. `--column` restricts the transformation to one column.

`statistics` computes population variance (division by N), not an unbiased
sample variance (division by N−1). One sample has population variance zero.
`histogram` uses equal-width bins on the declared interval, left-closed and
right-open except that the final bin includes the upper endpoint. Counts use
the decimal spellings of the finite input values and exact rational bin edges;
reported edges are rounded to binary64. Out-of-range values are errors rather
than silently dropped. The bin count must be between 1 and 100000; intervals
whose edges collapse at binary64 precision are refused.

### Frequency-domain representation

```bash
vigilia-process spectrum --input rounded.csv --output spectrum.csv \
    --column sample --sample-rate 8
vigilia-process plot --input spectrum.csv --output spectrum.svg \
    --column amplitude --x-column frequency_hz
```

The input order represents uniformly spaced samples at the declared sampling
rate in Hz. A radix-2 FFT requires a power-of-two sample count from 2 through
1048576. There is no resampling, zero padding, windowing or detrending. For N
samples, the output contains bins k=0..N/2 with frequency k*sample_rate/N.
The amplitude is |DFT[k]|/N at DC and Nyquist, and 2*|DFT[k]|/N elsewhere.
It is amplitude, not power, energy or power spectral density. Floating-point
roundoff varies slightly across platforms; use explicit comparison tolerances
rather than exact byte equality of FFT results. The independent tests include
known sine, DC, Nyquist and impulse cases and a direct DFT oracle.

The SVG renderer plots points in file order using independent axis scaling for
each figure. It is a simple diagnostic renderer, not a standardized scientific
plotting library; axis limits must be inspected before interpreting visual
similarity. It escapes XML labels and does not embed scripts or external assets.
Numeric comparisons, not visual inspection alone, determine the assertion verdict.

## Numerical comparison and post-comparison processing

```bash
vigilia-process compare --expected expected.csv --actual observed.csv \
    --absolute 0.000001 --relative 0.000001 --output comparison.json
vigilia-process residual --input comparison.json --output residual.csv
vigilia-process plot --input residual.csv --output residual.svg --column sample
```

The ordered column names and row counts must match. Values are paired by row
and column position, never by heuristic alignment. For aligned finite values
`e` and `a`, the comparison uses Python `math.isclose`:

```
abs(a - e) <= max(absolute, relative * max(abs(e), abs(a)))
```

Both tolerances default to zero (numeric equality after binary64 parsing).
Absolute tolerance is nonnegative, relative tolerance is in [0,1), and both
must be finite. Units and the correspondence of rows are part of the domain
contract supplied by the specification; the tool does not infer them. This is
not a textual equality check (`cmp` is appropriate when exact bytes matter).

The JSON output has `schema_version: 1`, expected and actual headers and row
counts, the tolerances, `shape_matches`, `verdict`, `mismatch_count`, and the
signed `residual` matrix (actual minus expected). A difference that cannot be
represented as a finite residual is an execution error, even if a verdict could
otherwise be calculated. A valid but differently shaped table is a mismatch;
its `residual` and `mismatch_count` are null. A malformed table is an execution
error, not a mismatch. `residual` refuses a structurally unaligned comparison
because no corresponding residual matrix exists. If shape mismatches are
possible, the JSON record itself remains diagnostic evidence; do not make
alignment-dependent residual rendering a required step unless that is the
intended verification policy. D4 does not yet provide arbitrary conditional
nodes based on the content of a comparator's report.

`vigilia` does not interpret this JSON schema as a native assertion verdict; it
uses the comparator process exit status. For example, an existing D3/D4
comparison declaration can use the utility as follows (the `subject` must be a
benchmark output):

```yaml
comparisons:
  - name: waveform-check
    subject: waveform
    program: vigilia-process
    args: [compare, --expected, '{expected}', --actual, '{actual}',
           --absolute, '0.000001', --output, '{output}']
    output: {produces: comparison-json, extension: json}
    on_mismatch: continue
```

An observed-only derivation can consume `waveform-check` through a named input
port and use `residual` or another external diagnostic program. The engine
retains earlier mismatches even if further processing succeeds.

## Checked-in signal-processing example

[`examples/signal-processing`](../examples/signal-processing/) contains a
synthetic eight-sample, 8 Hz signal with a 2 Hz amplitude-one component. The
reference waveform is fixed in source control; the tested application is a
small deterministic signal producer. The graph removes a differing build
metadata column, quantizes samples, branches into waveform, spectrum,
descriptive statistics and histogram comparisons, and preserves two regular SVG
plots and a comparison-residual plot. This is a representative signal-processing
fixture, not an audio file decoder or a real hardware measurement.

After building/installing or from a source checkout, copy the example to a
fresh retained workspace (Bash, from repository root):

```bash
engine=$(realpath bin/vigilia)
export PATH="$(realpath bin):$PATH"
workspace=$(mktemp -d "$HOME/vigilia-signal.XXXXXX")
cp -a examples/signal-processing/. "$workspace/"
(
    cd "$workspace" || exit
    unset WV_SIGNAL_FAULT
    "$engine" --show-domains --reporting-directory inspection &&
    "$engine" derive --output-directory vigilia &&
    "$engine" --console-type linear --reporting-directory report-pass --output-xml-junit
)
```

Expected: one native passing assertion containing four comparisons, with a
spectrum peak of amplitude one at 2 Hz, mean zero, population variance 0.5,
and four histogram counts 2, 0, 4, 2. Use a new report directory for each run.
The original reference data and generated benchmarks remain untouched by runtime
verification. Review benchmarks against independent expectations before adoption.

To inject a defect into the application (one sample is changed from 1 to 0.25),
without changing the reference or tolerances:

```bash
(
    cd "$workspace" || exit
    WV_SIGNAL_FAULT=1 "$engine" --console-type linear \
        --reporting-directory report-fail --output-xml-junit
    status=$?
    test "$status" -eq 1
)
```

Expected: one failed native assertion, no execution error, four mismatching
comparisons, and the diagnostic figures still generated. A recovery invocation
without `WV_SIGNAL_FAULT` into `report-recovery` should pass.

Find the individual processing results and SVGs:

```bash
find "$workspace/report-fail" \
    \( -name comparison-results.json -o -name artifact-index.json -o -name '*.svg' \)
```

Open individual figures from the retained workspace. The historical
`timelines-document` publisher still selects only one renderable artifact per
case; D7 will generalize publication of multiple figures. D6 will address
artifact integrity, provenance and retention. The example is outside the main
module inventory and is executed by the existing native processing regression.

## Legacy numerical comparison and CPU trace compatibility

The historical `Neurospaces::Tester::Comparators::numerical()` fallback is not
the same contract as the new CSV comparator. It accepts approximately 0.1%
relative difference with respect to the first value passed to it (currently
observed text in the runtime fallback), removes whitespace
from remaining text and aligns unequal sequences by discarding leading entries.
A targeted compatibility test confirms that more than five leading records
can be discarded and a match reported: the intended shift limit is initialized
to five but incremented instead of decremented. D5 deliberately does not change
the historical direct-assertion default. For strict legacy text tests avoid the numerical fallback: use `string_only:
true` and remove forced `numerical_compare` settings at assertion, command and
module levels. Set the project configuration's `numerical_compare` to false
when disabling the global policy; `--no-numerical-compare` alone is not a
reliable override when that configuration enables it. A forced numerical
comparison can take precedence over `string_only`. For numeric table
verification explicitly declare the new comparator. Before
changing the default, characterize project-specific usages, migrate specifications
that depend on tolerant alignment to explicit preprocessing, and validate both
hosted and local regressions. Do not claim a legacy numeric match proves that
all expected and observed records were present.

The existing CPU timeline comparator retains its key-based pairing, millisecond
tolerances and historical epsilon. It now rejects non-finite or nonnumeric
numeric columns, duplicate/repeated column headers, invalid tolerances and
unknown numerical-column overrides as execution errors. A valid unmatched key,
row count or column structure remains a mismatch. Existing synthetic legacy and
current trace self-tests remain in the processing regression. Real multi-period
scheduler recordings have not been supplied for this phase, so physical timing
accuracy on such recordings remains to be validated. No scheduler-specific
terminology is introduced into the generic processing utility.
