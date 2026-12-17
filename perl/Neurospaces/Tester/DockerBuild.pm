package Neurospaces::Tester::DockerBuild;

use strict;
use warnings;

use Cwd qw(abs_path);
use Digest::SHA;
use File::Temp qw(tempdir);
use File::Path qw(make_path);
use Fcntl qw(O_WRONLY O_CREAT O_EXCL);
use Errno qw(EINTR);
use IO::Select;
use IO::Handle ();
use Storable qw(dclone);
use POSIX ();
use Time::HiRes qw(time);

# Capture both streams without a shell. The Dockerfile and image name are
# arguments, not shell fragments. The raw wait status is captured at close.
sub _capture
{
    my ($options, @command) = @_;
    my $on_output = $options->{on_output};
    my $on_idle = $options->{on_idle};
    my $idle_interval = $options->{idle_interval} // 30;
    my $pid = open my $pipe, '-|';
    unless (defined $pid)
    {
        my $error = "cannot fork Docker process: $!\n";
        $on_output->($error) if $on_output;
        return ($error, -1);
    }
    if (!$pid)
    {
        open STDIN, '<', '/dev/null' or POSIX::_exit(127);
        open STDERR, '>&', \*STDOUT or POSIX::_exit(127);
        exec { $command[0] } @command or do {
            print STDERR "cannot execute $command[0]: $!\n";
            POSIX::_exit(127);
        };
    }
    binmode $pipe, ':raw';
    my $output = '';
    my $read_error;
    my $selector = $on_idle ? IO::Select->new($pipe) : undef;
    my $last_activity = time();
    # A callback sees bytes as soon as the pipe makes them available,
    # including unterminated lines and carriage-return progress updates.
    my $ok = eval {
        local $SIG{__DIE__};
        while (1)
        {
            if ($selector && !$selector->can_read($idle_interval))
            {
                if (time() - $last_activity >= $idle_interval)
                {
                    $on_idle->();
                    $last_activity = time();
                }
                next;
            }
            my $count = sysread($pipe, my $chunk, 16384);
            if (!defined $count)
            {
                next if $! == EINTR;
                $read_error = "cannot read Docker output: $!\n";
                last;
            }
            last unless $count;
            $last_activity = time();
            $output .= $chunk;
            $on_output->($chunk) if $on_output;
        }
        1;
    };
    my $error = $@;
    # A failed output sink must not leave the Docker client running.
    kill 'TERM', $pid unless $ok && !defined $read_error;
    close $pipe;
    my $status = $?;
    die $error unless $ok;
    if (defined $read_error)
    {
        $output .= $read_error;
        $on_output->($read_error) if $on_output;
        $status = -1;
    }
    return ($output, $status);
}

sub _status
{
    my ($raw) = @_;
    return 'Docker process capture failed' if $raw == -1;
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
    my ($output, $status) = _capture({}, $docker, 'image', 'inspect', '--format', '{{.Id}}', $name);
    return undef if $status;
    return $1 if $output =~ /\A\s*(sha256:[0-9a-f]{64})\s*\z/;
    return undef;
}

# In-process reuse is deliberately conservative. Hash the source context,
# including untracked files, rather than assuming a Git commit identifies the
# Docker input. A few simple, positive .dockerignore patterns are recognized
# only for efficiency; unknown patterns include MORE files, never fewer.
# With negations, do not omit anything. Dockerfile-specific ignore files take
# precedence over the context-wide ignore file.
sub _file_digest
{
    my ($path) = @_;
    open my $input, '<:raw', $path or return undef;
    my $sha = Digest::SHA->new(256);
    my $ok = eval { local $SIG{__DIE__}; $sha->addfile($input); 1 };
    close $input or return undef;
    return $ok ? $sha->hexdigest : undef;
}

