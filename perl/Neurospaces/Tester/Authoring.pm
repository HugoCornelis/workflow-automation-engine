# SPDX-License-Identifier: AGPL-3.0-or-later
package Neurospaces::Tester::Authoring;
use strict;
use warnings;
use Neurospaces::KnowledgeAuthoring ();
use YAML::PP ();
use File::Basename qw(dirname);
use Encode qw(encode decode FB_CROAK);

sub _read { Neurospaces::KnowledgeAuthoring::read_text($_[0]) }
sub _path { Neurospaces::KnowledgeAuthoring::source_path(@_) }
sub _yaml { encode('UTF-8', YAML::PP::Dump($_[0])) }
sub load_mapping {
    my ($path) = @_;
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

sub module_plan {
    my ($root, $name, $description, $options) = @_;
    $name =~ s/\.module\.yml\z//;
    Neurospaces::KnowledgeAuthoring::relative_name($name);
    die "Module already exists: $name\n" if -e _path($root, "$name.module.yml") || -e _path($root, $name);
    my $relative = $options->{structured} ? "$name/summary.yml" : "$name.module.yml";
    my $definition = {name => $relative, description => $description};
    $definition->{comment} = $options->{comment} if defined $options->{comment};
    $definition->{documentation} = $options->{documentation} if $options->{documentation};
    my @plan;
    if ($options->{structured}) {
        push @plan, {path => _path($root, $name), kind => 'directory'},
            {path => _path($root, "$name/command_definitions"), kind => 'directory'};
    } else { $definition->{command_definitions} = []; }
    push @plan, {path => _path($root, $relative), after => _yaml($definition)};
    return \@plan;
}

sub build_command {
    my ($command, $description, $o) = @_;
    die "Command and description are required\n" unless defined $command && length $command && defined $description && length $description;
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
            die "Invalid or duplicate requirement: $_\n" unless /\A[A-Z0-9]+(?:[-._][A-Z0-9]+)+\z/ && !$seen{$_}++;
        }
        $test->{requirements} = $o->{requirements};
    }
    $test->{tags} = $o->{tags} if $o->{tags} && @{$o->{tags}};
    $test->{comment} = $o->{test_comment} if defined $o->{test_comment};
    $test->{white_space} = 'convert seen 0a to 0d 0a newlines' if $o->{normalize};
    my $definition = {command => $command, description => $description, command_tests => [$test]};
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
1;
