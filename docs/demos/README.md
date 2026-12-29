# Demonstrations

The `automation-workflow demo` target introduces the relationship between
process knowledge, product knowledge, independent verification, and
publishable results. The demonstrations use the actual `workflow` and `vigilia`
engines, specifications, validators, and publishers. They do not execute
simulated test reports or substitute synthetic verdicts for native evidence.
The sample workloads are deterministic and deliberately small.

## Discover, preview and launch

Install the native tools and the source automation configuration as described
in the [installation guide](../installation.md). From the repository checkout:

```bash
automation-workflow --help-workflows | grep ' demo '
automation-workflow demo signal_sweep --help
automation-workflow demo signal_sweep --dry-run -- --trusted --show
automation-workflow demo signal_sweep -- --trusted --show
```

Generate the introductory PDF directly from the target documentation and its
operation help pages:

```bash
automation-workflow builtin manual demo
```

The builtin manual uses its normal PDF dependencies and viewer. To generate
only its RST source, without Pandoc or opening a viewer:

```bash
automation-workflow builtin manual demo -- --no-output-pdf --no-view --no-include-interactions
```

The manual resides in the automation configuration's volatile data, under
`dynamically-generated-manuals/`. No demo runs to generate the manual.

## Available demonstrations

| Workflow | What it demonstrates | Detailed procedure |
| --- | --- | --- |
| `demo integrated_engineering` | Python workflow build, independent specification, intentional failure, recovery, native reports and sealed evidence | [Integrated engineering](../tutorials/integrated-engineering-example.md) |
| `demo cpu_scheduling` | Synthetic gap logs, normalized scheduling timeline, comparison and figures | [CPU scheduling](../tutorials/cpu-scheduling-verification.md) |
| `demo signal_processing` | Typed parameters, waveform / spectrum / statistical graph, residual diagnostics and specification/evidence dossier | [Signal processing](../tutorials/signal-processing-verification.md) |
| `demo statistical_verification` | Metadata filtering, latency statistics, histograms and interactive tables | [Statistical processing](../tutorials/statistical-verification.md) |
| `demo signal_sweep` | Indexed references, two sweeps (pass and verified mismatch), exact retained configuration navigation, portable packages | [Signal sweep](signal-parameter-sweep.md) |
| `demo approved_execution` | Reviewed catalog and workspace, approved point selection, fresh request verification, publication | [Approved execution](signal-parameter-sweep.md#4-alternative-sequence-explicitly-approve-and-request-a-fresh-run) |
| `demo retained_collection` | Index and explore independent passing, failing and approved experiments; optionally use the local browser explorer, review an approved proposal and explicitly authorize trusted local execution | [Collection demo](retained-collection.md) |

All demonstrations require explicit `--trusted` authorization after reviewing
the corresponding code. This is ordinary local execution, not a sandbox.
No Docker, network, real-time hardware or AI service is required. The
integrated engineering example additionally needs a C compiler and installed
report tools. Its outputs are native evidence, not a generated HTML publication.

Examples:

```bash
automation-workflow demo integrated_engineering -- --trusted
automation-workflow demo cpu_scheduling -- --trusted --show
automation-workflow demo signal_processing -- --trusted --show
automation-workflow demo statistical_verification -- --trusted --show
automation-workflow demo signal_sweep -- --trusted --workspace "$HOME/signal-sweep-demo" --show
automation-workflow demo approved_execution -- --trusted --point half --show
automation-workflow demo retained_collection -- --trusted --show
```

The launcher creates and prints a fresh retained directory under HOME unless
`--workspace` identifies a new or empty directory with an existing parent.
No invocation resumes or overwrites a previous experiment. The three
domain-specific demonstrations reuse the existing marked tutorial sequences
and accept the tutorial prefix option `--through inspect|reference|verification|publication`.
The signal sweep and approved execution demonstrations execute distinct
marked sequences of the same sweep document. They prepare their own indexed
references; neither requires a preceding tutorial or an existing sweep.
The retained collection demo composes both procedures into a new workspace,
then indexes and publishes their independent outcomes and creates compatible waveform and spectrum comparisons without executing them again. It also prepares a pinned SQLite query snapshot and demonstrates offline metadata pagination and exact point selection. It also materializes one validated observation on demand and verifies pinned cache reuse.

Use `--show` only if a desktop browser is available. If absent, the launcher
prints the full paths and quoted `xdg-open` commands. A browser error does
not change verification evidence already retained. The sweep demo has two
publications; `--show` opens only the passing one. See the [five exploration
steps](signal-parameter-sweep.md#five-exploration-steps) to examine both.
When the intentional defect does not produce the expected native mismatch,
or validation fails, the demo stops and retains the workspace for diagnosis.

## Beyond the demonstrations

An interactive filter is a read-only query over observed configurations.
It does not express exhaustive coverage or permit a new application execution.
For large sweeps, see the [scaling roadmap](../vigilia-processing-publication.md#scaling-parameter-space-exploration).
Portable publications remain read-only; they cannot execute an application.
The optional local collection explorer can browse retained evidence, prepare reviewed
proposals and, only when the operator explicitly enables trusted execution, admit
an exact approved point after separate confirmation. Validated new request evidence
can be incorporated into a new collection epoch; the earlier epoch remains unchanged.
This loopback service is not a hosted service, authentication system or sandbox.
See [the collection demo](retained-collection.md) for the complete sequence.
