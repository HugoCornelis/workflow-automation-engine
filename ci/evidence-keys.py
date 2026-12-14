#!/usr/bin/env python3
"""Provision and inspect LOCAL DEVELOPMENT Ed25519 evidence-signing keys.

Keys are generated only on explicit request, outside the checkout/evidence
archive, with owner-only permissions and no overwrite. Production assurance
should use separately controlled signing keys and an independent trust anchor.
"""

import argparse
import hashlib
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
PREFIX = bytes.fromhex('302a300506032b6570032100')


class KeyError(ValueError):
    pass


def require(condition, message):
    if not condition:
        raise KeyError(message)


def openssl(*arguments):
    try:
        result = subprocess.run(['openssl', *map(str, arguments)],
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                check=False, timeout=30)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise KeyError(f'OpenSSL unavailable or timed out: {error}') from error
    require(result.returncode == 0,
            'OpenSSL operation failed (' + str(arguments[0]) + '): ' +
            result.stderr.decode('utf-8', 'replace').strip()[:250])
    return result.stdout


def spki(path, private=False):
    args = ['pkey']
    if not private:
        args.append('-pubin')
    args.extend(['-in', path, '-pubout', '-outform', 'DER'])
    encoded = openssl(*args)
    require(len(encoded) == len(PREFIX) + 32 and encoded.startswith(PREFIX),
            'key is not an Ed25519 key')
    return encoded


def fingerprint(public_key):
    return hashlib.sha256(spki(public_key)).hexdigest()


def _no_symlink_components(path):
    absolute = Path(os.path.abspath(os.path.expanduser(str(path))))
    for component in (absolute, *absolute.parents):
        require(not component.is_symlink(), f'symlink in key path: {component}')
    return absolute


def _outside_evidence_and_checkout(path):
    require(path != ROOT and ROOT not in path.parents,
            'key directory must be outside the source checkout')
    require(not any(piece == 'ci-results' or piece == 'ci-artifacts' or
                    piece.startswith('report_workflow-') for piece in path.parts),
            'key directory must be outside evidence directories')
    candidate = os.environ.get('CI_RESULTS_DIR')
    if candidate:
        results = Path(candidate).expanduser().resolve()
        require(path != results and results not in path.parents,
                'key directory must be outside CI_RESULTS_DIR')


def _private_file(path):
    require(path.is_file() and not path.is_symlink(), 'private key must be a regular file')
    st = path.stat()
    require(st.st_uid == os.getuid() and stat.S_IMODE(st.st_mode) == 0o600,
            'private key must be owned by the caller and have mode 0600')


def _write_exclusive(path, content, mode):
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    flags |= getattr(os, 'O_NOFOLLOW', 0)
    descriptor = os.open(path, flags, mode)
    try:
        os.fchmod(descriptor, mode)
        with os.fdopen(descriptor, 'wb') as stream:
            descriptor = -1
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
    finally:
        if descriptor != -1:
            os.close(descriptor)


def generate(directory, label):
    require(re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,47}', label) is not None,
            'label must be 1-48 alphanumeric/underscore/hyphen characters')
    path = _no_symlink_components(directory)
    _outside_evidence_and_checkout(path)
    require(path.parent.is_dir(), 'parent key directory does not exist')
    created = False
    try:
        path.mkdir(mode=0o700)
        created = True
    except FileExistsError:
        pass
    require(path.is_dir() and not path.is_symlink(), 'invalid key directory')
    st = path.stat()
    require(st.st_uid == os.getuid() and stat.S_IMODE(st.st_mode) == 0o700,
            'key directory must be owned by the caller and have mode 0700')
    private = path / (label + '-private.pem')
    public = path / (label + '-public.pem')
    require(not os.path.lexists(private) and not os.path.lexists(public),
            'keypair already exists; refusing to overwrite either key')
    temporary = Path(tempfile.mkdtemp(prefix='.keygen-', dir=path))
    private_linked = False
    try:
        secret = openssl('genpkey', '-algorithm', 'ED25519')
        _write_exclusive(temporary / 'private.pem', secret, 0o600)
        public_content = openssl('pkey', '-in', temporary / 'private.pem', '-pubout')
        _write_exclusive(temporary / 'public.pem', public_content, 0o644)
        require(spki(temporary / 'private.pem', private=True) == spki(temporary / 'public.pem'),
                'generated keypair does not match')
        # link() fails if the destination already exists. This prevents a TOCTOU
        # overwrite between the initial existence test and publication.
        os.link(temporary / 'private.pem', private, follow_symlinks=False)
        private_linked = True
        os.link(temporary / 'public.pem', public, follow_symlinks=False)
        _private_file(private)
    except BaseException:
        if private_linked:
            private.unlink()
        raise
    finally:
        shutil.rmtree(temporary)
    return private, public, fingerprint(public)


def check(private_key, public_key):
    private = _no_symlink_components(private_key)
    public = _no_symlink_components(public_key)
    _private_file(private)
    require(spki(private, private=True) == spki(public), 'private and public keys do not match')
    return fingerprint(public)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='operation', required=True)
    creation = sub.add_parser('generate', help='Create a new keypair outside the checkout')
    creation.add_argument('--directory', required=True, type=Path)
    creation.add_argument('--label', default='assurance')
    verify = sub.add_parser('check', help='Check a keypair and private-key permissions')
    verify.add_argument('--private-key', required=True, type=Path)
    verify.add_argument('--public-key', required=True, type=Path)
    inspect = sub.add_parser('fingerprint', help='Print public-key SPKI SHA-256')
    inspect.add_argument('--public-key', required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        if args.operation == 'generate':
            priv, pub, digest = generate(args.directory, args.label)
            print(f'Generated Ed25519 signing key: {priv}')
            print(f'Generated Ed25519 public key: {pub}')
            print(f'Public key SPKI SHA-256: {digest}')
        elif args.operation == 'check':
            print(f'Matching Ed25519 keypair; public key SPKI SHA-256: '
                  f'{check(args.private_key, args.public_key)}')
        else:
            print(f'Ed25519 public key SPKI SHA-256: {fingerprint(args.public_key)}')
        return 0
    except (KeyError, OSError) as error:
        print(f'Evidence key {args.operation} failed: {error}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
