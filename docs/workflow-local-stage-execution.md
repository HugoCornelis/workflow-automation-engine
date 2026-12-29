# Local stage execution for `workflow` extensions

Use the ordinary `workflow` command scheduling API for procedures whose
commands and execution roles are known when the workflow is scheduled. A
local procedure may instead need to choose its next command only after
observing the previous command's exit status and recording that outcome.
The `workflow` distribution provides a small Bash runtime for that case. It
is also usable during bootstrap, before the Perl engine and its dependencies
have been installed.

## Interface

Source `bin/workflow-files/local-stage-execution.bash` from a checkout, or
`$datadir/workflow-automation/local-stage-execution.bash` after installation
(the default installation path is
`/usr/local/share/workflow-automation/local-stage-execution.bash`). Bash 4.4
or later is required. The library only defines a function; sourcing it does
not execute stages or install signal traps.

```bash
workflow_run_local_stages DIRECTORY NEXT START FINISH [LABEL]
```

- `DIRECTORY`: an existing, caller-owned, fresh output directory. The
  runtime writes `<stage>.log` (combined stdout/stderr) and
  `<stage>.exit-code.txt` (the observed shell exit status). It refuses
  duplicate identifiers and pre-existing stage log/status files, including
  symbolic links. Concurrent writers are not supported.
- `NEXT`: a function receiving the name of a Bash array. Fill it with the
  next stage identifier followed by its command argument vector, or leave
  it empty to stop successfully dispatching. An identifier must match
  `[a-z][a-z0-9-]{0,79}`. The callback owns selection, dependencies and
  continuation policy, not the runtime.
- `START`: a function receiving the stage identifier before the command
  runs. Prepare any project-specific state and, if needed, durably record
  that the stage has started.
- `FINISH`: a function receiving the identifier and observed exit status,
  after the status file has been written. Record the outcome and update
  any state used by `NEXT`.
- `LABEL`: optional diagnostic prefix (default `Workflow`).

All three callbacks run in the calling Bash shell, not a subshell. They must
explicitly return nonzero on infrastructure errors; do not rely on
`set -e` inside callbacks invoked in conditional contexts. Use a nameref
(`local -n reply=$1`) in `NEXT` to set the supplied array. Names beginning
with `workflow_stage_` are reserved for the runtime's local variables.
Use trusted callbacks and ordinary local command argument vectors; run shell
control flow in a separate `bash -c` script, not with caller-mutating
builtins such as `exit`, `exec`, `cd` or `set`. The runtime is not a sandbox.

An ordinary unsuccessful command is recorded and the next callback is
consulted again. The runtime returns the first nonzero command exit status,
or zero if no command failed. A dispatch, preparation, recording or output
failure stops immediately and returns 125 if no earlier command failed;
otherwise it preserves the first nonzero command status. It never supplies a
made-up successful command outcome. A failed recorder can leave partial or
inconsistent evidence, which must not be accepted as a completed run.

The caller owns overall initialization, signal handling, finalization,
clock/metadata policy and independent verification. If the caller exits on
SIGINT or SIGTERM before observing a completed command, it should record the
stage as interrupted, not fabricate an exit status or duration. The runtime
does not handle asynchronous execution, remote roles, retries, or process-group
termination. It does not replace the ordinary native scheduling API.

## A small example

From the source checkout, run this script in Bash. The first stage fails
with status 7, but the independent second stage still runs. The runtime
returns 7 and retains both observed exit statuses. The example prints the
result and removes the temporary directory.

```bash
source bin/workflow-files/local-stage-execution.bash
output=$(mktemp -d)
index=0

next_stage() {
    local -n reply=$1
    case $index in
        0) reply=(build bash -c 'echo build failed; exit 7') ;;
        1) reply=(inspect printf '%s\n' 'independent inspection') ;;
    esac
    index=$((index + 1))
}

start_stage() { :; }
finish_stage() { printf '%s -> %s\n' "$1" "$2"; }

rc=0
workflow_run_local_stages "$output" next_stage start_stage finish_stage || rc=$?
printf 'Procedure exit: %s\n' "$rc"
cat "$output/build.exit-code.txt" "$output/inspect.exit-code.txt"
rm -rf -- "$output"
```

A project can implement such a script as an ordinary shell workflow, or
schedule it from a Python extension using the existing native API, for
example `execute_command_array(["bash scripts/procedure.sh"],
{'propagate_exit_code': 1})`. The engine still owns scheduling, interaction
inspection and dry-run behavior; the local runtime only runs when the script
is actually executed. Do not start the lifecycle during workflow discovery
or scheduling.

## Integration with CI

`ci/test.sh` supplies the three callbacks and retains its bootstrap and
finalization responsibilities. The CI stage plan and continuation policy
remain in `configured-workflows/ci_stage_plan.py`, and the independent
recorder in `ci/execution_metadata.py` still owns state transitions, monotonic
timing, schema validation and historical evidence verification. Both direct
CI bootstrap and `automation-workflow ci run` exercise this same runtime.
See [CI execution metadata](../ci/EXECUTION.md) and the
[CI engine integration audit](ci-engine-integration-audit.md).
