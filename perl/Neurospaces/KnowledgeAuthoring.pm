# SPDX-License-Identifier: AGPL-3.0-or-later
package Neurospaces::KnowledgeAuthoring;
use strict;
use warnings;
use File::Basename qw(dirname);
use File::Temp qw(tempfile);
use Fcntl qw(:DEFAULT);
use JSON::PP ();
use Encode qw(decode FB_CROAK);

# Plans are data, never executable. A defined before value means replacement.
# Callers must provide paths in their trusted project and serialize writers.
sub read_text {
    my ($path) = @_;
    die "Not a regular source file: $path\n" unless -f $path && !-l $path;
    open my $fh, '<:raw', $path or die "Read $path: $!\n";
    local $/;
    my $text = <$fh> // '';
    close $fh or die "Close $path: $!\n";
    return $text;
}

sub shell_quote {
    my ($text) = @_;
    $text =~ s/'/'"'"'/g;
    return "'$text'";
}

sub relative_name {
    my ($name) = @_;
    die "Unsafe relative source name\n" unless defined $name &&
        $name =~ m{\A[A-Za-z0-9_][A-Za-z0-9_.-]*(?:/[A-Za-z0-9_][A-Za-z0-9_.-]*)*\z};
    return $name;
}

sub source_path {
    my ($root, $name) = @_;
    relative_name($name);
    my $path = $root;
    for my $part (split m{/}, $name) {
        $path .= "/$part";
        die "Symbolic link in source path: $path\n" if -l $path;
    }
    return $path;
}

sub _check {
    my ($change, $planned) = @_;
    my $path = $change->{path};
    die "Symbolic link: $path\n" if -l $path;
    if (defined $change->{before}) {
        die "Source changed since planning: $path\n" unless read_text($path) eq $change->{before};
    } else {
        die "Source already exists: $path\n" if -e $path;
    }
    die "Missing parent directory: $path\n" unless -d dirname($path) || ($planned && $planned->{dirname($path)});
}

sub plan_json {
    my ($plan) = @_;
    my @changes = map {
        my %copy = %$_;
        for my $key (qw(before after)) {
            $copy{$key} = decode('UTF-8', $copy{$key}, FB_CROAK) if defined $copy{$key} && !utf8::is_utf8($copy{$key});
        }
        \%copy;
    } @$plan;
    return JSON::PP->new->canonical->ascii->pretty->encode({version => 1, changes => \@changes});
}

sub _write {
    my ($path, $text, $replace, $mode) = @_;
    my ($fh, $tmp) = tempfile('.authoring-XXXXXX', DIR => dirname($path), UNLINK => 0);
    my $ok = eval {
        binmode $fh, ':raw';
        print {$fh} $text or die "Write $tmp: $!\n";
        close $fh or die "Close $tmp: $!\n";
        chmod($mode, $tmp) or die "chmod $tmp: $!\n";
        if ($replace) { rename($tmp, $path) or die "Replace $path: $!\n"; }
        else { link($tmp, $path) or die "Create $path: $!\n"; unlink $tmp; }
        1;
    };
    my $error = $@;
    unlink $tmp if -e $tmp;
    die $error unless $ok;
}

# Static syntax checks use temporary source files and argument vectors. Perl
# compile-time hooks can execute arbitrary code; only run them by explicit opt-in.
sub syntax_check {
    my ($type, $text, $trusted_perl) = @_;
    return {severity => 'warning', message => 'Perl compile-time code not loaded; use --trusted-perl to enable'}
        if $type eq 'perl' && !$trusted_perl;
    my ($fh, $file) = tempfile('authoring-syntax-XXXXXX', TMPDIR => 1, UNLINK => 1);
    binmode $fh, ':raw';
    print {$fh} $text or die "Write syntax fixture: $!\n";
    close $fh or die "Close syntax fixture: $!\n";
    my @command = $type eq 'python' ? ('python3', '-I', '-S', '-c',
        'import sys; compile(open(sys.argv[1], "rb").read(), "<workflow>", "exec")', $file) :
        $type eq 'shell' ? ('bash', '--noprofile', '--norc', '-n', $file) :
        $type eq 'perl' ? ($^X, '-c', $file) : die "Unknown source type: $type\n";
    require IPC::Open3;
    my ($log, $logfile) = tempfile('authoring-diagnostics-XXXXXX', TMPDIR => 1, UNLINK => 1);
    my $fd = fileno($log);
    local $ENV{BASH_ENV}; delete $ENV{BASH_ENV};
    local $ENV{ENV}; delete $ENV{ENV};
    my $pid = IPC::Open3::open3(undef, ">&$fd", ">&$fd", @command);
    waitpid($pid, 0);
    my $status = $?;
    seek($log, 0, 0) or die "Read syntax diagnostics: $!\n";
    local $/;
    my $message = <$log> // '';
    $message =~ s/\Q$file\E/<source>/g;
    return $status ? {severity => 'error', message => $message || "Syntax check failed: $status"} : undef;
}

