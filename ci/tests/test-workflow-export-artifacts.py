#!/usr/bin/env python3
"""Verify artifact inspection and fail-closed publication without a native engine."""
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


HERE = Path(__file__).resolve().parent
EXPORT = load('exporter', HERE / 'test-workflow-export-sh.py')
ARTIFACTS = load('artifacts', HERE.parent / 'workflow-export-artifacts.py')
EVIDENCE = load('evidence_tests', HERE / 'test-evidence-integrity.py')


class ArtifactTests(unittest.TestCase):
    def test_inspection_rejects_modified_payload(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'script.sh'
            path.write_text(EXPORT.render([EXPORT.record('printf ok')]))
            self.assertEqual(ARTIFACTS.inspect_script(path)['manifest']['selected_operations'], 1)
            path.write_text(path.read_text().replace('printf ok', 'printf changed'))
            with self.assertRaisesRegex(ValueError, 'digest mismatch'):
                ARTIFACTS.inspect_script(path)

    def test_per_role_publication_and_refusal(self):
        records = [EXPORT.record('printf one'), EXPORT.record('printf two', role='other')]
        role_map = {'local': {'number': 1}, 'other': {'number': 2}}
        calls = []
        scripts = {str(i): EXPORT.render(records, roles=role_map, options={'option_export_role': str(i)}) for i in (1, 2)}
        def engine(args, **kwargs):
            calls.append(args)
            filename = next(a.split('=', 1)[1] for a in args if a.startswith('--export-sh='))
            selector = next(a.split('=', 1)[1] for a in args if a.startswith('--export-role='))
            if selector not in scripts:
                raise ValueError('unknown role')
            path = Path(filename)
            path.write_text(scripts[selector])
            path.chmod(0o700)
        with tempfile.TemporaryDirectory() as tmp, patch.object(ARTIFACTS.subprocess, 'run', side_effect=engine):
            target = Path(tmp) / 'set'
            index = ARTIFACTS.per_role(target, ['1', '2'], ['project-workflow', 'target', 'op', '--', 'arg'])
            entries = json.loads(index.read_text())['artifacts']
            self.assertEqual([x['selector'] for x in entries], ['1', '2'])
            self.assertEqual(target.stat().st_mode & 0o777, 0o700)
            self.assertEqual(index.stat().st_mode & 0o777, 0o600)
            self.assertLess(calls[0].index('--export-role=1'), calls[0].index('--'))
            with self.assertRaises(ValueError):
                ARTIFACTS.per_role(target, ['1'], ['project-workflow', 'target', 'op'])
            missing = Path(tmp) / 'failed'
            with self.assertRaises(ValueError):
                ARTIFACTS.per_role(missing, ['1', 'missing'], ['project-workflow', 'target', 'op'])
            self.assertFalse(missing.exists())


class BindingTests(EVIDENCE.EvidenceFixture, unittest.TestCase):
    def test_artifact_binding_and_native_seal(self):
        path = self.root / 'procedure.sh'
        path.write_text(EXPORT.render([EXPORT.record('printf ok')]))
        digest = ARTIFACTS.inspect_script(path)['script_sha256']
        with self.assertRaisesRegex(ValueError, 'digest'):
            ARTIFACTS.attach(self.report, path, '0' * 64)
        self.assertFalse((self.report / ARTIFACTS.BINDING_DIRECTORY).exists())
        binding = ARTIFACTS.attach(self.report, path, digest)
        self.assertEqual(ARTIFACTS.verify_binding(self.report, digest)['script_sha256'], digest)
        self.invoke('seal')
        self.invoke('verify')
        self.assertIn('workflow-export/procedure.sh', (self.report / 'evidence-manifest.json').read_text())
        with self.assertRaisesRegex(ValueError, 'sealed'):
            ARTIFACTS.attach(self.report, path, digest)
        self.assertEqual(ARTIFACTS.verify_binding(self.report, digest)['run']['exit_code'], 0)
        # Modify only the wrapper: its payload digest is unchanged, but the
        # independently pinned full script and evidence inventory both reject it.
        retained = binding.parent / 'procedure.sh'
        retained.write_text(retained.read_text().replace('RUN_VERBOSE=0', 'RUN_VERBOSE=1'))
        with self.assertRaisesRegex(ValueError, 'full script digest'):
            ARTIFACTS.verify_binding(self.report, digest)
        self.invoke('verify', succeeds=False)


if __name__ == '__main__':
    unittest.main(verbosity=2)
