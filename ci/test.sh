#!/usr/bin/env bash
# Shared entry point for GitHub Actions, GitLab CI and local validation.
set -euo pipefail

usage() {
    printf 'Usage: VIGILIA_TEST_PROFILE=smoke|regression|full %s [--test-only] [--focused] [--continue-independent]\n' "$0" >&2
    printf '   or: VIGILIA_REGEX_SELECTOR=REGEX %s [--test-only] [--focused] [--continue-independent]\n' "$0" >&2
}

build=1
focused=0
continue_independent=${VIGILIA_CONTINUE_INDEPENDENT:-0}
if [[ $continue_independent != 0 && $continue_independent != 1 ]]; then
    echo 'VIGILIA_CONTINUE_INDEPENDENT must be 0 or 1' >&2
    exit 2
fi
while (( $# )); do
    case $1 in
        --test-only) build=0 ;;
        --focused) focused=1 ;;
        --continue-independent) continue_independent=1 ;;
        *) usage; exit 2 ;;
    esac
    shift
done
if (( focused )) && [[ -n ${VIGILIA_TEST_PROFILE:-} ]]; then
    echo '--focused requires explicit selection, not a CI profile' >&2
    exit 2
fi
# Profile selection is opt-in for the shared CI interface. The previous
# explicit-regex invocation remains supported for focused reruns and probes.
case "${VIGILIA_TEST_PROFILE:-}" in
    smoke|regression)
        VIGILIA_REGEX_SELECTOR=${VIGILIA_REGEX_SELECTOR:-'.*'}
        ;;
    full)
        if [[ -n ${VIGILIA_EXACT_MODULE:-} ]]; then
            echo 'Full suite must not be narrowed by VIGILIA_EXACT_MODULE' >&2
            exit 2
        fi
        if [[ "${VIGILIA_ALLOW_FULL:-0}" != 1 ]]; then
            echo 'Full suite requires VIGILIA_ALLOW_FULL=1 on an isolated Docker runner' >&2
            exit 2
        fi
        VIGILIA_REGEX_SELECTOR=${VIGILIA_REGEX_SELECTOR:-'.*'}
        ;;
    '')
        if [[ -z ${VIGILIA_EXACT_MODULE:-} ]]; then
            : "${VIGILIA_REGEX_SELECTOR:?Set VIGILIA_TEST_PROFILE or an explicit regex selector}"
        elif [[ -n ${VIGILIA_REGEX_SELECTOR:-} ]]; then
            echo 'Choose either VIGILIA_EXACT_MODULE or VIGILIA_REGEX_SELECTOR' >&2
            exit 2
        else
            VIGILIA_REGEX_SELECTOR='.*'  # retained for CI environment metadata
        fi
        ;;
    *)
        echo "Unsupported VIGILIA_TEST_PROFILE: $VIGILIA_TEST_PROFILE" >&2
        exit 2
        ;;
esac
if (( EUID == 0 )); then
    echo 'Run the test harness as a non-root user.' >&2
    exit 2
fi

cd -- "$(dirname -- "$0")/.."
export LC_ALL=C.UTF-8 TERM=dumb VIGILIA_CI=1 VIGILIA_REGEX_SELECTOR
export VIGILIA_EXACT_MODULE="${VIGILIA_EXACT_MODULE:-}"
export VIGILIA_TEST_PROFILE="${VIGILIA_TEST_PROFILE:-}"
export NEUROSPACES_HARNESS_OPTION_EMAIL=0

# Separate evidence from every invocation; never reuse an older report.
results_root=${CI_RESULTS_DIR:-"$PWD/ci-results"}
mkdir -p -- "$results_root"
results_root=$(cd -- "$results_root" && pwd -P)
run_dir=$(mktemp -d "$results_root/run.XXXXXX")
export VIGILIA_REPORT_DIR="$run_dir/report"
mkdir -- "$VIGILIA_REPORT_DIR"
check_started=0
execution_ready=0
execution_metadata() {
    python3 ci/execution_metadata.py "$run_dir" "$@"
}

