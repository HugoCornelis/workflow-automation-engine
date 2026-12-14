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
        self.assertEqual(names, ["junit.xml", "report.yml", "results.jsonl",
                                 "run.json", "successes/00001/seen.bin"])
        self.assertEqual(manifest["run_id"], json.loads((self.report / "run.json").read_text())["run_id"])
        entry = next(item for item in manifest["files"] if item["path"].endswith("seen.bin"))
        self.assertEqual(entry["sha256"], hashlib.sha256(b"abc\x00\xff\n").hexdigest())
        self.assertEqual(entry["size"], 6)
        self.assertIn("UNSIGNED", self.invoke("verify").stdout)
        self.invoke("seal", succeeds=False)

    def test_modification_deletion_and_addition_rejected(self):
        self.invoke("seal")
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


if __name__ == "__main__":
    unittest.main(verbosity=2)
