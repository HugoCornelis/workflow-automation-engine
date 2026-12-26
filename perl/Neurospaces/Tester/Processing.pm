package Neurospaces::Tester::Processing;

# Domain-neutral identities, paths and plans for artifact processing.
# No execution, shell expansion, filesystem discovery or publication here.
use strict;
use warnings;
use File::Basename qw(basename dirname);
use JSON::PP ();
use POSIX ();
use Scalar::Util qw(isdual);
use File::Temp qw(tempfile);
use Cwd ();
use Digest::SHA ();
use Encode ();
use File::Copy ();
use File::Path ();
use File::Spec ();
use Time::HiRes ();
use Neurospaces::Tester::Provenance ();

sub identifier {
    my ($value) = @_;
    return defined($value) && !ref($value)
        && $value =~ /\A[A-Za-z0-9._-]+\z/ && $value ne '.' && $value ne '..';
}

# D9a: the declaration is the value source. A binding occupies one argv slot;
# it cannot change the program, artifact identity, paths or template syntax.
# D10b overrides are applied to a run-local copy of the declaration.
sub _parameter_text {
    my ($value, $where) = @_;
    die "$where must be a scalar without control characters\n"
        unless defined($value) && !ref($value) && $value !~ /[\x00-\x1f\x7f]/;
    return join('', $value);
}

sub _parameter_number {
    my ($value, $integer, $where) = @_;
    my $text = _parameter_text($value, $where);
    die "$where must be a finite " . ($integer ? 'integer' : 'number') . "\n"
        unless $text =~ /\A-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?\z/
            && (!$integer || $text =~ /\A-?(?:0|[1-9][0-9]*)\z/);
    my $number = 0 + $text;
    (my $mantissa = $text) =~ s/[eE].*\z//;
    die "$where is outside the supported numeric range\n"
        unless POSIX::isfinite($number) && (!$integer || abs($number) <= 9007199254740991)
            && ($number != 0 || $mantissa !~ /[1-9]/);
    return $number;
}

sub _parameter_declaration {
    my ($name, $spec, $namespace) = @_;
    $namespace //= "processing";
    my $where = "parameter $namespace.$name";
    die "$where must be a mapping\n" unless ref($spec) eq 'HASH';
    my %allowed = map { $_ => 1 } qw(type default minimum maximum choices unit description);
    die "$where has an unknown field\n" if grep { !$allowed{$_} } keys %$spec;
    my $type = _parameter_text($spec->{type}, "$where type");
    die "$where has an unsupported type\n" unless $type =~ /\A(?:integer|number|boolean|string|enum)\z/;
    die "$where requires a default\n" unless exists($spec->{default});
    my %entry = (type => $type, bindings => []);
    for my $field (qw(unit description)) {
        $entry{$field} = _parameter_text($spec->{$field}, "$where $field") if exists($spec->{$field});
    }
    my $value = $spec->{default};
    my $argument;
    if ($type eq 'integer' || $type eq 'number') {
        $value = _parameter_number($value, $type eq 'integer', "$where default");
        for my $bound (qw(minimum maximum)) {
            next unless exists $spec->{$bound};
            $entry{$bound} = _parameter_number($spec->{$bound}, $type eq 'integer', "$where $bound");
            die "$where default violates $bound\n" if $bound eq 'minimum' ? $value < $entry{$bound} : $value > $entry{$bound};
        }
        $argument = JSON::PP->new->allow_nonref->encode($value);
    } elsif ($type eq 'boolean') {
        # YAML::PP may return 1/0 or Perl's dual-valued false.
        if (JSON::PP::is_bool($value) || (defined($value) && !ref($value)
                && !length($value) && isdual($value))) {
            $value = $value ? JSON::PP::true : JSON::PP::false;
        } elsif (defined($value) && !ref($value) && $value =~ /\A(?:true|false|1|0)\z/) {
            $value = ($value eq 'true' || $value eq '1') ? JSON::PP::true : JSON::PP::false;
        } else {
            die "$where default must be boolean (true or false)\n";
        }
        $argument = $value ? 'true' : 'false';
    } else {
        $value = _parameter_text($value, "$where default");
        $argument = $value;
        if ($type eq 'enum') {
            die "$where requires a nonempty choices list\n"
                unless ref($spec->{choices}) eq 'ARRAY' && @{$spec->{choices}};
            my %seen;
            my @choices = map { _parameter_text($_, "$where choice") } @{$spec->{choices}};
            die "$where has duplicate choices\n" if grep { $seen{$_}++ } @choices;
            die "$where default is not a declared choice\n" unless $seen{$value};
            $entry{choices} = \@choices;
        }
    }
    die "$where bounds require a numeric type\n"
        if ($type ne 'integer' && $type ne 'number') && (exists($spec->{minimum}) || exists($spec->{maximum}));
    die "$where choices require enum type\n" if $type ne 'enum' && exists($spec->{choices});
    $entry{value} = $value;
    $entry{argument} = join('', $argument);
    return \%entry;
}

