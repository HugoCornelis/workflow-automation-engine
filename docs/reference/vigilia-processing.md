# Processing and parameterized verification reference

[Reference index](README.md) · [Publications and experiments](vigilia-publication.md)

The normal specification, selection and verification lifecycle remains the
basis for derived verification. Processing can transform an acquired artifact,
compare it against a committed reference, or render diagnostics. A figure is
not itself the assertion result; an error is not a mismatch. Reference
derivation and runtime verification are distinct operations.

## Find the contract

| Task | Source of current technical detail |
| --- | --- |
| Write a conversion, use a program and literal template arguments | [Conversion reference](../../CONVERSIONS.md) |
| Define identity, artifact freshness, expected and observed input | [Case and artifact identity](../../CONVERSIONS.md#case-and-artifact-identity) |
| Compare at several points without losing an earlier failure | [Ordered comparison checkpoints](../../CONVERSIONS.md#ordered-comparison-checkpoints-d3) |
| Branch, join or reuse artifacts | [Named graphs](../../CONVERSIONS.md#named-artifact-graphs-d4) |
| Use numerical, CPU and statistical processing utilities | [Utilities](../vigilia-processing-utilities.md), [CPU timeline](../cpu_trace_2_timeline.md) |
| Retain exact consumed benchmarks and observed artifacts | [Provenance and retention](../../CONVERSIONS.md#processing-provenance-and-retention-d6) |
| Inspect declared processing domains | [Domain inspection](../../CONVERSIONS.md#inspect-processing-domains) |
| Declare and bind typed processing parameters | [D9a](../vigilia-processing-pipelines.md#513-d9a-typed-processing-parameters) |
| Declare application parameters | [D9b](../vigilia-processing-pipelines.md#514-d9b-typed-application-parameters) |
| Configure presentation defaults separately | [D9c](../vigilia-processing-pipelines.md#515-d9c-typed-presentation-parameters) |
| Maintain parameter-indexed reference artifacts | [D10a](../vigilia-processing-pipelines.md#516-d10a-parameter-indexed-reference-identity) |
| Override typed values at invocation | [D10b](../vigilia-processing-pipelines.md#517-d10b-explicit-invocation-time-parameter-overrides) |
| Run bounded independent configurations | [D10c](../vigilia-processing-pipelines.md#518-d10c-bounded-declarative-parameter-sweeps) |

Follow the [processing architecture and implementation chronology](../vigilia-processing-pipelines.md)
for the design rationale and explicit limitations. The historical illustrative
declaration is not an implemented schema. Use the actual interface in the
conversion reference and implemented contracts.

## Practical exercises

- [CPU scheduling](../tutorials/cpu-scheduling-verification.md): normalize gaps and compare timelines.
- [Signal processing](../tutorials/signal-processing-verification.md): waveform, spectrum,
  histograms, reference identity and typed parameters.
- [Statistical verification](../tutorials/statistical-verification.md): metadata and distributions.
- [Signal sweep](../demos/signal-parameter-sweep.md): independently derived
  benchmark sets, passing and deliberately faulty sweeps.

Inspect declarations before executing code, keep reference production
independent from the tested application, and retain separate native reports.
