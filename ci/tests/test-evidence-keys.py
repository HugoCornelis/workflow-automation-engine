#!/usr/bin/env python3
"""Offline key-provisioning tests: permissions, tampering, safety and CLI."""

import os
from pathlib import Path
import shutil
import stat
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
TOOL = ROOT / 'ci/evidence-keys.py'


@unittest.skipUnless(shutil.which('openssl'), 'OpenSSL is required')
class EvidenceKeyTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.keydir = self.root / 'keys'

    def invoke(self, action, *options, succeeds=True):
        result = subprocess.run(['python3', str(TOOL), action, *map(str, options)],
                                cwd=ROOT, capture_output=True, text=True, timeout=30)
        if succeeds:
            self.assertEqual(result.returncode, 0, result.stderr)
        else:
            self.assertNotEqual(result.returncode, 0, result.stdout)
        return result

    def generate(self, label='assurance'):
        return self.invoke('generate', '--directory', self.keydir, '--label', label)

    def test_owner_only_keypair_and_matching_fingerprint(self):
        result = self.generate()
        priv = self.keydir / 'assurance-private.pem'
        pub = self.keydir / 'assurance-public.pem'
        self.assertEqual(stat.S_IMODE(self.keydir.stat().st_mode), 0o700)
        self.assertEqual(stat.S_IMODE(priv.stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(pub.stat().st_mode), 0o644)
        self.assertIn('BEGIN PRIVATE KEY', priv.read_text())
        self.assertNotIn('BEGIN PRIVATE KEY', result.stdout)
        checked = self.invoke('check', '--private-key', priv, '--public-key', pub)
        self.assertIn('Matching', checked.stdout)
        self.assertEqual(result.stdout.rsplit(': ', 1)[-1].strip(),
                         checked.stdout.rsplit(': ', 1)[-1].strip())
        self.assertEqual(checked.stdout.rsplit(': ', 1)[-1].strip(),
                         self.invoke('fingerprint', '--public-key', pub).stdout.rsplit(': ', 1)[-1].strip())

    def test_no_overwrite_and_unrelated_keys_preserved(self):
        self.generate()
        private = self.keydir / 'assurance-private.pem'
        original = private.read_bytes()
        self.assertIn('refusing to overwrite', self.invoke(
            'generate', '--directory', self.keydir, succeeds=False).stderr)
        self.assertEqual(private.read_bytes(), original)
        self.generate('second')
        self.assertEqual(private.read_bytes(), original)

    def test_rejects_reachable_source_and_report_locations(self):
        self.assertIn('outside the source checkout', self.invoke(
            'generate', '--directory', ROOT / 'dont-create-keys',
            succeeds=False).stderr)
        self.assertFalse((ROOT / 'dont-create-keys').exists())
        self.assertIn('outside evidence directories', self.invoke(
            'generate', '--directory', self.root / 'ci-results' / 'keys',
            succeeds=False).stderr)

    def test_rejects_symlink_and_permissive_directory(self):
        self.keydir.mkdir(mode=0o755)
        self.keydir.chmod(0o755)
        self.assertIn('0700', self.invoke('generate', '--directory', self.keydir,
                                         succeeds=False).stderr)
        self.keydir.rmdir()
        (self.root / 'redirected').mkdir()
        self.keydir.symlink_to(self.root / 'redirected', target_is_directory=True)
        self.assertIn('symlink', self.invoke('generate', '--directory', self.keydir,
                                           succeeds=False).stderr)

    def test_rejects_invalid_label_and_existing_key_destination(self):
        self.assertIn('label', self.invoke('generate', '--directory', self.keydir,
                                          '--label', '../evil', succeeds=False).stderr)
        self.assertFalse(self.keydir.exists())
        self.keydir.mkdir(mode=0o700)
        existing = self.keydir / 'assurance-public.pem'
        existing.write_text('do not touch')
        self.assertIn('refusing to overwrite', self.invoke('generate',
                        '--directory', self.keydir, succeeds=False).stderr)
        self.assertEqual(existing.read_text(), 'do not touch')
        self.assertFalse((self.keydir / 'assurance-private.pem').exists())

    def test_wrong_public_key_and_private_permissions_rejected(self):
        self.generate()
        self.generate('other')
        private = self.keydir / 'assurance-private.pem'
        wrong = self.keydir / 'other-public.pem'
        self.assertIn('do not match', self.invoke('check', '--private-key', private,
                     '--public-key', wrong, succeeds=False).stderr)
        private.chmod(0o644)
        self.assertIn('0600', self.invoke('check', '--private-key', private,
                      '--public-key', self.keydir / 'assurance-public.pem',
                      succeeds=False).stderr)

    def test_no_private_key_inside_ci_results_dir(self):
        env = os.environ.copy()
        env['CI_RESULTS_DIR'] = str(self.root / 'job-dir')
        dest = self.root / 'job-dir' / 'secret'
        result = subprocess.run(['python3', str(TOOL), 'generate', '--directory', str(dest)],
                                capture_output=True, text=True, env=env)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('CI_RESULTS_DIR', result.stderr)


if __name__ == '__main__':
    unittest.main(verbosity=2)
