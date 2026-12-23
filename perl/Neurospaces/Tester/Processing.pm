package Neurospaces::Tester::Processing;

# Domain-neutral identities and paths for sequential artifact processing.
# No execution, shell expansion, filesystem discovery or publication here.
use strict;
use warnings;
use File::Basename qw(basename dirname);
use JSON::PP ();
use File::Temp qw(tempfile);

sub identifier {
    my ($value) = @_;
    return defined($value) && !ref($value)
        && $value =~ /\A[A-Za-z0-9._-]+\z/ && $value ne '.' && $value ne '..';
}

sub relative_path {
    my ($path) = @_;
    return defined($path) && !ref($path) && length($path)
        && $path !~ /[\x00-\x1f\x7f\\]/
        && !grep { $_ eq '' || $_ eq '.' || $_ eq '..' } split(m{/}, $path, -1);
}

sub validate_mirror {
    my ($mirror) = @_;
    die "unsafe specification mirror '$mirror'\n"
        unless defined($mirror) && ($mirror eq '' || (relative_path($mirror)
            && $mirror =~ /\A[A-Za-z0-9._\/-]+\z/));
    return $mirror;
}

sub case_mirror {
    my ($module, $test) = @_;
    my $module_name = $module->{name} // '';
    die "processing module name must be a scalar\n" if ref($module_name);
    $module_name =~ s{/summary\.ya?ml$}{};
    $module_name =~ s{\.ya?ml$}{};
    my $conversion = $test->{conversion};
    die "conversion must be a mapping\n" unless ref($conversion) eq 'HASH';
    my $name = $test->{name} // $test->{context_path} // 'unnamed';
    if (exists $conversion->{id}) {
        die "conversion.id must be a safe identifier\n" unless identifier($conversion->{id});
        $name = $conversion->{id};
    }
    die "processing case name must be a scalar\n" if ref($name);
    my $mirror = length($module_name) ? "$module_name/$name" : $name;
    # Preserve the historical name mapping for existing benchmarks.
    $mirror =~ s{[^A-Za-z0-9._/-]}{_}g;
    return validate_mirror($mirror);
}

sub validate_cases {
    my ($modules) = @_;
    my %seen;
    for my $module (@$modules) {
        for my $command (@{$module->{command_definitions} || []}) {
            for my $test (@{$command->{command_tests} || []}) {
                next unless exists $test->{conversion};
                die "conversion must be a mapping\n" unless ref($test->{conversion}) eq 'HASH';
                my $case = case_mirror($module, $test);
                die "duplicate processing case '$case'; set conversion.id to a unique identifier\n"
                    if $seen{$case}++;
            }
        }
    }
}

# Runtime selection may exclude malformed declarations; record ambiguity only
# for valid identities in the loaded library. A selected ambiguous case must
# not be credited against a reference belonging to another assertion.
sub case_collisions {
    my ($modules) = @_;
    my %counts;
    local $SIG{'__DIE__'} = undef;
    for my $module (@$modules) {
        for my $command (@{$module->{command_definitions} || []}) {
            for my $test (@{$command->{command_tests} || []}) {
                next unless exists $test->{conversion};
                my $case = eval { case_mirror($module, $test) };
                $counts{$case}++ if defined($case);
            }
        }
    }
    return {map { $_ => 1 } grep { $counts{$_} > 1 } keys %counts};
}

sub artifact_stem {
    my ($input) = @_;
    die "processing input path must be a non-empty scalar\n"
        unless defined($input) && !ref($input) && length($input);
    (my $stem = basename($input)) =~ s/\.[^.]+$//;
    die "invalid processing input stem\n" if !length($stem) || $stem eq '.' || $stem eq '..'
        || $stem =~ /[\x00-\x1f\x7f\\\/]/;
    return $stem;
}

sub stage_paths {
    my ($mirror, $stem, $stage) = @_;
    validate_mirror($mirror);
    my $name = $stage->{name};
    my $ext = exists($stage->{extension}) ? $stage->{extension} : $name;
    die "invalid processing stage name or extension\n" unless identifier($name) && identifier($ext) && $name ne 'artifact-index.json';
    die "invalid processing artifact stem\n" unless defined($stem) && !ref($stem)
        && length($stem) && $stem ne '.' && $stem ne '..' && $stem !~ /[\x00-\x1f\x7f\\\/]/;
    my $suffix = length($mirror) ? "/$mirror" : '';
    my $leaf = "$stem.$ext";
    return {
        id => $name,
        path => "derived-and-generated$suffix/$name/$leaf",
        ($stage->{benchmark} ? (benchmark_path => "benchmarks$suffix/$name/$leaf") : ()),
        (defined($stage->{produces}) ? (domain => $stage->{produces}) : ()),
    };
}

sub write_index {
    my ($filename, $index) = @_;
    # This is an artifact inventory, not a seal or execution provenance claim.
    my ($output, $temporary) = tempfile('.artifact-index.XXXXXXXX', DIR => dirname($filename), UNLINK => 0);
    binmode $output, ':raw';
    my $ok = eval {
        print {$output} JSON::PP->new->canonical->utf8->pretty->encode($index)
            or die "cannot write $temporary: $!\n";
        close $output or die "cannot close $temporary: $!\n";
        rename($temporary, $filename) or die "cannot publish $filename: $!\n";
        1;
    };
    if (!$ok) {
        my $error = $@ || 'artifact index publication failed';
        close $output;
        unlink $temporary;
        die $error;
    }
}

1;
