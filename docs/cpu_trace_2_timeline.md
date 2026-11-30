# `cpu_trace_2_timeline` — canonical ARINC 653 CPU-timeline format

`bin/cpu_trace_2_timeline` is the last stage of vigilia's "CPU timeline"
conversion chain. It folds a scheduler test run's declarative result into a
**deterministic, volatile-field-free** timeline that serves two consumers at
once: the numerical compare (with tolerance) and the figure renderer
(`data_2_figure`). It is an external command, invoked by vigilia the way
`data_2_figure` is; it holds no state and touches no git repository.

## Inputs (auto-detected; override with `--format`)

- **`ftrace`** — an annotated ftrace from a multi-process run
  (`arinc653-trace-annotated-*.txt`). Logical ids (`P0`, `P1`, …) and ARINC
  priorities are read from the trace's
  `# Processes (by ARINC priority, highest first): P0(pid…,prio…), …` header, so
  **no PID reaches the output**. Per-period boundaries come from the recurring
  `arinc653_*` stat events (their first two numbers are the current period start
  and deadline), not only from `setup_new_rt_entity` (which fires once at
  release). Run intervals come from `sched_switch` (switch-in → switch-out). Per-process runs are coalesced across sub-quantum gaps and sub-quantum slivers are dropped (`--coalesce-ms`, default one quantum) to remove startup context-switch noise; real preemption (a non-trivial other-process run between two runs) is preserved.
- **`gaplog`** — a single-process `arinc653-sched-test` log with an
  `Observed >1 ms execution gaps` section.

## Output

Self-describing text: `#` header lines then whitespace-separated columns. All
times are milliseconds **relative to the earliest period start** (never absolute
monotonic clocks). `--quantise-ms` rounds every millisecond value to a step
(default `0.001` = 1 µs; coarsen it to damp run-to-run jitter — a later chain
stage's compare tolerance absorbs the remainder).

### `source: ftrace` — per-process run intervals (a Gantt schedule)

```
# arinc653-timeline v1
# source: ftrace
# columns: process cpu period_index period_start_ms deadline_ms run_start_ms run_end_ms run_ms budget_ms
P0 3 0 0.000 5.000 2.160 5.040 2.880 5.000
P1 3 0 1.000 6.000 5.040 6.022 0.982 5.000
P0 3 1 20.000 25.000 20.091 25.023 4.932 5.000
...
```

| column            | meaning                                                      |
|-------------------|--------------------------------------------------------------|
| `process`         | logical id from the trace header (`P0` = highest ARINC prio) |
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
# arinc653-timeline v1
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
cpu_trace_2_timeline arinc653-trace-annotated-pid179437.txt         # -> stdout
cpu_trace_2_timeline some-run.log -o run.timeline
cat some.log | cpu_trace_2_timeline --format gaplog --quantise-ms 0.1
cpu_trace_2_timeline --selftest                                     # built-in check
```

## Scope

This command only *emits* the timeline (the last chain stage). Dispatch from a
specification's `type` indicator to the vigilia package that runs the chain,
convert-then-compare with configurable tolerances, the Gantt figure type, and the
`descriptor.yml` / directory hierarchy are separate steps in the design document.
A native machine-readable mode in `arinc653-sched-test` remains an optional future
input instead of folding ftrace.