# Command-definition scope is deliberately independent of conversion scope.
# Return a fresh plan, never modify the YAML specification.
sub has_application_parameters {
    my ($command) = @_;
    return exists($command->{parameters})
        || (ref($command->{arguments}) eq 'ARRAY'
            && grep { ref($_) eq 'HASH' && exists($_->{parameter}) } @{$command->{arguments}});
}

sub application_plan {
    my ($command) = @_;
    return undef unless has_application_parameters($command);
    my $declared = $command->{parameters};
    die "command.parameters must contain only a nonempty application namespace\n"
        unless ref($declared) eq 'HASH' && keys(%$declared) == 1
            && ref($declared->{application}) eq 'HASH' && keys %{$declared->{application}};
    die "application parameters require a direct local executable, without class, recycling or command_user\n"
        if exists($command->{class}) || $command->{recycle} || exists($command->{command_user})
            || !defined($command->{command}) || ref($command->{command})
            || $command->{command} !~ /\A[A-Za-z0-9_\/.][A-Za-z0-9_\/.+-]*\z/;
    die "application parameters require an arguments list\n"
        unless ref($command->{arguments}) eq 'ARRAY';
    my %parameters;
    for my $name (sort keys %{$declared->{application}}) {
        die "invalid application parameter name '$name'\n" unless $name =~ /\A[A-Za-z][A-Za-z0-9_-]*\z/;
        $parameters{$name} = _parameter_declaration($name, $declared->{application}{$name}, 'application');
    }
    my @argv = (_parameter_text($command->{command}, 'application executable'));
    for my $arg (@{$command->{arguments}}) {
        if (ref($arg) eq 'HASH') {
            die "application binding must contain only parameter: application.NAME\n"
                unless keys(%$arg) == 1 && defined($arg->{parameter}) && !ref($arg->{parameter})
                    && $arg->{parameter} =~ /\Aapplication\.([A-Za-z][A-Za-z0-9_-]*)\z/;
            my $name = $1;
            my $entry = $parameters{$name} or die "unknown application parameter '$name'\n";
            push @{$entry->{bindings}}, {argv_index => scalar(@argv)};
            push @argv, $entry->{argument};
        } else {
            push @argv, _parameter_text($arg, 'application argument');
        }
    }
    for my $name (sort keys %parameters) {
        die "unused application parameter '$name'\n" unless @{$parameters{$name}{bindings}};
    }
    return {schema_version => 1, argv => \@argv, parameters => {application => \%parameters}};
}

