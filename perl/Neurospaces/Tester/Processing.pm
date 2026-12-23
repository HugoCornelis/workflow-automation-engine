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
    die "artifact filename conflicts with stage descriptor\n" if $leaf eq 'descriptor.yml';
    return {
        id => $name,
        path => "derived-and-generated$suffix/$name/$leaf",
        ($stage->{benchmark} ? (benchmark_path => "benchmarks$suffix/$name/$leaf") : ()),
        (defined($stage->{produces}) ? (domain => $stage->{produces}) : ()),
    };
}

# Validate comparison checkpoints against the resolved sequential chain.
# A diagnostic tail may consume a comparison's single declared output; general
# graph dependencies and multiple inputs remain a separate extension.
sub comparison_plan {
    my ($conversion, $chain) = @_;
    my %stages = map { $_->{name} => $_ } @$chain;
    my %names = map { $_ => 1 } keys %stages;
    my @plan;
    if (exists $conversion->{comparisons}) {
        die "conversion.compare and conversion.comparisons are mutually exclusive\n"
            if exists $conversion->{compare};
        die "conversion.comparisons must be a non-empty list\n"
            unless ref($conversion->{comparisons}) eq 'ARRAY' && @{$conversion->{comparisons}};
        for my $item (@{$conversion->{comparisons}}) {
            die "comparison must be a mapping\n" unless ref($item) eq 'HASH';
            my $name = $item->{name};
            die "invalid or duplicate comparison name\n"
                unless identifier($name) && !$names{$name}++ && $name ne 'artifact-index.json';
            my $subject = $item->{subject};
            die "comparison '$name' requires a reference benchmark subject\n"
                unless identifier($subject) && $stages{$subject} && $stages{$subject}->{benchmark}
                    && !$stages{$subject}->{observed_only};
            die "comparison '$name' needs a program and scalar args\n"
                unless identifier($item->{program}) && ref($item->{args}) eq 'ARRAY'
                    && !grep { !defined($_) || ref($_) } @{$item->{args}};
            die "comparison '$name' tolerance must be a mapping\n"
                if exists($item->{tolerance}) && ref($item->{tolerance}) ne 'HASH';
            my $policy = $item->{on_mismatch} // 'stop';
            die "comparison '$name' on_mismatch must be stop or continue\n"
                unless !ref($policy) && ($policy eq 'stop' || $policy eq 'continue');
            my %entry = (%$item, on_mismatch => $policy);
            if (exists $item->{output}) {
                my $out = $item->{output};
                die "comparison '$name' output requires produces and a valid extension\n"
                    unless ref($out) eq 'HASH' && defined($out->{produces}) && !ref($out->{produces})
                        && length($out->{produces}) && $out->{produces} !~ /[\x00-\x1f\x7f]/
                        && identifier($out->{extension});
                $entry{output} = { %$out, name => $name, benchmark => 0 };
            }
            push @plan, \%entry;
        }
    }
    my %outputs = map { $_->{name} => $_->{output} } grep { $_->{output} } @plan;
    my $tail = 0;
    for my $stage (@$chain) {
        if ($stage->{observed_only}) {
            die "observed-only stage '$stage->{name}' cannot be a benchmark\n" if $stage->{benchmark};
            if (!$tail) {
                die "observed-only stages require comparison checkpoints\n" unless @plan;
                if (exists $stage->{input}) {
                    my $input = $stage->{input};
                    die "first observed-only stage input must name a comparison output\n"
                        unless identifier($input) && $outputs{$input};
                    die "observed-only stage '$stage->{name}' consumes incompatible domain\n"
                        if defined($stage->{consumes}) && $stage->{consumes} ne $outputs{$input}->{produces};
                }
            } elsif (exists $stage->{input}) {
                die "only the first observed-only stage may specify input (branching is not supported)\n";
            }
            $tail = 1;
        } else {
            die "reference stage cannot follow an observed-only stage\n" if $tail;
            die "explicit stage input is only supported for the observed-only tail\n" if exists $stage->{input};
        }
    }
    # Checkpoints run in chain order; declaration order breaks ties.
    my %position;
    $position{$chain->[$_]->{name}} = $_ for 0 .. $#$chain;
    return [sort { $position{$a->{subject}} <=> $position{$b->{subject}} } @plan];
}

sub domains {
    my ($chain, $comparisons) = @_;
    my %domains;
    for my $stage (@$chain, map { $_->{output} || () } @$comparisons) {
        for my $key ('consumes', 'produces') {
            $domains{$stage->{$key}} = 1 if defined($stage->{$key});
        }
    }
    return [sort keys %domains];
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
