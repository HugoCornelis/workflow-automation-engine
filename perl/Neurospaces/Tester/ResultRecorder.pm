package Neurospaces::Tester::ResultRecorder;

use strict;
use warnings;

use Digest::SHA qw(sha256_hex);
use Encode qw(encode);
use File::Path qw(make_path);
use File::Temp qw(tempfile);
use JSON::PP ();
use Neurospaces::Tester::Provenance ();
use POSIX qw(strftime);
use Scalar::Util qw(refaddr);
use Time::HiRes qw(time);

# A command_test is one logical test case, even if it checks both output and
# exit status.  The journal is an append-only record of completed cases and
# infrastructure errors.  It deliberately does not depend on console output
# or on the aggregate report.yml schema.

sub new
{
    my ($class, %options) = @_;

    my $directory = $options{directory};
    die "result recorder requires a reporting directory\n"
        unless defined $directory && -d $directory;

    my $filename = "$directory/results.jsonl";
    open my $output, '>:raw', $filename
        or die "cannot open $filename for recording test results: $!\n";
    $output->autoflush(1);

    my $self = bless {
        directory => $directory,
        filename => $filename,
        output => $output,
        json => JSON::PP->new->utf8->canonical->allow_nonref,
        run_id => join('-', int(time()), $$),
        identities => {},
        infrastructure_occurrences => {},
        success_directories => $options{success_directories} ? 1 : 0,
        success_count => 0,
        result_counts => {
            journal_records => 0,
            passed => 0,
            failed => 0,
            skipped => 0,
            error => 0,
            infrastructure_errors => 0,
        },
    }, $class;

    # A running record is written before the first test is loaded. A process
    # killed without reaching finish() cannot leave a successful run.json.
    $self->{run_metadata} = {
        schema_version => 1,
        run_id => $self->{run_id},
        producer => { name => 'vigilia' },
        status => 'Running',
        started_at => _utc_timestamp(),
        finished_at => undef,
        exit_code => undef,
        result_counts => undef,
        artifacts => { results_jsonl => 'results.jsonl' },
        selection => { mode => 'unknown', filters => [] },
        source => Neurospaces::Tester::Provenance::source(
            $options{source_directory}),
        executor => Neurospaces::Tester::Provenance::executor(
            script => $options{executor_path}),
        environment => { docker => { resources => [] } },
    };
    $self->_write_run_metadata();
    return $self;
}

sub _utc_timestamp
{
    return strftime('%Y-%m-%dT%H:%M:%SZ', gmtime(time()));
}

# Replace the entire document atomically. Partial JSON must never be treated
# as a usable evidence record, including after an interrupted write.
sub _write_run_metadata
{
    my ($self) = @_;
    my $filename = "$self->{directory}/run.json";
    my ($output, $temporary) = tempfile('.run.json.XXXXXXXX',
                                        DIR => $self->{directory}, UNLINK => 0);
    binmode $output, ':raw';
    my $ok = eval {
        print {$output} $self->{json}->encode($self->{run_metadata}), "\n"
            or die "cannot write $temporary: $!\n";
        close $output or die "cannot close $temporary: $!\n";
        rename($temporary, $filename)
            or die "cannot rename $temporary to $filename: $!\n";
        1;
    };
    unless ($ok)
    {
        my $error = $@ || "unknown run metadata write error\n";
        close $output;
        unlink $temporary;
        die $error;
    }
}

