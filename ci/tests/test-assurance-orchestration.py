#!/usr/bin/env python3
"""Independent CLI tests for the three staged assurance workflow operations."""

import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
CLI = ROOT / 'ci' / 'assurance-workflow.py'
APPROVAL = ROOT / 'ci' / 'assurance-approval.py'
EVIDENCE = ROOT / 'ci' / 'evidence.py'
spec = importlib.util.spec_from_file_location(
    'orchestration_test_fixture', Path(__file__).with_name('assurance-orchestration-fixture.py'))
fixture = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fixture)


@unittest.skipUnless(shutil.which('perl') and shutil.which('openssl'),
                     'requires Perl and OpenSSL')
class AssuranceOrchestrationTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.report, self.catalog, self.policy = fixture.create(self.root / 'fixture')
        self.output = self.root / 'approvals'
        self.output.mkdir()
        for name in ('signer', 'reviewer', 'impostor'):
            self.generate_key(name)

    def generate_key(self, label):
        private = self.root / f'{label}-private.pem'
        public = self.root / f'{label}-public.pem'
        subprocess.run(['openssl', 'genpkey', '-algorithm', 'ED25519',
                        '-out', str(private)], capture_output=True, check=True)
        subprocess.run(['openssl', 'pkey', '-in', str(private), '-pubout',
                        '-out', str(public)], capture_output=True, check=True)
        private.chmod(0o600)

    def invoke(self, action, *options, succeeds=True):
        response = subprocess.run([sys.executable, str(CLI), action, *map(str, options)],
                                  cwd=ROOT, capture_output=True, text=True)
        if succeeds:
            self.assertEqual(response.returncode, 0, response.stderr + response.stdout)
        else:
            self.assertNotEqual(response.returncode, 0, response.stdout)
        return response

    def preparation(self, *, strict=True, succeeds=True, policy=None, catalog=None):
        options = [self.report, '--catalog', catalog or self.catalog,
                   '--policy', policy or self.policy]
        if strict:
            options.append('--require-satisfied')
        return self.invoke('prepare', *options, succeeds=succeeds)

    def signing(self, *, succeeds=True, private='signer', public='signer',
                policy=None, strict=True):
        options = [self.report, '--catalog', self.catalog, '--policy', policy or self.policy,
                   '--private-key', self.root / f'{private}-private.pem',
                   '--public-key', self.root / f'{public}-public.pem']
        if strict:
            options.append('--require-satisfied')
        return self.invoke('sign', *options, succeeds=succeeds)

    def approval(self, *, succeeds=True, reviewer='reviewer', signer='signer',
                 confirm=True, policy=None):
        options = [self.report, self.output, '--trusted-policy', policy or self.policy,
                   '--trusted-catalog', self.catalog,
                   '--evidence-public-key', self.root / f'{signer}-public.pem',
                   '--approver-private-key', self.root / f'{reviewer}-private.pem',
                   '--approver-public-key', self.root / f'{reviewer}-public.pem',
                   '--approver-id', 'independent.reviewer',
                   '--scope', 'Review of exactly the referenced execution']
        if confirm:
            options.append('--confirm-approval')
        return self.invoke('approve', *options, succeeds=succeeds)

    def test_strict_complete_lifecycle_distinct_keys_no_auto_approval(self):
        self.preparation()
        manifest = self.report / 'evidence-manifest.json'
        self.assertTrue(manifest.exists())
        self.assertFalse((self.report / 'evidence-manifest.sig').exists())
        self.assertEqual(json.loads((self.report / 'assurance-assessment.json').read_text())
                         ['claim_approval'], 'not_assessed')
        self.signing()
        self.assertFalse((self.output / 'assurance-approval.json').exists())
        before = manifest.read_bytes()
        self.approval()
        self.assertEqual(before, manifest.read_bytes())
        self.assertFalse((self.report / 'assurance-approval.json').exists())
        self.assertEqual(json.loads((self.output / 'assurance-approval.json').read_text())
                         ['decision'], 'approved')
        verification = subprocess.run(
            [sys.executable, str(APPROVAL), 'verify', str(self.report), str(self.output),
             '--trusted-policy', str(self.policy), '--trusted-catalog', str(self.catalog),
             '--evidence-public-key', str(self.root / 'signer-public.pem'),
             '--approver-public-key', str(self.root / 'reviewer-public.pem')],
            cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(verification.returncode, 0, verification.stderr)

    def test_no_overwrites_at_each_boundary(self):
        self.preparation()
        self.preparation(succeeds=False)
        self.signing()
        self.signing(succeeds=False)
        self.approval()
        self.approval(succeeds=False)

    def test_missing_explicit_approval_authorization(self):
        self.preparation()
        self.signing()
        self.approval(confirm=False, succeeds=False)
        self.assertFalse((self.output / 'assurance-approval.json').exists())

    def test_unsigned_and_untrusted_evidence_rejected(self):
        self.preparation()
        self.approval(succeeds=False)
        self.signing()
        self.approval(signer='impostor', succeeds=False)
        self.assertFalse((self.output / 'assurance-approval.json').exists())

    def test_same_key_cannot_sign_and_approve(self):
        self.preparation()
        self.signing()
        self.approval(reviewer='signer', succeeds=False)
        self.assertFalse((self.output / 'assurance-approval.json').exists())

    def test_tampering_blocks_sign_and_approval(self):
        self.preparation()
        (self.report / 'assertion-output.txt').write_text('altered before signing\n')
        self.signing(succeeds=False)
        self.assertFalse((self.report / 'evidence-manifest.sig').exists())

        other = self.root / 'other'
        other_report, _, _ = fixture.create(other)
        self.report = other_report
        self.preparation()
        self.signing()
        (self.report / 'assertion-output.txt').write_text('altered after signing\n')
        self.approval(succeeds=False)
        self.assertFalse((self.output / 'assurance-approval.json').exists())

    def test_altered_external_baseline_rejected(self):
        self.preparation()
        modified = self.root / 'modified-policy.json'
        modified.write_text(self.policy.read_text().replace(
            'WV-POLICY-DISPOSABLE-001', 'WV-POLICY-DISPOSABLE-002'))
        self.signing(policy=modified, succeeds=False)
        self.signing()
        self.approval(policy=modified, succeeds=False)

    def test_incomplete_coverage_not_approvable_but_can_be_sealed(self):
        self.report, _, _ = fixture.create(self.root / 'incomplete', 'incomplete')
        self.preparation(strict=True, succeeds=False)
        self.assertFalse((self.report / 'evidence-manifest.json').exists())
        # A failed strict gate deliberately leaves evidence for diagnosis.
        self.assertTrue((self.report / 'requirements-trace.json').exists())
        self.preparation(strict=False, succeeds=False)  # cannot overwrite it
        self.report, _, _ = fixture.create(self.root / 'incomplete-unsigned', 'incomplete')
        self.preparation(strict=False)
        self.signing(strict=False)
        self.approval(succeeds=False)

    def test_filtered_invocation_is_not_policy_complete(self):
        self.report, _, _ = fixture.create(self.root / 'filtered', 'filtered')
        self.preparation(strict=True, succeeds=False)
        self.assertFalse((self.report / 'evidence-manifest.json').exists())

    def test_unsafe_approval_output_and_key_path(self):
        self.preparation()
        self.signing()
        self.output = self.report / 'in-report-approval'
        self.output.mkdir()
        self.approval(succeeds=False)
        self.assertFalse((self.output / 'assurance-approval.json').exists())


if __name__ == '__main__':
    unittest.main(verbosity=2)
