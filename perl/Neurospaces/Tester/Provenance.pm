package Neurospaces::Tester::Provenance;

use strict;
use warnings;

use Cwd qw(abs_path);
use Digest::SHA ();
use File::Basename qw(basename);
use IPC::Open3 qw(open3);
use JSON::PP ();
use Symbol qw(gensym);

# Only small, fixed-output Git commands are used. Do not retain Git error
# messages or status filenames: both can disclose local paths or credentials.
sub _command
{
    my (@arguments) = @_;
    my $stderr = gensym();
    my $output;
    my $pid = eval { open3(undef, $output, $stderr, @arguments) };
    return (0, '') unless $pid;
    local $/;
    my $text = <$output> // '';
    close $output;
    # Drain diagnostics without including them in the evidence.
    my $ignored = <$stderr>;
    close $stderr;
    waitpid($pid, 0);
    return ($? == 0 ? 1 : 0, $text);
}

sub _digest_file
{
    my ($path) = @_;
    return undef unless defined $path;
    my $resolved = abs_path($path);
    return undef unless defined $resolved && -f $resolved;
    open my $input, '<:raw', $resolved or return undef;
    my $sha = Digest::SHA->new(256);
    my $ok = eval { $sha->addfile($input); 1 };
    close $input or $ok = 0;
    return undef unless $ok;
    return { path => $resolved, sha256 => $sha->hexdigest };
}

sub source
{
    my ($directory) = @_;
    return { status => 'unavailable', reason => 'no source directory' }
        unless defined $directory && -d $directory;

    my ($found, $root) = _command('git', '-C', $directory, 'rev-parse', '--show-toplevel');
    return { status => 'unavailable', reason => 'not a Git working tree or Git unavailable' }
        unless $found;
    chomp $root;
    my ($has_head, $revision) = _command('git', '-C', $root, 'rev-parse', '--verify', 'HEAD');
    return { status => 'unavailable', reason => 'no Git HEAD revision' }
        unless $has_head && $revision =~ /\A[0-9a-f]{40,64}\s*\z/i;
    chomp $revision;

    my ($has_status, $porcelain) = _command('git', '-C', $root,
        'status', '--porcelain=v1', '--untracked-files=normal');
    return { status => 'unavailable', reason => 'cannot inspect Git working tree' }
        unless $has_status;
    my ($has_branch, $branch) = _command('git', '-C', $root,
        'symbolic-ref', '--quiet', '--short', 'HEAD');
    chomp $branch;
    $branch = undef unless $has_branch && length $branch;

    # Porcelain lines beginning with ?? are untracked; all other changed
    # entries (including renamed/deleted files) count as tracked changes.
    my @lines = grep { length } split /\n/, $porcelain;
    my $tracked_dirty = scalar(grep { substr($_, 0, 2) ne '??' } @lines) ? 1 : 0;
    my $untracked = scalar(grep { substr($_, 0, 2) eq '??' } @lines) ? 1 : 0;
    return {
        status => 'recorded', repository => basename($root),
        revision => $revision, branch => $branch,
        dirty => ($tracked_dirty || $untracked ? JSON::PP::true : JSON::PP::false),
        tracked_dirty => ($tracked_dirty ? JSON::PP::true : JSON::PP::false),
        untracked => ($untracked ? JSON::PP::true : JSON::PP::false),
    };
}

sub executor
{
    my (%options) = @_;
    my $script = _digest_file($options{script});
    my $recorder = _digest_file($INC{'Neurospaces/Tester/ResultRecorder.pm'});
    my $junit = _digest_file($INC{'Neurospaces/Tester/JUnit.pm'});
    my $provenance = _digest_file($INC{'Neurospaces/Tester/Provenance.pm'});
    return { status => 'unavailable', reason => 'executor or reporting module not readable' }
        unless $script && $recorder && $junit && $provenance;
    my %modules = (result_recorder => $recorder, junit => $junit,
                   provenance => $provenance);
    if (exists $INC{'Neurospaces/Tester/DockerProvenance.pm'})
    {
        my $docker_provenance =
            _digest_file($INC{'Neurospaces/Tester/DockerProvenance.pm'});
        return { status => 'unavailable', reason => 'Docker provenance module not readable' }
            unless $docker_provenance;
        $modules{docker_provenance} = $docker_provenance;
    }
    if (exists $INC{'Neurospaces/Tester/DockerBuild.pm'})
    {
        my $build = _digest_file($INC{'Neurospaces/Tester/DockerBuild.pm'});
        return { status => 'unavailable', reason => 'Docker build module not readable' }
            unless $build;
        $modules{docker_build} = $build;
    }
    return { status => 'recorded', script => $script, modules => \%modules };
}

1;