# Called after the result journal and any optional JUnit export are closed.
# Status is the native run status, not a claim that all tests passed: a
# Finished run can have a nonzero exit code and failed assertions.
sub finish
{
    my ($self, %options) = @_;
    die "result journal must be closed before finishing metadata\n"
        if $self->{output};
    die "run metadata was already finalized\n"
        unless $self->{run_metadata}->{status} eq 'Running';

    my $status = $options{status} // '';
    die "invalid terminal run status '$status'\n"
        unless $status =~ /\A(?:Finished|Interrupted|Died|ReportingError)\z/;
    my $exit_code = $options{exit_code};
    die "invalid run exit code\n"
        unless defined $exit_code && $exit_code =~ /\A[0-9]+\z/;
    die "nonzero exit code required for a non-finished run\n"
        if $status ne 'Finished' && !$exit_code;
    die "zero exit code cannot describe failed test results\n"
        if !$exit_code && ($self->{result_counts}->{failed}
                          || $self->{result_counts}->{error});

    die "zero exit code cannot describe a failed Docker build\n"
        if !$exit_code && grep { !$_->{ok} }
            @{$self->{run_metadata}->{environment}->{docker}->{builds} // []};

    my %artifacts = %{$self->{run_metadata}->{artifacts}};
    $artifacts{report_yml} = 'report.yml'
        if -f "$self->{directory}/report.yml";
    $artifacts{junit_xml} = 'junit.xml'
        if -f "$self->{directory}/junit.xml";

    $self->{run_metadata} = {
        %{$self->{run_metadata}},
        status => $status,
        finished_at => _utc_timestamp(),
        exit_code => int($exit_code),
        result_counts => { %{$self->{result_counts}} },
        artifacts => \%artifacts,
    };
    $self->_write_run_metadata();
}

# Record each actual container/image identity immediately after the Docker
# harness prepares it, not just at the end of the run. Container names and
# mutable tags alone are insufficient to identify the executed image.
sub record_docker_resource
{
    my ($self, $record) = @_;
    die "cannot append Docker provenance to a finalized run\n"
        unless $self->{run_metadata}->{status} eq 'Running';
    die "Docker provenance must be an object\n"
        unless ref($record) eq 'HASH';
    push @{$self->{run_metadata}->{environment}->{docker}->{resources}}, $record;
    $self->_write_run_metadata();
}

# Build attempts are separate from runtime resource identities and assertion
# outcomes. An image build is not proof that a test ran in a container.
sub record_docker_build
{
    my ($self, $record) = @_;
    die "cannot append Docker build provenance to a finalized run\n"
        unless $self->{run_metadata}->{status} eq 'Running';
    die "Docker build provenance must be an object\n"
        unless ref($record) eq 'HASH';
    push @{$self->{run_metadata}->{environment}->{docker}->{builds}}, $record;
    $self->_write_run_metadata();
}

# Coverage policy must never silently assume a filtered run loaded the
# complete test library. This field is set by the vigilia command dispatcher.
sub set_selection_scope
{
    my ($self, $filters) = @_;
    die "selection filters must be an array\n"
        unless ref($filters) eq 'ARRAY';
    die "cannot modify selection of a finalized run\n"
        unless $self->{run_metadata}->{status} eq 'Running';
    die "selection scope already set\n"
        unless $self->{run_metadata}->{selection}->{mode} eq 'unknown';
    for my $filter (@$filters) {
        die "invalid selection filter\n" unless defined($filter) &&
            !ref($filter) && $filter =~ /\A[a-z_]+\z/;
    }
    $self->{run_metadata}->{selection} = {
        mode => @$filters ? 'filtered' : 'unfiltered',
        filters => [@$filters],
    };
    $self->_write_run_metadata();
}

# The accepted invocation plan is not a verdict. Effective argv and observed
# parameter provenance remain the evidence of what was actually executed.
sub set_parameter_overrides {
    my ($self, $record) = @_;
    die "cannot set parameter overrides on a finalized or already configured run\n"
        unless $self->{run_metadata}{status} eq 'Running' && !exists($self->{run_metadata}{parameter_overrides});
    die "parameter override record must be an object\n" unless ref($record) eq 'HASH';
    die "selection scope already set\n" unless $self->{run_metadata}{selection}{mode} eq 'unknown';
    $self->{run_metadata}{parameter_overrides} = $record;
    $self->{run_metadata}{selection} = {mode => 'filtered', filters => ['module', 'parameter_overrides']};
    $self->_write_run_metadata();
}

sub filename { return $_[0]->{filename}; }
sub run_id { return $_[0]->{run_id}; }

# Identity uses definition order, not the order in which the user selected or
# executed tests.  The module name is the source-relative specification path
# for YAML modules.  Duplicate command descriptions are therefore harmless.
sub register_definitions
{
    my ($self, $modules) = @_;

    my @requirement_links;
    my %registered_ids;
    for my $module (@$modules)
    {
        my $module_name = $module->{name} // '<unnamed module>';
        my $commands = $module->{command_definitions} || [];

        for my $command_index (0 .. $#$commands)
        {
            my $command = $commands->[$command_index];
            my $command_path = $command->{command_definition_path}
                // sprintf('command-%04d', $command_index + 1);
            my $tests = $command->{command_tests} || [];

            for my $test_index (0 .. $#$tests)
            {
                my $test = $tests->[$test_index];
                my $identity = join('::', $module_name, $command_path,
                                    sprintf('test-%04d', $test_index + 1));
                # Requirements are explicit test assertions, never inferred
                # from module/command ancestry or from a passing setup step.
                die "duplicate test identifier '$identity' in definitions\n"
                    if $registered_ids{$identity}++;
                my $requirements = $test->{requirements} // [];
                die "requirements must be an array for $identity\n"
                    unless ref($requirements) eq 'ARRAY';
                my %seen;
                for my $requirement (@$requirements)
                {
                    die "invalid requirement ID in $identity\n"
                        unless defined $requirement && !ref($requirement)
                            && $requirement =~ /\A[A-Z][A-Z0-9]*(?:[-._][A-Z0-9]+)+\z/;
                    die "duplicate requirement '$requirement' in $identity\n"
                        if $seen{$requirement}++;
                }
                push @requirement_links, {
                    id => $identity,
                    requirements => [@$requirements],
                } if @$requirements;
                $self->{identities}->{refaddr($test)} = {
                    id => $identity,
                    module => $module_name,
                    command_definition_path => $command_path,
                    command_index => $command_index + 1,
                    test_index => $test_index + 1,
                    classname => $module_name,
                    (@$requirements ? (requirements => [@$requirements]) : ()),
                    name => $command_path . '::test-' . sprintf('%04d', $test_index + 1),
                };
            }
        }
    }

    # This is the complete mapping of requirements to all LOADED test
    # definitions, including assertions excluded by --tags or --tag-query.
    # The journal alone cannot distinguish an unmapped requirement from a
    # mapped test that was not executed in this selected run.
    my $index_path = "$self->{directory}/requirements-index.json";
    my ($output, $temporary) = tempfile('.requirements-index.XXXXXXXX',
        DIR => $self->{directory}, UNLINK => 0);
    binmode $output, ':raw';
    my $ok = eval {
        print {$output} $self->{json}->encode({
            schema_version => 1,
            run_id => $self->{run_id},
            tests => \@requirement_links,
        }), "\n" or die "cannot write $temporary: $!\n";
        close $output or die "cannot close $temporary: $!\n";
        rename($temporary, $index_path)
            or die "cannot rename $temporary to $index_path: $!\n";
        1;
    };
    if (!$ok) {
        my $error = $@ || "unknown requirements index write error\n";
        close $output;
        unlink $temporary;
        die $error;
    }
    $self->{run_metadata}->{artifacts}->{requirements_index}
        = 'requirements-index.json';
    $self->_write_run_metadata();
}

sub identity_for
{
    my ($self, $test) = @_;
    my $identity = $self->{identities}->{refaddr($test)};
    die "result recorder: unregistered command_test\n" unless $identity;
    return { %$identity };
}

sub _append
{
    my ($self, $record) = @_;
    $record->{run_id} = $self->{run_id};
    my $encoded = $self->{json}->encode($record);
    print { $self->{output} } $encoded, "\n"
        or die "cannot append test result to $self->{filename}: $!\n";
    $self->{result_counts}->{journal_records}++;
    $self->{result_counts}->{$record->{status}}++;
    $self->{result_counts}->{infrastructure_errors}++
        if $record->{kind} eq 'infrastructure_error';
    return $record;
}

sub record_test
{
    my ($self, $test, $properties, $evidence) = @_;
    my $identity = $self->identity_for($test);
    my $status = $properties->{status};
    die "invalid test status '$status'\n"
        unless defined $status && $status =~ /\A(?:passed|failed|skipped|error)\z/;

    my $record = {
        kind => 'test',
        %$identity,
        %$properties,
    };
    # Metadata from the execution caller must not override specification
    # claims; the index is authoritative for the requirement associations.
    if (exists $identity->{requirements}) {
        $record->{requirements} = [@{$identity->{requirements}}];
    } else {
        delete $record->{requirements};
    }

    # Detailed output from successful tests is optional because it can be
    # large or sensitive; failed output is retained in the legacy error
    # directories, and the failure diagnostic is also in the journal.
    if ($status eq 'passed' && $self->{success_directories})
    {
        $self->_record_success_evidence($record, $evidence || {});
    }

    return $self->_append($record);
}

# Success evidence is opt-in.  Store precisely the available expected/seen
# data without constructing a diff for a successful comparison.  Keep the
# manifest small and hash the actual bytes written to each evidence file.
sub _record_success_evidence
{
    my ($self, $record, $evidence) = @_;
    my $description = $record->{description} // 'test';
    $description =~ s/[^A-Za-z0-9._-]+/-/g;
    $description =~ s/\A[.-]+|[.-]+\z//g;
    $description = substr($description || 'test', 0, 70);

    my $ordinal = ++$self->{success_count};
    my $relative = sprintf('successes/%06d-%s', $ordinal, $description);
    my $directory = "$self->{directory}/$relative";
    die "success directory already exists: $directory\n" if -e $directory;
    make_path($directory);
    die "could not create success directory: $directory\n" unless -d $directory;

    my %files = (expected => '010_expected.txt', seen => '020_seen.txt',
                 before_match => '025_before_match.txt');
    my %manifest;
    for my $field (qw(expected seen before_match))
    {
        next unless defined $evidence->{$field};
        my $filename = $files{$field};
        my $data = $evidence->{$field};
        $data = encode('UTF-8', $data) if utf8::is_utf8($data);
        open my $output, '>:raw', "$directory/$filename"
            or die "cannot write $directory/$filename: $!\n";
        print {$output} $data or die "cannot write $directory/$filename: $!\n";
        close $output or die "cannot close $directory/$filename: $!\n";
        $manifest{$field} = { path => $filename, sha256 => sha256_hex($data) };
    }

    $record->{success_directory} = $relative;
    $record->{evidence} = \%manifest;

    # The per-success manifest contains the test identity and outcome as well
    # as references to the available supporting evidence.
    open my $summary, '>:raw', "$directory/000_summary.json"
        or die "cannot create $directory/000_summary.json: $!\n";
    print {$summary} $self->{json}->encode({ %$record, run_id => $self->{run_id} }), "\n"
        or die "cannot write $directory/000_summary.json: $!\n";
    close $summary or die "cannot close $directory/000_summary.json: $!\n";
}

sub record_infrastructure_error
{
    my ($self, $error) = @_;
    my $module = $error->{module_name} // '<harness>';
    my $description = $error->{description} // 'execution infrastructure error';
    my $key = "$module\0$description";
    my $ordinal = ++$self->{infrastructure_occurrences}->{$key};

    return $self->_append({
        kind => 'infrastructure_error',
        id => join('::', $module, 'infrastructure', $description, $ordinal),
        module => $module,
        classname => $module,
        name => sprintf('infrastructure/%s/%04d', $description, $ordinal),
        status => 'error',
        error => $error->{error} // 'unspecified infrastructure error',
        context_path => $error->{context_path},
    });
}

sub close
{
    my ($self) = @_;
    my $output = delete $self->{output};
    close $output or die "cannot close $self->{filename}: $!\n" if $output;
}

1;
