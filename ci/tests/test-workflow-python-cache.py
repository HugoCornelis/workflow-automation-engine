#!/usr/bin/env python3
"""Python plugin edits must invalidate persistent Inline::Python cache bindings."""

import contextlib
import hashlib
import io
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
WORKFLOW = ROOT / "bin/workflow"
SOURCE = WORKFLOW.read_text(encoding="utf-8")


def perl_loader_call(path):
    """Evaluate production Perl fingerprint helper with the SHA-256 utility."""
    utility = re.search(r"sub file_sha256sum\s*\{.*?\n\}", SOURCE, re.S)
    helper = re.search(r"sub _python_plugin_loader_call\s*\{.*?\n\}", SOURCE, re.S)
    if utility is None or helper is None:
        raise AssertionError("Cannot locate production fingerprint helpers")
    program = (
        "package Utilities;\n" + utility.group() + "\n"
        + "package FieldProject;\n" + helper.group() + "\n"
        + "print FieldProject::_python_plugin_loader_call($ARGV[0]);\n"
    )
    return subprocess.check_output(["perl", "-e", program, str(path)], text=True)


def loader_namespace():
    marker = "<<'PYTHON_WORKFLOW_PLUGIN_LOADER';\n"
    if marker not in SOURCE:
        raise AssertionError("Cannot locate production Python plugin loader")
    loader = SOURCE.split(marker, 1)[1].split("\nPYTHON_WORKFLOW_PLUGIN_LOADER", 1)[0]
    namespace = {}
    exec(compile(loader, str(WORKFLOW), "exec"), namespace)
    return namespace


class FingerprintTests(unittest.TestCase):
    def test_digest_changes_when_plugin_changes_without_changing_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            plugin = Path(tmp) / "cachetest-commands.py"
            plugin.write_text("def probe_old(argv): pass\n", encoding="utf-8")
            first = perl_loader_call(plugin)
            self.assertIn(hashlib.sha256(plugin.read_bytes()).hexdigest(), first)
            plugin.write_text("def probe_new(argv): pass\n", encoding="utf-8")
            second = perl_loader_call(plugin)
            self.assertIn(hashlib.sha256(plugin.read_bytes()).hexdigest(), second)
            self.assertNotEqual(first, second)
            self.assertIn("_workflow_load_plugin(", first)

    def test_loader_executes_exact_fingerprinted_bytes(self):
        with tempfile.TemporaryDirectory() as tmp:
            plugin = Path(tmp) / "cachetest-commands.py"
            plugin.write_text("def probe_old(argv):\n    return 'old'\n", encoding="utf-8")
            digest = hashlib.sha256(plugin.read_bytes()).hexdigest()
            ns = loader_namespace()
            ns["_workflow_load_plugin"](str(plugin), digest)
            self.assertEqual(ns["probe_old"]([]), "old")
            plugin.write_text("def probe_new(argv):\n    return 'new'\n", encoding="utf-8")
            # A rejected load emits an expected diagnostic; suppress it in
            # the regression output without suppressing the actual exception.
            with contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaisesRegex(RuntimeError, "failed to load"):
                    ns["_workflow_load_plugin"](str(plugin), digest)
            self.assertNotIn("probe_new", ns)
            ns["_workflow_load_plugin"](str(plugin), hashlib.sha256(plugin.read_bytes()).hexdigest())
            self.assertEqual(ns["probe_new"]([]), "new")

    def test_utf8_and_crlf_source_hashed_as_bytes(self):
        with tempfile.TemporaryDirectory() as tmp:
            plugin = Path(tmp) / "plugin with 'quote'-commands.py"
            plugin.write_bytes("def probe_café(argv):\r\n    return 'ok'\r\n".encode("utf-8"))
            digest = hashlib.sha256(plugin.read_bytes()).hexdigest()
            loader_call = perl_loader_call(plugin)
            self.assertIn(digest, loader_call)
            compile(loader_call, "generated Inline source", "exec")
            ns = loader_namespace()
            ns["_workflow_load_plugin"](str(plugin), digest)
            self.assertEqual(ns["probe_café"]([]), "ok")


class RealInlineCacheTests(unittest.TestCase):
    def test_operation_addition_and_removal_without_erasing_cache(self):
        dependencies = subprocess.run(
            ["perl", "-MInline::Python", "-MYAML::PP", "-MJSON", "-MFile::chdir", "-MClone", "-e", "1"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False,
        )
        if dependencies.returncode:
            self.skipTest("real Inline::Python workflow integration dependencies unavailable")
        with tempfile.TemporaryDirectory(prefix="workflow-inline-cache-") as tmp:
            root = Path(tmp)
            executable = root / "cachetest-workflow"
            shutil.copy2(WORKFLOW, executable)
            executable.chmod(0o755)
            (root / "cachetest-configuration").write_text(
                "return {\n"
                "  workflow_filenames => ['cachetest-commands.py'],\n"
                "  targets => { probe => { description => 'test' } },\n"
                "  roles => { local => { localuser => 'yes' } },\n"
                "};\n", encoding="utf-8",
            )
            plugin = root / "cachetest-commands.py"
            plugin.write_text(
                "def probe_old(argv):\n    print_to_stdout('OLD_OPERATION\\n')\n"
                "def probe_old_help(command, argv):\n    return 'old help'\n", encoding="utf-8",
            )

            def operations():
                result = subprocess.run(
                    [str(executable), "--help-workflows"],
                    cwd=root, capture_output=True, text=True, timeout=40,
                )
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                return result.stdout

            def run_operation(name):
                result = subprocess.run(
                    [str(executable), "probe", name],
                    cwd=root, capture_output=True, text=True, timeout=40,
                )
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                return result.stdout

            first = operations()
            self.assertIn("probe old", first)
            self.assertNotIn("probe new", first)
            # Inline::Python's print() does not reliably reach the enclosing
            # workflow process's stdout. Use the documented Perl callback.
            self.assertIn("OLD_OPERATION", run_operation("old"))
            cache = root / "cachetest-commands-data/cache/_Inline"
            self.assertTrue(cache.exists(), "Expected persistent Inline cache")

            plugin.write_text(
                "def probe_new(argv):\n    print_to_stdout('NEW_OPERATION\\n')\n"
                "def probe_new_help(command, argv):\n    return 'new help'\n", encoding="utf-8",
            )
            second = operations()  # deliberately DO NOT remove cache
            self.assertIn("probe new", second)
            self.assertNotIn("probe old", second)
            self.assertIn("NEW_OPERATION", run_operation("new"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
