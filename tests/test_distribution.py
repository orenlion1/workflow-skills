"""Validate the release boundary independently of any receiving repository."""
import json
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
PACKAGES = {'open-edit-close-execute', 'hydrate-task', 'config-manager', 'publish-it', 'release-it',
            'workflow-artifact-naming', 'token-usage', 'aws-mcp', 'gcx-cli',
            'rovo-dev-mcp', 'slack-mcp', 'greenhouse-api', 'doc-storage', 'nexus-registry-auth'}


class DistributionTests(unittest.TestCase):
    def test_catalog_contains_only_the_declared_independent_packages(self):
        catalog = json.loads((ROOT / 'skill-sync-catalog.json').read_text())
        self.assertEqual(catalog['schema'], 'skill-sync-catalog/v1')
        self.assertEqual(catalog['id'], 'workflow-skills')
        self.assertEqual(set(catalog['roots']), PACKAGES)
        self.assertEqual(set(catalog['packages']), PACKAGES)
        for name, spec in catalog['packages'].items():
            self.assertEqual(spec['dependencies'], ['config-manager'] if name in {'doc-storage', 'publish-it'} else [], name)
            self.assertEqual(spec['host_files'], ['VERSIONING.md'] if name == 'release-it' else [])

    def test_runtime_links_and_licenses_are_self_contained(self):
        for name in PACKAGES:
            directory = ROOT / 'skills' / name
            self.assertEqual((directory / 'LICENSE').read_bytes(), (ROOT / 'LICENSE').read_bytes())
            for markdown in directory.rglob('*.md'):
                for target in re.findall(r'\]\(([^)\s]+)\)', markdown.read_text()):
                    path = target.split('#')[0]
                    if not path or ':' in path:
                        continue
                    resolved = (markdown.parent / path).resolve()
                    self.assertTrue(resolved.is_relative_to(directory.resolve()), target)
                    self.assertTrue(resolved.is_file(), target)

    def test_no_upstream_host_template_is_required(self):
        self.assertFalse((ROOT / 'templates/TASK.md').exists())
        self.assertFalse((ROOT / '.env').exists())
        catalog = json.loads((ROOT / 'skill-sync-catalog.json').read_text())
        self.assertNotIn('config-manager.json', catalog['packages']['config-manager']['host_files'])


if __name__ == '__main__':
    unittest.main()
