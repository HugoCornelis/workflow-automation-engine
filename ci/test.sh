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
execution_record_failed=0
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

run_step() {
    local stage=$1 rc=0
    shift
    if ! execution_metadata start "$stage"; then
        execution_record_failed=1
        return 125
    fi
    printf 'CI stage: %s\n' "$stage"
    "$@" > "$run_dir/$stage.log" 2>&1 || rc=$?
    if ! printf '%s\n' "$rc" > "$run_dir/$stage.exit-code.txt"; then
        execution_record_failed=1
        (( rc != 0 )) || rc=125
        printf 'Cannot record status for stage: %s\n' "$stage" >&2
        return "$rc"
    fi
    if ! execution_metadata finish "$stage" "$rc"; then
        execution_record_failed=1
        (( rc != 0 )) || rc=125
        printf 'Cannot record execution metadata for stage: %s\n' "$stage" >&2
    fi
    if (( rc != 0 )); then
        printf 'CI stage failed: %s (exit %s); see %s/%s.log\n' \
            "$stage" "$rc" "$run_dir" "$stage" >&2
    fi
    return "$rc"
}

# Dispatch from the same plan used to initialize the execution record.
# Keep bootstrap, exit policy, sidecars and Automake collection in the harness.
# The recorder evaluates dependencies; no command inventory or dependency
# graph is maintained here. Read argv without eval or word splitting.
first_rc=0
while :; do
    if ! execution_metadata next > "$run_dir/.next-stage"; then
        printf 'Cannot select next CI stage\n' >&2
        (( first_rc != 0 )) || first_rc=125
        exit "$first_rc"
    fi
    mapfile -d '' -t next < "$run_dir/.next-stage"
    rm -f -- "$run_dir/.next-stage"
    if (( ${#next[@]} == 0 )); then
        break
    fi
    if (( ${#next[@]} < 3 )); then
        echo 'Invalid CI stage dispatch' >&2
        exit 125
    fi
    group=${next[0]}
    stage=${next[1]}
    case $group in
        preliminary|gate|report) ;;
        *) echo 'Invalid CI stage group' >&2; exit 125 ;;
    esac
    if [[ $stage == make-check ]]; then
        # Clear generated outputs only immediately before this run so early
        # build failures cannot collect stale evidence.
        rm -f -- run_harness.sh.log run_harness.sh.trs test-suite.log
        check_started=1
    fi
    rc=0
    run_step "$stage" "${next[@]:2}" || rc=$?
    if (( rc != 0 && first_rc == 0 )); then
        first_rc=$rc
    fi
    # If recording itself failed, further stages cannot safely use the live
    # record as an execution authority. Stop without manufacturing outcomes.
    if (( execution_record_failed )); then
        exit "$first_rc"
    fi
    if (( rc != 0 )); then
        case $group in
            preliminary) if (( ! continue_independent )); then exit "$first_rc"; fi ;;
            gate) exit "$first_rc" ;;
            report) ;; # Independent validation and sealing may still run.
        esac
    fi
done
exit "$first_rc"
