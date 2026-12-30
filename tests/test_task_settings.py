"""Exercise the host's pre-editor call with real files and closed stdin."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
HELPER = ROOT / 'skills/config-manager/scripts/profile_env.py'
DEFAULT = 'SETTINGS__DEFAULT__'
FAN = DEFAULT + 'FAN_OUT='
PDF = DEFAULT + 'GENERATE_PDF='
HTML = DEFAULT + 'GENERATE_HTML='


class TaskSettingsTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        subprocess.run(['git', 'init', '-q', temp.name], check=True)
        (self.root / '.gitignore').write_text('.env\n.settings\n')
        (self.root / 'templates').mkdir()
        self.task = self.root / 'TASK.md'
        template = (ROOT / 'tests/fixtures/profile-template.md').read_bytes()
        (self.root / 'templates/TASK.md').write_bytes(template)
        self.task.write_bytes(template)
        self.settings = self.root / '.settings'
        self.env = self.root / '.env'

    def invoke(self, *args, fail=False):
        result = subprocess.run([sys.executable, '-B', str(HELPER), '--repository-root',
                                 str(self.root), *args], stdin=subprocess.DEVNULL,
                                capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 2 if fail else 0, result.stderr)
        return result.stderr if fail else json.loads(result.stdout)

    def prepare(self, *args, **kwargs):
        return self.invoke('prepare-task', '--task', self.task.name, *args, **kwargs)

    def test_create_then_edit_without_a_profile(self):
        self.env.write_text('PROFILE__BAD__REPO=invalid value\n')
        self.settings.write_text(FAN + 'disabled\n' + PDF + 'enabled\n')
        before = self.task.read_bytes()
        self.assertFalse(self.prepare('--dry-run')['warnings'])
        self.assertEqual(before, self.task.read_bytes())
        self.assertTrue(self.prepare()['verified'])
        draft = self.task.read_text()
        self.assertIn('- Fan-out: `disabled`', draft)
        self.assertIn('- Generate PDF: `enabled`', draft)
        self.assertIn('`<enter repo name>`', draft)
        self.task.write_text(draft.replace('`<enter repo name>`', '`org/service`')
                             + '\n<!-- keep -->\n- Other: `mine`\n')
        self.settings.write_text(FAN + 'enabled\n' + HTML + 'disabled\n')
        self.prepare()
        edited = self.task.read_text()
        for item in ('org/service', 'Fan-out: `disabled`', 'Generate HTML: `disabled`',
                     '<!-- keep -->', 'Other: `mine`'):
            self.assertIn(item, edited)
        self.prepare()
        self.assertEqual(edited, self.task.read_text())

    def test_absent_empty_and_all_invalid_do_not_change_task(self):
        before = self.task.read_bytes()
        self.prepare()
        self.assertFalse(self.settings.exists())
        for body in ('', '# nothing\n', FAN + 'nope\n'):
            self.settings.write_text(body)
            self.assertEqual(len(self.prepare()['warnings']), int('nope' in body))
            self.assertEqual(before, self.task.read_bytes())
        self.assertFalse(self.env.exists())

    def test_mixed_file_decline_and_strict_commands(self):
        body = (PDF + 'enabled\n' + FAN + 'private-invalid\n' + DEFAULT + 'UNKNOWN=secret\n'
                + DEFAULT + 'DOCUMENT_STORAGE=example\n' + DEFAULT + 'HTML_THEME=bad value\n'
                + DEFAULT + 'PUBLISH no-assignment\n' + HTML + 'disabled\n')
        self.settings.write_text(body)
        result = self.prepare()
        self.assertEqual([w['line'] for w in result['warnings']], [2, 3, 4, 5, 6])
        self.assertNotIn('private-invalid', json.dumps(result))
        self.assertIn('disabled', result['warnings'][0]['proposal'])
        self.assertEqual(self.settings.read_text(), body)
        self.assertIn('Generate PDF: `enabled`', self.task.read_text())
        self.assertIn('Generate HTML: `disabled`', self.task.read_text())
        self.invoke('settings-show', fail=True)

    def test_partial_repair_reloads_before_first_task_write(self):
        self.env.write_text('PROFILE__APP__REPO=service\nPROFILE__APP__FAN_OUT=enabled\n'
                            'PROFILE__APP__0SETTINGS=team\n')
        self.settings.write_bytes((FAN + 'off\r\n# keep\r\n' + HTML + 'bad\r\n'
                                   + 'SETTINGS__TEAM__GENERATE_PDF=enabled').encode())
        original = self.task.read_bytes()
        args = ('--profile', 'app', '--repair', '1=' + FAN + 'disabled')
        preview = self.prepare(*args, '--dry-run')
        self.assertEqual(self.task.read_bytes(), original)
        self.prepare(*args, fail=True)
        self.assertIn('off', self.settings.read_text())
        result = self.prepare(*args, '--approve', preview['approval'])
        self.assertEqual([w['line'] for w in result['warnings']], [3])
        self.assertIn(b"='disabled'\r\n# keep\r\n", self.settings.read_bytes())
        self.assertIn(HTML + 'bad', self.settings.read_text())
        self.assertFalse(self.settings.read_bytes().endswith(b'\n'))
        draft = self.task.read_text()
        self.assertIn('Fan-out: `disabled`', draft)
        self.assertIn('Generate PDF: `enabled`', draft)
        self.assertIn('service', draft)
        self.assertEqual(draft.count('- Fan-out:'), 1)
        self.prepare('--profile', 'app', fail=True)
        self.prepare('--profile', 'app', '--replace')
        self.assertEqual(draft, self.task.read_text())

    def test_review_must_match_and_repairs_must_be_valid(self):
        self.settings.write_text(FAN + 'bad\n' + HTML + 'enabled\n')
        before = self.task.read_bytes()
        args = ('--repair', '1=' + FAN + 'disabled')
        token = self.prepare(*args, '--dry-run')['approval']
        for repair in ('1=' + FAN + 'enabled', '1=' + FAN + 'bad', '2=', '1=UNMANAGED=x'):
            self.prepare('--repair', repair, '--approve', token, fail=True)
        changed = self.settings.read_text() + '# changed\n'
        self.settings.write_text(changed)
        self.prepare(*args, '--approve', token, fail=True)
        self.assertEqual(self.settings.read_text(), changed)
        self.assertEqual(before, self.task.read_bytes())

    def test_identical_and_conflicting_duplicates(self):
        self.settings.write_text(FAN + 'enabled\n' + FAN + 'disabled\n'
                                 + PDF + 'enabled\n' + PDF + 'ENABLED\n')
        preview = self.prepare('--dry-run')
        self.assertNotIn('FAN_OUT', preview['fields'])
        self.assertEqual(preview['fields']['GENERATE_PDF'], 'enabled')
        args = ('--repair', '2=', '--repair', '4=')
        token = self.prepare(*args, '--dry-run')['approval']
        self.assertFalse(self.prepare(*args, '--approve', token)['warnings'])
        self.assertEqual(self.task.read_text().count('- Generate PDF:'), 1)
        self.assertEqual(self.task.read_text().count('- Fan-out:'), 1)
        self.assertIn('# ' + FAN + 'disabled', self.settings.read_text())

    def test_host_handoff_and_explicit_override(self):
        for skill in ('config-manager', 'open-edit-close-execute'):
            guide = ' '.join((ROOT / 'skills' / skill / 'SKILL.md').read_text().split())
            for requirement in ('TASK creation or editing', 'before opening the editor',
                                'prepare-task', '.settings', 'without prompting'):
                self.assertIn(requirement, guide)
        self.settings.write_text(FAN + 'invalid\n' + HTML + 'disabled\n')
        self.env.write_text('PROFILE__BAD__REPO=invalid value\n')
        self.invoke('schema')
        self.prepare('--field', 'FAN_OUT=disabled')
        # The waiting editor sees the resolved draft. The host reads back the saved edit.
        editor = """from pathlib import Path
