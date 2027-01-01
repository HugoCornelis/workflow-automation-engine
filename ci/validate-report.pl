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
my $errors = $global->{error_count};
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
for my $counter ([$tests, 'command_test'], [$errors, 'error_count']) {
    defined($counter->[0]) && !ref($counter->[0]) && $counter->[0] =~ /\A[0-9]+\z/
        or die "Missing or invalid counter: $counter->[1]\n";
}

printf "Status: %s\nTests:  %s\nErrors: %s\n", $status, $tests, $errors;
$tests > 0 or die "No command tests executed\n";
if ($errors != 0) {
    # error_count is the historical aggregate of assertion failures and
    # execution errors. Keep the existing quality gate, but make the
    # distinction and the native diagnostic IDs visible in the stage log.
    my ($failures, $execution_errors) = @{$global}{qw(failure_count execution_error_count)};
    if (defined($failures) && !ref($failures) && $failures =~ /\A[0-9]+\z/
        && defined($execution_errors) && !ref($execution_errors) && $execution_errors =~ /\A[0-9]+\z/
        && $failures + $execution_errors == $errors) {
        printf "Assertion failures: %s\nExecution errors: %s\n", $failures, $execution_errors;
    }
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
    die "Regression tests reported errors\n";
}
