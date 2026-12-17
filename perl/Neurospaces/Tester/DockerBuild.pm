package Neurospaces::Tester::DockerBuild;

use strict;
use warnings;

use File::Temp qw(tempdir);
use POSIX ();
use Time::HiRes qw(time);

# Capture both streams without a shell. The Dockerfile and image name are
# arguments, not shell fragments. The raw wait status is captured at close.
sub _capture
{
    my (@command) = @_;
    my $pid = open my $pipe, '-|';
    return ("cannot fork Docker process: $!\n", -1) unless defined $pid;
    if (!$pid)
    {
        open STDERR, '>&', \*STDOUT or POSIX::_exit(127);
        exec { $command[0] } @command or do {
            print STDERR "cannot execute $command[0]: $!\n";
            POSIX::_exit(127);
        };
    }
    local $/;
    my $output = <$pipe> // '';
    close $pipe;
    my $status = $?;
    return ($output, $status);
}

sub _status
{
    my ($raw) = @_;
    return 'could not start Docker' if $raw == -1;
    return 'signal ' . ($raw & 127) if $raw & 127;
    return 'exit status ' . ($raw >> 8);
}

# Restrict automatic recovery to APT download/index inconsistency. Do not
# retry an arbitrary Dockerfile failure, package-manager script failure,
# compiler error, daemon permission error or unrelated HTTP 404.
sub _apt_metadata_failure
{
    my ($output) = @_;
    return $output =~ /(?:E:\s*Failed to fetch[^\n]*(?:404\s+Not Found|Hash Sum mismatch|File has unexpected size)|E:\s*Hash Sum mismatch)/i;
}

sub image_id
{
    my ($docker, $name) = @_;
    my ($output, $status) = _capture($docker, 'image', 'inspect', '--format', '{{.Id}}', $name);
    return undef if $status;
    return $1 if $output =~ /\A\s*(sha256:[0-9a-f]{64})\s*\z/;
    return undef;
}

sub build
{
    my ($class, %request) = @_;
    my $docker = $request{docker} // 'docker';
    my $file = $request{dockerfile} // '';
    my $image = $request{image} // '';
    my $context = $request{context} // '.';
    my $cache = $request{cache} // 'normal';
    my $recovery = $request{recovery} // 'apt';
    my $pull = $request{pull} ? 1 : 0;
    my $result = {
        ok => 0, image => $image, dockerfile => $file,
        context => $context, cache => $cache, recovery => $recovery,
        pull => $pull, attempts => [],
    };

    die "invalid Docker build cache policy '$cache'\n"
        unless $cache eq 'normal' || $cache eq 'no-cache';
    die "invalid Docker build recovery policy '$recovery'\n"
        unless $recovery eq 'apt' || $recovery eq 'none';

    if (!length($file) || !-f $file || $image !~ /\A[a-zA-Z0-9][a-zA-Z0-9_.\/:@-]*\z/)
    {
        $result->{error} = "invalid Dockerfile or image name ($file, $image)";
        return $result;
    }

    local $ENV{BUILDKIT_PROGRESS} = 'plain';
    my $temporary = tempdir('vigilia-docker-build-XXXXXXXX', TMPDIR => 1, CLEANUP => 1);
    my $no_cache = $cache eq 'no-cache';
    for my $number (1, 2)
    {
        my $iidfile = "$temporary/image-$number";
        my @command = ($docker, 'build', '--tag', $image, '--file', $file,
                       '--iidfile', $iidfile);
        push @command, '--no-cache' if $no_cache;
        push @command, '--pull' if $pull;
        push @command, $context;

        my $started = time();
        my ($output, $status) = _capture(@command);
        my $attempt = {
            number => $number, no_cache => $no_cache ? 1 : 0, pull => $pull,
            raw_status => $status, status => _status($status),
            duration_seconds => time() - $started, output => $output,
        };
        push @{$result->{attempts}}, $attempt;
        $request{on_output}->($output) if $request{on_output};

        if (!$status)
        {
            # Never mistake a pre-existing mutable tag for the image just
            # built. Require the builder's immutable ID and matching tag.
            my $id;
            if (open my $iid, '<', $iidfile)
            {
                my $text = <$iid> // '';
                close $iid;
                $id = $1 if $text =~ /\A\s*(sha256:[0-9a-f]{64})\s*\z/;
            }
            if (defined $id && (image_id($docker, $image) // '') eq $id)
            {
                $result->{ok} = 1;
                $result->{image_id} = $id;
                return $result;
            }
            $result->{error} = "Docker build succeeded but its image ID could not be verified ($image)";
            return $result;
        }

        if ($number == 1 && !$no_cache && $recovery eq 'apt'
            && _apt_metadata_failure($output))
        {
            $attempt->{recovery_reason} = 'APT package/index download inconsistency';
            $no_cache = 1;
            $request{on_output}->("Retrying Docker build once with --no-cache (APT download/index inconsistency)\n")
                if $request{on_output};
            next;
        }
        last;
    }

    $result->{error} = "Docker build and tag ($image), based on Dockerfile ($file), failed:\n"
        . join('', map { "Attempt $_->{number} ($_->{status}):\n"
                         . (length($_->{output}) ? $_->{output} : "(no Docker build output)\n")
                         . "\n" } @{$result->{attempts}});
    return $result;
}

1;
