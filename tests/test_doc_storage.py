"""Exercise profile-backed snapshots across real temporary stores."""
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from urllib.parse import urlunsplit

ROOT = Path(__file__).resolve().parents[1]
STORAGE = ROOT / 'skills/doc-storage/scripts/doc_storage.py'
PROFILE = ROOT / 'skills/profile-manager/scripts/profile_env.py'


class DocStorageTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.workspace = Path(temporary.name).resolve()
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

    def git_init(self, path, name):
        subprocess.run(['git', 'init', '-q', path], check=True)
        subprocess.run(['git', '-C', path, 'remote', 'add', 'origin',
                        'https://github.com/archive-test/' + name], check=True)

    def write(self, root, name, data):
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

    def command(self, script, *args, expected=0):
        result = subprocess.run([sys.executable, '-B', script, '--repository-root',
                                 self.source, *args], capture_output=True, text=True)
        self.assertEqual(result.returncode, expected, result.stderr or result.stdout)
        return json.loads(result.stdout if expected == 0 else result.stderr)

    def configure(self, value):
        self.command(PROFILE, 'set', '--profile', 'archive', '--field',
                     'DOCUMENT_STORAGE=' + value)

    def storage(self, *args, **kwargs):
        return self.command(STORAGE, '--profile', 'archive', *args, **kwargs)

    def prepare(self, *args):
        manifest = self.storage('prepare', '--file', self.task, '--file', self.report, *args)
        self.manifest.write_text(json.dumps(manifest), encoding='utf-8')

    def test_directory_snapshot_retries_and_verifies_exact_bytes(self):
        self.configure(self.target.as_uri())
        self.prepare()
        for _ in range(2):
            receipt = self.storage('stage', '--manifest', self.manifest)
            self.assertCountEqual(receipt['staged_files'], [self.task, self.report])
        result = self.storage('verify', '--manifest', self.manifest)
        self.assertEqual(result['files'], 2)
        self.assertEqual((self.target / self.task).read_bytes(), self.task_data)
        self.write(self.target, self.task, b'Destination changed')
        self.storage('verify', '--manifest', self.manifest, expected=2)

    def test_stale_input_blocks_all_writes_and_existing_documents_require_review(self):
        self.configure(self.target.as_uri())
        self.prepare()
        self.write(self.source, self.task, b'Changed')
        self.storage('stage', '--manifest', self.manifest, expected=2)
        self.assertEqual(list(self.target.iterdir()), [])
        self.write(self.target, self.task, b'Unrelated')
        self.storage('prepare', '--file', self.task, expected=2)
        self.prepare('--replace-owned')
        self.write(self.target, self.task, b'Concurrent change')
        self.storage('stage', '--manifest', self.manifest, expected=2)
        self.assertEqual((self.target / self.task).read_bytes(), b'Concurrent change')
        self.assertFalse((self.target / self.report).exists())

    def test_github_checkout_origin_and_index_are_verified(self):
        self.git_init(self.target, 'delivery-docs')
        self.configure('https://github.com/archive-test/delivery-docs')
        self.prepare()
        self.storage('stage', '--manifest', self.manifest)
        self.assertTrue((self.target / self.report).is_file())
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
        self.storage('stage', '--manifest', self.manifest)
        self.assertEqual((self.target / self.task).read_bytes(), self.task_data)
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

    def test_git_read_back_checks_branch_reachability_exact_head_and_file_mode(self):
        spec = importlib.util.spec_from_file_location('doc_storage', STORAGE)
        storage = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(storage)
        self.git_init(self.target, 'delivery-docs')

        def git(*args):
            return subprocess.check_output(['git', '-C', self.target, *args], text=True).strip()

        git('symbolic-ref', 'HEAD', 'refs/heads/master')
        self.configure('https://github.com/archive-test/delivery-docs')
        manifest = self.storage('prepare', '--file', self.task)
        self.manifest.write_text(json.dumps(manifest), encoding='utf-8')
        self.storage('stage', '--manifest', self.manifest)
        git('add', '--', self.task)
        self.commit(git, 'Archive task')
        revision = git('rev-parse', 'HEAD')
        files = json.loads(self.manifest.read_text())['files']
        remote = self.target.as_uri()
        self.assertEqual(storage.verify_git_snapshot(remote, files, revision), 'master')
        git('branch', 'archive/checkout')
        self.assertEqual(storage.verify_git_snapshot(remote, files, revision, 'archive/checkout'),
                         'archive/checkout')
        self.commit(git, 'Advance base', '--allow-empty')
        self.assertEqual(storage.verify_git_snapshot(remote, files, revision, base_branch='master'),
                         'master')
        with self.assertRaisesRegex(storage.DocsError, 'head differs'):
            storage.verify_git_snapshot(remote, files, revision, 'master')
        with self.assertRaisesRegex(storage.DocsError, 'missing, stale or has an unexpected mode'):
            storage.verify_git_snapshot(remote, [dict(files[0], mode='100755')], revision)
        with self.assertRaisesRegex(storage.DocsError, 'not reachable'):
            storage.verify_git_snapshot(remote, files, git('rev-parse', 'HEAD'),
                                        base_branch='archive/checkout')

    def commit(self, git, message, *args):
        git('-c', 'user.name=Archive Fixture', '-c', 'user.email=fixture@example.org',
            'commit', '-m', message, *args)


if __name__ == '__main__':
    unittest.main()
