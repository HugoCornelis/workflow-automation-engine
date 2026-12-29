#!/usr/bin/env bash
# Hosted integration regression for the exact-path Vigilia selector.
# This is deliberately non-executing inspection: a developer can run it on a
# machine with the required Perl modules without provisioning test containers.
set -euo pipefail
cd -- "$(dirname -- "$0")/../.."
root=$(mktemp -d)
output="$root/output"
errors="$root/errors"
trap 'rm -rf -- "$root"' EXIT

bin/vigilia --reporting-directory "$root/report" --show-command-descriptions \
    --module 20_vigilia/10_help/summary.yml > "$output"
grep -Fq '20_vigilia/10_help/summary.yml' "$output"
if grep -Fq '40_workflow-automator/' "$output"; then
    echo 'Exact module selection included a non-requested module' >&2
    exit 1
fi

if bin/vigilia --reporting-directory "$root/report" --show-command-descriptions \
    --module 20_vigilia/__no_such_module__/summary.yml > "$output" 2> "$errors"; then
    echo 'Unknown module should have been rejected' >&2
    exit 1
fi
grep -Fq -- '--module does not exist' "$errors"

if bin/vigilia --reporting-directory "$root/report" --show-command-descriptions \
    --module 20_vigilia/10_help/summary.yml \
    --regex-selector '^40_workflow' > "$output" 2> "$errors"; then
    echo 'Conflicting exact and regex selectors were accepted' >&2
    exit 1
fi
grep -Fq -- '--module cannot be combined' "$errors"
# The core-only companion and native selector share the same exact-path
# discovery contract. Companion output preserves caller order; the engine
# retains its native library order.
first=20_vigilia/14_tag_selection.module.yml
second=20_vigilia/10_help/summary.yml
selection=$(bin/vigilia-modules --module "$first" --module "$second")
[[ $selection == "$first"$'\n'"$second" ]]
bin/vigilia --reporting-directory "$root/report" --show-command-descriptions --module "$first" --module "$second" > "$output"
grep -Fq "$first" "$output"
grep -Fq "$second" "$output"
if grep -Fq '40_workflow-automator/' "$output"; then
    echo 'Native multi-module selection included a non-requested module' >&2
    exit 1
fi
for bad in "$first" '../bad.t' '20_vigilia/__no_such_module__/summary.yml'; do
    if bin/vigilia-modules --module "$first" --module "$bad" > "$output" 2> "$errors" || [[ -s $output ]]; then
        echo 'Companion accepted or partially emitted an invalid selection' >&2
        exit 1
    fi
    if bin/vigilia --reporting-directory "$root/report" --show-command-descriptions --module "$first" --module "$bad" > "$output" 2> "$errors"; then
        echo 'Native selector accepted an invalid selection' >&2
        exit 1
    fi
done
printf 'Exact Vigilia module selection regression tests passed.\n'
