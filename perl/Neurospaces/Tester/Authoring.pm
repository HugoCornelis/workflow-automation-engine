# SPDX-License-Identifier: AGPL-3.0-or-later
package Neurospaces::Tester::Authoring;
use strict;
use warnings;
use Neurospaces::KnowledgeAuthoring ();
use File::Basename qw(dirname);
use Encode qw(encode decode FB_CROAK);

sub _read { Neurospaces::KnowledgeAuthoring::read_text($_[0]) }
sub _path { Neurospaces::KnowledgeAuthoring::source_path(@_) }
sub _yaml { require YAML::PP; encode('UTF-8', YAML::PP::Dump($_[0])) }
sub load_mapping {
    my ($path) = @_;
    require YAML::PP;
    my $value = YAML::PP::Load(decode('UTF-8', _read($path), FB_CROAK));
    die "$path: expected a YAML mapping\n" unless ref $value eq 'HASH';
    return $value;
}

sub module_path {
    my ($root, $name) = @_;
    my $base = _path($root, $name);
    my @paths = $name =~ /(?:\.module\.yml|\/summary\.yml)\z/ ? ($base) :
        ("$base.module.yml", "$base/summary.yml");
    my @existing = grep { -f $_ && !-l $_ } @paths;
    die "Module is missing or ambiguous: $name\n" unless @existing == 1;
    my $relative = substr($existing[0], length($root) + 1);
    return _path($root, $relative);
}

# Resolve the CLI selectors independently of YAML loading. Retain the
# negated --no-file-structured spelling accepted by Getopt::Long.
sub module_layout {
    my ($file_structured, $standalone) = @_;
    die "Choose only one of --file-structured and --standalone\n"
        if defined $file_structured && defined $standalone;
    return $standalone ? 0 : 1 if defined $standalone;
    return $file_structured ? 1 : 0 if defined $file_structured;
    return 1;
}

sub module_plan {
    my ($root, $name, $description, $options) = @_;
    $name =~ s/\.module\.yml\z//;
    Neurospaces::KnowledgeAuthoring::relative_name($name);
    die "Module already exists: $name\n" if -e _path($root, "$name.module.yml") || -e _path($root, $name);
    my $structured = $options->{structured} // 1;
    my $relative = $structured ? "$name/summary.yml" : "$name.module.yml";
    my $definition = {name => $relative, description => $description};
    $definition->{comment} = $options->{comment} if defined $options->{comment};
    $definition->{documentation} = $options->{documentation} if $options->{documentation};
    my @plan;
    if ($structured) {
        push @plan, {path => _path($root, $name), kind => 'directory'},
            {path => _path($root, "$name/command_definitions"), kind => 'directory'};
    } else { $definition->{command_definitions} = []; }
    push @plan, {path => _path($root, $relative), after => _yaml($definition)};
    return \@plan;
}

sub templates {
    return { 'exit-code' => 'Expected exit status', 'exact-output' => 'Exact output',
        'pattern-output' => 'Regular expression', interactive => 'Read a prompt and send a reply',
        'file-comparison' => 'Compare an artifact with a reference after a readiness message',
        'reference-comparison' => 'Independent reference output', requirement => 'Traceable requirement',
        'numerical-comparison' => 'Exit status of an independently reviewed numerical comparator',
        statistical => 'Exit status of an independently reviewed statistical comparator',
        'parameter-sweep' => 'Exit status of an independently reviewed sweep driver',
        docker => 'Explicit expectation for a command using existing module Docker harness' };
}
sub check_template {
    my ($name, $o) = @_;
    return unless defined $name;
    die "Unknown specification template: $name\n" unless exists templates()->{$name};
    my %required = ('exit-code' => 'exit_code', 'exact-output' => 'exact', 'pattern-output' => 'regex',
        interactive => 'prompt', 'file-comparison' => 'output_file', 'reference-comparison' => 'from_file',
        'numerical-comparison' => 'exit_code', statistical => 'exit_code', 'parameter-sweep' => 'exit_code');
    die "Template $name needs $required{$name}\n" if exists $required{$name} && !defined $o->{$required{$name}};
    die "Requirement template needs --requirement\n" if $name eq 'requirement' && !@{$o->{requirements} || []};
    die "File comparison template needs --expect-prompt for artifact readiness\n" if $name eq 'file-comparison' && !defined $o->{prompt};
}

