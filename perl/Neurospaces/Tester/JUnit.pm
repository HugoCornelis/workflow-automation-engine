package Neurospaces::Tester::JUnit;

use strict;
use warnings;

use JSON::PP ();

# Convert the execution journal, not report.yml and not console output.  Both
# the producer and consumer are integrated components of vigilia; this module
# deliberately does not require the specification-to-documentation converter.

sub _xml
{
    my ($text) = @_;
    $text = '' unless defined $text;
    $text = "$text";
    # XML 1.0 disallows most control characters (and isolated surrogates).
    $text =~ s/[^\x09\x0A\x0D\x20-\x{D7FF}\x{E000}-\x{FFFD}\x{10000}-\x{10FFFF}]//g;
    $text =~ s/&/&amp;/g;
    $text =~ s/</&lt;/g;
    $text =~ s/>/&gt;/g;
    $text =~ s/"/&quot;/g;
    $text =~ s/'/&apos;/g;
    return $text;
}

sub _counts
{
    my ($rows) = @_;
    my %counts = (tests => scalar(@$rows), failures => 0, errors => 0, skipped => 0);
    for my $record (@$rows)
    {
        $counts{failures}++ if $record->{status} eq 'failed';
        $counts{errors}++ if $record->{status} eq 'error';
        $counts{skipped}++ if $record->{status} eq 'skipped';
    }
    return \%counts;
}

sub _attributes
{
    my ($attributes) = @_;
    return join '', map {
        ' ' . $_ . '="' . _xml($attributes->{$_}) . '"'
    } sort keys %$attributes;
}

sub generate
{
    my ($class, %options) = @_;
    my $journal = $options{journal} // die "missing JUnit journal filename\n";
    my $output_filename = $options{output} // die "missing JUnit output filename\n";
    my $status = $options{run_status} // 'Finished';

    open my $input, '<:raw', $journal
        or die "cannot open $journal for JUnit export: $!\n";

    my $json = JSON::PP->new->utf8;
    my %suites;
    my @suite_names;
    my %test_ids;
    my $run_id;
    my $line_number = 0;

    while (my $line = <$input>)
    {
        $line_number++;
        my $record = eval { $json->decode($line) };
        die "malformed journal record at $journal:$line_number: $@\n" if $@;
        die "non-object journal record at $journal:$line_number\n"
            unless ref($record) eq 'HASH';
        die "missing test identity at $journal:$line_number\n"
            unless defined $record->{id};
        die "missing or invalid outcome at $journal:$line_number\n"
            unless ($record->{status} // '') =~ /\A(?:passed|failed|skipped|error)\z/;
        die "unknown journal event at $journal:$line_number\n"
            unless ($record->{kind} // '') =~ /\A(?:test|infrastructure_error)\z/;
        die "missing journal run identifier at $journal:$line_number\n"
            unless defined $record->{run_id};
        $run_id //= $record->{run_id};
        die "journal combines multiple runs at $journal:$line_number\n"
            unless $record->{run_id} eq $run_id;
        die "duplicate test identifier '$record->{id}' in $journal\n"
            if $test_ids{$record->{id}}++;

        my $module = $record->{module} // '<harness>';
        if (!exists $suites{$module})
        {
            push @suite_names, $module;
            $suites{$module} = [];
        }
        push @{ $suites{$module} }, $record;
    }
    close $input or die "cannot close $journal: $!\n";

    # A test run that dies or receives SIGINT must not look all-green merely
    # because the assertions that completed before termination passed.
    if ($status ne 'Finished')
    {
        my $module = '<vigilia-run>';
        if (!exists $suites{$module})
        {
            push @suite_names, $module;
            $suites{$module} = [];
        }
        push @{ $suites{$module} }, {
            id => 'vigilia::incomplete-run',
            name => 'incomplete-run',
            classname => $module,
            status => 'error',
            error => "vigilia run did not finish (status: $status)",
        };
    }

    my @all = map { @{ $suites{$_} } } @suite_names;
    my $totals = _counts(\@all);
    my $temporary = "$output_filename.tmp.$$";

    open my $output, '>:encoding(UTF-8)', $temporary
        or die "cannot open $temporary for JUnit export: $!\n";

    my $ok = eval
    {
        print {$output} "<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n";
        print {$output} '<testsuites' . _attributes($totals) . ">\n";

        for my $suite_name (@suite_names)
        {
            my $rows = $suites{$suite_name};
            my $suite_counts = _counts($rows);
            print {$output} '  <testsuite'
                . _attributes({ name => $suite_name, %$suite_counts }) . ">\n";

            for my $row (@$rows)
            {
                my $name = $row->{name} // $row->{id};
                my %attributes = (
                    classname => $row->{classname} // $suite_name,
                    name => $name,
                );
                $attributes{time} = sprintf('%.6f', $row->{duration})
                    if defined $row->{duration} && $row->{duration} >= 0;

                my $testcase = '    <testcase' . _attributes(\%attributes);
                my $outcome = $row->{status};
                if ($outcome eq 'passed')
                {
                    print {$output} "$testcase/>\n";
                }
                elsif ($outcome eq 'skipped')
                {
                    print {$output} "$testcase>\n";
                    print {$output} '      <skipped message="'
                        . _xml($row->{reason} // 'disabled') . '"/>' . "\n";
                    print {$output} "    </testcase>\n";
                }
                else
                {
                    my $element = $outcome eq 'failed' ? 'failure' : 'error';
                    my $message = $row->{error} // $row->{reason} // 'unknown error';
                    my $details = "$message";
                    $details .= "\nExpected:\n$row->{expected}"
                        if defined $row->{expected};
                    $details .= "\nObserved:\n$row->{seen}"
                        if defined $row->{seen};
                    print {$output} "$testcase>\n";
                    print {$output} "      <$element message=\"" . _xml($message)
                        . "\">" . _xml($details) . "</$element>\n";
                    print {$output} "    </testcase>\n";
                }
            }
            print {$output} "  </testsuite>\n";
        }
        print {$output} "</testsuites>\n";
        close $output or die "cannot close $temporary: $!\n";
        rename($temporary, $output_filename)
            or die "cannot rename $temporary to $output_filename: $!\n";
        1;
    };
    if (!$ok)
    {
        my $error = $@ || 'unknown JUnit write error';
        close $output;
        unlink $temporary;
        die $error;
    }
    return $totals;
}

1;
