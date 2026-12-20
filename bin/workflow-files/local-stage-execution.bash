# Local serial execution lifecycle for workflow shell plugins and bootstrap.
# Source this file in Bash (4.4 or newer); it does not change shell options
# or traps. See docs/workflow-local-stage-execution.md for the contract.

# workflow_run_local_stages DIRECTORY NEXT START FINISH [LABEL]
# NEXT receives the name of an array to fill with (stage-id argv...). An
# empty array means no more work. START receives stage-id, FINISH receives
# stage-id and observed exit status. Nonzero callback status is a lifecycle
# failure, not a command outcome. All callbacks run in the calling shell.
workflow_run_local_stages()
{
    if (( $# < 4 || $# > 5 )); then
        echo 'Usage: workflow_run_local_stages DIRECTORY NEXT START FINISH [LABEL]' >&2
        return 125
    fi
    local workflow_stage_directory=$1 workflow_stage_next=$2
    local workflow_stage_start=$3 workflow_stage_finish=$4 workflow_stage_label=${5:-Workflow}
    local workflow_stage_id workflow_stage_log workflow_stage_status workflow_stage_fd
    local workflow_stage_rc=0 workflow_stage_first_rc=0
    local -a workflow_stage_argv=()
    local -A workflow_stage_seen=()
    if [[ ! -d $workflow_stage_directory ]]; then
        printf '%s: missing stage output directory: %s\n' "$workflow_stage_label" "$workflow_stage_directory" >&2
        return 125
    fi
    # Make the path independent of working-directory changes in callbacks.
    workflow_stage_directory=$(cd -- "$workflow_stage_directory" && pwd -P) || return 125
    while :; do
        workflow_stage_argv=()
        if ! "$workflow_stage_next" workflow_stage_argv; then
            printf '%s: cannot select next stage\n' "$workflow_stage_label" >&2
            return "$(( workflow_stage_first_rc != 0 ? workflow_stage_first_rc : 125 ))"
        fi
        (( ${#workflow_stage_argv[@]} )) || return "$workflow_stage_first_rc"
        if (( ${#workflow_stage_argv[@]} < 2 )) || [[ -z ${workflow_stage_argv[1]} ]]; then
            printf '%s: invalid stage dispatch\n' "$workflow_stage_label" >&2
            return "$(( workflow_stage_first_rc != 0 ? workflow_stage_first_rc : 125 ))"
        fi
        workflow_stage_id=${workflow_stage_argv[0]}
        if [[ ! $workflow_stage_id =~ ^[a-z][a-z0-9-]{0,79}$ ]]; then
            printf '%s: invalid stage identifier: %s\n' "$workflow_stage_label" "$workflow_stage_id" >&2
            return "$(( workflow_stage_first_rc != 0 ? workflow_stage_first_rc : 125 ))"
        fi
        workflow_stage_log=$workflow_stage_directory/$workflow_stage_id.log
        workflow_stage_status=$workflow_stage_directory/$workflow_stage_id.exit-code.txt
        if [[ ${workflow_stage_seen[$workflow_stage_id]+present} || -e $workflow_stage_log || -L $workflow_stage_log || -e $workflow_stage_status || -L $workflow_stage_status ]]; then
            printf '%s: duplicate stage or existing output: %s\n' "$workflow_stage_label" "$workflow_stage_id" >&2
            return "$(( workflow_stage_first_rc != 0 ? workflow_stage_first_rc : 125 ))"
        fi
        workflow_stage_seen[$workflow_stage_id]=1
        # Open the log before announcing a start. Failure to open the log is
        # an infrastructure failure, not an observed command exit status.
        if ! exec {workflow_stage_fd}> "$workflow_stage_log"; then
            printf '%s: cannot open stage log: %s\n' "$workflow_stage_label" "$workflow_stage_log" >&2
            return "$(( workflow_stage_first_rc != 0 ? workflow_stage_first_rc : 125 ))"
        fi
        if ! "$workflow_stage_start" "$workflow_stage_id"; then
            exec {workflow_stage_fd}>&-
            printf '%s: cannot start stage: %s\n' "$workflow_stage_label" "$workflow_stage_id" >&2
            return "$(( workflow_stage_first_rc != 0 ? workflow_stage_first_rc : 125 ))"
        fi
        printf '%s stage: %s\n' "$workflow_stage_label" "$workflow_stage_id"
        workflow_stage_rc=0
        # Preserve argv literally. No eval, background execution, pipeline or
        # command substitution: the caller's signal traps remain authoritative.
        command -- "${workflow_stage_argv[@]:1}" >&"$workflow_stage_fd" 2>&1 || workflow_stage_rc=$?
        if (( workflow_stage_rc != 0 && workflow_stage_first_rc == 0 )); then
            workflow_stage_first_rc=$workflow_stage_rc
        fi
        if ! exec {workflow_stage_fd}>&-; then
            return "$(( workflow_stage_first_rc != 0 ? workflow_stage_first_rc : 125 ))"
        fi
        # Retain the independently observed status before notifying the recorder.
        # Never dispatch further stages if either recording operation fails.
        if [[ -e $workflow_stage_status || -L $workflow_stage_status ]] ||
            ! printf '%s\n' "$workflow_stage_rc" > "$workflow_stage_status"; then
            printf '%s: cannot record status for stage: %s\n' "$workflow_stage_label" "$workflow_stage_id" >&2
            return "$(( workflow_stage_first_rc != 0 ? workflow_stage_first_rc : 125 ))"
        fi
        if ! "$workflow_stage_finish" "$workflow_stage_id" "$workflow_stage_rc"; then
            printf '%s: cannot finish stage: %s\n' "$workflow_stage_label" "$workflow_stage_id" >&2
            return "$(( workflow_stage_first_rc != 0 ? workflow_stage_first_rc : 125 ))"
        fi
        if (( workflow_stage_rc != 0 )); then
            printf '%s stage failed: %s (exit %s); see %s\n' \
                "$workflow_stage_label" "$workflow_stage_id" "$workflow_stage_rc" "$workflow_stage_log" >&2
        fi
    done
}
