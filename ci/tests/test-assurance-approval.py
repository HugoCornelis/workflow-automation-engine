#!/usr/bin/env python3
"""Exercise independent approval: distinct signer, trusted baselines and tampering."""

import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[2]
APPROVAL_TOOL = ROOT / 'ci' / 'assurance-approval.py'
EVIDENCE_TOOL = ROOT / 'ci' / 'evidence.py'
spec = importlib.util.spec_from_file_location('assurance_policy_fixture',
                                              ROOT / 'ci' / 'tests' / 'test-assurance-policy.py')
fixture_module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fixture_module)


@unittest.skipUnless(shutil.which('openssl'), 'requires OpenSSL for Ed25519')
class ApprovalTests(unittest.TestCase):
    def setUp(self):
        helper = fixture_module.AssurancePolicyTests(
            'test_satisfied_mandatory_optional_not_automatically_approved')
        self.addCleanup(helper.doCleanups)
        helper.setUp()
        self.helper = helper
        self.report = helper.report
        self.root = helper.root
        self.out = self.root / 'approvals'
        self.out.mkdir()
        self.keypair('evidence')
        self.keypair('reviewer')
        self.keypair('stranger')

    def keypair(self, label):
        private = self.root / f'{label}-private.pem'
        public = self.root / f'{label}-public.pem'
        subprocess.run(['openssl', 'genpkey', '-algorithm', 'ED25519',
                        '-out', str(private)], capture_output=True, check=True)
        subprocess.run(['openssl', 'pkey', '-in', str(private), '-pubout',
                        '-out', str(public)], capture_output=True, check=True)
        private.chmod(0o600)

    def prepare(self, *, incomplete=False):
        self.helper.run_fixture(unselected='1' if incomplete else '0')
        self.helper.invoke('generate')  # policy assessment from trace fixture
        self.command_evidence('seal')
        self.command_evidence('sign', '--private-key', self.root / 'evidence-private.pem',
                              '--public-key', self.root / 'evidence-public.pem')

    def command_evidence(self, action, *options):
        args = ['python3', str(EVIDENCE_TOOL), action, str(self.report),
                *map(str, options)]
        response = subprocess.run(args, cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(response.returncode, 0, response.stderr)
        return response

    def issue_args(self, action, *, approver='reviewer', extra=()):
        args = ['python3', str(APPROVAL_TOOL), action, str(self.report), str(self.out),
                '--trusted-policy', str(self.helper.policy),
                '--trusted-catalog', str(self.helper.catalog),
                '--evidence-public-key', str(self.root / 'evidence-public.pem'),
                '--approver-public-key', str(self.root / f'{approver}-public.pem')]
        if action == 'issue':
            args += ['--approver-private-key', str(self.root / f'{approver}-private.pem'),
                     '--approver-id', 'independent.reviewer',
                     '--scope', 'Review and approve the bounded sample assurance claim']
        args += list(map(str, extra))
        return args

    def invoke(self, action, *, approver='reviewer', succeeds=True, extra=()):
        result = subprocess.run(self.issue_args(action, approver=approver, extra=extra),
                                cwd=ROOT, capture_output=True, text=True)
        if succeeds:
            self.assertEqual(result.returncode, 0, result.stderr)
        else:
            self.assertNotEqual(result.returncode, 0, result.stdout)
        return result

    def test_signed_approval_is_outside_unchanged_report(self):
        self.prepare()
        manifest_before = (self.report / 'evidence-manifest.json').read_bytes()
        self.assertFalse((self.out / 'assurance-approval.json').exists())
        self.invoke('issue')
        self.assertEqual(manifest_before, (self.report / 'evidence-manifest.json').read_bytes())
        self.assertFalse((self.report / 'assurance-approval.json').exists())
        doc = json.loads((self.out / 'assurance-approval.json').read_text())
        self.assertEqual(doc['decision'], 'approved')
        self.assertEqual(doc['bindings']['run_id'], self.helper.assessment()['run_id'])
        self.invoke('verify')
        self.invoke('issue', succeeds=False)
        self.command_evidence('verify', '--public-key', self.root / 'evidence-public.pem',
                              '--require-signature')

    def test_wrong_trust_anchor_or_modified_signature_rejected(self):
        self.prepare()
        self.invoke('issue')
        self.invoke('verify', approver='stranger', succeeds=False)
        sig = self.out / 'assurance-approval.sig'
        sig.write_bytes(bytes([sig.read_bytes()[0] ^ 1]) + sig.read_bytes()[1:])
        self.invoke('verify', succeeds=False)

    def test_approval_record_change_rejected(self):
        self.prepare()
        self.invoke('issue')
        record = self.out / 'assurance-approval.json'
        doc = json.loads(record.read_text())
        doc['scope'] = 'Different safety function'
        record.write_text(json.dumps(doc))
        self.invoke('verify', succeeds=False)

    def test_policy_baseline_change_rejected(self):
        self.prepare()
        self.invoke('issue')
        self.helper.policy.write_text(self.helper.policy.read_text().replace(
            'WV-POLICY-TEST-001', 'WV-POLICY-TEST-004'))
        self.invoke('verify', succeeds=False)

    def test_incomplete_coverage_refuses_approval(self):
        self.prepare(incomplete=True)
        self.invoke('issue', succeeds=False)
        self.assertFalse((self.out / 'assurance-approval.json').exists())

    def test_signing_key_cannot_also_approve(self):
        self.prepare()
        self.invoke('issue', approver='evidence', succeeds=False)


if __name__ == '__main__':
    unittest.main(verbosity=2)
