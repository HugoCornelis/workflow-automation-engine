package Neurospaces::Tester::DockerProvenance;

use strict;
use warnings;

use JSON::PP ();
use Neurospaces::Tester::Provenance ();
use POSIX qw(strftime);

sub _utc_timestamp
{
    return strftime('%Y-%m-%dT%H:%M:%SZ', gmtime());
}

sub _base
{
    my (%options) = @_;
    return {
        type => $options{type} // 'container',
        harness_id => $options{harness_id} // '<unnamed harness>',
        observed_at => _utc_timestamp(),
        status => 'unavailable',
        image => { configured_name => $options{image_name} // '' },
    };
}

sub _repo_digests
{
    my ($docker, $image_id) = @_;
    my ($ok, $raw) = Neurospaces::Tester::Provenance::_command(
        $docker, 'image', 'inspect', '--format', '{{json .RepoDigests}}', $image_id);
    return [] unless $ok;
    my $value = eval { JSON::PP->new->decode($raw) };
    return [] unless ref($value) eq 'ARRAY';
    my @digests = grep { defined $_ && !ref $_ &&
        m{\A[^\s]+\@sha256:[0-9a-f]{64}\z} } @$value;
    return \@digests;
}

sub inspect_container
{
    my (%options) = @_;
    my $result = _base(%options, type => 'container');
    my $name = $options{container_name} // '';
    $result->{container} = { name => $name };
    if (defined $options{preparation_error})
    {
        $result->{reason} = 'Docker container preparation failed';
        return $result;
    }
    return { %$result, reason => 'container name unavailable' }
        unless length $name;

    my $docker = $options{docker_executable} // 'docker';
    my ($ok, $raw) = Neurospaces::Tester::Provenance::_command(
        $docker, 'container', 'inspect', '--format', '{{json .}}', $name);
    return { %$result, reason => 'cannot inspect Docker container' }
        unless $ok;
    my $info = eval { JSON::PP->new->decode($raw) };
    return { %$result, reason => 'invalid Docker container inspection data' }
        unless ref($info) eq 'HASH';

    my $container_id = $info->{Id} // '';
    my $image_id = $info->{Image} // '';
    return { %$result, reason => 'Docker did not return immutable container/image IDs' }
        unless $container_id =~ /\A[0-9a-f]{64}\z/i
           && $image_id =~ /\Asha256:[0-9a-f]{64}\z/i;

    # An inspect response for a different container would create misleading
    # evidence even though the JSON happened to contain valid IDs.
    if (defined $info->{Name} && $info->{Name} ne "/$name")
    {
        return { %$result, reason => 'Docker returned a different container name' };
    }

    $result->{status} = 'recorded';
    $result->{container}->{id} = $container_id;
    $result->{image}->{id} = $image_id;
    $result->{image}->{repository_digests} = _repo_digests($docker, $image_id);
    return $result;
}

sub inspect_snapshot
{
    my (%options) = @_;
    my $result = _base(%options, type => 'image_snapshot');
    $result->{container} = { name => $options{container_name} // '' };
    my $image = $options{image_name} // '';
    return { %$result, reason => 'snapshot image name unavailable' }
        unless length $image;
    my $docker = $options{docker_executable} // 'docker';
    my ($ok, $raw) = Neurospaces::Tester::Provenance::_command(
        $docker, 'image', 'inspect', '--format', '{{json .}}', $image);
    return { %$result, reason => 'cannot inspect Docker snapshot image' }
        unless $ok;
    my $info = eval { JSON::PP->new->decode($raw) };
    return { %$result, reason => 'invalid Docker snapshot inspection data' }
        unless ref($info) eq 'HASH';
    my $image_id = $info->{Id} // '';
    return { %$result, reason => 'Docker did not return immutable snapshot image ID' }
        unless $image_id =~ /\Asha256:[0-9a-f]{64}\z/i;
    $result->{status} = 'recorded';
    $result->{image}->{id} = $image_id;
    $result->{image}->{repository_digests} = _repo_digests($docker, $image_id);
    return $result;
}

1;
