package Neurospaces::Tester::ModuleSelection;

# Core-only module discovery and exact-path selection, shared by Vigilia and
# its bootstrap companion. No configuration or specification code is loaded.
use strict;
use warnings;
use File::Find ();

sub _root
{
    my ($root) = @_;
    die "$0: missing specification directory\n" unless defined $root && length $root;
    $root =~ s{/+\z}{} unless $root eq '/';
    return $root;
}

sub relative_path
{
    my ($root, $filename) = @_;
    $root = _root($root);
    # File::Find preserves the supplied prefix except for a trailing slash.
    $filename =~ s{\A\Q$root\E/?}{};
    $filename =~ s{\A\./}{};
    return $filename;
}

sub discover
{
    my ($root) = @_;
    $root = _root($root);
    die "$0: specification directory does not exist: $root\n" unless -d $root;
    my @files;
    # As with find's default traversal, do not descend symlink directories.
    # Only actual files can be module definitions (including links to files).
    # Fail on discovery errors instead of claiming a partial inventory is all.
    local $SIG{__WARN__} = sub { die @_ };
    File::Find::find({
        no_chdir => 1,
        wanted => sub {
            my $filename = $File::Find::name;
            return unless -f $filename;
            return unless $filename =~ m{(?:\.t|\.module\.yml|/summary\.yml)\z};
            push @files, $filename;
        },
    }, $root);
    return [sort @files];
}

sub is_exact_path
{
    my ($path) = @_;
    return defined $path
        && $path =~ m{\A[A-Za-z0-9_./-]+\z}
        && $path !~ m{\A/|(?:\A|/)\.\.?/|/\.\.?(/|\z)|//}
        && $path =~ m{(?:\.t|\.module\.yml|/summary\.yml)\z};
}

sub validate_paths
{
    my ($paths) = @_;
    my %seen;
    foreach my $path (@$paths) {
        die "$0: Invalid --module path '$path'\n" unless is_exact_path($path);
        die "$0: Duplicate --module path '$path'\n" if $seen{$path}++;
    }
}

sub require_discovered
{
    my ($root, $files, $paths) = @_;
    my %discovered = map { relative_path($root, $_) => 1 } @$files;
    foreach my $path (@$paths) {
        die "$0: --module does not exist: $path\n" unless $discovered{$path};
    }
}

1;