# Display only; never execute the formatted line.
sub application_command_line {
    my ($plan) = @_;
    my ($command, @arguments) = @{$plan->{argv}};
    my @quoted = map { my $s = $_; $s =~ s/'/'"'"'/g; "'$s'" } @{$plan->{argv}};
    return {command => $command, arguments => \@arguments, command_prefix => [],
        original_command => join(' ', @quoted)};
}

sub bind_parameters {
    my ($conversion) = @_;
    return ($conversion, undef) unless exists $conversion->{parameters};
    my $declared = $conversion->{parameters};
    die "conversion.parameters must contain only a nonempty processing namespace\n"
        unless ref($declared) eq 'HASH' && keys(%$declared) == 1
            && ref($declared->{processing}) eq 'HASH' && keys %{$declared->{processing}};
    die "typed parameters require an inline chain or graph\n"
        unless ref($conversion->{graph}) eq 'ARRAY' || ref($conversion->{chain}) eq 'ARRAY';
    my %parameters;
    for my $name (sort keys %{$declared->{processing}}) {
        die "invalid processing parameter name '$name'\n" unless $name =~ /\A[A-Za-z][A-Za-z0-9_-]*\z/;
        $parameters{$name} = _parameter_declaration($name, $declared->{processing}{$name});
    }
    my %copy = %$conversion;
    for my $field (qw(graph chain comparisons)) {
        next unless exists $copy{$field};
        die "conversion.$field must be a list\n" unless ref($copy{$field}) eq 'ARRAY';
        my @entries;
        for my $item (@{$copy{$field}}) {
            die "conversion.$field entry must be a mapping\n" unless ref($item) eq 'HASH';
            my %entry = %$item;
            if (ref($entry{args}) eq 'ARRAY') {
                my @args;
                for my $arg (@{$entry{args}}) {
                    if (ref($arg) eq 'HASH') {
                        die "parameter binding must be a mapping with only parameter: processing.NAME\n"
                            unless keys(%$arg) == 1 && defined($arg->{parameter}) && !ref($arg->{parameter})
                                && $arg->{parameter} =~ /\Aprocessing\.([A-Za-z][A-Za-z0-9_-]*)\z/;
                        my $name = $1;
                        my $param = $parameters{$name} or die "unknown processing parameter '$name'\n";
                        die "parameter binding requires a valid operation name\n" unless identifier($entry{name});
                        push @{$param->{bindings}}, {
                            kind => $field eq 'comparisons' ? 'comparison' : 'derivation',
                            name => $entry{name}, argv_index => scalar(@args) + 1,
                            reference => ($field ne 'comparisons' && !$entry{observed_only}) ? 1 : 0,
                        };
                        # Existing interpolation is single-pass. Escape braces
                        # so parameter data cannot introduce a second template.
                        my $literal = $param->{argument};
                        $literal =~ s/([{}])/$1$1/g;
                        push @args, $literal;
                    } else {
                        push @args, $arg;
                    }
                }
                $entry{args} = \@args;
            }
            push @entries, \%entry;
        }
        $copy{$field} = \@entries;
    }
    for my $name (sort keys %parameters) {
        die "unused processing parameter '$name'\n" unless @{$parameters{$name}{bindings}};
    }
    # Legacy compare arguments are not part of this declaration contract.
    # Require explicit checkpoints for parameterized comparisons.
    if (ref($copy{compare}) eq 'HASH' && ref($copy{compare}{args}) eq 'ARRAY') {
        die "parameter bindings in compare.args require explicit comparisons\n" if grep { ref($_) } @{$copy{compare}{args}};
    }
    return (\%copy, {processing => \%parameters});
}

# CLI values are data, not YAML, JSON, shell expressions or templates.
# ASCII parameter names are qualified by their namespace; split only on
# the first equals sign so string parameters can contain '=' or be empty.
sub parse_parameter_overrides {
    my ($arguments) = @_;
    my %values;
    for my $arg (@$arguments) {
        die "--parameter requires application.NAME=VALUE or processing.NAME=VALUE\n"
            unless $arg =~ /\A((?:application|processing)\.[A-Za-z][A-Za-z0-9_-]*)=(.*)\z/s;
        my ($name, $value) = ($1, $2);
        die "duplicate parameter override '$name'\n" if exists $values{$name};
        $value = Encode::decode('UTF-8', $value, Encode::FB_CROAK()) unless utf8::is_utf8($value);
        $values{$name} = _parameter_text($value, "override $name");
    }
    return \%values;
}

# Deliberately narrow D10b scope: one exact module, one direct local command,
# one enabled indexed assertion. No implicit broadcasts or harness lifecycle.
# Construct a fresh shallow copy of the changed declaration branches only.
# Existing definition objects are not modified until all validation succeeds.
sub parameter_override_target {
    my ($modules, $values) = @_;
    die "parameter overrides require exactly one module with one command and one assertion\n"
        unless @$modules == 1 && @{$modules->[0]{command_definitions} || []} == 1
            && @{$modules->[0]{command_definitions}[0]{command_tests} || []} == 1;
    my ($module) = @$modules;
    my ($command) = @{$module->{command_definitions}};
    my ($test) = @{$command->{command_tests}};
    for my $element ($module, $command, $test) {
        die "parameter overrides require an enabled local case without harnessing, preparation or reparation\n"
            if $element->{disabled} || $element->{error}
                || grep { exists($element->{$_}) } qw(harnessing preparation reparation);
    }
    die "parameter overrides require a direct local command without class, recycling or command_user\n"
        if exists($command->{class}) || $command->{recycle} || exists($command->{command_user})
            || !defined($command->{command}) || ref($command->{command})
            || $command->{command} !~ /\A[A-Za-z0-9_\/.][A-Za-z0-9_\/.+-]*\z/;
    my $conversion = $test->{conversion};
    die "parameter overrides require conversion.reference_identity: parameter-set, an explicit conversion.id and actual acquisition\n"
        unless ref($conversion) eq 'HASH' && ($conversion->{reference_identity} // '') eq 'parameter-set'
            && identifier($conversion->{id}) && ref($conversion->{actual}) eq 'HASH';
    # Validate original declarations before replacing a default: an override
    # must not conceal a malformed specification.
    application_plan($command);
    bind_parameters($conversion);
    my %effective_command = %$command;
    my %effective_conversion = %$conversion;
    my %arguments;
    for my $qualified (sort keys %$values) {
        my ($namespace, $name) = split /\./, $qualified, 2;
        my $owner = $namespace eq 'application' ? \%effective_command : \%effective_conversion;
        my $parameters = $owner->{parameters} || {};
        die "unknown parameter override '$qualified'\n"
            unless ref($parameters->{$namespace}) eq 'HASH' && ref($parameters->{$namespace}{$name}) eq 'HASH';
        my $declaration = $parameters->{$namespace}{$name};
        my %changed = (%$declaration, default => $values->{$qualified});
        my $entry = _parameter_declaration($name, \%changed, $namespace);
        $owner->{parameters} = {%$parameters, $namespace => {%{$parameters->{$namespace}}, $name => \%changed}};
        $arguments{$qualified} = $entry->{argument};
    }
    return { module => $module, command => $command, test => $test,
        effective_command => \%effective_command, effective_conversion => \%effective_conversion,
        arguments => \%arguments };
}

# Reuse the same applicability checks before an override run starts and at
# the ordinary comparison boundary. The latter remains essential if inputs
# change between preflight and processing.
sub indexed_reference_preflight {
    my ($base, $case, $stem, $processing, $application, $stages, $plan) = @_;
    my $id = parameter_set_id($processing, $application);
    my ($reference, $path, $fingerprint) = read_parameter_reference($base, $id, $case);
    require_parameter_contract($reference, $processing, $application);
    my %stages = map { $_->{name} => $_ } @$stages;
    for my $point (@$plan) {
        my $paths = stage_paths($case, $stem, $stages{$point->{subject}});
        my $expected = parameter_reference_path($base, "parameter-sets/$id/$paths->{benchmark_path}");
        $point->{expected_path} = $expected;
        $point->{expected_fingerprint} = parameter_benchmark_fingerprint(
            $reference, $point->{subject}, $paths->{benchmark_path}, $expected);
    }
    return ($id, $path, $fingerprint);
}

# D10a: hash the actual, typed argument representation, not JSON numeric
# formatting, metadata, or the order of the declaration mapping. The case
# identity remains a separate path component.
sub parameter_set_id {
    my ($processing, $application) = @_;
    my %namespaces = (%{$processing || {}}, %{$application ? $application->{parameters} : {}});
    my $sha = Digest::SHA->new(256);
    $sha->add("vigilia-parameter-set-v1\n");
    my $count = 0;
    for my $namespace (sort keys %namespaces) {
        for my $name (sort keys %{$namespaces{$namespace}}) {
            my $entry = $namespaces{$namespace}{$name};
            for my $field ($namespace, $name, $entry->{type}, $entry->{argument}) {
                my $bytes = Encode::encode('UTF-8', $field);
                $sha->add(length($bytes) . ':' . $bytes);
            }
            ++$count;
        }
    }
    die "parameter-set reference identity requires typed parameters\n" unless $count;
    return $sha->hexdigest;
}

sub parameter_reference_base {
    my ($base, $id) = @_;
    die "invalid parameter-set identity\n" unless defined($id) && $id =~ /\A[0-9a-f]{64}\z/;
    return "$base/parameter-sets/$id";
}

# Do not follow symbolic links within an indexed reference tree, even when
# they lead to another parameter set with identical bytes.
sub parameter_reference_path {
    my ($base, $relative) = @_;
    die "unsafe parameter reference path\n" unless relative_path($relative);
    for my $component (split m{/}, $relative) {
        $base .= "/$component";
        die "symlink in parameter reference path: $base\n" if -l $base;
    }
    return $base;
}

sub parameter_reference_policy {
    my ($policy) = @_;
    $policy //= {};
    die "indexed reference requires snapshot provenance and reserves input parameter-reference\n"
        unless ref($policy) eq 'HASH' && ($policy->{external_inputs} // 'snapshot') eq 'snapshot'
            && (!exists($policy->{inputs}) || (ref($policy->{inputs}) eq 'HASH'
                && !exists($policy->{inputs}{'parameter-reference'})));
    return $policy;
}

sub read_parameter_reference {
    my ($base, $id, $case) = @_;
    my $path = parameter_reference_path($base, "parameter-sets/$id/derived-and-generated/$case/processing-provenance.json");
    die "parameter-set reference not found: $path\n" unless -f $path;
    open my $fh, '<:raw', $path or die "cannot read parameter-set reference: $!\n";
    my $bytes = do { local $/; <$fh> };
    close $fh or die "cannot close parameter-set reference: $!\n";
    my $record = JSON::PP->new->utf8->decode($bytes);
    die "parameter-set reference identity or status mismatch\n"
        unless ref($record) eq 'HASH' && ($record->{schema_version} // 0) == 1
            && ($record->{mode} // '') eq 'reference' && ($record->{status} // '') eq 'completed'
            && !$record->{integrity_error} && !exists($record->{application_execution})
            && ($record->{case} // '') eq $case && ($record->{parameter_set_id} // '') eq $id
            && parameter_set_id($record->{parameters}, $record->{reference_application_plan}) eq $id
            && ref($record->{steps}) eq 'ARRAY';
    return ($record, $path, {sha256 => Digest::SHA::sha256_hex($bytes), size => length($bytes)});
}

# Parameter identity excludes descriptive metadata and static argument slots.
# The applicability record is deliberately stricter: a changed declaration or
# application argv requires review even if the effective-value ID is unchanged.
sub require_parameter_contract {
    my ($reference, $processing, $application) = @_;
    my $plan = $application ? {map { $_ => $application->{$_} } qw(schema_version argv parameters)} : undef;
    my $json = JSON::PP->new->canonical->allow_nonref;
    die "parameter-set reference declaration or application argv differs\n"
        unless $json->encode($reference->{parameters}) eq $json->encode($processing)
            && $json->encode($reference->{reference_application_plan}) eq $json->encode($plan);
}

sub parameter_benchmark_fingerprint {
    my ($record, $subject, $relative, $path) = @_;
    my @steps = grep { $_->{kind} eq 'benchmark' && $_->{name} eq $subject && $_->{status} eq 'passed' } @{$record->{steps}};
    my @outputs = @steps == 1 ? values %{$steps[0]{outputs} || {}} : ();
    die "unrecorded parameter-set benchmark: $relative\n"
        unless @outputs == 1 && ($outputs[0]{path} // '') eq $relative
            && ($outputs[0]{sha256} // '') =~ /\A[0-9a-f]{64}\z/ && defined($outputs[0]{size});
    die "parameter-set benchmark differs from reference record: $path\n"
        unless -f $path && _same_content($outputs[0], _fingerprint($path));
    return {sha256 => $outputs[0]{sha256}, size => $outputs[0]{size}};
}

# Check the bytes actually captured by provenance_step before comparator launch.
sub require_captured_fingerprint {
    my ($entry, $fingerprint) = @_;
    die "parameter-set reference input changed before execution\n"
        unless $entry && _same_content($entry, $fingerprint);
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
    die "invalid processing stage name or extension\n" unless identifier($name) && identifier($ext) && $name !~ /\A(?:artifact-index\.json|processing-provenance\.json|processing-snapshots)\z/;
    die "invalid processing artifact stem\n" unless defined($stem) && !ref($stem)
        && length($stem) && $stem ne '.' && $stem ne '..' && $stem !~ /[\x00-\x1f\x7f\\\/]/;
    my $suffix = length($mirror) ? "/$mirror" : '';
    my $leaf = "$stem.$ext";
    die "artifact filename conflicts with stage descriptor\n" if $leaf eq 'descriptor.yml' || $leaf eq 'processing-provenance.json';
    return {
        id => $name,
        path => "derived-and-generated$suffix/$name/$leaf",
        ($stage->{benchmark} ? (benchmark_path => "benchmarks$suffix/$name/$leaf") : ()),
        (defined($stage->{produces}) ? (domain => $stage->{produces}) : ()),
    };
}

# Validate comparison checkpoints against the resolved sequential chain.
# For graph mode, validate the same comparator contract against named output
# descriptors; graph_plan validates dependencies instead of a sequential tail.
sub comparison_plan {
    my ($conversion, $chain, $graph) = @_;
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
                unless identifier($name) && !$names{$name}++ && $name !~ /\A(?:artifact-index\.json|processing-provenance\.json|processing-snapshots)\z/;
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
    return \@plan if $graph;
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

# Explicit graph declarations are opt-in. The old chain planner remains intact.
# A node produces named artifacts; comparison outputs share that namespace.
sub graph_plan {
    my ($conversion) = @_;
    my $graph = $conversion->{graph};
    die "conversion.graph must be a non-empty list\n" unless ref($graph) eq 'ARRAY' && @$graph;
    die "conversion.graph cannot be combined with chain or compare\n"
        if exists($conversion->{chain}) || exists($conversion->{compare});
    my $policy = $conversion->{on_error} // 'stop';
    die "graph on_error must be stop or continue-independent\n"
        unless !ref($policy) && ($policy eq 'stop' || $policy eq 'continue-independent');
    my $domain = sub { defined($_[0]) && !ref($_[0]) && length($_[0]) && $_[0] !~ /[\x00-\x1f\x7f]/ };
    die "graph requires source_domain\n" unless $domain->($conversion->{source_domain});
    die "graph requires a reference input path\n"
        unless defined($conversion->{input}) && !ref($conversion->{input}) && length($conversion->{input});
    my %artifacts = (source => { produces => $conversion->{source_domain} });
    my $sources = $conversion->{sources} // {};
    die "graph sources must be a mapping\n" unless ref($sources) eq 'HASH';
    for my $id (sort keys %$sources) {
        my $entry = $sources->{$id};
        die "invalid graph source '$id'\n" unless identifier($id) && !$artifacts{$id}
            && ref($entry) eq 'HASH' && $domain->($entry->{produces})
            && defined($entry->{input}) && !ref($entry->{input}) && length($entry->{input});
        $artifacts{$id} = { produces => $entry->{produces} };
    }
    my (%nodes, %producer, @nodes, @outputs);
    for my $node (@$graph) {
        die "graph node must be a mapping\n" unless ref($node) eq 'HASH';
        my $name = $node->{name};
        die "invalid or duplicate graph node name\n" unless identifier($name) && !$nodes{$name};
        die "graph node '$name' needs a program and scalar args\n"
            unless identifier($node->{program}) && ref($node->{args}) eq 'ARRAY'
                && !grep { !defined($_) || ref($_) } @{$node->{args}};
        for my $field (qw(inputs outputs)) {
            die "graph node '$name' requires non-empty $field mapping\n"
                unless ref($node->{$field}) eq 'HASH' && keys %{$node->{$field}};
        }
        my %copy = %$node;
        $copy{inputs} = { %{$node->{inputs}} };
        $copy{outputs} = [];
        for my $id (sort keys %{$node->{outputs}}) {
            my $out = $node->{outputs}{$id};
            die "invalid or duplicate graph artifact '$id'\n"
                unless identifier($id) && $id !~ /\A(?:artifact-index\.json|processing-provenance\.json|processing-snapshots)\z/ && !$artifacts{$id};
            die "graph artifact '$id' requires produces and a valid extension\n"
                unless ref($out) eq 'HASH' && $domain->($out->{produces}) && identifier($out->{extension});
            die "observed-only graph output '$id' cannot be a benchmark\n" if $node->{observed_only} && $out->{benchmark};
            my $entry = { %$out, name => $id, observed_only => $node->{observed_only} ? 1 : 0 };
            $artifacts{$id} = $entry;
            $producer{$id} = $name;
            push @outputs, $entry;
            push @{$copy{outputs}}, $entry;
        }
        $nodes{$name} = \%copy;
        push @nodes, \%copy;
    }
    # The existing comparison validator owns comparator declarations and
    # their output contract. Graph outputs are synthetic subject stages.
    my $comparisons = comparison_plan($conversion, \@outputs, 1);
    die "runtime graph requires comparison checkpoints\n" if exists($conversion->{actual}) && !@$comparisons;
    for my $point (@$comparisons) {
        die "comparison name '$point->{name}' conflicts with graph source\n" if $artifacts{$point->{name}};
        next unless $point->{output};
        $artifacts{$point->{name}} = { %{$point->{output}}, observed_only => 1 };
        $producer{$point->{name}} = $producer{$point->{subject}};
    }
    for my $node (@nodes) {
        my %deps;
        for my $port (sort keys %{$node->{inputs}}) {
            my $in = $node->{inputs}{$port};
            die "invalid graph input port '$port'\n" unless identifier($port);
            die "graph input '$port' requires artifact and consumes\n"
                unless ref($in) eq 'HASH' && identifier($in->{artifact}) && $domain->($in->{consumes});
            my $id = $in->{artifact};
            die "unknown graph artifact '$id'\n" unless $artifacts{$id};
            die "graph input '$port' consumes incompatible domain for '$id'\n"
                unless $in->{consumes} eq $artifacts{$id}->{produces};
            die "reference graph node '$node->{name}' depends on observed-only artifact '$id'\n"
                if !$node->{observed_only} && $artifacts{$id}->{observed_only};
            $deps{$producer{$id}} = 1 if exists $producer{$id};
        }
        $node->{dependencies} = [sort keys %deps];
    }
    # Stable topological order: the first ready node in declaration order.
    my (@ordered, %done);
    while (@ordered < @nodes) {
        my ($ready) = grep { !$done{$_->{name}} && !grep { !$done{$_} } @{$_->{dependencies}} } @nodes;
        die "cyclic graph artifact dependencies\n" unless $ready;
        push @ordered, $ready;
        $done{$ready->{name}} = 1;
    }
    my @ordered_outputs = map { @{$_->{outputs}} } @ordered;
    my %position;
    $position{$ordered_outputs[$_]->{name}} = $_ for 0 .. $#ordered_outputs;
    @$comparisons = sort { $position{$a->{subject}} <=> $position{$b->{subject}} } @$comparisons;
    return { nodes => \@ordered, outputs => \@ordered_outputs, comparisons => $comparisons,
        on_error => $policy, source_domain => $conversion->{source_domain}, sources => $sources };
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

# Case-scoped processing provenance. The engine is the sole writer; atomic
# snapshots leave a running record after interruption. This is not a sandbox,
# a signature, or a claim that arbitrary plugin dependencies are exhaustive.
our $ACTIVE;

sub _fingerprint {
    my ($path) = @_;
    die "processing evidence: not a regular file: $path\n" unless -f $path;
    open my $fh, '<:raw', $path or die "cannot open $path: $!\n";
    my $sha = Digest::SHA->new(256);
    my $size = 0;
    while (1) {
        my $n = read($fh, my $buffer, 1024 * 1024);
        die "cannot read $path: $!\n" unless defined $n;
        last unless $n;
        $sha->add($buffer); $size += $n;
    }
    close $fh or die "cannot close $path: $!\n";
    return { sha256 => $sha->hexdigest, size => $size };
}

sub _same_content {
    my ($a, $b) = @_;
    return $a->{sha256} eq $b->{sha256} && $a->{size} == $b->{size};
}

sub _relative_to_base {
    my ($absolute) = @_;
    my $prefix = $ACTIVE->{base};
    $prefix .= '/' unless $prefix =~ m{/$};
    return undef unless index($absolute, $prefix) == 0;
    my $relative = substr($absolute, length($prefix));
    return relative_path($relative) ? $relative : undef;
}

sub _persist_provenance {
    write_index($ACTIVE->{filename}, $ACTIVE->{record});
}

sub provenance_begin {
    my (%args) = @_;
    my $policy = $args{policy} // {};
    die "conversion.provenance must be a mapping with optional external_inputs and inputs\n"
        unless ref($policy) eq 'HASH' && !grep { $_ ne 'external_inputs' && $_ ne 'inputs' } keys %$policy;
    my $declared = $policy->{inputs} // {};
    die "provenance.inputs must map identifiers to file paths\n" unless ref($declared) eq 'HASH'
        && !grep { !identifier($_) || !defined($declared->{$_}) || ref($declared->{$_}) || !length($declared->{$_}) } keys %$declared;
    my $retention = $policy->{external_inputs} // 'snapshot';
    die "provenance.external_inputs must be snapshot or digest-only\n"
        unless !ref($retention) && ($retention eq 'snapshot' || $retention eq 'digest-only');
    File::Path::make_path($args{base});
    my $base = Cwd::abs_path($args{base}) or die "cannot resolve processing base\n";
    my $filename = "$base/$args{path}";
    die "unsafe provenance path\n" unless relative_path($args{path});
    File::Path::make_path(dirname($filename));
    die "unsafe provenance directory\n" unless Cwd::abs_path(dirname($filename)) eq dirname($filename);
    die "unsafe provenance record: $filename\n" if -l $filename || (-e $filename && ($args{mode} eq 'observed' || !-f $filename));
    if (-e $filename) {
        my @target = stat($filename);
        for my $known (@{$args{protected_paths} || []}, values %$declared) {
            my @source = stat($known);
            die "provenance record aliases an input: $filename\n" if @source && $source[0] == $target[0] && $source[1] == $target[1];
        }
    }
    my $reference_source;
    if ($args{mode} eq 'reference') {
        local $SIG{CHLD} = 'DEFAULT';
        $reference_source = Neurospaces::Tester::Provenance::source($args{source_directory});
    }
    $ACTIVE = { base => $base, filename => $filename, retention => $retention,
        record => { schema_version => 1, mode => $args{mode}, case => $args{case},
            run_id => $args{run_id}, assertion_id => $args{assertion_id},
            ($reference_source ? (source_revision => $reference_source) : ()),
            ($args{parameters} ? (parameters => $args{parameters}) : ()),
            ($args{parameter_set_id} ? (parameter_set_id => $args{parameter_set_id}) : ()),
            ($args{reference_application_plan} && $args{mode} eq 'reference'
                ? (reference_application_plan => $args{reference_application_plan}) : ()),
            ($args{application_execution} && $args{mode} eq 'observed'
                ? (application_execution => $args{application_execution}) : ()),
            external_inputs => $retention, status => 'running',
            started_at_epoch => Time::HiRes::time(), working_directory => Cwd::getcwd(), steps => [], records => {}, declared_inputs => {}, declared_input_paths => $declared },
        declared_paths => $declared };
    _persist_provenance();
    for my $id (sort keys %$declared) {
        $ACTIVE->{record}{declared_inputs}{$id} = _file_evidence($declared->{$id}, 0);
        _persist_provenance();
    }
}

# Inputs inside the processing base are retained in place. External inputs
# (especially committed benchmarks) are copied by digest unless explicitly
# configured otherwise. Executables are fingerprinted, not copied.
sub _file_evidence {
    my ($path, $output) = @_;
    my $resolved = Cwd::abs_path($path);
    die "processing evidence: missing file '$path'\n" unless defined($resolved) && -f $resolved;
    my $relative = _relative_to_base($resolved);
    my $entry = { %{_fingerprint($resolved)}, original_path => "$path" };
    if (defined $relative) {
        die "processing evidence: unsafe output '$path'\n" if $output && -l $path;
        $entry->{path} = $relative;
        $entry->{retention} = 'in-place';
    } elsif ($output) {
        die "processing output outside evidence base: $path\n";
    } elsif ($ACTIVE->{retention} eq 'snapshot') {
        my $folder = dirname($ACTIVE->{filename}) . '/processing-snapshots';
        File::Path::make_path($folder);
        die "unsafe processing snapshot directory\n" unless Cwd::abs_path($folder) eq $folder;
        my $target = "$folder/$entry->{sha256}";
        die "unsafe processing snapshot\n" if -l $target;
        if (!-e $target) {
            my ($handle, $temporary) = tempfile('.snapshot.XXXXXXXX', DIR => $folder, UNLINK => 0);
            close $handle or die "cannot close snapshot: $!\n";
            if (!File::Copy::copy($resolved, $temporary) || !_same_content($entry, _fingerprint($temporary))) {
                unlink $temporary;
                die "cannot preserve external processing input '$path'\n";
            }
            rename($temporary, $target) or die "cannot publish snapshot: $!\n";
        }
        die "processing snapshot digest mismatch\n" unless _same_content($entry, _fingerprint($target));
        $entry->{path} = _relative_to_base($target);
        $entry->{retention} = 'snapshot';
    } else {
        $entry->{retention} = 'digest-only';
    }
    return $entry;
}

sub _program_evidence {
    my ($name) = @_;
    my @candidates = $name =~ m{/} ? ($name) : map { "$_/$name" } File::Spec->path();
    for my $candidate (@candidates) {
        next unless -f $candidate && -x $candidate;
        my $resolved = Cwd::abs_path($candidate);
        return { resolved_path => $resolved, %{_fingerprint($resolved)} };
    }
    return { unavailable => JSON::PP::true };
}

# Called by acquisition transports once their actual argv is expanded.
sub provenance_transport_argv {
    my (@argv) = @_;
    return unless $ACTIVE;
    die "transport needs an executable\n" unless @argv && defined($argv[0]) && length($argv[0]);
    my $record = $ACTIVE->{record}{steps}[-1];
    die "transport provenance outside acquisition\n" unless $record->{kind} eq 'acquisition' && $record->{status} eq 'running';
    $record->{argv} = [map { "$_" } @argv];
    $record->{program} = _program_evidence($argv[0]);
    _persist_provenance();
}

sub _check_declared_inputs {
    for my $id (sort keys %{$ACTIVE->{declared_paths}}) {
        my $entry = $ACTIVE->{record}{declared_inputs}{$id};
        die "declared processing input '$id' changed or was not captured\n" unless $entry
            && _same_content($entry, _fingerprint($ACTIVE->{declared_paths}{$id}));
    }
}

# Record the exact expanded argv and declared inputs before launch. The
# callback returns a raw wait status (or synthetic copy status); successful
# outputs are credited only after all of them exist and inputs are unchanged.
sub provenance_step {
    my ($kind, $name, $argv, $inputs, $outputs, $execute, $details) = @_;
    unless ($ACTIVE) {
        my @result = $execute->();
        return wantarray ? @result : $result[0];
    }
    my $record = { ordinal => scalar(@{$ACTIVE->{record}{steps}}) + 1,
        kind => $kind, name => $name, argv => [map { "$_" } @$argv], status => 'running',
        status_source => ($kind eq 'acquisition' || $kind eq 'benchmark' ? 'operation' : 'wait'),
        inputs => {}, outputs => {}, started_at_epoch => Time::HiRes::time(),
        ($details ? (details => $details) : ()) };
    push @{$ACTIVE->{record}{steps}}, $record;
    my $start = Time::HiRes::clock_gettime(Time::HiRes::CLOCK_MONOTONIC());
    _persist_provenance();
    my @result;
    my $ok = eval {
        _check_declared_inputs();
        for my $id (sort keys %$inputs) { $record->{inputs}{$id} = _file_evidence($inputs->{$id}, 0); }
        $record->{program} = _program_evidence($argv->[0]) if @$argv;
        _persist_provenance();
        @result = $execute->();
        my $status = $result[0];
        $record->{wait_status} = $status;
        $record->{diagnostic} = "$result[1]" if $status && defined($result[1]);
        $record->{verdict} = $status == 0 ? 'passed' : 'failed'
            if $kind eq 'comparison' && ($status == 0 || $status == 256);
        for my $id (sort keys %$inputs) {
            die "processing input changed during '$name': $inputs->{$id}\n"
                unless _same_content($record->{inputs}{$id}, _fingerprint($inputs->{$id}));
        }
        _check_declared_inputs();
        if (@{$record->{argv}} && !$record->{program}{unavailable}) {
            my $after = _program_evidence($record->{argv}[0]);
            die "processing executable changed during '$name'\n"
                if $after->{unavailable} || $after->{resolved_path} ne $record->{program}{resolved_path}
                    || !_same_content($record->{program}, $after);
        }
        if ($status == 0 || ($kind eq 'comparison' && $status == 256)) {
            my %complete;
            for my $id (sort keys %$outputs) {
                my $path = $outputs->{$id};
                die "$kind '$name' output missing or not a regular file: $path\n" unless -f $path && !-l $path;
                $complete{$id} = _file_evidence($path, 1);
            }
            $record->{outputs} = \%complete;
            $record->{status} = $status ? 'failed' : 'passed';
        } else { $record->{status} = 'error'; }
        1;
    };
    my $error = $@;
    if (!$ok) { $record->{status} = 'error'; $record->{error} = "$error"; }
    $record->{duration_seconds} = Time::HiRes::clock_gettime(Time::HiRes::CLOCK_MONOTONIC()) - $start;
    $record->{finished_at_epoch} = Time::HiRes::time();
    _persist_provenance();
    die $error unless $ok;
    return wantarray ? @result : $result[0];
}

sub provenance_finish {
    my ($status, $records, $diagnostic) = @_;
    return unless $ACTIVE;
    $ACTIVE->{record}{diagnostic} = "$diagnostic" if defined($diagnostic) && length($diagnostic);
    for my $id (sort keys %$records) {
        my $path = $records->{$id};
        $ACTIVE->{record}{records}{$id} = _file_evidence($path, 1) if -f $path;
    }
    my $integrity = eval {
        my %checked;
        for my $entry (values %{$ACTIVE->{record}{declared_inputs}}) {
            next unless defined $entry->{path};
            $checked{$entry->{path}} = _fingerprint("$ACTIVE->{base}/$entry->{path}");
            die "retained declared processing input changed: $entry->{path}\n"
                unless _same_content($entry, $checked{$entry->{path}});
        }
        for my $step (@{$ACTIVE->{record}{steps}}) {
            for my $entry (values %{$step->{inputs}}, values %{$step->{outputs}}) {
                next unless defined $entry->{path};
                my $key = $entry->{path};
                $checked{$key} //= _fingerprint("$ACTIVE->{base}/$key");
                die "retained processing artifact changed: $key\n"
                    unless _same_content($entry, $checked{$key});
            }
        }
        1;
    };
    my $error = $@;
    $ACTIVE->{record}{status} = $integrity ? $status : 'error';
    $ACTIVE->{record}{integrity_error} = "$error" unless $integrity;
    $ACTIVE->{record}{finished_at_epoch} = Time::HiRes::time();
    _persist_provenance();
    die $error unless $integrity;
}

1;