p = Path('TASK.md')
body = p.read_text()
assert 'Fan-out: `disabled`' in body and 'Generate HTML: `disabled`' in body
p.write_text(body.replace('Generate HTML: `disabled`', 'Generate HTML: `enabled`'))
"""
        subprocess.run([sys.executable, '-c', editor], cwd=self.root, check=True)
        self.assertIn('Generate HTML: `enabled`', self.task.read_text())

    def test_window_needs_effective_endpoints_and_lists_do_not_duplicate(self):
        self.task.write_text('## Resources\n- Rhyming endpoints: `'
                             '[{"id":"ops","kind":"slack","target":"#ops"}]`\n')
        self.settings.write_text(DEFAULT + 'RHYMING_HISTORICAL_WINDOW_DAYS=12\n'
                                 + DEFAULT + 'PUBLISH=\'["one","two"]\'\n')
        self.prepare()
        self.prepare()
        self.assertEqual(self.task.read_text().count('- Publish:'), 2)
        self.assertIn('Rhyming historical window days: `12`', self.task.read_text())
        self.task.write_text('## Resources\n')
        self.prepare()
        self.assertNotIn('historical window', self.task.read_text())

    def test_skipped_inherited_setting_does_not_block_valid_profile(self):
        self.env.write_text('PROFILE__APP__REPO=service\n'
                            'PROFILE__APP__0INHERIT=base:FAN_OUT\n'
                            'PROFILE__BASE__0SETTINGS=team\n')
        self.settings.write_text('SETTINGS__TEAM__FAN_OUT=off\n' + PDF + 'enabled\n')
        result = self.prepare('--profile', 'app')
        self.assertEqual(result['fields']['REPO'], 'service')
        self.assertIn('Generate PDF: `enabled`', self.task.read_text())
        self.assertIn('disabled', result['warnings'][0]['proposal'])
        self.assertNotIn('off', result['warnings'][0]['proposal'])
        self.assertNotIn('off', self.task.read_text())

    def test_no_writes_on_malformed_task_or_unsafe_store(self):
        original = self.task.read_bytes()
        self.settings.symlink_to(self.task)
        self.prepare(fail=True)
        self.assertEqual(original, self.task.read_bytes())
        self.settings.unlink()
        self.settings.write_text(FAN + 'bad\n')
        self.task.write_text('## Resources\n- Fan-out: `bad`\n')
        self.prepare('--repair', '1=' + FAN + 'disabled', '--dry-run', fail=True)
        self.assertEqual(self.settings.read_text(), FAN + 'bad\n')
