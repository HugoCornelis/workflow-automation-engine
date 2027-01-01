#!/usr/bin/env perl
use strict;
use warnings;
use YAML::PP ();

@ARGV == 1 or die "Usage: $0 REPORT.yml\n";
my ($filename) = @ARGV;
-f $filename && -s $filename or die "Missing or empty report: $filename\n";

my $report = YAML::PP::LoadFile($filename);
ref($report) eq 'HASH' or die "Invalid report root\n";
my $global = $report->{global};
ref($global) eq 'HASH' or die "Missing global report data\n";
my $counters = $global->{test_counters};
ref($counters) eq 'HASH' or die "Missing test counters\n";
my $current = $counters->{current};
ref($current) eq 'HASH' or die "Missing current test counters\n";

my $status = $global->{status};
my $tests = $current->{command_test};
my $modern = exists $global->{non_success_count};
my $non_success = $modern ? $global->{non_success_count} : $global->{error_count};
my ($failures, $execution_errors) = @{$global}{qw(failure_count execution_error_count)};
sub count_valid {
    my ($value) = @_;
    return defined($value) && !ref($value) && $value =~ /\A[0-9]+\z/;
}
my $executed = $counters->{executed_totals};
if (defined $executed) {
    ref($executed) eq 'HASH' or die "Invalid executed_totals counter
";
    my $executed_tests = $executed->{command_test};
    defined($executed_tests) && !ref($executed_tests) && $executed_tests =~ /\A[0-9]+\z/
        or die "Missing or invalid executed_totals.command_test
";
    $executed_tests == $tests
        or die "Processed versus executed test counters disagree in runtime report
";
}

defined($status) && !ref($status) && $status eq 'Finished'
    or die "Report does not describe a finished test run\n";
for my $counter ([$tests, 'command_test'], [$non_success, 'non_success_count (historical error_count)']) {
    defined($counter->[0]) && !ref($counter->[0]) && $counter->[0] =~ /\A[0-9]+\z/
        or die "Missing or invalid counter: $counter->[1]\n";
}

# Old reports may contain only an aggregate. Never infer a split from it.
my $split = exists($global->{failure_count}) || exists($global->{execution_error_count});
if ($modern || $split) {
    count_valid($failures) && count_valid($execution_errors)
        && $failures + $execution_errors == $non_success
        or die "Inconsistent failure and execution-error counters\n";
}
if ($modern && exists $global->{error_count}) {
    count_valid($global->{error_count}) && $global->{error_count} == $non_success
        or die "Conflicting historical non-success counter\n";
}
printf "Status: %s\nTests:  %s\nNon-success count: %s\n", $status, $tests, $non_success;
if ($modern || $split) {
    printf "Assertion failures: %s\nExecution errors: %s\n", $failures, $execution_errors;
} else {
    print "Assertion failures: unknown (historical report)\nExecution errors: unknown (historical report)\n";
}
$tests > 0 or die "No command tests executed\n";
if ($non_success != 0) {
    my $reports = ref($report->{errors}) eq 'HASH' ? $report->{errors}{error_reports} : undef;
    if (ref($reports) eq 'HASH') {
        my @ids = sort { $a <=> $b } grep { /\A[0-9]{1,12}\z/ } keys %$reports;
        my $limit = 20;
        for my $id (@ids[0 .. ($#ids < $limit - 1 ? $#ids : $limit - 1)]) {
            my $record = $reports->{$id};
            next unless ref($record) eq 'HASH';
            my $outcome = $record->{outcome} // '';
            $outcome = 'unknown' unless !ref($outcome) && $outcome =~ /\A(?:failed|error)\z/;
            my $module = $record->{module_name};
            $module = '<unknown module>' unless defined($module) && !ref($module);
            # Module identity only, not the command, error text or output.
            $module =~ s/[^\x20-\x7e]/?/g;
            $module = substr($module, 0, 240);
            printf "Diagnostic %s: %s; module: %s\n", $id, $outcome, $module;
        }
        printf "Additional diagnostic records: %d\n", scalar(@ids) - $limit if @ids > $limit;
    }
    print "Full native diagnostics: $filename\n";
    die "Regression tests reported failures or execution errors\n";
}
