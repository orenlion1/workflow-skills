"""Exercise profile-backed snapshots across real temporary stores."""
import base64
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import urlunsplit

ROOT = Path(__file__).resolve().parents[1]
STORAGE = ROOT / 'skills/doc-storage/scripts/doc_storage.py'
PROFILE = ROOT / 'skills/config-manager/scripts/profile_env.py'


class DocStorageTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.workspace = Path(temporary.name).resolve()
        # A stand-in GitHub CLI keeps the visibility check off the network.
        self.visibility = 'private'
        tools = self.workspace / 'tools'
        tools.mkdir()
        (tools / 'gh').write_text('#!/bin/sh\nprintf \'{"visibility": "%s"}\' "$TEST_VISIBILITY"\n')
        (tools / 'gh').chmod(0o700)
        self.source = self.workspace / 'source'
        self.target = self.workspace / 'delivery-docs'
        self.source.mkdir()
        self.target.mkdir()
        self.git_init(self.source, 'source')
        self.write(self.source, 'templates/TASK.md',
                   b'# Task\n\n## Resources\n\n'
                   b'- Document storage: `<GitHub or Bitbucket repository URL or file URI>`\n')
        self.write(self.source, '.gitignore', b'.env\n')
        self.task = 'docs/tasks/TASK-checkout.md'
        self.report = 'docs/reports/REPORT-checkout.md'
        self.task_data = b'[Report](../reports/REPORT-checkout.md)\n'
        self.write(self.source, self.task, self.task_data)
        self.write(self.source, self.report, b'Report body\n')
        self.manifest = self.workspace / 'snapshot.json'
        self.task_name = '2026-12-14-checkout'
        self.archive = self.target / 'source' / self.task_name

    def git_init(self, path, name):
        subprocess.run(['git', 'init', '-q', path], check=True)
        subprocess.run(['git', '-C', path, 'remote', 'add', 'origin',
                        'https://github.com/archive-test/' + name], check=True)

    def write(self, root, name, data):
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

    def command(self, script, *args, expected=0):
        environment = dict(os.environ, TEST_VISIBILITY=self.visibility,
                           PATH=f"{self.workspace / 'tools'}{os.pathsep}{os.environ['PATH']}")
        result = subprocess.run([sys.executable, '-B', script, '--repository-root',
                                 self.source, *args], capture_output=True, text=True, env=environment)
        self.assertEqual(result.returncode, expected, result.stderr or result.stdout)
        return json.loads(result.stdout if expected == 0 else result.stderr)

    def configure(self, value):
        self.command(PROFILE, 'set', '--profile', 'archive', '--field',
                     'DOCUMENT_STORAGE=' + value)

    def storage(self, *args, **kwargs):
        return self.command(STORAGE, '--profile', 'archive', *args, **kwargs)

    def prepare(self, *args):
        manifest = self.storage('prepare', '--task-name', self.task_name,
                                '--file', self.task, '--file', self.report, *args)
        self.manifest.write_text(json.dumps(manifest), encoding='utf-8')

    def test_directory_snapshot_retries_and_verifies_exact_bytes(self):
        self.configure(self.target.as_uri())
        self.prepare()
        for _ in range(2):
            receipt = self.storage('stage', '--manifest', self.manifest)
            self.assertCountEqual(receipt['staged_files'],
                                  [f'source/{self.task_name}/{path}' for path in (self.task, self.report)])
        result = self.storage('verify', '--manifest', self.manifest)
        self.assertEqual(result['files'], 2)
        self.assertEqual((self.archive / self.task).read_bytes(), self.task_data)
        self.write(self.archive, self.task, b'Destination changed')
        self.storage('verify', '--manifest', self.manifest, expected=2)

    def test_stale_input_blocks_all_writes_and_existing_documents_require_review(self):
        self.configure(self.target.as_uri())
        self.prepare()
        self.write(self.source, self.task, b'Changed')
        self.storage('stage', '--manifest', self.manifest, expected=2)
        self.assertEqual(list(self.target.iterdir()), [])
        self.write(self.archive, self.task, b'Unrelated')
        self.storage('prepare', '--task-name', self.task_name, '--file', self.task, expected=2)
        self.prepare('--replace-owned')
        self.write(self.archive, self.task, b'Concurrent change')
        self.storage('stage', '--manifest', self.manifest, expected=2)
        self.assertEqual((self.archive / self.task).read_bytes(), b'Concurrent change')
        self.assertFalse((self.archive / self.report).exists())

    def test_github_checkout_origin_and_index_are_verified(self):
        self.git_init(self.target, 'delivery-docs')
        self.configure('https://github.com/archive-test/delivery-docs')
        self.prepare()
        self.storage('stage', '--manifest', self.manifest)
        self.assertTrue((self.archive / self.report).is_file())
        result = subprocess.check_output(['git', '-C', self.target, 'ls-files'])
        self.assertEqual(result, b'')
        self.configure('https://github.com/archive-test/source')
        self.storage('--checkout', self.target, 'resolve', expected=2)

    def test_manifest_is_bound_to_the_profile_destination(self):
        self.configure(self.target.as_uri())
        self.prepare()
        other = self.workspace / 'other'
        other.mkdir()
        self.configure(other.as_uri())
        self.storage('stage', '--manifest', self.manifest, expected=2)
        self.assertEqual(list(other.iterdir()), [])

    def test_bitbucket_branch_url_and_ignition_remote_resolve_to_same_repository(self):
        self.git_init(self.target, 'delivery-docs')
        bitbucket = urlunsplit(('https', 'bitbucket.org', '/archive-test/delivery-docs', '', ''))
        ssh_host = 'ssh.bitbucket.org'
        subprocess.run(['git', '-C', self.target, 'remote', 'set-url', 'origin',
                        f'git@{ssh_host}:archive-test/delivery-docs.git'], check=True)
        self.configure(bitbucket + '/src/master/')
        info = self.storage('resolve')
        self.assertEqual(info['kind'], 'bitbucket')
        self.assertEqual(info['destination'], bitbucket)
        self.assertEqual(info['base_branch'], 'master')
        self.prepare()
        # The Bitbucket visibility request is covered separately without network access.
        self.storage('stage', '--manifest', self.manifest, '--allow-public')
        self.assertEqual((self.archive / self.task).read_bytes(), self.task_data)
        self.configure(bitbucket + '/src/other/')
        self.storage('stage', '--manifest', self.manifest, expected=2)
        self.configure(bitbucket + '/src/feature%2Fdocs/')
        self.assertEqual(self.storage('resolve')['base_branch'], 'feature/docs')
        self.configure(bitbucket + '/src/master/docs/')
        self.storage('resolve', expected=2)
        self.configure(bitbucket + '/src/master/')
        subprocess.run(['git', '-C', self.target, 'remote', 'set-url', '--push', 'origin',
                        f'git@{ssh_host}:archive-test/unrelated.git'], check=True)
        self.storage('resolve', expected=2)

    def storage_module(self):
        spec = importlib.util.spec_from_file_location('doc_storage', STORAGE)
        storage = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(storage)
        return storage

    def test_github_gate_uses_archived_paths_for_pr_scope_and_read_back(self):
        self.git_init(self.target, 'delivery-docs')
        self.configure('https://github.com/archive-test/delivery-docs')
        self.prepare()
        manifest = json.loads(self.manifest.read_text())
        info = self.storage('resolve')
        storage = self.storage_module()
        repository = 'repos/archive-test/delivery-docs'
        revision = 'b' * 40
        paths = {f"{manifest['archive_prefix']}/{item['path']}": item for item in manifest['files']}
        pr = {'state': 'OPEN', 'isDraft': False, 'headRefOid': revision, 'baseRefName': 'main',
              'mergeStateStatus': 'CLEAN', 'mergeable': 'MERGEABLE', 'reviewDecision': '',
              'url': 'https://github.com/archive-test/delivery-docs/pull/1'}
        responses = {
            ('pr', 'view'): pr,
            ('api', repository): {'default_branch': 'main', 'visibility': 'private'},
            ('api', repository + '/rules/branches/main'): [],
            ('api', repository + '/branches/main/protection'): None,
            ('api', '--paginate', '--slurp', repository + '/pulls/1/files'):[
                [{'filename': path} for path in paths]],
            ('api', f'{repository}/git/trees/{revision}?recursive=1'): {'tree': [
                {'path': path, 'type': 'blob', 'mode': item['mode'], 'sha': item['blob']}
                for path, item in paths.items()]},
        }
        for path, item in paths.items():
            data = (self.source / item['path']).read_bytes()
            responses[('api', f'{repository}/contents/{path}?ref={revision}')] = {
                'encoding': 'base64', 'content': base64.b64encode(data).decode('ascii')}

        def github(*args, **kwargs):
            return responses[args[:2] if args[:2] == ('pr', 'view') else args]

        with patch.object(storage, 'gh_json', side_effect=github):
            self.assertTrue(storage.delivery_gate(info, manifest, 1, revision)['ready'])
            responses[('api', '--paginate', '--slurp', repository + '/pulls/1/files')] = [
                [{'filename': self.task}]]
            with self.assertRaisesRegex(storage.DocsError, 'outside its reviewed manifest'):
                storage.delivery_gate(info, manifest, 1, revision)
            responses[('api', repository)]['visibility'] = 'public'
            with self.assertRaisesRegex(storage.DocsError, 'repository is public'):
                storage.delivery_gate(info, manifest, 1, revision)

    def test_public_or_unknown_github_storage_blocks_staging_before_any_write(self):
        self.git_init(self.target, 'delivery-docs')
        self.configure('https://github.com/archive-test/delivery-docs')
        self.prepare()
        for self.visibility, message in (('public', 'repository is public'), ('', 'cannot determine')):
            with self.subTest(visibility=self.visibility):
                error = self.storage('stage', '--manifest', self.manifest, expected=2)['error']
                self.assertIn(message, error)
                self.assertFalse((self.target / 'source').exists())
        self.visibility = 'public'
        self.storage('stage', '--manifest', self.manifest, '--allow-public')
        self.assertTrue((self.archive / self.task).is_file())

    def test_bitbucket_storage_is_private_only_when_anonymous_access_is_refused(self):
        storage = self.storage_module()
        info = {'kind': 'bitbucket',
                'destination': urlunsplit(('https', 'bitbucket.org', '/archive-test/delivery-docs', '', ''))}
        for status, message in ((401, None), (403, None), (404, None), (200, 'repository is public'),
                                (429, 'cannot determine'), (500, 'cannot determine')):
            with self.subTest(status=status), patch.object(storage, 'anonymous_status', return_value=status):
                if message is None:
                    storage.require_not_public(info)
                else:
                    with self.assertRaisesRegex(storage.DocsError, message):
                        storage.require_not_public(info)
        with patch.object(storage, 'urlopen', side_effect=storage.URLError('offline')):
            with self.assertRaisesRegex(storage.DocsError, 'cannot determine'):
                storage.require_not_public(info)

    def test_git_read_back_checks_branch_reachability_exact_head_and_file_mode(self):
        storage = self.storage_module()
        self.git_init(self.target, 'delivery-docs')

        def git(*args):
            return subprocess.check_output(['git', '-C', self.target, *args], text=True).strip()

        git('symbolic-ref', 'HEAD', 'refs/heads/master')
        self.configure('https://github.com/archive-test/delivery-docs')
        manifest = self.storage('prepare', '--task-name', self.task_name, '--file', self.task)
        self.manifest.write_text(json.dumps(manifest), encoding='utf-8')
        self.storage('stage', '--manifest', self.manifest)
        prefix = Path('source') / self.task_name
        git('add', '--', (prefix / self.task).as_posix())
        self.commit(git, 'Archive task')
        revision = git('rev-parse', 'HEAD')
        files = json.loads(self.manifest.read_text())['files']
        remote = self.target.as_uri()
        self.assertEqual(storage.verify_git_snapshot(remote, files, revision, prefix=prefix), 'master')
        git('branch', 'archive/checkout')
        self.assertEqual(storage.verify_git_snapshot(remote, files, revision, 'archive/checkout', prefix=prefix),
                         'archive/checkout')
        self.commit(git, 'Advance base', '--allow-empty')
        self.assertEqual(storage.verify_git_snapshot(remote, files, revision, base_branch='master', prefix=prefix),
                         'master')
        with self.assertRaisesRegex(storage.DocsError, 'head differs'):
            storage.verify_git_snapshot(remote, files, revision, 'master', prefix=prefix)
        with self.assertRaisesRegex(storage.DocsError, 'missing, stale or has an unexpected mode'):
            storage.verify_git_snapshot(remote, [dict(files[0], mode='100755')], revision, prefix=prefix)
        with self.assertRaisesRegex(storage.DocsError, 'not reachable'):
            storage.verify_git_snapshot(remote, files, git('rev-parse', 'HEAD'),
                                        base_branch='archive/checkout', prefix=prefix)

    def test_nested_origin_uses_repository_name_and_keeps_docs_logs_and_readme_together(self):
        remote = urlunsplit(('ssh', '@'.join(('git', 'gitlab.com')),
                             '/team/subgroup/other-repo.git', '', ''))
        subprocess.run(['git', '-C', self.source, 'remote', 'set-url', 'origin', remote], check=True)
        self.configure(self.target.as_uri())
        self.write(self.source, 'logs/LOG-checkout.md', b'Log')
        self.write(self.source, 'README.md', b'[Task](docs/tasks/TASK-checkout.md)')
        self.prepare('--slug', 'checkout', '--file', 'README.md')
        self.storage('stage', '--manifest', self.manifest)
        archive = self.target / 'other-repo' / self.task_name
        self.assertEqual((archive / self.task).read_bytes(), self.task_data)
        self.assertTrue((archive / 'README.md').is_file())
        self.assertTrue((archive / 'logs/LOG-checkout.md').is_file())
        self.assertFalse((self.target / 'docs').exists())
        receipt = self.storage('verify', '--manifest', self.manifest)
        self.assertEqual(receipt['files'], 4)
        self.assertEqual(receipt['archive_prefix'], f'other-repo/{self.task_name}')

    def test_originless_source_and_different_tasks_with_same_source_file(self):
        subprocess.run(['git', '-C', self.source, 'remote', 'remove', 'origin'], check=True)
        self.configure(self.target.as_uri())
        self.prepare()
        self.storage('stage', '--manifest', self.manifest)
        self.write(self.source, self.task, b'Second task')
        self.task_name = '2026-12-15-checkout'
        self.prepare()
        self.storage('stage', '--manifest', self.manifest)
        self.assertEqual((self.archive / self.task).read_bytes(), self.task_data)
        self.assertEqual((self.target / 'source' / self.task_name / self.task).read_bytes(),
                         b'Second task')

    def test_legacy_manifest_can_verify_historical_bytes(self):
        self.configure(self.target.as_uri())
        self.prepare()
        manifest = json.loads(self.manifest.read_text())
        manifest['schema'] = 'doc-storage-manifest/v1'
        del manifest['archive_prefix']
        self.manifest.write_text(json.dumps(manifest), encoding='utf-8')
        self.write(self.target, self.task, self.task_data)
        self.write(self.target, self.report, b'Report body\n')
        self.assertEqual(self.storage('verify', '--manifest', self.manifest)['files'], 2)
        self.storage('stage', '--manifest', self.manifest, expected=2)
        self.assertFalse(self.archive.exists())

    def test_invalid_task_name_and_unsafe_archive_ancestor_are_refused(self):
        self.configure(self.target.as_uri())
        for task_name in ('2026-02-31-checkout', '2026-12-14-../checkout'):
            with self.subTest(task_name=task_name):
                self.storage('prepare', '--task-name', task_name, '--file', self.task, expected=2)
        self.prepare()
        hidden = self.workspace / 'elsewhere'
        hidden.mkdir()
        (self.target / 'source').symlink_to(hidden, target_is_directory=True)
        self.storage('stage', '--manifest', self.manifest, expected=2)
        self.assertEqual(list(hidden.iterdir()), [])

    def test_undated_archive_is_the_default_and_never_replaces_another_file(self):
        self.configure(self.target.as_uri())
        select = ('prepare', '--file', self.task, '--file', self.report)
        manifest = self.storage(*select)
        self.assertEqual(manifest['archive_prefix'], 'source')
        self.manifest.write_text(json.dumps(manifest), encoding='utf-8')
        receipt = self.storage('stage', '--manifest', self.manifest)
        self.assertCountEqual(receipt['staged_files'], [f'source/{path}' for path in (self.task, self.report)])
        self.assertEqual(self.storage('verify', '--manifest', self.manifest)['files'], 2)
        self.assertEqual((self.target / 'source' / self.task).read_bytes(), self.task_data)
        self.write(self.source, self.task, b'A different task with the same name\n')
        self.assertIn('verify ownership', self.storage(*select, expected=2)['error'])
        self.assertEqual((self.target / 'source' / self.task).read_bytes(), self.task_data)
        for prefix in ('other', 'source/', 'source/undated', 'source/2026-12-14-a/b', '../source'):
            with self.subTest(prefix=prefix):
                self.manifest.write_text(json.dumps(dict(manifest, archive_prefix=prefix)), encoding='utf-8')
                self.storage('verify', '--manifest', self.manifest, expected=2)

    def test_page_and_history_defaults_never_select_an_archive(self):
        self.write(self.source, '.gitignore', b'.env\n.settings\n')
        with (self.source / 'templates/TASK.md').open('a') as template:
            template.write('- Publish: `<pages>`\n- Rhyming endpoints: `<json>`\n'
                           '- Rhyming historical window days: `<days>`\n')
        defaults = ('settings-set', '--group', 'default', '--field')
        self.command(PROFILE, *defaults, 'PUBLISH=https://example.atlassian.net/wiki/spaces/OPS',
                     '--field', 'RHYMING_ENDPOINTS=[{"id":"prior","kind":"repository",'
                     '"provider":"github","target":"https://github.com/example-org/archive"}]',
                     '--field', 'RHYMING_HISTORICAL_WINDOW_DAYS=7')
        self.assertIn('default settings group', self.command(STORAGE, 'resolve', expected=2)['error'])
        self.command(PROFILE, *defaults, 'DOCUMENT_STORAGE=' + self.target.as_uri())
        self.assertEqual(self.command(STORAGE, 'resolve')['root'], str(self.target))
        self.assertFalse((self.source / '.env').exists())

    def test_workspace_settings_select_the_store_without_a_profile_store(self):
        self.write(self.source, '.gitignore', b'.env\n.settings\n')
        self.assertIn('default settings group', self.command(STORAGE, 'resolve', expected=2)['error'])
        self.command(PROFILE, 'settings-set', '--group', 'default', '--field',
                     'DOCUMENT_STORAGE=' + self.target.as_uri())
        self.assertFalse((self.source / '.env').exists())
        self.assertEqual(self.command(STORAGE, 'resolve')['root'], str(self.target))
        # A setting meant for another host and an unreadable profile store do not matter.
        with (self.source / '.settings').open('a') as settings:
            settings.write("SETTINGS__DEFAULT__GENERATE_HTML='enabled'\n")
        self.write(self.source, '.env', b'PROFILE__APP__REPO=not a value\n')
        manifest = self.command(STORAGE, 'prepare', '--task-name', self.task_name, '--file', self.task)
        self.manifest.write_text(json.dumps(manifest), encoding='utf-8')
        self.command(STORAGE, 'stage', '--manifest', self.manifest)
        self.assertEqual(self.command(STORAGE, 'verify', '--manifest', self.manifest)['files'], 1)
        self.assertEqual((self.archive / self.task).read_bytes(), self.task_data)
        self.storage('resolve', expected=2)

    def commit(self, git, message, *args):
        git('-c', 'user.name=Archive Fixture', '-c', 'user.email=fixture@example.org',
            'commit', '-m', message, *args)


if __name__ == '__main__':
    unittest.main()
