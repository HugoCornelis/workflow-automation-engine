# `cpu_trace_2_timeline` — canonical CPU timeline format

`bin/cpu_trace_2_timeline` is a derivation stage in `vigilia`'s CPU scheduling
conversion chain, one domain-specific application of the
[generic processing infrastructure](vigilia-processing-pipelines.md). It folds
a scheduler test run's recorded result into a
**deterministic, volatile-field-free** timeline that serves two consumers at
once: the numerical compare (with tolerance) and the figure renderer
(`cpu_timeline_2_figure`). It is an external processing command; it holds no
state and touches no Git repository.

## Inputs (auto-detected; override with `--format`)

- **`ftrace`** — an annotated ftrace from a multi-process run
  (`scheduler-trace-annotated-*.txt`, for example). Logical ids (`P0`, `P1`, …)
  and scheduling priorities are read from the trace's
  `# Processes (by priority, highest first): P0(pid…,prio…), …` header, so
  **no PID reaches the output**. For the currently supported ARINC 653 trace
  dialect, per-period boundaries come from recurring `arinc653_*` statistic
  events (their first two numbers are the current period start and deadline).
  The one-time `setup_new_rt_entity` release event alone is not sufficient
  to describe recurring periods. Run intervals come from `sched_switch`
  (switch-in → switch-out). Per-process runs on the same CPU are coalesced
  across gaps at most `--coalesce-ms` (default 0.1 ms); runs shorter than that
  threshold are dropped to remove startup context-switch noise. Longer gaps
  are preserved.
- **`gaplog`** — a single-process `arinc653-sched-test` log with an
  `Observed >1 ms execution gaps` section.

## Output

Self-describing text: `#` header lines then whitespace-separated columns. All
times are milliseconds **relative to the earliest period start** (never absolute
monotonic clocks). `--quantise-ms` rounds every millisecond value to a step
(default `0.001` = 1 µs; coarsen it to damp run-to-run jitter — the subsequent comparison tolerance can absorb the remainder).

### `source: ftrace` — per-process run intervals (a Gantt schedule)

```
# timeline v1
# source: ftrace
# columns: process cpu period_index period_start_ms deadline_ms run_start_ms run_end_ms run_ms budget_ms
P0 3 0 0.000 5.000 2.160 5.040 2.880 5.000
P1 3 0 1.000 6.000 5.040 6.022 0.982 5.000
P0 3 1 20.000 25.000 20.091 25.023 4.932 5.000
...
```

| column            | meaning                                                      |
|-------------------|--------------------------------------------------------------|
| `process`         | logical id from the trace header (`P0` = highest scheduling priority) |
| `cpu`             | CPU the interval ran on                                       |
| `period_index`    | 0-based period number for that process                       |
| `period_start_ms` | start of the process's period (relative)                     |
| `deadline_ms`     | the period's deadline (relative; = period_start + budget)    |
| `run_start_ms`    | when the process was switched in                             |
| `run_end_ms`      | when it was switched out                                     |
| `run_ms`          | `run_end_ms − run_start_ms`                                  |
| `budget_ms`       | configured `rt_runtime`                                      |

Rows are sorted by `run_start_ms`, then `process`. A process preempted and
resumed within a period yields more than one row for that `period_index`.

### `source: gaplog` — the single-process gap series

```
# timeline v1
# source: gaplog
# params: cpu=1 priority=80 runtime_ms=5 deadline_ms=5 period_ms=20
# columns: gap_index gap_ms
0 15.125
1 15.135
...
```

The `# params:` line echoes the (stable, configured) test options. The raw log's
`sample timeline` value is intentionally dropped: it is volatile, absent for
`gap[00]`, and derivable from the period.

## Usage

```
cpu_trace_2_timeline scheduler-trace-annotated.txt         # -> stdout
cpu_trace_2_timeline some-run.log -o run.timeline
cat some.log | cpu_trace_2_timeline --format gaplog --quantise-ms 0.1
cpu_trace_2_timeline --selftest                                     # built-in check
```

## Scope

This command only *emits* the canonical timeline; comparison and graphical
rendering are separate steps. See [the current conversion interface](../CONVERSIONS.md)
for chain declarations, tolerance configuration and artifact descriptors. The
source dialect is distinct from the output format: actual ARINC 653 event names
and the `arinc653-sched-test` input program are retained where they identify
external formats or applications. A native machine-readable scheduler output or
an additional trace adapter could provide another input representation. The
[processing roadmap](vigilia-processing-pipelines.md#45-cpu-scheduling-baseline-and-naming)
records the earlier ftrace self-test failure and its D0/D1 correction. The synthetic
ftrace and gap-log self-tests now pass; a representative real multi-period
recording still needs validation. The executable
[CPU scheduling tutorial](tutorials/cpu-scheduling-verification.md) demonstrates
the gap-log path through native graph verification and publication.