collect() {
    local rc=$? f
    trap - EXIT
    set +e
    rm -f -- "$run_dir/.next-stage" || { (( rc != 0 )) || rc=1; }
    if (( check_started )); then
        for f in run_harness.sh.log run_harness.sh.trs test-suite.log; do
            if [[ -f "$f" ]]; then
                cp -- "$f" "$run_dir/" || { (( rc != 0 )) || rc=1; }
            elif (( rc == 0 )); then
                printf 'Missing Automake evidence: %s\n' "$f" >&2
                rc=1
            fi
        done
    fi
    printf '%s\n' "$rc" > "$run_dir/exit-code.txt" || { (( rc != 0 )) || rc=1; }
    if (( execution_ready )); then
        if ! execution_metadata finalize "$rc"; then
            (( rc != 0 )) || rc=1
            printf '%s\n' "$rc" > "$run_dir/exit-code.txt"
            printf 'Cannot finalize CI execution metadata\n' >&2
        fi
    fi
    printf 'CI result: %s; evidence: %s\n' "$rc" "$run_dir"
    if (( rc != 0 && check_started )); then
        # Stage logs show the failure boundary, not the native assertions.
        # Print paths only: command output and diffs can contain secrets.
        printf 'CI native test diagnostics (review before sharing):\n' >&2
        for f in run_harness.sh.log test-suite.log report/report.yml report/results.jsonl report/junit.xml report/run.json; do
            if [[ -f "$run_dir/$f" ]]; then
                printf '  %s\n' "$run_dir/$f" >&2
            fi
        done
    fi
    exit "$rc"
}
trap collect EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

printf 'CI evidence: %s\n' "$run_dir"
{
    git rev-parse HEAD
    uname -a
    cat /etc/os-release
    printf 'Profile: %s\nSelector: %s\nBuild and install: %s\n' \
        "${VIGILIA_TEST_PROFILE:-<explicit regex>}" "$VIGILIA_REGEX_SELECTOR" "$build"
} > "$run_dir/environment.txt"
execution_options=()
if (( continue_independent )); then
    execution_options+=(--continue-independent)
fi
execution_metadata init --build "$build" --focused "$focused" "${execution_options[@]}"
execution_ready=1

# The checkout supplies the same local stage execution runtime available to
# installed workflow shell plugins. No installed engine is needed to bootstrap.
source bin/workflow-files/local-stage-execution.bash

ci_next_stage() {
    local -n ci_dispatch_result=$1
    local -a ci_dispatch=()
    execution_metadata next > "$run_dir/.next-stage" || return 1
    mapfile -d '' -t ci_dispatch < "$run_dir/.next-stage" || return 1
    rm -f -- "$run_dir/.next-stage" || return 1
    if (( ${#ci_dispatch[@]} == 0 )); then
        ci_dispatch_result=()
        return 0
    fi
    if (( ${#ci_dispatch[@]} < 3 )); then
        echo 'Invalid CI stage dispatch' >&2
        return 1
    fi
    case ${ci_dispatch[0]} in
        preliminary|gate|report) ;;
        *) echo 'Invalid CI stage group' >&2; return 1 ;;
    esac
    ci_dispatch_result=("${ci_dispatch[@]:1}")
}

ci_start_stage() {
    local stage=$1
    if [[ $stage == make-check ]]; then
        # Clear generated outputs only immediately before this run so early
        # build failures cannot collect stale evidence.
        rm -f -- run_harness.sh.log run_harness.sh.trs test-suite.log || return 1
    fi
    execution_metadata start "$stage" || return 1
    if [[ $stage == make-check ]]; then
        check_started=1
    fi
    return 0
}

ci_finish_stage() {
    execution_metadata finish "$@"
}

# The plan determines eligibility/continuation; the runtime executes and
# observes commands; the CI recorder independently validates transitions.
# The caller retains the EXIT/INT/TERM traps and finalization of CI evidence.
rc=0
workflow_run_local_stages "$run_dir" ci_next_stage ci_start_stage ci_finish_stage CI || rc=$?
exit "$rc"
