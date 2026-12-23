#!/usr/bin/env python3
"""Offline regression tests for evidence inventory and Ed25519 authenticity."""

import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
TOOL = ROOT / "ci" / "evidence.py"
PERL = ROOT / "perl"

PERL_FIXTURE = r'''
use strict;
use warnings;
use Neurospaces::Tester::ResultRecorder;
my $rec = Neurospaces::Tester::ResultRecorder->new(directory => $ARGV[0]);
my $test = {description => 'evidence fixture'};
$rec->register_definitions([{name => 'smoke/summary.yml', command_definitions => [{
    command_tests => [$test],
}]}]);
$rec->record_test($test, {status => 'passed'});
$rec->close();
$rec->finish(status => 'Finished', exit_code => 0);
'''


class EvidenceFixture:
    # Shared temporary-report setup and CLI invocation assertions.
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.report = self.root / "report"
        self.report.mkdir()
        run = subprocess.run(["perl", f"-I{PERL}", "-e", PERL_FIXTURE,
                              str(self.report)], capture_output=True, text=True, cwd=ROOT)
        self.assertEqual(run.returncode, 0, run.stderr)
        (self.report / "report.yml").write_text("global:\n  status: Finished\n")
        (self.report / "junit.xml").write_text("<testsuites/>\n")
        evidence = self.report / "successes" / "00001"
        evidence.mkdir(parents=True)
        (evidence / "seen.bin").write_bytes(b"abc\x00\xff\n")

    def invoke(self, action, *options, succeeds=True):
        result = subprocess.run(["python3", str(TOOL), action, str(self.report),
                                 *map(str, options)], capture_output=True, text=True)
        if succeeds:
            self.assertEqual(result.returncode, 0, result.stderr)
        else:
            self.assertNotEqual(result.returncode, 0, result.stdout)
        return result



class EvidenceTests(EvidenceFixture, unittest.TestCase):
    def test_hashes_complete_sorted_evidence_inventory(self):
        self.invoke("seal")
        manifest = json.loads((self.report / "evidence-manifest.json").read_text())
        names = [entry["path"] for entry in manifest["files"]]
        self.assertEqual(names, sorted(names))
        # ResultRecorder now publishes the loaded-definition/requirement index;
        # the evidence seal must cover it alongside the execution journal.
        self.assertEqual(names, ["junit.xml", "report.yml", "requirements-index.json",
                                 "results.jsonl", "run.json", "successes/00001/seen.bin"])
        self.assertEqual(manifest["run_id"], json.loads((self.report / "run.json").read_text())["run_id"])
        entry = next(item for item in manifest["files"] if item["path"].endswith("seen.bin"))
        self.assertEqual(entry["sha256"], hashlib.sha256(b"abc\x00\xff\n").hexdigest())
        self.assertEqual(entry["size"], 6)
        self.assertIn("UNSIGNED", self.invoke("verify").stdout)
        self.invoke("seal", succeeds=False)

    def test_modification_deletion_and_addition_rejected(self):
        self.invoke("seal")
        # A modified requirements-to-test mapping must invalidate the seal,
        # just like any other evidence file.
        index_path = self.report / "requirements-index.json"
        original_index = index_path.read_bytes()
        index_path.write_bytes(original_index + b"\n")
        self.assertIn("mismatch", self.invoke("verify", succeeds=False).stderr)
        index_path.write_bytes(original_index)
        target = self.report / "successes" / "00001" / "seen.bin"
        target.write_bytes(b"modified")
        self.assertIn("mismatch", self.invoke("verify", succeeds=False).stderr)
        target.write_bytes(b"abc\x00\xff\n")
        target.unlink()
        self.assertIn("inventory changed", self.invoke("verify", succeeds=False).stderr)
        target.write_bytes(b"abc\x00\xff\n")
        (self.report / "unexpected.txt").write_text("unlisted")
        self.assertIn("inventory changed", self.invoke("verify", succeeds=False).stderr)

    def test_manifest_missing_or_run_unfinished_rejected(self):
        self.invoke("verify", succeeds=False)
        run_path = self.report / "run.json"
        run = json.loads(run_path.read_text())
        run["status"] = "Running"
        run_path.write_text(json.dumps(run))
        self.assertIn("invalid run metadata", self.invoke("seal", succeeds=False).stderr)

    def test_symlink_and_special_path_rejected(self):
        (self.report / "link").symlink_to(self.root / "not-in-report")
        self.assertIn("symlink", self.invoke("seal", succeeds=False).stderr)

    def test_forged_manifest_paths_rejected(self):
        self.invoke("seal")
        path = self.report / "evidence-manifest.json"
        manifest = json.loads(path.read_text())
        manifest["files"][0]["path"] = "../outside"
        path.write_text(json.dumps(manifest))
        self.assertIn("unsafe evidence path", self.invoke("verify", succeeds=False).stderr)

    def test_malformed_manifest_and_duplicate_file_rejected(self):
        self.invoke("seal")
        path = self.report / "evidence-manifest.json"
        manifest = json.loads(path.read_text())
        manifest["files"].append(manifest["files"][-1])
        path.write_text(json.dumps(manifest))
        self.assertIn("duplicates", self.invoke("verify", succeeds=False).stderr)


