#!/usr/bin/env python3
"""Offline CI-artifact inventory, ZIP verification and signature regression."""

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[2]
TOOL = ROOT / "ci" / "ci-artifact-evidence.py"


class ArtifactFixture(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        # Synthetic evidence must not inherit the hosting runner identity.
        self.env = os.environ.copy()
        for name in ("GITHUB_ACTIONS", "GITHUB_SHA", "GITHUB_JOB", "GITHUB_RUN_ID",
                     "GITHUB_RUN_ATTEMPT", "GITLAB_CI", "CI_COMMIT_SHA",
                     "CI_JOB_ID", "CI_PIPELINE_ID"):
            self.env.pop(name, None)
        self.results = self.base / "ci-results"
        self.results.mkdir()
        (self.results / "deps.log").write_text("dependencies installed\n")
        (self.results / "docker-preflight.log").write_text("daemon ok\n")
        run = self.results / "run.ABC123"
        run.mkdir()
        (run / "environment.txt").write_text("a" * 40 + "\nLinux\n")
        (run / "make-check.log").write_text("all tests passed\n")
        (run / "make-check.exit-code.txt").write_text("0\n")
        (run / "exit-code.txt").write_text("0\n")
        (run / "run_harness.sh.log").write_text("automake\n")
        report = run / "report"
        report.mkdir()
        (report / "run.json").write_text('{"status":"Finished"}\n')
        (report / "results.jsonl").write_text('{"status":"passed"}\n')
        (self.results / "negative-probe").mkdir()
        (self.results / "negative-probe" / "probe.log").write_text("expected rejection\n")

    def invoke(self, action, *options, succeeds=True):
        result = subprocess.run(["python3", str(TOOL), action, str(self.results),
                                 *map(str, options)], capture_output=True, text=True, cwd=ROOT,
                                 env=self.env)
        if succeeds:
            self.assertEqual(result.returncode, 0, result.stderr)
        else:
            self.assertNotEqual(result.returncode, 0, result.stdout)
        return result

    def archive(self, prefix="", remove=(), add=None):
        dest = self.base / ("prefixed.zip" if prefix else "flat.zip")
        with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as z:
            for path in sorted(self.results.rglob("*")):
                if path.is_file():
                    rel = path.relative_to(self.results).as_posix()
                    if rel not in remove:
                        z.write(path, prefix + rel)
            if add:
                z.writestr(prefix + add[0], add[1])
        return dest

    def verify_zip(self, archive, *options, succeeds=True):
        result = subprocess.run(["python3", str(TOOL), "verify-zip", str(archive),
                                 *map(str, options)], capture_output=True, text=True, env=self.env)
        if succeeds:
            self.assertEqual(result.returncode, 0, result.stderr)
        else:
            self.assertNotEqual(result.returncode, 0, result.stdout)
        return result


class CIInventoryTests(ArtifactFixture):
    def test_inventory_contains_all_job_and_run_logs(self):
        self.invoke("seal")
        manifest = json.loads((self.results / "ci-evidence-manifest.json").read_text())
        paths = [entry["path"] for entry in manifest["files"]]
        self.assertEqual(paths, sorted(paths))
        self.assertIn("ci-artifact-context.json", paths)
        for path in ("deps.log", "docker-preflight.log", "run.ABC123/environment.txt",
                     "run.ABC123/make-check.log", "run.ABC123/run_harness.sh.log",
                     "run.ABC123/report/run.json", "negative-probe/probe.log"):
            self.assertIn(path, paths)
        self.assertEqual(json.loads((self.results / "ci-artifact-context.json").read_text())[
            "phase"], "after-diagnostics-before-upload")
        self.assertIn("UNSIGNED", self.invoke("verify").stdout)
        self.invoke("seal", succeeds=False)

    def test_preliminary_reports_are_included_in_outer_seal(self):
        report = self.results / 'run.ABC123/preliminary-reports/artifact-workflow'
        report.mkdir(parents=True)
        for name in ('report.yml', 'junit.xml', 'run.json', 'results.jsonl'):
            (report / name).write_text('fixture evidence\n')
        self.invoke('seal')
        manifest = json.loads((self.results / 'ci-evidence-manifest.json').read_text())
        paths = {entry['path'] for entry in manifest['files']}
        for path in report.iterdir():
            self.assertIn(path.relative_to(self.results).as_posix(), paths)
        self.verify_zip(self.archive())
        (report / 'junit.xml').write_text('modified evidence\n')
        self.assertIn('SHA-256', self.invoke('verify', succeeds=False).stderr)

    def test_structured_execution_is_sealed_and_semantically_checked(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location('execution_metadata', ROOT / 'ci/execution_metadata.py')
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        revision = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()
        run = self.results / 'run.ABC123'
        (run / 'environment.txt').write_text(revision + '\nLinux\n')
        data = m.new_record(revision, 'local', 'explicit', dict(regex='.*', exact_module='',
                            build=False, focused=True, continue_independent=False),
                            [('make-check', True, 'selected', [])])
        m.start(data, 'make-check')
        m.finish(data, 'make-check', 0)
        m.finalize(data, 0)
        m.atomic_write(run / m.NAME, data)
        (run / 'make-check.exit-code.txt').write_text('2\n')
        self.assertIn('stage exit sidecar mismatch', self.invoke('seal', succeeds=False).stderr)
        (run / 'make-check.exit-code.txt').write_text('0\n')
        self.invoke('seal')
        self.invoke('verify')
        manifest_path = self.results / 'ci-evidence-manifest.json'
        manifest = json.loads(manifest_path.read_text())
        self.assertIn('run.ABC123/' + m.NAME, [entry['path'] for entry in manifest['files']])
        self.verify_zip(self.archive())
        self.verify_zip(self.archive('ci-results/'))
        # Even with a recomputed unsigned inventory, contradictory metadata
        # must not be accepted as a valid execution record.
        sidecar = run / 'make-check.exit-code.txt'
        sidecar.write_text('1\n')
        entry = next(e for e in manifest['files'] if e['path'] == 'run.ABC123/make-check.exit-code.txt')
        entry.update(sha256=hashlib.sha256(sidecar.read_bytes()).hexdigest(), size=sidecar.stat().st_size)
        manifest_path.write_text(json.dumps(manifest, sort_keys=True, separators=(',', ':')) + '\n')
        self.assertIn('stage exit sidecar mismatch', self.verify_zip(self.archive(), succeeds=False).stderr)

    def test_mutated_missing_new_file_and_nested_symlink_rejected(self):
        self.invoke("seal")
        log = self.results / "deps.log"
        log.write_text("tampered\n")
        self.assertIn("SHA-256", self.invoke("verify", succeeds=False).stderr)
        log.write_text("dependencies installed\n")
        log.unlink()
        self.assertIn("inventory changed", self.invoke("verify", succeeds=False).stderr)
        log.write_text("dependencies installed\n")
        (self.results / "unexpected.txt").write_text("added after seal\n")
        self.assertIn("inventory changed", self.invoke("verify", succeeds=False).stderr)
        (self.results / "unexpected.txt").unlink()
        (self.results / "link").symlink_to(self.results / "deps.log")
        self.assertIn("symlink", self.invoke("verify", succeeds=False).stderr)

    def test_zip_flat_and_prefixed_and_tamper(self):
        self.invoke("seal")
        self.assertIn("Verified", self.verify_zip(self.archive()).stdout)
        prefixed = self.archive("ci-results/")
        self.verify_zip(prefixed)
        tampered = self.archive(add=("extra.txt", "not sealed"))
        self.assertIn("inventory changed", self.verify_zip(tampered, succeeds=False).stderr)
        missing = self.archive(remove=("deps.log",))
        self.verify_zip(missing, succeeds=False)

    def test_archive_rejects_duplicate_and_unsafe_members(self):
        self.invoke("seal")
        archive = self.base / "malicious.zip"
        with zipfile.ZipFile(archive, "w") as z:
            z.writestr("ci-evidence-manifest.json", (self.results / "ci-evidence-manifest.json").read_bytes())
            z.writestr("../secret.txt", "fake")
        self.assertIn("unsafe", self.verify_zip(archive, succeeds=False).stderr)
        archive = self.archive()
        with zipfile.ZipFile(archive, "a") as z:
            z.write(self.results / "deps.log", "deps.log")
        self.assertIn("duplicate", self.verify_zip(archive, succeeds=False).stderr)

    def test_missing_manifest_rejected_and_incomplete_run_can_be_sealed(self):
        self.invoke("verify", succeeds=False)
        self.invoke("seal")
        self.verify_zip(self.archive())
        self.assertEqual(json.loads((self.results / "ci-artifact-context.json").read_text())[
            "provider"], "local")

    def test_provider_context_uses_explicit_runner_identity(self):
        for provider, env, job in (
                ("github", {"GITHUB_ACTIONS": "true", "GITHUB_JOB": "test",
                            "GITHUB_RUN_ID": "123", "GITHUB_RUN_ATTEMPT": "2"},
                 {"id": "test", "pipeline_id": "123", "attempt": "2"}),
                ("gitlab", {"GITLAB_CI": "true", "CI_JOB_ID": "456",
                            "CI_PIPELINE_ID": "789"},
                 {"id": "456", "pipeline_id": "789", "attempt": None})):
            with self.subTest(provider=provider):
                # A new independent evidence root for each provider.
                self.results = self.base / provider
                self.results.mkdir()
                self.env.update(env)
                try:
                    self.invoke("seal")
                    context = json.loads((self.results / "ci-artifact-context.json").read_text())
                    self.assertEqual(context["provider"], provider)
                    self.assertEqual(context["job"], job)
                    self.invoke("verify")
                finally:
                    for key in env:
                        self.env.pop(key, None)

    def test_context_is_allowlisted_not_full_environment(self):
        self.invoke("seal")
        context = (self.results / "ci-artifact-context.json").read_text()
        self.assertNotIn("GITHUB_TOKEN", context)
        self.assertNotIn("GITLAB_TOKEN", context)


@unittest.skipUnless(shutil.which("openssl"), "requires OpenSSL for Ed25519 tests")
class CISignatureTests(ArtifactFixture):
    def setUp(self):
        super().setUp()
        self.private = self.base / "private.pem"
        self.public = self.base / "public.pem"
        subprocess.run(["openssl", "genpkey", "-algorithm", "ED25519", "-out",
                        str(self.private)], check=True, capture_output=True)
        subprocess.run(["openssl", "pkey", "-in", str(self.private), "-pubout",
                        "-out", str(self.public)], check=True, capture_output=True)
        self.invoke("seal")

    def sign(self):
        self.invoke("sign", "--private-key", self.private, "--public-key", self.public)

    def test_directory_and_zip_signature(self):
        self.sign()
        self.invoke("verify", "--public-key", self.public, "--require-signature")
        self.verify_zip(self.archive(), "--public-key", self.public, "--require-signature")
        self.assertIn("SIGNATURE NOT VERIFIED", self.verify_zip(self.archive()).stdout)
        self.assertNotIn("private.pem", [p.name for p in self.results.iterdir()])

    def test_wrong_trust_anchor_or_unsigned_requires_signature(self):
        other_private = self.base / "other-private.pem"
        other_public = self.base / "other-public.pem"
        subprocess.run(["openssl", "genpkey", "-algorithm", "ED25519", "-out",
                        str(other_private)], check=True, capture_output=True)
        subprocess.run(["openssl", "pkey", "-in", str(other_private), "-pubout",
                        "-out", str(other_public)], check=True, capture_output=True)
        self.verify_zip(self.archive(), "--public-key", self.public, succeeds=False)
        self.sign()
        self.verify_zip(self.archive(), "--public-key", other_public, succeeds=False)
        self.invoke("verify", "--require-signature", succeeds=False)

    def test_rewritten_log_and_recomputed_manifest_rejected_by_signature(self):
        self.sign()
        log = self.results / "deps.log"
        log.write_text("forged\n")
        manifest_path = self.results / "ci-evidence-manifest.json"
        manifest = json.loads(manifest_path.read_text())
        entry = next(item for item in manifest["files"] if item["path"] == "deps.log")
        entry["sha256"] = hashlib.sha256(log.read_bytes()).hexdigest()
        entry["size"] = log.stat().st_size
        manifest_path.write_bytes((json.dumps(manifest, separators=(",", ":"),
                                              sort_keys=True, ensure_ascii=False) + "\n").encode())
        self.assertIn("SIGNATURE NOT VERIFIED", self.invoke("verify").stdout)
        self.verify_zip(self.archive(), "--public-key", self.public, succeeds=False)


if __name__ == "__main__":
    unittest.main(verbosity=2)