sub build_command {
    my ($command, $description, $o) = @_;
    die "Command and description are required\n" unless defined $command && length $command && defined $description && length $description;
    check_template($o->{template}, $o);
    die "--send requires --expect-prompt\n" if defined $o->{send} && !defined $o->{prompt};
    my @reads = grep { defined $o->{$_} } qw(text exact regex from_file output_file);
    die "Choose one output expectation\n" if @reads > 1;
    my $test = {description => $description};
    if (defined $o->{text}) { $test->{read} = $o->{text}; }
    if (defined $o->{exact}) { $test->{read} = {exact => $o->{exact}}; }
    if (defined $o->{regex}) { eval { qr/$o->{regex}/ }; die "Invalid regular expression: $@" if $@; $test->{read} = ['-re', $o->{regex}]; }
    if (defined $o->{from_file}) { $test->{read} = {exact => decode('UTF-8', _read($o->{from_file}), FB_CROAK)}; }
    if (defined $o->{output_file}) {
        die "--reference-file is required with --expect-file\n" unless defined $o->{reference_file};
        $test->{read} = {application_output_file => $o->{output_file}, expected_output_file => $o->{reference_file}};
    } elsif (defined $o->{reference_file}) { die "--reference-file requires --expect-file\n"; }
    if (defined $o->{exit_code}) {
        die "Exit code must be an integer from 0 to 255\n" unless $o->{exit_code} =~ /\A[0-9]+\z/ && $o->{exit_code} <= 255;
        $test->{exit_code} = 0 + $o->{exit_code};
    }
    die "Supply an independent expectation or --capture --preview\n" unless exists $test->{read} || exists $test->{exit_code};
    if (defined $o->{timeout}) {
        die "Timeout must be positive\n" unless $o->{timeout} =~ /\A[0-9]+(?:\.[0-9]+)?\z/ && $o->{timeout} > 0;
        $test->{timeout} = 0 + $o->{timeout};
    }
    if ($o->{requirements} && @{$o->{requirements}}) {
        my %seen;
        for (@{$o->{requirements}}) {
            die "Invalid or duplicate requirement: $_\n" unless /\A[A-Z][A-Z0-9]*(?:[-._][A-Z0-9]+)+\z/ && !$seen{$_}++;
        }
        $test->{requirements} = $o->{requirements};
    }
    $test->{tags} = $o->{tags} if $o->{tags} && @{$o->{tags}};
    $test->{comment} = $o->{test_comment} if defined $o->{test_comment};
    $test->{white_space} = 'convert seen 0a to 0d 0a newlines' if $o->{normalize};
    my @tests;
    if (defined $o->{prompt}) {
        push @tests, {description => 'Wait for readiness or prompt', read => $o->{prompt}, (defined $o->{timeout} ? (timeout => $test->{timeout}) : ())};
        $test->{write} = $o->{send} if defined $o->{send};
    }
    push @tests, $test;
    my $definition = {command => $command, description => $description, command_tests => \@tests};
    $definition->{comment} = $o->{command_comment} if defined $o->{command_comment};
    return $definition;
}

sub command_plan {
    my ($root, $name, $definition, $prefix) = @_;
    my $path = module_path($root, $name);
    my $module = load_mapping($path);
    if ($path =~ /\.module\.yml\z/) {
        die "--test-prefix is only for file-structured modules\n" if defined $prefix;
        die "$path: command_definitions must be an array\n" unless ref $module->{command_definitions} eq 'ARRAY';
        push @{$module->{command_definitions}}, $definition;
        return [{path => $path, before => _read($path), after => _yaml($module)}];
    }
    my $directory = dirname($path) . '/command_definitions';
    die "Missing command_definitions: $directory\n" unless -d $directory && !-l $directory;
    opendir my $dh, $directory or die "Read $directory: $!\n";
    my @files = readdir $dh; closedir $dh;
    if (!defined $prefix) {
        my @numbers = sort {$a <=> $b} map { /\A(\d+)_.*\.yml\z/ ? $1 : () } @files;
        $prefix = @numbers ? $numbers[-1] + 10 : 100;
    }
    die "Invalid or already used test prefix\n" unless $prefix =~ /\A[0-9]+\z/ && !grep { /\A\Q$prefix\E_/ } @files;
    my $slug = lc $definition->{description}; $slug =~ s/[^a-z0-9]+/-/g; $slug =~ s/\A-+|-+\z//g;
    $slug = substr($slug || 'test', 0, 60);
    return [{path => "$directory/${prefix}_$slug.yml", after => _yaml($definition)}];
}

