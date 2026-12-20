#!/usr/bin/env bash
# Run independently selected Docker-based Vigilia modules in one CI job.
# The regular ci/test.sh entry point remains responsible for build, execution,
# report validation, and the positive-test-count quality gate.
set -euo pipefail

usage() {
    printf 'Usage: %s [--test-only] [--module PATH ...]\n' "$0" >&2
    printf '  Or set VIGILIA_DOCKER_MODULES to comma-separated module paths.\n' >&2
    printf '  Or set VIGILIA_DOCKER_MODULES_FILE to a newline-delimited list.\n' >&2
    printf '  Without a selection, the focused suite deliberately does not run.\n' >&2
}

test_only=0
declare -a command_line_modules=()
while (( $# )); do
    case $1 in
        --test-only) test_only=1; shift ;;
        --module)
            if (( $# < 2 )); then usage; exit 2; fi
            command_line_modules+=("$2")
            shift 2
            ;;
        *) usage; exit 2 ;;
    esac
done

cd -- "$(dirname -- "$0")/.."
repository_root=$PWD
modules_file=${VIGILIA_DOCKER_MODULES_FILE:-"$repository_root/ci/docker-suite.modules"}
# Accept exactly one selection source. All sources share the same strict path
# validation, so manual CI input cannot be interpreted as shell commands.
declare -a raw_modules=()
if (( ${#command_line_modules[@]} )) &&
   [[ -n ${VIGILIA_DOCKER_MODULES:-}${VIGILIA_DOCKER_MODULES_FILE:-} ]]; then
    echo 'Use only one of --module, VIGILIA_DOCKER_MODULES, or VIGILIA_DOCKER_MODULES_FILE.' >&2
    exit 2
fi
if [[ -n ${VIGILIA_DOCKER_MODULES:-} && -n ${VIGILIA_DOCKER_MODULES_FILE:-} ]]; then
    echo 'Use only one Docker module selection source.' >&2
    exit 2
fi
if (( ${#command_line_modules[@]} )); then
    raw_modules=("${command_line_modules[@]}")
elif [[ -n ${VIGILIA_DOCKER_MODULES:-} ]]; then
    # GitHub workflow_dispatch and GitLab pipeline variables accept a simple
    # comma-separated list, independent of a tracked module-selection file.
    selection=${VIGILIA_DOCKER_MODULES//$'\n'/,}
    if [[ $selection == ,* || $selection == *, || $selection == *,,* ]]; then
        echo 'Empty Docker suite module path in selection.' >&2
        exit 2
    fi
    IFS=, read -r -a raw_modules <<< "$selection"
else
    if [[ ! -f $modules_file ]]; then
        printf 'Missing Docker suite module list: %s\n' "$modules_file" >&2
        exit 2
    fi
    while IFS= read -r module || [[ -n $module ]]; do
        [[ $module =~ ^[[:space:]]*(#|$) ]] && continue
        raw_modules+=("$module")
    done < "$modules_file"
fi

# Require an explicit selection. The core-only Vigilia inventory validates
# the entire request before any Docker or build side effects. It deliberately
# does not load test/configuration code: bundled Perl dependencies may not yet
# be installed. Keep the requested order for isolated execution.
if (( ${#raw_modules[@]} == 0 )); then
    echo 'Docker suite requires at least one explicitly selected module (--module, VIGILIA_DOCKER_MODULES or VIGILIA_DOCKER_MODULES_FILE).' >&2
    exit 2
fi
inventory_args=()
for module in "${raw_modules[@]}"; do
    inventory_args+=("--module=$module")
done
selection=$(bin/vigilia-modules "${inventory_args[@]}") || exit 2
mapfile -t modules <<< "$selection"
if (( ${#modules[@]} != ${#raw_modules[@]} )); then
    echo 'Incomplete Docker suite module inventory' >&2
    exit 2
fi

results_root=${CI_RESULTS_DIR:-"$repository_root/ci-results"}
mkdir -p -- "$results_root"
results_root=$(cd -- "$results_root" && pwd -P)
suite_parent="$results_root/docker-suite"
mkdir -p -- "$suite_parent"
suite_root=$(mktemp -d "$suite_parent/run.XXXXXX")
printf 'Docker suite evidence: %s\n' "$suite_root"

# The suite is serial. Existing Docker specifications may reuse container and
# network names; never run two of these modules concurrently in one daemon.
if ! docker info > "$suite_root/docker-preflight.log" 2>&1; then
    cat "$suite_root/docker-preflight.log" >&2
    echo 'Docker daemon is unavailable; no modules executed.' >&2
    exit 2
fi

printf 'module\tstatus\texit_code\tevidence\n' > "$suite_root/summary.tsv"
# Reuse the generic local lifecycle for serial execution, observed status,
# logging and refusal to continue after lifecycle errors. Docker policy and
# the per-module evidence layout stay here, not in the workflow runtime.
source bin/workflow-files/local-stage-execution.bash
failed=0
index=0
completed=0
trap 'exit 130' INT
trap 'exit 143' TERM

docker_suite_next() {
    local -n dispatch=$1
    dispatch=()
    (( index < ${#modules[@]} )) || return 0
    module=${modules[index]}
    index=$((index + 1))
    directory_name=$(printf '%02d-%s' "$index" "${module//\//_}") || return 1
    module_root="$suite_root/$directory_name"
    local -a args=(--focused)
    if (( test_only || index > 1 )); then
        args+=(--test-only)
    fi
    # An inherited regex must not conflict with or narrow exact selection.
    dispatch=("module-$index" env -u VIGILIA_REGEX_SELECTOR
              VIGILIA_TEST_PROFILE='' "VIGILIA_EXACT_MODULE=$module"
              "CI_RESULTS_DIR=$module_root" ./ci/test.sh "${args[@]}")
}

docker_suite_start() {
    local stage=$1
    mkdir -- "$module_root" || return 1
    printf '%s\n' "$module" > "$module_root/module.txt" || return 1
    # selector.txt now records the actual exact selector, not a legacy regex.
    printf '%s\n' "$module" > "$module_root/selector.txt" || return 1
    # The runtime has already opened its log. Retain the established per-module
    # console path even if interrupted, without a symlink or extra live writer.
    ln -- "$suite_root/$stage.log" "$module_root/console.log" || return 1
    printf 'Docker suite %d/%d: %s\n' "$index" "${#modules[@]}" "$module" || return 1
    # A previous module may have left this legacy container name in use.
    # Absence is normal; cleanup and diagnostic failures remain best-effort.
    docker container rm -f vigilia_test_container \
        > "$module_root/docker-cleanup.log" 2>&1 || true
    return 0
}

docker_suite_finish() {
    local stage=$1 rc=$2 status
    # Preserve diagnostics before the next module reuses Docker resources.
    docker ps -a > "$module_root/docker-containers.log" 2>&1 || true
    docker network ls > "$module_root/docker-networks.log" 2>&1 || true
    docker image ls > "$module_root/docker-images.log" 2>&1 || true
    docker logs vigilia_test_container > "$module_root/docker-container.log" 2>&1 || true
    if (( rc == 0 )); then
        status=PASS
    else
        status=FAIL
        failed=1
        tail -n 40 "$module_root/console.log" >&2 || true
    fi
    printf '%s\t%s\t%d\t%s\n' "$module" "$status" "$rc" "$directory_name" \
        >> "$suite_root/summary.tsv" || return 1
    printf 'Docker suite %-4s %s (exit %d; %s)\n' \
        "$status" "$module" "$rc" "$module_root" || return 1
    completed=$((completed + 1))
    return 0
}

rc=0
workflow_run_local_stages "$suite_root" docker_suite_next docker_suite_start docker_suite_finish 'Docker suite' || rc=$?
cat "$suite_root/summary.tsv"
# Retain the suite's public aggregate status (1 for any failed module).
# An incomplete lifecycle is an infrastructure error, not a passed suite.
if (( completed != ${#modules[@]} || (rc != 0 && failed == 0) )); then
    echo 'Docker suite lifecycle incomplete; see retained evidence.' >&2
    exit 2
fi
exit "$failed"