@unittest.skipUnless(shutil.which("openssl"), "requires OpenSSL for Ed25519 tests")
class SignatureTests(EvidenceFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.private = self.root / "private.pem"
        self.public = self.root / "public.pem"
        result = subprocess.run(["openssl", "genpkey", "-algorithm", "ED25519",
                                 "-out", str(self.private)], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        result = subprocess.run(["openssl", "pkey", "-in", str(self.private),
                                 "-pubout", "-out", str(self.public)],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.invoke("seal")

    def sign(self):
        return self.invoke("sign", "--private-key", self.private,
                           "--public-key", self.public)

    def test_detached_ed25519_signature_and_independent_verification(self):
        self.sign()
        self.assertEqual((self.report / "evidence-manifest.sig").stat().st_size, 64)
        self.assertNotIn("private.pem", [p.name for p in self.report.iterdir()])
        self.assertIn("signature", self.invoke("verify", "--public-key", self.public,
                                                "--require-signature").stdout)
        self.invoke("sign", "--private-key", self.private,
                    "--public-key", self.public, succeeds=False)

    def test_signature_cannot_be_verified_by_untrusted_key(self):
        self.sign()
        other_private = self.root / "other-private.pem"
        other_public = self.root / "other-public.pem"
        subprocess.run(["openssl", "genpkey", "-algorithm", "ED25519",
                        "-out", str(other_private)], check=True)
        subprocess.run(["openssl", "pkey", "-in", str(other_private), "-pubout",
                        "-out", str(other_public)], check=True)
        self.assertIn("fingerprint", self.invoke("verify", "--public-key", other_public,
                                                   succeeds=False).stderr)

    def test_signature_detects_manifest_replacement_even_if_hashes_recomputed(self):
        self.sign()
        # Alter a file and repair the unsigned manifest, without the signer.
        target = self.report / "successes" / "00001" / "seen.bin"
        target.write_bytes(b"forged")
        manifest_path = self.report / "evidence-manifest.json"
        manifest = json.loads(manifest_path.read_text())
        record = next(item for item in manifest["files"] if item["path"].endswith("seen.bin"))
        record["sha256"] = hashlib.sha256(b"forged").hexdigest()
        record["size"] = 6
        manifest_path.write_bytes((json.dumps(manifest, separators=(",", ":"),
                                              sort_keys=True, ensure_ascii=False) + "\n").encode())
        self.assertIn("SIGNATURE NOT VERIFIED", self.invoke("verify").stdout)
        self.assertIn("OpenSSL operation failed", self.invoke("verify", "--public-key", self.public,
                                                                succeeds=False).stderr)

    def test_signature_required_without_external_trust_anchor_fails(self):
        self.sign()
        self.assertIn("trusted --public-key", self.invoke(
            "verify", "--require-signature", succeeds=False).stderr)
        self.assertIn("SIGNATURE NOT VERIFIED", self.invoke("verify").stdout)

    def test_missing_signature_is_not_authenticated(self):
        self.sign()
        (self.report / "evidence-manifest.sig").unlink()
        self.assertIn("missing detached", self.invoke("verify", "--public-key", self.public,
                                                       succeeds=False).stderr)


class DistributedReportToolsTests(EvidenceFixture, unittest.TestCase):
    """Exercise the installed layout without Git, CI or the engine on PATH."""

    def setUp(self):
        super().setUp()
        self.installed = self.root / "custom-prefix" / "bin"
        self.installed.mkdir(parents=True)
        for name in ("vigilia-validate-junit", "vigilia-validate-run-metadata", "vigilia-validate-processing", "vigilia-evidence"):
            shutil.copy2(ROOT / "bin" / name, self.installed / name)
        self.junit = self.report / "junit.xml"
        self.junit.write_text(
            '<testsuites tests="1" failures="0" errors="0" skipped="0">'
            '<testsuite name="example" tests="1" failures="0" errors="0" skipped="0">'
            '<testcase classname="example" name="test"/></testsuite></testsuites>\n')

    def tool(self, name, *args, succeeds=True):
        result = subprocess.run([str(self.installed / name), *map(str, args)],
                                cwd=self.root, capture_output=True, text=True)
        if succeeds:
            self.assertEqual(result.returncode, 0, result.stderr)
        else:
            self.assertNotEqual(result.returncode, 0, result.stdout)
        return result

    def test_installed_validators_and_legacy_evidence_interoperate(self):
        self.tool("vigilia-validate-junit", self.junit)
        self.tool("vigilia-validate-run-metadata", self.report / "run.json")
        self.tool("vigilia-evidence", "seal", self.report)
        self.assertIn("UNSIGNED", self.invoke("verify").stdout)
        self.assertIn("UNSIGNED", self.tool("vigilia-evidence", "verify", self.report).stdout)
        (self.report / "junit.xml").write_text("modified")
        self.assertIn("mismatch", self.tool("vigilia-evidence", "verify", self.report,
                                           succeeds=False).stderr)

    def test_installed_tools_reject_invalid_reports_and_untrusted_signature_request(self):
        self.junit.write_text('<testsuites tests="2" failures="0" errors="0" skipped="0"/>')
        self.tool("vigilia-validate-junit", self.junit, succeeds=False)
        run_path = self.report / "run.json"
        data = json.loads(run_path.read_text())
        data["status"] = "Running"
        run_path.write_text(json.dumps(data))
        self.tool("vigilia-validate-run-metadata", run_path, succeeds=False)
        self.assertIn("invalid run metadata", self.tool("vigilia-evidence", "seal", self.report,
                                                        succeeds=False).stderr)
        self.assertIn("trusted --public-key", self.tool("vigilia-evidence", "verify", self.report,
                                                       "--require-signature", succeeds=False).stderr)

    def test_valid_failed_junit_is_not_a_passing_quality_gate(self):
        self.junit.write_text(
            '<testsuites tests="1" failures="1" errors="0" skipped="0">'
            '<testsuite name="example" tests="1" failures="1" errors="0" skipped="0">'
            '<testcase classname="example" name="test"><failure/></testcase>'
            '</testsuite></testsuites>')
        result = self.tool("vigilia-validate-junit", self.junit)
        self.assertIn("'failures': 1", result.stdout)

    @unittest.skipUnless(shutil.which("openssl"), "requires OpenSSL for Ed25519 tests")
    def test_legacy_seal_and_installed_signing_interoperate(self):
        private = self.root / "private.pem"
        public = self.root / "public.pem"
        subprocess.run(["openssl", "genpkey", "-algorithm", "ED25519", "-out", str(private)],
                       check=True, capture_output=True)
        subprocess.run(["openssl", "pkey", "-in", str(private), "-pubout", "-out", str(public)],
                       check=True, capture_output=True)
        self.invoke("seal")
        self.tool("vigilia-evidence", "sign", self.report, "--private-key", private,
                  "--public-key", public)
        self.invoke("verify", "--public-key", public, "--require-signature")
        self.tool("vigilia-evidence", "verify", self.report, "--public-key", public,
                  "--require-signature")


if __name__ == "__main__":
    unittest.main(verbosity=2)