# Recognize only ignore patterns that can be shown to exclude a path.
# Share this conservative rule set between reuse and live-log safety.
sub _context_ignore_matcher
{
    my ($root, $file) = @_;
    my $ignore = -f "$file.dockerignore" ? "$file.dockerignore" : "$root/.dockerignore";
    my @patterns;
    if (-f $ignore)
    {
        open my $fh, '<', $ignore or return undef;
        @patterns = grep { length && !/^#/ } map { s/^\s+|\s+$//gr } <$fh>;
        close $fh or return undef;
        @patterns = () if grep { /^!/ } @patterns;
    }
    my %literal;
    my %recursive;
    my $report_glob;
    for my $pattern (@patterns)
    {
        $pattern =~ s{^/|/$}{}g;
        if ($pattern =~ m{\A[.a-zA-Z0-9_-]+(?:/[.a-zA-Z0-9_-]+)*\z}
            && $pattern !~ m{(?:\A|/)\.\.?(?:/|\z)})
        {
            $literal{$pattern} = 1;
        }
        elsif ($pattern =~ m{\A\*\*/([a-zA-Z0-9_.-]+)\z})
        {
            $recursive{$1} = 1;
        }
        elsif ($pattern eq 'report_*')
        {
            $report_glob = 1;
        }
    }

    return (sub {
        my ($relative) = @_;
        my ($leaf) = $relative =~ m{([^/]+)\z};
        return length($relative) && ($literal{$relative}
            || $recursive{$leaf}
            || ($report_glob && $relative =~ /\Areport_[^\/]*\z/));
    }, $ignore);
}

sub _live_log_directory_safe
{
    my ($context, $file, $directory) = @_;
    return 1 unless defined $directory;
    my $root = abs_path($context);
    my $path = abs_path($directory);
    return 0 unless defined $root && defined $path;
    return 0 if $path eq $root;
    my $prefix = $root eq '/' ? '/' : "$root/";
    return 1 unless index($path, $prefix) == 0;
    my ($ignored) = _context_ignore_matcher($root, $file);
    return 0 unless $ignored;
    my $relative = '';
    for my $component (split m{/}, substr($path, length($prefix)))
    {
        $relative .= (length($relative) ? '/' : '') . $component;
        return 1 if $ignored->($relative);
    }
    return 0;
}

sub _context_fingerprint
{
    my ($context, $file) = @_;
    my $root = abs_path($context);
    return undef unless defined $root && -d $root;
    my ($ignored, $ignore) = _context_ignore_matcher($root, $file);
    return undef unless $ignored;

    my $sha = Digest::SHA->new(256);
    my @pending = ('');
    while (@pending)
    {
        my $relative = pop @pending;
        my $path = length($relative) ? "$root/$relative" : $root;
        my @stat = lstat($path);
        return undef unless @stat;
        next if $ignored->($relative);

        # NUL-delimited names and fixed-width hashes keep records unambiguous.
        $sha->add($relative, "\0", $stat[2], "\0", $stat[4], "\0", $stat[5], "\0");
        if (-l _)
        {
            my $target = readlink($path);
            return undef unless defined $target;
            $sha->add($target, "\0");
        }
        elsif (-d _)
        {
            opendir my $dh, $path or return undef;
            my @children = sort grep { $_ ne '.' && $_ ne '..' } readdir $dh;
            closedir $dh or return undef;
            push @pending, map { length($relative) ? "$relative/$_" : $_ } reverse @children;
        }
        elsif (-f _)
        {
            my $digest = _file_digest($path);
            return undef unless defined $digest;
            $sha->add($digest);
        }
        else
        {
            return undef;  # Unknown input: do not claim equivalence.
        }
    }

    # Include the Dockerfile and applicable ignore rules even when outside
    # the context or excluded by .dockerignore.
    my $file_digest = _file_digest($file);
    return undef unless defined $file_digest;
    $sha->add($file_digest);
    if (-f $ignore)
    {
        my $ignore_digest = _file_digest($ignore);
        return undef unless defined $ignore_digest;
        $sha->add($ignore_digest);
    }
    return $sha->hexdigest;
}

my %build_results;
my $build_sequence = 0;

sub _request_key
{
    my (%request) = @_;
    my $file = $request{dockerfile} // '';
    my $context = $request{context} // '.';
    my $fingerprint = _context_fingerprint($context, $file);
    return undef unless defined $fingerprint;
    my $sha = Digest::SHA->new(256);
    for my $value ($request{docker} // 'docker', abs_path($file) // $file,
        abs_path($context) // $context, $request{image} // '',
        $request{cache} // 'normal', $request{recovery} // 'apt',
        $request{pull} ? 1 : 0, $fingerprint,
        map { ("$_=$ENV{$_}") } sort keys %ENV)
    {
        $sha->add($value, "\0");
    }
    return $sha->hexdigest;
}

sub _event
{
    my ($request, $kind, $message, %details) = @_;
    if ($request->{on_event})
    {
        $request->{on_event}->({ kind => $kind, message => $message, %details });
    }
    elsif ($request->{on_output} && ($kind eq 'retry' || $kind eq 'reuse'))
    {
        $request->{on_output}->("$message\n");
    }
}


sub build
{
    my ($class, %request) = @_;
    my $safe_logs = _live_log_directory_safe($request{context} // '.',
        $request{dockerfile} // '', $request{evidence_directory});
    my $reuse = $safe_logs && ($request{reuse} // 1);
    _event(\%request, 'phase', 'Calculating Docker build context fingerprint') if $reuse;
    my $key = $reuse ? _request_key(%request) : undef;
    if (defined $key && exists $build_results{$key})
    {
        _event(\%request, 'phase', 'Checking reusable Docker build result');
        my $previous = $build_results{$key};
        # The context is unchanged, but a mutable tag may have been
        # overwritten or deleted. Never use a cached success in that case.
        if (!$previous->{ok} ||
            (image_id($request{docker} // 'docker', $request{image}) // '')
                eq $previous->{image_id})
        {
            my $result = dclone($previous);
            $result->{reused} = 1;
            $result->{attempts} = [];
            _event(\%request, 'reuse',
                "Reusing Docker build $result->{build_id} for $result->{image}");
            return $result;
        }
    }

    my $digest = _file_digest($request{dockerfile} // '');
    my $build_id = ++$build_sequence;
    my $result = $class->_build(%request, build_id => $build_id, safe_logs => $safe_logs);
    $result->{dockerfile_sha256} = $digest if defined $digest;
    $result->{build_id} = $build_id;
    $result->{reused} = 0;

    # Do not reuse a result if a build or another process changed its inputs
    # during the operation. Each new Vigilia process starts with an empty map.
    _event(\%request, 'phase', 'Checking Docker build context after preparation') if defined $key;
    if (defined $key && (_request_key(%request) // '') eq $key)
    {
        $build_results{$key} = dclone($result);
    }
    return $result;
}

sub _build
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

    unless ($request{safe_logs})
    {
        $result->{error} = "Live Docker build logs would enter the build context, or exclusion cannot be proven; "
            . "use --reporting-directory outside the build context or exclude the report directory in .dockerignore";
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

        my $live_log;
        if (defined $request{evidence_directory})
        {
            my $directory = $request{evidence_directory};
            make_path("$directory/docker-builds");
            my $path = "$directory/" . _attempt_log_path($request{build_id}, $number) . '.partial';
            sysopen $live_log, $path, O_WRONLY | O_CREAT | O_EXCL, 0600
                or die "cannot create live Docker build log $path: $!\n";
            binmode $live_log, ':raw';
            $live_log->autoflush(1);
        }

        my $started = time();
        my $possible_attempts = !$no_cache && $recovery eq 'apt' && $number == 1 ? 2 : $number;
        _event(\%request, 'attempt',
            "Starting Docker build attempt $number/$possible_attempts (cache: "
                . ($no_cache ? 'no-cache' : 'normal') . ')',
            attempt => $number);
        my ($output, $status) = _capture({
            on_output => sub {
                my ($chunk) = @_;
                if ($live_log)
                {
                    print {$live_log} $chunk or die "cannot write live Docker build log: $!\n";
                }
                $request{on_output}->($chunk) if $request{on_output};
            },
            on_idle => $request{on_event} ? sub {
                _event(\%request, 'idle', sprintf(
                    'Docker build still running (attempt %d, elapsed %.0f seconds)',
                    $number, time() - $started));
            } : undef,
            idle_interval => $request{idle_interval},
        }, @command);
        close $live_log or die "cannot close live Docker build log: $!\n" if $live_log;
        _event(\%request, 'attempt_end', sprintf(
            'Docker build attempt %d finished (%s, %.1f seconds)',
            $number, _status($status), time() - $started));
        my $attempt = {
            number => $number, no_cache => $no_cache ? 1 : 0, pull => $pull,
            raw_status => $status, status => _status($status),
            started_at => POSIX::strftime('%Y-%m-%dT%H:%M:%SZ', gmtime($started)),
            duration_seconds => time() - $started, output => $output,
            ($live_log ? (streamed_log => 1) : ()),
        };
        push @{$result->{attempts}}, $attempt;

        if (!$status)
        {
            # Never mistake a pre-existing mutable tag for the image just
            # built. Require the builder's immutable ID and matching tag.
            _event(\%request, 'phase', 'Verifying immutable Docker image ID');
            my $id;
            if (open my $iid, '<', $iidfile)
            {
                my $text = <$iid> // '';
                close $iid;
                $id = $1 if $text =~ /\A\s*(sha256:[0-9a-f]{64})\s*\z/;
            }
            my $tag_id = image_id($docker, $image);
            # Some builders report a manifest ID rather than a config ID.
            # Accept that form only if inspection resolves it to the same
            # immutable local image as the newly built tag.
            if (defined $id && defined $tag_id
                && ($tag_id eq $id || (image_id($docker, $id) // '') eq $tag_id))
            {
                $result->{ok} = 1;
                $result->{image_id} = $tag_id;
                return $result;
            }
            $result->{error} = "Docker build succeeded but its image ID could not be verified ($image)";
            return $result;
        }

        if ($number == 1 && $status != -1 && !($status & 127)
            && !$no_cache && $recovery eq 'apt'
            && _apt_metadata_failure($output))
        {
            $attempt->{recovery_reason} = 'APT package/index download inconsistency';
            $no_cache = 1;
            _event(\%request, 'retry',
                'Retrying Docker build once with --no-cache (APT download/index inconsistency)');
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

sub _attempt_log_path
{
    my ($id, $number) = @_;
    return sprintf('docker-builds/build-%06d-attempt-%02d.log', $id, $number);
}

# Publish a compact, independent provenance record. The full combined Docker
# streams are retained as immutable-named files and hashed; a reused build
# references its earlier build_id and does not invent another attempt.
sub evidence_record
{
    my ($result, $directory, %scope) = @_;
    my %record = %$result;
    delete $record{error};
    if (!$result->{ok})
    {
        my ($first_line) = split /\n/, $result->{error} // 'Docker build failed', 2;
        $record{error} = $first_line;
    }
    $record{observed_at} = POSIX::strftime('%Y-%m-%dT%H:%M:%SZ', gmtime());
    $record{$_} = $scope{$_} for keys %scope;
    $record{attempts} = [];

    for my $attempt (@{$result->{attempts}})
    {
        my %metadata = %$attempt;
        my $output = delete $metadata{output};
        make_path("$directory/docker-builds");
        my $relative = _attempt_log_path($result->{build_id}, $attempt->{number});
        my $path = "$directory/$relative";
        my $digest = Digest::SHA::sha256_hex($output);
        my $size = length($output);
        if (delete $metadata{streamed_log})
        {
            my $partial = "$path.partial";
            die "live Docker build log $partial differs from captured output\n"
                unless -f $partial && -s $partial == $size
                    && (_file_digest($partial) // '') eq $digest;
            # Publish without replacing a pre-existing attempt log. The
            # .partial name denotes not yet finalized evidence, even if the
            # Docker process exited just before the run was interrupted.
            link $partial, $path or die "cannot publish Docker build log $path: $!\n";
            unlink $partial or die "cannot remove partial Docker build log $partial: $!\n";
        }
        else
        {
            sysopen my $fh, $path, O_WRONLY | O_CREAT | O_EXCL, 0600
                or die "cannot create Docker build log $path: $!\n";
            binmode $fh, ':raw';
            print {$fh} $output or die "cannot write Docker build log $path: $!\n";
            close $fh or die "cannot close Docker build log $path: $!\n";
        }
        $metadata{log} = {
            path => $relative, sha256 => $digest, size => $size,
        };
        push @{$record{attempts}}, \%metadata;
    }
    return \%record;
}


1;