sub update_plan {
    my ($root, $name, $command, $index, $new_read) = @_;
    my $path = module_path($root, $name);
    my @sources;
    if ($path =~ /\.module\.yml\z/) {
        my $module = load_mapping($path);
        die "Invalid command_definitions\n" unless ref $module->{command_definitions} eq 'ARRAY';
        @sources = map { [$path, $module, $_] } @{$module->{command_definitions}};
    } else {
        my $directory = dirname($path) . '/command_definitions';
        die "Invalid command_definitions directory\n" unless -d $directory && !-l $directory;
        opendir my $dh, $directory or die "Read $directory: $!\n";
        for my $file (sort grep { /\.yml\z/ } readdir $dh) {
            my $p = "$directory/$file"; my $d = load_mapping($p); push @sources, [$p, $d, $d];
        }
        closedir $dh;
    }
    my @found = grep { ref $_->[2] eq 'HASH' && defined $_->[2]{command} && $_->[2]{command} eq $command } @sources;
    die "Command missing or ambiguous; select a unique command\n" unless @found == 1;
    my ($file, $document, $definition) = @{$found[0]};
    my $tests = $definition->{command_tests};
    die "Invalid assertion index\n" unless ref $tests eq 'ARRAY' && $index =~ /\A[1-9][0-9]*\z/ && $index <= @$tests;
    my $test = $tests->[$index - 1];
    die "Selected assertion has no read clause\n" unless ref $test eq 'HASH' && exists $test->{read};
    $test->{read} = $new_read;
    return [{path => $file, before => _read($file), after => _yaml($document)}];
}
# Native structural validation covers the declarative authoring profile.
# Extension fields are warnings by default, errors in strict mode. No test
# commands, converters, harnesses, Perl modules or references are executed.
my %known = (
    module => {map {$_ => 1} qw(name description documentation comment command_definitions tags harnessing numerical_compare disabled disable error parameters domains)},
    command => {map {$_ => 1} qw(command arguments description comment command_tests tags command_user class numerical_compare harnessing disabled disable error parameters domains)},
    test => {map {$_ => 1} qw(description read write wait timeout exit_code tester white_space tags disabled disable error requirements conversion figure comment numerical_compare)},
);
sub _issue {
    my ($issues, $path, $message, $severity) = @_;
    push @$issues, {path => $path, message => $message, severity => $severity || 'error'};
}
sub _fields {
    my ($object, $kind, $path, $issues, $strict) = @_;
    if (ref $object ne 'HASH') { _issue($issues, $path, 'Expected a mapping'); return 0; }
    for my $field (sort keys %$object) {
        _issue($issues, "$path/$field", "Unknown $kind field: $field", $strict ? 'error' : 'warning') unless $known{$kind}{$field};
    }
    for my $key (qw(description comment)) {
        _issue($issues, "$path/$key", 'Expected text') if exists $object->{$key} && (!defined $object->{$key} || ref $object->{$key});
    }
    if (exists $object->{tags}) {
        _issue($issues, "$path/tags", 'Expected an array of nonempty text tags') unless ref $object->{tags} eq 'ARRAY' && !grep { !defined $_ || ref $_ || !length $_ } @{$object->{tags}};
    }
    return 1;
}
sub _validate_test {
    my ($test, $path, $issues, $strict, $last) = @_;
    return unless _fields($test, 'test', $path, $issues, $strict);
    if (!grep { exists $test->{$_} } qw(read write wait exit_code tester conversion disabled disable error)) {
        _issue($issues, $path, 'No assertion or interaction declared');
    }
    if (exists $test->{exit_code}) {
        my $n = $test->{exit_code};
        _issue($issues, "$path/exit_code", 'Expected an integer from 0 to 255') unless defined $n && !ref $n && $n =~ /\A[0-9]+\z/ && $n <= 255;
        _issue($issues, "$path/exit_code", 'Exit assertion should terminate the command lifecycle', 'warning') unless $last;
    }
    for my $field (qw(timeout wait)) {
        next unless exists $test->{$field};
        my $n = $test->{$field};
        _issue($issues, "$path/$field", 'Expected a nonnegative number') unless defined $n && !ref $n && $n =~ /\A[0-9]+(?:\.[0-9]+)?\z/;
    }
    if (exists $test->{requirements}) {
        my $ids = $test->{requirements}; my %seen;
        _issue($issues, "$path/requirements", 'Expected unique valid requirement IDs') unless ref $ids eq 'ARRAY' && !grep { !defined $_ || ref $_ || !/\A[A-Z][A-Z0-9]*(?:[-._][A-Z0-9]+)+\z/ || $seen{$_}++ } @$ids;
    }
    if (exists $test->{read}) {
        my $r = $test->{read};
        if (!defined $r) { _issue($issues, "$path/read", 'Expected an output assertion'); }
        elsif (ref $r eq 'ARRAY') {
            if (@$r == 2 && defined $r->[0] && $r->[0] eq '-re' && defined $r->[1] && !ref $r->[1]) {
                eval { qr/$r->[1]/ }; _issue($issues, "$path/read", "Invalid regex: $@") if $@;
            } else { _issue($issues, "$path/read", 'Legacy Expect argument array outside authoring profile', $strict ? 'error' : 'warning'); }
        } elsif (ref $r eq 'HASH') {
            if (exists $r->{exact}) {
                _issue($issues, "$path/read/exact", 'Exact output must be scalar text and the only read key') unless defined $r->{exact} && !ref $r->{exact} && keys(%$r) == 1;
                _issue($issues, "$path/read/exact", 'Exact output should terminate the command lifecycle', 'warning') unless $last;
            } elsif (exists $r->{application_output_file}) {
                _issue($issues, "$path/read", 'File comparison requires an application file and one independent reference') unless defined $r->{application_output_file} && !ref $r->{application_output_file} && (exists $r->{expected_output_file} xor exists $r->{expected_output});
            } else { _issue($issues, "$path/read", 'Read mapping outside authoring profile', $strict ? 'error' : 'warning'); }
        } elsif (ref $r) { _issue($issues, "$path/read", 'Unsupported output assertion type'); }
    }
}
sub validate_command {
    my ($command, $path, $issues, $strict) = @_;
    return unless _fields($command, 'command', $path, $issues, $strict);
    _issue($issues, "$path/command", 'Expected nonempty command text') unless defined $command->{command} && !ref $command->{command} && length $command->{command};
    if (exists $command->{arguments}) {
        _issue($issues, "$path/arguments", 'Expected an array of scalar arguments') unless ref $command->{arguments} eq 'ARRAY' && !grep { !defined $_ || ref $_ } @{$command->{arguments}};
    }
    my $tests = $command->{command_tests};
    if (ref $tests ne 'ARRAY' || !@$tests) { _issue($issues, "$path/command_tests", 'Expected a nonempty assertion array'); return; }
    for my $i (0 .. $#$tests) { _validate_test($tests->[$i], "$path/command_tests/$i", $issues, $strict, $i == $#$tests); }
}
sub validate_file {
    my ($file, $strict) = @_;
    my @issues;
    eval {
        die "Only declarative .yml sources can be statically validated\n" unless $file =~ /\.yml\z/;
        my $value = load_mapping($file);
        if ($file =~ /(?:\.module\.yml|\/summary\.yml|\Asummary\.yml)\z/) {
            _fields($value, 'module', $file, \@issues, $strict);
            _issue(\@issues, "$file/name", 'Expected nonempty module identity') unless defined $value->{name} && !ref $value->{name} && length $value->{name};
            if ($file =~ /\.module\.yml\z/) {
                my $commands = $value->{command_definitions};
                if (ref $commands ne 'ARRAY') { _issue(\@issues, "$file/command_definitions", 'Expected an array'); }
                else { for my $i (0 .. $#$commands) { validate_command($commands->[$i], "$file/command_definitions/$i", \@issues, $strict); } }
            } else {
                my $directory = dirname($file) . '/command_definitions';
                die "Missing or unsafe command_definitions directory\n" unless -d $directory && !-l $directory;
                opendir my $dh, $directory or die "Read $directory: $!\n";
                for my $name (sort grep { /\.yml\z/ } readdir $dh) {
                    push @issues, @{validate_file("$directory/$name", $strict)};
                }
                closedir $dh;
            }
        } else { validate_command($value, $file, \@issues, $strict); }
        1;
    } or _issue(\@issues, $file, $@ || 'Validation failed');
    return \@issues;
}

1;