sub apply_plan {
    my ($plan) = @_;
    my %paths;
    my %directories;
    for my $change (@$plan) {
        die "Duplicate plan path: $change->{path}\n" if $paths{$change->{path}}++;
        _check($change, \%directories);
        $directories{$change->{path}} = 1 if ($change->{kind} // '') eq 'directory';
    }
    my @done;
    my $ok = eval {
        for my $change (@$plan) {
            _check($change);
            if (($change->{kind} // '') eq 'directory') {
                mkdir($change->{path}) or die "Create directory $change->{path}: $!\n";
                push @done, [$change, undef];
                next;
            }
            my $mode = defined $change->{before} ? (stat($change->{path}))[2] & 0777 : ($change->{mode} // 0644);
            _write($change->{path}, $change->{after}, defined $change->{before}, $mode);
            push @done, [$change, $mode];
        }
        1;
    };
    return 1 if $ok;
    my $error = $@;
    for my $entry (reverse @done) {
        my ($change, $mode) = @$entry;
        eval {
            if (($change->{kind} // '') eq 'directory') {
                rmdir($change->{path}) or die "Remove directory $change->{path}: $!\n";
                next;
            }
            die "Source changed during rollback: $change->{path}\n"
                unless read_text($change->{path}) eq $change->{after};
            if (defined $change->{before}) { _write($change->{path}, $change->{before}, 1, $mode); }
            else { unlink($change->{path}) or die "Remove $change->{path}: $!\n"; }
        };
        $error .= "Rollback failed: $@" if $@;
    }
    die $error;
}
# Shared, offline authoring frontend helpers. No procedure is run here.
sub ask {
    my ($label) = @_;
    print STDERR "$label: ";
    my $value = <STDIN>;
    die "Authoring cancelled (end of input)\n" unless defined $value;
    chomp $value;
    return $value;
}
sub workflow_templates {
    return {
        simple => 'One explicit command', sequence => 'Explicit command sequence',
        shell => 'Preserve a shell procedure', parameterized => 'Python argument parser and shell environment parameters',
        remote => 'Commands on an existing role', docker => 'Commands on an existing Docker role',
        tmux => 'Commands on an existing tmux role', composition => 'Explicit workflow invocations',
        build => 'Explicit build commands', verification => 'Explicit verification commands', publication => 'Explicit publication commands',
    };
}
sub parameterized_python {
    my ($name, $commands, $parameters, $description, $role) = @_;
    require JSON::PP;
    my $literal = sub { JSON::PP->new->allow_nonref->encode($_[0]) };
    die "Parameterized template needs commands and parameters\n" unless @$commands && @$parameters;
    my (%seen, @args, @exports, @completion);
    for my $p (@$parameters) {
        my ($key, $type, $default) = split /:/, $p, 3;
        die "Parameter must be NAME:integer| string:DEFAULT\n" unless defined $default && $key =~ /\A[A-Za-z_][A-Za-z0-9_]*\z/ && $type =~ /\A(?:integer|string)\z/ && !$seen{$key}++ && $key ne 'help';
        die "Invalid integer default\n" if $type eq 'integer' && $default !~ /\A-?[0-9]+\z/;
        my $value = $type eq 'integer' ? 0 + $default : $literal->($default);
        my $pytype = $type eq 'integer' ? 'int' : 'str';
        push @args, '    parser.add_argument(' . $literal->("--$key") . ", type=$pytype, default=$value)";
        push @exports, $literal->("export $key=") . " + shlex.quote(str(args.$key)) + \"; \"";
        push @completion, $literal->("--$key") . ': ' . $literal->($type);
    }
    my $body = "import argparse\nimport shlex\n\ndef $name(argv):\n    parser = argparse.ArgumentParser(description=" . $literal->($description // $name) . ")\n";
    $body .= join("\n", @args) . "\n    args = parser.parse_args(argv)\n    prefix = " . join(' + ', @exports) . "\n";
    $body .= '    commands = [' . join(', ', map { $literal->($_) } @$commands) . "]\n";
    $body .= '    execute_command_array([prefix + command for command in commands]' . (defined $role ? ', {"role": ' . $literal->($role) . '}' : '') . ")\n\n";
    $body .= "def ${name}_help(command, argv):\n    return command + " . $literal->(": " . ($description // $name) . " Options: " . join(", ", @$parameters)) . "\n\n";
    $body .= "def ${name}_completor(command, argv, analysis):\n    return {" . join(', ', @completion) . "}\n";
    return $body;
}

1;
