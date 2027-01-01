#!/usr/bin/env bash
# Validate report semantics against real execution and non-executing inspection.
set -euo pipefail
cd -- "$(dirname -- "$0")/../.."
root=$(mktemp -d "${TMPDIR:-/tmp}/vigilia-report-counters.XXXXXX")
cleanup() {
    local rc=$? log
    if (( rc != 0 )); then
        for log in "$root/execution.log" "$root/inspection.log" "$root/status.log" "$root/status-empty.log"; do
            if [[ -f $log ]]; then
                printf '\n--- %s ---\n' "${log##*/}" >&2
                cat -- "$log" >&2
            fi
        done
    fi
    rm -rf -- "$root"
}
trap cleanup EXIT
export NEUROSPACES_HARNESS_OPTION_EMAIL=0
export VIGILIA_COUNTER_FIXTURE_ROOT="$root"
export VIGILIA_COUNTER_FIXTURE_MARKER="$root/executed"
mkdir "$root/specifications"

# Keep the expected counts independent of the evolving application test
# library. Both modes discover four assertions; tags select different subsets.
cat > "$root/vigilia.config" <<'CONFIG'
return {
    core_directory => './',
    description => 'Isolated native report counter regression fixture',
    tests_directory => "$ENV{VIGILIA_COUNTER_FIXTURE_ROOT}/specifications",
    html_output_directory => "$ENV{VIGILIA_COUNTER_FIXTURE_ROOT}/html",
    package => { name => 'report-counters-fixture', version => 'test' },
};
CONFIG

cat > "$root/specifications/common.module.yml" <<'YAML'
---
name: common.module.yml
description: Shared smoke and regression assertion
tags: [ci:smoke, ci:regression]
command_definitions:
  - description: Run the common command
    command: /bin/sh
    arguments: [-c, 'printf "common\n" >> "$VIGILIA_COUNTER_FIXTURE_MARKER"']
    command_tests:
      - description: Common exit status
        exit_code: 0
        timeout: 10
YAML

cat > "$root/specifications/regression.module.yml" <<'YAML'
---
name: regression.module.yml
description: Regression-only assertions
tags: [ci:regression]
command_definitions:
  - description: First regression command
    command: /bin/sh
    arguments: [-c, 'printf "regression-1\n" >> "$VIGILIA_COUNTER_FIXTURE_MARKER"']
    command_tests:
      - description: First regression exit status
        exit_code: 0
        timeout: 10
  - description: Second regression command
    command: /bin/sh
    arguments: [-c, 'printf "regression-2\n" >> "$VIGILIA_COUNTER_FIXTURE_MARKER"']
    command_tests:
      - description: Second regression exit status
        exit_code: 0
        timeout: 10
YAML

cat > "$root/specifications/manual.module.yml" <<'YAML'
---
name: manual.module.yml
description: Excluded from both CI selections
tags: [manual]
command_definitions:
  - description: Run the manual command
    command: /bin/sh
    arguments: [-c, 'printf "manual\n" >> "$VIGILIA_COUNTER_FIXTURE_MARKER"']
    command_tests:
      - description: Manual exit status
        exit_code: 0
        timeout: 10
YAML

bin/vigilia --config-filename "$root/vigilia.config" \
  --console-type linear --tags ci:smoke \
  --reporting-directory "$root/execution" > "$root/execution.log" 2>&1

if [[ ! -f $VIGILIA_COUNTER_FIXTURE_MARKER ]] ||
   ! cmp -s "$VIGILIA_COUNTER_FIXTURE_MARKER" <(printf 'common\n'); then
    echo 'Execution did not run exactly the smoke command' >&2
    exit 1
fi
rm -- "$VIGILIA_COUNTER_FIXTURE_MARKER"

bin/vigilia --config-filename "$root/vigilia.config" \
  --console-type linear --tags ci:regression --show-modules \
  --reporting-directory "$root/inspection" > "$root/inspection.log" 2>&1

if [[ -e $VIGILIA_COUNTER_FIXTURE_MARKER ]]; then
    echo 'Inspection unexpectedly executed a command' >&2
    exit 1
fi

# The live display must count selected assertions rather than all discovered
# assertions, and must not execute a command for an empty selection.
COLUMNS=120 bin/vigilia --config-filename "$root/vigilia.config" \
  --console-type status --tags ci:smoke \
  --reporting-directory "$root/status" > "$root/status.log" 2>&1
grep -Fq 'Information: 0 test(s) executed, 1 pending; 0 failure(s), 0 error(s) encountered' "$root/status.log"
grep -Fq 'Information: 1 test(s) executed, 0 pending; 0 failure(s), 0 error(s) encountered' "$root/status.log"
cmp -s "$VIGILIA_COUNTER_FIXTURE_MARKER" <(printf 'common\n')
rm -- "$VIGILIA_COUNTER_FIXTURE_MARKER"
COLUMNS=120 bin/vigilia --config-filename "$root/vigilia.config" \
  --console-type status --tags no-such-tag \
  --reporting-directory "$root/status-empty" > "$root/status-empty.log" 2>&1
grep -Fq 'Information: 0 test(s) executed, 0 pending; 0 failure(s), 0 error(s) encountered' "$root/status-empty.log"
test ! -e "$VIGILIA_COUNTER_FIXTURE_MARKER"

perl -MYAML::PP -e '
    sub check_count {
        my ($mode, $c, $field, $key, $expected) = @_;
        my $actual = $c->{$field}->{$key};
        die "$mode: $field.$key expected $expected, got "
            . (defined $actual ? $actual : "<missing>") . "\n"
            unless defined($actual) && !ref($actual)
                && $actual =~ /\A[0-9]+\z/ && $actual == $expected;
    }
    for my $mode (qw(execution inspection)) {
        my $report = YAML::PP::LoadFile("$ARGV[0]/$mode/report.yml");
        my $global = $report->{global};
        die "$mode: incomplete report\n" unless $global->{status} eq "Finished";
        die "$mode: ambiguous legacy aggregate was written\n" if exists $global->{error_count};
        for my $field (qw(non_success_count failure_count execution_error_count)) {
            die "$mode: missing or nonzero $field\n"
                unless defined($global->{$field}) && $global->{$field} == 0;
        }
        my $c = $global->{test_counters};
        my %discovered = (module_definition => 3, command_definition => 4, command_test => 4);
        my %selected = $mode eq "execution"
            ? (module_definition => 1, command_definition => 1, command_test => 1)
            : (module_definition => 2, command_definition => 3, command_test => 3);
        for my $k (qw(module_definition command_definition command_test)) {
            for my $field (qw(expected_totals discovered_totals)) {
                check_count($mode, $c, $field, $k, $discovered{$k});
            }
            for my $field (qw(selected_totals current processed_totals)) {
                check_count($mode, $c, $field, $k, $selected{$k});
            }
            check_count($mode, $c, "executed_totals", $k,
                $mode eq "execution" ? $selected{$k} : 0);
        }
        die "$mode: incorrect requested tags\n" unless
            @{$global->{selection}->{requested_tags}} == 1 &&
            $global->{selection}->{requested_tags}->[0] eq
                ($mode eq "execution" ? "ci:smoke" : "ci:regression");
        print "PASS $mode: discovered=$c->{discovered_totals}->{command_test} "
            . "selected=$c->{selected_totals}->{command_test} "
            . "processed=$c->{current}->{command_test} "
            . "executed=$c->{executed_totals}->{command_test}\n";
    }
' "$root"
echo 'Native report counter regression tests passed.'
