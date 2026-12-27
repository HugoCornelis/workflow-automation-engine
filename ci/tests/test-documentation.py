#!/usr/bin/env python3
"""Exercise offline documentation checking without loading native engines."""
import importlib.util
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('documentation', ROOT / 'ci/check-documentation.py')
doc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(doc)


class DocumentationTests(unittest.TestCase):
    def test_local_links_and_anchors(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            readme = root / 'README.md'
            guide = root / 'guide.md'
            guide.write_text('# A heading\n## A heading\n')
            readme.write_text('[guide](guide.md#a-heading-1)\n'
                              '[external](https://invalid.example/path)\n'
                              '```bash\n[not a link](absent.md)\n```\n')
            edges, _, errors, count = doc.check_links(root, [readme, guide])
            self.assertEqual(errors, [])
            self.assertEqual(count, 1)
            self.assertEqual(doc.reachable(edges, readme), {readme, guide})
            readme.write_text('[bad](guide.md#missing)\n[missing](other.md)\n'
                              '[escape](../../etc/passwd)\n')
            _, _, errors, _ = doc.check_links(root, [readme, guide])
            self.assertEqual(len(errors), 3)
            self.assertIn('missing anchor', errors[0])

    def test_distribution_entries(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'Makefile.am').write_text('EXTRA_DIST = \\\n\tdocs/guide.md\n'
                                             'dist_bin_SCRIPTS = bin/tool\n')
            self.assertEqual(doc.distribution_errors(root, {root / 'docs/guide.md',
                                                            root / 'bin/tool'}), [])
            self.assertEqual(doc.distribution_errors(root, {root / 'docs/absent.md'}),
                             ['not explicitly distributed: docs/absent.md'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
