"""Exercise the profile store helper through its public command-line interface."""
import importlib.util
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
HELPER = ROOT / 'skills' / 'config-manager' / 'scripts' / 'profile_env.py'
TEMPLATE = ROOT / 'tests/fixtures/profile-template.md'


def load_helper():
    specification = importlib.util.spec_from_file_location('profile_env', HELPER)
    module = importlib.util.module_from_spec(specification)
    specification.loader.exec_module(module)
    return module


# Assert against the helper's own setting constants rather than repeating their spelling.
PROFILE_ENV = load_helper()
ENABLED, DISABLED = PROFILE_ENV.ENABLED, PROFILE_ENV.DISABLED
TOGGLE_ERROR = PROFILE_ENV.TOGGLE_ERROR.lstrip('; ')
TOGGLES = tuple(PROFILE_ENV.CONTROL_DEFAULTS)
RETIRED = PROFILE_ENV.HYDRATE_AND_STORE_ON_PUBLISH
PUBLISH_PAIR = HYDRATE, ARCHIVE = PROFILE_ENV.SUCCESSORS[RETIRED]
RETIRED_LABEL = 'Hydrate and store on publish'
PUBLISH_LABELS = ('Hydrate on publish', 'Doc storage archive')
ARCHIVE_LABEL = PUBLISH_LABELS[1]
WORKSPACE = 'SETTINGS__DEFAULT__'
SET_DEFAULT = ('settings-set', '--group', 'default', '--field')
RETIRED_VALUE = RETIRED + "='disabled'\n"
RETIRED_LINE = WORKSPACE + RETIRED_VALUE


class ProfileSyntaxTests(unittest.TestCase):
    def test_ascii_keys_and_numbers_preserve_export_whitespace(self):
        pm = PROFILE_ENV
        self.assertTrue(pm.ASSIGNMENT.fullmatch("export\u00a0FIELD_2='ok'"))
        for key in ('FIELD_é', 'FIELD_２'):
            self.assertIsNone(pm.KEY.fullmatch(key))
            self.assertIsNone(pm.ASSIGNMENT.fullmatch(key + "='ok'"))
        with self.assertRaises(pm.ProfileError):
            pm.check_field(pm.HISTORICAL_WINDOW, '1２')

    def test_endpoint_duplicate_keys_fail_without_echoing_input(self):
        payload = '[{"kind":"slack","id":"first","id":"second","target":"#example"}]'
        with self.assertRaises(PROFILE_ENV.ProfileError) as error:
            PROFILE_ENV.validate_rhyming_endpoints(payload)
        self.assertNotIn('second', str(error.exception))


class ProfileStoreTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name) / 'repository'
        (self.root / 'templates').mkdir(parents=True)
        self.template = self.root / 'templates' / 'TASK.md'
        self.template.write_text(TEMPLATE.read_text(encoding='utf-8'), encoding='utf-8')
        self.store = self.root / '.env'
        self.git('init')

    def test_load_store_distinguishes_missing_empty_and_populated_files(self):
        self.assertEqual(PROFILE_ENV.load_store(self.store), ([], {}, False))
        self.store.write_text('', encoding='utf-8')
        self.assertEqual(PROFILE_ENV.load_store(self.store), ([], {}, True))
        text = f"{PROFILE_ENV.PREFIX}TEST_NAME='sample'\n"
        self.store.write_text(text, encoding='utf-8')
        lines, managed, exists = PROFILE_ENV.load_store(self.store)
        self.assertTrue(exists)
        self.assertEqual((lines, managed), PROFILE_ENV.parse_store(text))
        self.assertTrue(managed)

    def git(self, *arguments):
        return subprocess.run(['git', '-C', str(self.root), *arguments],
                              capture_output=True, text=True, check=True)

    def run_helper(self, *arguments):
        return subprocess.run([sys.executable, '-B', str(HELPER),
                               '--repository-root', str(self.root), *arguments],
                              capture_output=True, text=True, check=False)

    def ok(self, *arguments):
        result = self.run_helper(*arguments)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout) if result.stdout.startswith('{') else result.stdout

    def fails(self, *arguments):
        result = self.run_helper(*arguments)
        self.assertEqual(result.returncode, 2, result.stdout)
        return result.stderr

    def ignore_and_init(self):
        self.ok('ignore')
        self.ok('init')

    def test_live_pair_preserves_inputs_and_scopes_routes(self):
        self.ignore_and_init()
        self.ok('ignore', '--settings')
        self.ok('settings-set', '--group', 'default', '--field', 'FAN_OUT=disabled')
        shared = '[{"id":"base","kind":"slack","target":"#shared"}]'
        scoped = '[{"id":"history","kind":"slack","target":"#local-history"}]'
        self.ok('set', '--profile', 'base', '--field', 'REPO=base',
                '--field', 'RHYMING_ENDPOINTS=' + shared)
        self.ok('set', '--profile', 'app', '--field', 'REPO=["app","common"]',
                '--inherit', 'base:RHYMING_ENDPOINTS')
        self.ok('set', '--profile', 'east', '--field', 'REPO=["common","infra"]',
                '--field', 'AWS_REGION=us-east-1', '--field', 'SLACK_CHANNEL=#ops',
                '--field', 'RHYMING_ENDPOINTS=[{"id":"ops","kind":"slack","target":"#ops"}]')
        pair = ('--profile', 'east', '--profile', 'app')
        self.assertIn('conflicting field RHYMING_ENDPOINTS', self.fails('show', *pair))
        route = ('set', '--profile', 'app', '--route-for', 'east', '--field',
                 'SLACK_CHANNEL=#local', '--field', 'RHYMING_ENDPOINTS=' + scoped)
        before = self.store.read_bytes()
        self.ok(*route, '--dry-run')
        self.assertEqual(before, self.store.read_bytes())
        self.ok(*route)
        settings = self.root / '.settings'
        before = self.store.read_bytes(), settings.read_bytes()
        shown = self.ok('show', *pair)
        self.assertEqual(shown['profiles'], ['east', 'app'])
        self.assertEqual(shown['field_sources']['SLACK_CHANNEL'], 'route:app')
        self.assertEqual(shown['field_sources']['FAN_OUT'], 'settings:default')
        self.assertEqual(shown['effective_fan_out'], DISABLED)
        self.assertEqual(json.loads(shown['fields']['REPO']), ['app', 'common', 'infra'])
        self.assertEqual(shown['fields']['SLACK_CHANNEL'], '#local')
        self.assertEqual(self.ok('endpoints', *pair)['endpoints'], json.loads(scoped))
        self.assertEqual(self.ok('endpoints', '--profile', 'app')['endpoints'], json.loads(shared))
        self.assertEqual(self.ok('show', '--profile', 'east')['fields']['SLACK_CHANNEL'], '#ops')
        self.assertEqual(self.ok('show', '--profile', 'app', '--profile', 'east')['fields'],
                         shown['fields'])
        self.assertNotIn('SLACK_CHANNEL', self.ok('show', '--profile', 'base',
                                                  '--profile', 'app')['fields'])
        task = self.root / 'draft.md'
        task.write_text('## Resources\n')
        load = ('load', *pair, '--task', str(task))
        self.assertEqual(self.ok(*load, '--dry-run')['fields'], shown['fields'])
        self.assertEqual(task.read_text(), '## Resources\n')
        self.assertTrue(self.ok(*load)['verified'])
        self.assertEqual(task.read_text().strip(), self.ok('render', *pair).strip())
        self.assertTrue(self.ok('lint')['clean'])
        self.assertEqual(before, (self.store.read_bytes(), settings.read_bytes()))
        self.ok('set', '--profile', 'east', '--field', 'AWS_REGION=us-east-2')
        self.assertIn('us-east-2', self.ok('render', *pair))
        self.assertIn('ambiguous', self.fails('show', *pair, '--profile', 'base'))
        self.assertIn('ambiguous', self.fails('set', '--profile', 'east', '--route-for', 'app',
                                              '--field', 'SLACK_CHANNEL=#reverse'))
        self.assertIn('route', self.fails('remove', '--profile', 'east'))
        self.ok('set', '--profile', 'app', '--route-for', 'east',
                '--field', 'SLACK_CHANNEL=', '--field', 'RHYMING_ENDPOINTS=')
        self.ok('remove', '--profile', 'east')

    def test_live_conflict_precedence_and_selection_guards(self):
        self.ignore_and_init()
        for name in ('one', 'two', 'three'):
            self.ok('set', '--profile', name, '--field', 'REPO=' + name,
                    '--field', 'GRAFANA_CONTEXT=private-' + name)
        pair = ('--profile', 'one', '--profile', 'two')
        task = self.root / 'draft.md'
        task.write_text('## Resources\n')
        load = ('load', *pair, '--task', str(task))
        before = self.store.read_bytes()
        for command in [('show', *pair), ('render', *pair), ('endpoints', *pair), load]:
            error = self.fails(*command)
            self.assertIn('conflicting field GRAFANA_CONTEXT', error)
            self.assertNotIn('private-', error)
        self.assertEqual(task.read_text(), '## Resources\n')
        self.fails('show', '--profile', 'one', '--profile', 'one')
        self.fails('show', '--profile', 'missing', '--profile', 'one')
        self.fails('set', '--profile', 'one', '--route-for', 'two', '--field', 'AWS_REGION=us-east-1')
        self.fails('set', '--profile', 'one', '--route-for', 'missing', '--field', 'SLACK_CHANNEL=#ops')
        self.fails('set', '--profile', 'one', '--route-for', 'two', '--field', 'RHYMING_ENDPOINTS=[]')
        task.write_text('## Resources\n- Grafana context: `explicit-task`\n')
        self.fails(*load)
        self.assertEqual(self.ok(*load, '--replace', '--dry-run')['fields']['GRAFANA_CONTEXT'],
                         'explicit-task')
        loaded = self.ok(*load, '--replace', '--field', 'GRAFANA_CONTEXT=explicit-command')
        self.assertEqual(loaded['fields']['GRAFANA_CONTEXT'], 'explicit-command')
        self.assertEqual(json.loads(loaded['fields']['REPO']), ['one', 'two'])
        self.assertEqual(before, self.store.read_bytes())
        self.assertFalse((self.root / '.settings').exists())

    def test_workspace_destinations_and_history_without_env(self):
        self.ok('ignore', '--settings')
        pages = ['https://example.atlassian.net/wiki/spaces/OPS/pages/123',
                 'https://example.grafana.net/a/grafana-assistant-app/pages?folder=reports']
        endpoints = [{'id': 'prior', 'kind': 'confluence', 'target': pages[0]},
                     {'id': 'search', 'kind': 'grafana-assistant-search',
                      'context': 'demo', 'target': 'prior investigations'},
                     {'id': 'docs', 'kind': 'repository', 'provider': 'github',
                      'target': 'https://github.com/example-org/example-docs'}]
        args = ('settings-set', '--group', 'default', '--field', 'PUBLISH=' + json.dumps(pages),
                '--field', 'RHYMING_ENDPOINTS=' + json.dumps(endpoints),
                '--field', 'RHYMING_HISTORICAL_WINDOW_DAYS=7')
        self.ok(*args)
        self.assertFalse(self.store.exists())
        self.assertEqual(self.ok('destinations'), {'destinations': pages, 'source': 'settings:default'})
        self.store.write_text("PROFILE__BROKEN__REPO='unfinished\n")
        settings = self.root / '.settings'
        before = self.store.read_bytes(), settings.read_bytes()
        self.assertEqual(self.ok('endpoints'), {'endpoints': endpoints, 'historical_window_days': 7})
        self.assertEqual(self.ok('destinations')['destinations'], pages)
        self.assertEqual(before, (self.store.read_bytes(), settings.read_bytes()))
        self.fails('destinations', '--profile', 'missing')
        self.fails('endpoints', '--profile', 'missing')

    def test_workspace_values_win_over_fallbacks_and_routes_until_task_override(self):
        self.ignore_and_init()
        self.ok('ignore', '--settings')
        fallback = 'https://example.atlassian.net/wiki/spaces/OLD'
        shared = 'https://example.atlassian.net/wiki/spaces/ALL'
        routed = '[{"id":"route","kind":"slack","target":"#route"}]'
        history = '[{"id":"history","kind":"slack","target":"#history"}]'
        self.ok('set', '--profile', 'east', '--field', 'REPO=infra', '--field', 'PUBLISH=' + fallback,
                '--field', 'RHYMING_HISTORICAL_WINDOW_DAYS=14')
        self.ok('set', '--profile', 'app', '--field', 'REPO=service',
                '--field', 'RHYMING_HISTORICAL_WINDOW_DAYS=14')
        self.ok('set', '--profile', 'app', '--route-for', 'east', '--field', 'RHYMING_ENDPOINTS=' + routed)
        original = self.store.read_bytes()
        self.ok('settings-set', '--group', 'default', '--field', 'PUBLISH=' + shared,
                '--field', 'RHYMING_ENDPOINTS=' + history, '--field', 'RHYMING_HISTORICAL_WINDOW_DAYS=7')
        pair = ('--profile', 'east', '--profile', 'app')
        self.assertEqual(self.ok('destinations', *pair)['destinations'], [shared])
        self.assertEqual(self.ok('endpoints', *pair)['endpoints'], json.loads(history))
        self.assertEqual(self.ok('endpoints', *pair)['historical_window_days'], 7)
        task = self.root / 'TASK.md'
        task.write_text('## Resources\n- Rhyming historical window days: `21`\n')
        loaded = self.ok('load', *pair, '--task', task)
        self.assertFalse(loaded['replaced'])
        self.assertEqual(self.ok('endpoints', '--task', task),
                         {'endpoints': json.loads(history), 'historical_window_days': 21})
        task.write_text('## Resources\n- Publish: `one`\n- Publish: `two`\n'
                        '- Rhyming endpoints: `' + routed + '`\n- Rhyming historical window days: `21`\n')
        before = task.read_bytes()
        self.assertEqual(self.ok('destinations', *pair, '--task', task)['destinations'], ['one', 'two'])
        self.assertEqual(self.ok('destinations', '--task', task)['source'], 'task')
        selection = self.ok('endpoints', *pair, '--task', task)
        self.assertEqual((selection['endpoints'], selection['historical_window_days']), (json.loads(routed), 21))
        self.assertEqual(task.read_bytes(), before)
        task.write_text('## Resources\n- Publish: `one`\n- Publish: `one`\n')
        self.fails('destinations', '--task', task)
        self.ok('settings-remove', '--group', 'default')
        self.assertEqual(self.ok('destinations', *pair)['destinations'], [fallback])
        self.assertEqual(self.ok('endpoints', *pair)['endpoints'], json.loads(routed))
        self.assertEqual(self.ok('endpoints', *pair)['historical_window_days'], 14)
        self.assertEqual(self.store.read_bytes(), original)

    def test_empty_split_store_does_not_seed_profile_windows(self):
        self.ok('setup')
        self.ok('set', '--profile', 'app', '--field', 'REPO=service')
        self.assertNotIn('__RHYMING_HISTORICAL_WINDOW_DAYS=', self.store.read_text())
        self.assertEqual(self.ok('destinations'), {'destinations': [], 'source': 'unset'})
        self.ok('settings-set', '--group', 'default', '--field', 'RHYMING_HISTORICAL_WINDOW_DAYS=30')
        self.assertEqual(self.ok('endpoints'), {'endpoints': [], 'historical_window_days': None})
        self.assertNotIn('historical window', self.ok('render', '--profile', 'app'))
        self.fails('endpoints', '--profile', 'absent')
        self.fails('destinations', '--profile', 'absent')

    def test_workspace_settings_apply_without_links_and_keep_explicit_task_precedence(self):
        self.ignore_and_init()
        self.ok('ignore', '--settings')
        routes = {name: 'https://example.atlassian.net/wiki/spaces/' + name.upper()
                  for name in ('one', 'two')}
        for name, route in routes.items():
            self.ok('set', '--profile', name, '--field', 'REPO=' + name,
                    '--field', 'FAN_OUT=enabled', '--field', 'PUBLISH=' + route)
        args = ('settings-set', '--group', 'default', '--field', 'FAN_OUT=disabled')
        self.assertEqual(self.ok(*args, '--dry-run')['affected_profiles'], ['one', 'two'])
        self.ok(*args)
        for name, route in routes.items():
            shown = self.ok('show', '--profile', name)
            self.assertEqual(shown['field_sources']['FAN_OUT'], 'settings:default')
            self.assertEqual(shown['effective_fan_out'], 'disabled')
            self.assertEqual(shown['fields']['PUBLISH'], route)
            self.assertNotIn('settings_group', shown)
        self.assertIn('workspace settings', self.fails(
            'set', '--profile', 'one', '--field', 'FAN_OUT=enabled'))
        self.ok('set', '--profile', 'three', '--field', 'REPO=three')
        self.assertNotIn('PROFILE__THREE__FAN_OUT', self.store.read_text())
        task = self.root / 'TASK.md'
        task.write_text('## Resources\n- Fan-out: `enabled`\n')
        self.assertEqual(self.ok('load', '--profile', 'one', '--task', str(task),
                                '--dry-run')['fields']['FAN_OUT'], 'enabled')
        composed = self.ok('compose', '--profile', 'one', '--profile', 'two', '--into', 'combo',
                           '--field', 'PUBLISH=' + routes['one'])
        self.assertEqual(composed['fields']['FAN_OUT'], 'disabled')
        self.assertNotIn('__FAN_OUT', '\n'.join(
            line for line in (self.root / '.settings').read_text().splitlines()
            if line.startswith('SETTINGS__SNAPSHOT_COMBO_')))
        self.ok('settings-remove', '--group', 'default')
        self.assertEqual(self.ok('show', '--profile', 'one')['effective_fan_out'], 'enabled')


    def test_shared_settings_keep_task_overrides_and_snapshot_independent(self):
        self.ignore_and_init()
        self.ok('ignore', '--settings')
        with self.template.open('a') as template:
            template.write('- Document storage: `<directory or repository>`\n')
        self.ok('settings-set', '--group', 'shared', '--field', 'FAN_OUT=disabled',
                '--field', 'DOCUMENT_STORAGE=file:///example/reports')
        for name in ('one', 'two'):
            self.ok('set', '--profile', name, '--settings', 'shared', '--field', 'REPO=' + name)
        self.assertNotIn('__FAN_OUT', self.store.read_text())
        self.assertEqual(self.ok('show', '--profile', 'one')['field_sources']['FAN_OUT'],
                         'settings:shared')
        task = self.root / 'TASK.md'
        task.write_text('## Resources\n- Fan-out: `enabled`\n')
        loaded = self.ok('load', '--profile', 'one', '--task', str(task), '--dry-run')
        self.assertEqual(loaded['fields']['FAN_OUT'], 'enabled')
        self.assertEqual(loaded['fields']['DOCUMENT_STORAGE'], 'file:///example/reports')
        snapshot = self.ok('compose', '--profile', 'one', '--profile', 'two', '--into', 'combo')
        self.assertTrue(snapshot['settings_group'].startswith('snapshot-combo-'))
        self.assertIn('linked by', self.fails('settings-remove', '--group', 'shared'))
        preview = self.ok('settings-set', '--group', 'shared', '--field', 'FAN_OUT=enabled', '--dry-run')
        self.assertEqual(preview['affected_profiles'], ['one', 'two'])
        self.assertEqual(self.ok('show', '--profile', 'one')['effective_fan_out'], 'disabled')
        self.ok('settings-set', '--group', 'shared', '--field', 'FAN_OUT=enabled')
        self.assertEqual(self.ok('show', '--profile', 'two')['effective_fan_out'], 'enabled')
        self.assertEqual(self.ok('show', '--profile', 'combo')['effective_fan_out'], 'disabled')
        self.assertEqual((self.root / '.settings').stat().st_mode & 0o777, 0o600)

    def test_migration_reuses_groups_and_preserves_inheritance_and_unmanaged_bytes(self):
        self.ignore_and_init()
        self.ok('ignore', '--settings')
        self.store.write_bytes(
            b"# untouched\r\nOTHER='value'\r\n"
            b"PROFILE__OPS__REPO='ops'\r\nPROFILE__OPS__FAN_OUT='disabled'\r\n"
            b"PROFILE__BASE__REPO='base'\r\nPROFILE__BASE__FAN_OUT='disabled'\r\n"
            b"PROFILE__APP__REPO='app'\r\nPROFILE__APP__0INHERIT='ops:FAN_OUT'\r\n"
        )
        before = self.store.read_bytes()
        expected = {name: self.ok('render', '--profile', name) for name in ('ops', 'base', 'app')}
        plan = self.ok('migrate-settings')
        self.assertEqual(len({item['group'] for item in plan['profiles']}), 1)
        self.assertEqual(self.store.read_bytes(), before)
        self.assertFalse((self.root / '.settings').exists())
        self.ok('migrate-settings', '--apply')
        migrated = self.store.read_bytes()
        self.assertIn(b"# untouched\r\nOTHER='value'\r\n", migrated)
        self.assertNotIn(b'__FAN_OUT=', migrated)
        self.assertEqual(self.ok('migrate-settings', '--apply')['profiles'], [])
        settings = (self.root / '.settings').read_bytes()
        self.store.write_bytes(before)  # Interrupt after the settings file has been written.
        self.ok('migrate-settings', '--apply')
        self.assertEqual((self.root / '.settings').read_bytes(), settings)
        self.assertEqual(self.store.read_bytes(), migrated)
        for name, resources in expected.items():
            self.assertEqual(self.ok('render', '--profile', name), resources)

    def test_settings_fail_closed_on_conflicts_missing_groups_and_custom_store(self):
        self.ignore_and_init()
        self.ok('ignore', '--settings')
        self.ok('settings-set', '--group', 'shared', '--field', 'FAN_OUT=disabled')
        self.assertIn('belongs in the profile store',
                      self.fails('settings-set', '--group', 'shared', '--field', 'AWS_REGION=us-east-1'))
        self.store.write_text("PROFILE__APP__REPO='app'\nPROFILE__APP__0SETTINGS='shared'\n"
                              "PROFILE__APP__FAN_OUT='enabled'\n")
        self.assertIn('conflicts with its settings group on FAN_OUT',
                      self.fails('show', '--profile', 'app'))
        isolated = self.root / '.env.isolated'
        isolated.write_bytes(self.store.read_bytes())
        self.assertIn('settings group is not in the store',
                      self.fails('--env', str(isolated), 'show', '--profile', 'app'))
        self.assertIn('conflicts with its settings group',
                      self.fails('--env', str(isolated), '--settings-file', '.settings',
                                 'show', '--profile', 'app'))
        self.assertIn('settings group is not in the store',
                      self.fails('set', '--profile', 'app', '--settings', 'missing'))
        before = self.store.read_bytes()
        self.assertIn('conflicts with its settings group', self.fails('migrate-settings', '--apply'))
        self.assertEqual(self.store.read_bytes(), before)


    def test_settings_do_not_depend_on_the_profile_store(self):
        self.ok('ignore', '--settings')
        self.ok('settings-set', '--group', 'default', '--field', 'FAN_OUT=disabled')
        self.assertFalse(self.store.exists())
        self.store.write_text('PROFILE__APP__REPO=not a value\n')
        self.assertIn('not a plain or quoted value', self.fails('list'))
        self.assertEqual(self.ok('settings-list')['groups'], {'default': ['FAN_OUT']})
        self.assertEqual(self.ok('settings-show')['settings']['FAN_OUT']['effective'], 'disabled')
        self.assertFalse(self.ok('settings-init')['changed'])
        self.ok('settings-update')
        self.assertIn('not a plain or quoted value', self.fails('settings-show', '--profile', 'app'))

    def test_known_settings_outside_the_template_are_reported_and_preserved(self):
        self.ignore_and_init()
        self.ok('ignore', '--settings')
        path = self.root / '.settings'
        foreign = "SETTINGS__DEFAULT__DOCUMENT_STORAGE='https://example.org/kept'\n"
        path.write_text(foreign + "SETTINGS__DEFAULT__FAN_OUT='disabled'\n")
        shown = self.ok('settings-show')
        self.assertNotIn('DOCUMENT_STORAGE', shown['settings'])
        self.assertEqual(shown['unsupported_settings'], ['DOCUMENT_STORAGE'])
        self.assertEqual(self.ok('settings-list')['groups'], {'default': ['FAN_OUT']})
        self.ok('set', '--profile', 'app', '--field', 'REPO=demo')
        self.assertNotIn('DOCUMENT_STORAGE', self.ok('show', '--profile', 'app')['fields'])
        self.assertIn('DOCUMENT_STORAGE', self.run_helper('render', '--profile', 'app').stderr)
        self.ok('settings-set', '--group', 'default', '--replace', '--field', 'FAN_OUT=enabled')
        self.assertIn(foreign, path.read_text())
        self.ok('settings-remove', '--group', 'default')
        self.assertEqual(path.read_text(), '')
        path.write_text("SETTINGS__DEFAULT__FANOUT='disabled'\n")
        self.assertIn('not allowed in the settings store: FANOUT', self.fails('settings-show'))

    def test_repository_profile_resolves_live_environment_fields(self):
        self.ignore_and_init()
        self.ok('set', '--profile', 'ops', '--field', 'REPO=environment-repo',
                '--field', 'GRAFANA_CONTEXT=metrics-lab', '--field', 'GENERATE_PDF=enabled')
        link = 'ops:GRAFANA_CONTEXT,GENERATE_PDF'
        before = self.store.read_bytes()
        arguments = ('set', '--profile', 'app', '--field', 'REPO=app-repo', '--inherit', link)
        preview = self.ok(*arguments, '--dry-run')
        self.assertNotIn('GRAFANA_CONTEXT', preview['fields'])
        self.assertNotIn('GENERATE_PDF', preview['fields'])
        self.assertEqual(self.store.read_bytes(), before)
        self.ok(*arguments)
        shown = self.ok('show', '--profile', 'app')
        self.assertEqual(shown['inherits'], link)
        self.assertEqual(shown['fields']['REPO'], 'app-repo')
        self.assertEqual(shown['effective_generate_pdf'], 'enabled')
        self.assertNotIn('lint_notice', shown)
        self.ok('set', '--profile', 'ops', '--field', 'GRAFANA_CONTEXT=metrics-new')
        self.assertIn('metrics-new', self.ok('render', '--profile', 'app'))
        task = self.root / 'TASK.md'
        task.write_text('## Resources\n- Generate PDF: `disabled`\n', encoding='utf-8')
        fields = self.ok('load', '--profile', 'app', '--task', str(task))['fields']
        self.assertEqual(fields['GRAFANA_CONTEXT'], 'metrics-new')
        self.assertEqual(fields['GENERATE_PDF'], 'disabled')
        self.assertIn('app-repo', task.read_text(encoding='utf-8'))
        self.ok('set', '--profile', 'app', '--field', 'GENERATE_PDF=disabled')
        self.assertEqual(self.ok('show', '--profile', 'app')['effective_generate_pdf'], 'disabled')
        before = self.store.read_bytes()
        self.assertIn('lacks GRAFANA_CONTEXT', self.fails('set', '--profile', 'ops',
                                                         '--field', 'GRAFANA_CONTEXT='))
        self.assertIn('not in the store', self.fails('remove', '--profile', 'ops'))
        self.assertIn('non-REPO', self.fails('set', '--profile', 'app', '--inherit', 'ops:REPO'))
        self.assertEqual(self.store.read_bytes(), before)

    def test_grafana_irm_context_roundtrip_and_task_precedence(self):
        schema = {entry['field']: entry for entry in self.ok('schema')['fields']}
        self.assertEqual(schema['GRAFANA_IRM_CONTEXT']['label'], 'Grafana IRM context')
        self.ignore_and_init()
        self.ok('set', '--profile', 'ops', '--field', 'GRAFANA_CONTEXT=metrics-lab',
                '--field', 'Grafana IRM context: incident-lab')
        self.ok('set', '--profile', 'ops', '--field', 'AWS_REGION=us-west-2')
        shown = self.ok('show', '--profile', 'ops')['fields']
        self.assertEqual(shown['GRAFANA_CONTEXT'], 'metrics-lab')
        self.assertEqual(shown['GRAFANA_IRM_CONTEXT'], 'incident-lab')
        self.assertIn('- Grafana IRM context: `incident-lab`',
                      self.ok('render', '--profile', 'ops'))
        task = self.root / 'TASK.md'
        task.write_text('## Resources\n- Grafana IRM context: `incident-task-lab`\n')
        self.ok('load', '--profile', 'ops', '--task', str(task), '--replace')
        self.assertIn('- Grafana context: `metrics-lab`', task.read_text())
        self.assertIn('- Grafana IRM context: `incident-task-lab`', task.read_text())
        self.ok('load', '--profile', 'ops', '--task', str(task), '--replace',
                '--field', 'GRAFANA_IRM_CONTEXT=incident-override-lab')
        self.assertIn('- Grafana IRM context: `incident-override-lab`', task.read_text())
        self.assertEqual(self.ok('show', '--profile', 'ops')['fields'], shown)

    def test_html_theme_schema_defaults_precedence_and_validation(self):
        schema = {entry['field']: entry for entry in self.ok('schema')['fields']}
        self.assertEqual(schema['HTML_THEME']['enum'], ['light', 'dark', 'system'])
        self.assertEqual(schema['HTML_THEME']['default'], 'light, dark')
        self.assertFalse(schema['HTML_THEME']['resource'])
        self.ignore_and_init()
        self.ok('set', '--profile', 'ops', '--field', 'REPO=service-a')
        self.assertEqual(self.ok('show', '--profile', 'ops')['effective_html_theme'], 'light, dark')
        self.ok('set', '--profile', 'ops', '--field', 'HTML theme: DARK')
        self.ok('set', '--profile', 'ops', '--field', 'GENERATE_HTML=enabled')
        self.assertEqual(self.ok('show', '--profile', 'ops')['fields']['HTML_THEME'], 'dark')
        task = self.root / 'TASK.md'
        task.write_text('## Resources\n- HTML theme: light\n')
        self.ok('load', '--profile', 'ops', '--task', str(task))
        self.assertIn('- HTML theme: `light`', task.read_text())
        self.ok('load', '--profile', 'ops', '--task', str(task), '--replace',
                '--field', 'HTML_THEME=system')
        self.assertIn('- HTML theme: `system`', task.read_text())
        before = self.store.read_bytes()
        for invalid in ('auto', 'enabled', 'blue'):
            self.assertIn('invalid HTML_THEME', self.fails('set', '--profile', 'ops',
                          '--field', 'HTML_THEME=' + invalid))
            self.assertEqual(self.store.read_bytes(), before)
        self.assertIn('no actual resource', self.fails('set', '--profile', 'only',
                      '--field', 'HTML_THEME=light'))
        task.write_text('## Resources\n- HTML theme: LIGHT\n')
        self.ok('lint', '--task', str(task), '--fix')
        self.assertIn('- HTML theme: `light`', task.read_text())
        self.ok('set', '--profile', 'ops', '--field', 'HTML_THEME=')
        self.assertEqual(self.ok('show', '--profile', 'ops')['effective_html_theme'], 'light, dark')

    def test_html_theme_list_roundtrip_precedence_lint_and_atomic_validation(self):
        self.ignore_and_init()
        self.ok('set', '--profile', 'ops', '--field', 'REPO=service-a',
                '--field', 'HTML theme: LIGHT, dark')
        shown = self.ok('show', '--profile', 'ops')
        self.assertEqual(shown['effective_html_theme'], 'light, dark')
        task = self.root / 'TASK.md'
        task.write_text('## Resources\n')
        self.ok('load', '--profile', 'ops', '--task', str(task))
        self.assertIn('- HTML theme: `light, dark`', task.read_text())
        for key in ('Markdown', 'PDF'):
            self.assertIn('- Generate ' + key + ': `disabled`', task.read_text())
        self.assertIn('- Generate HTML: `enabled`', task.read_text())
        first = task.read_bytes()
        self.ok('load', '--profile', 'ops', '--task', str(task), '--replace')
        self.assertEqual(task.read_bytes(), first)
        task.write_text('## Resources\n- HTML theme: DARK, LIGHT\n')
        self.ok('lint', '--task', str(task), '--fix')
        self.assertIn('- HTML theme: `dark, light`', task.read_text())
        self.ok('load', '--profile', 'ops', '--task', str(task))
        self.assertIn('- HTML theme: `dark, light`', task.read_text())
        self.ok('load', '--profile', 'ops', '--task', str(task), '--replace',
                '--field', 'HTML_THEME=system')
        self.assertIn('- HTML theme: `system`', task.read_text())
        before = self.store.read_bytes()
        for invalid in ('light,light', 'light,', 'light,blue', '[]',
                        '["light","LIGHT"]', '["light",2]'):
            self.assertIn('invalid HTML_THEME', self.fails(
                'set', '--profile', 'ops', '--field', 'HTML_THEME=' + invalid))
            self.assertEqual(self.store.read_bytes(), before)
        self.ok('set', '--profile', 'ops', '--field', 'HTML_THEME=["light","dark"]')
        self.assertEqual(self.ok('show', '--profile', 'ops')['effective_html_theme'],
                         'light, dark')
        for value in ('light, blue', 'dark, DARK'):
            task.write_text('## Resources\n- HTML theme: ' + value + '\n')
            before_task = task.read_bytes()
            self.fails('load', '--profile', 'ops', '--task', str(task))
            self.assertEqual(task.read_bytes(), before_task)
        self.ok('set', '--profile', 'other', '--field', 'REPO=service-b',
                '--field', 'HTML_THEME=dark')
        self.assertIn('HTML_THEME', self.fails('compose', '--profile', 'ops',
                      '--profile', 'other', '--into', 'both'))
        self.ok('compose', '--profile', 'ops', '--profile', 'other', '--into', 'both',
                '--field', 'HTML_THEME=light, dark')
        self.assertEqual(self.ok('show', '--profile', 'both')['effective_html_theme'],
                         'light, dark')

    def test_html_theme_composition_conflict_and_custom_template(self):
        self.ignore_and_init()
        self.ok('set', '--profile', 'one', '--field', 'REPO=service-a', '--field', 'HTML_THEME=light')
        self.ok('set', '--profile', 'two', '--field', 'REPO=service-b', '--field', 'HTML_THEME=dark')
        before = self.store.read_bytes()
        self.assertIn('HTML_THEME', self.fails('compose', '--profile', 'one',
                      '--profile', 'two', '--into', 'both'))
        self.assertEqual(self.store.read_bytes(), before)
        self.ok('compose', '--profile', 'one', '--profile', 'two', '--into', 'both',
                '--field', 'HTML_THEME=system')
        self.assertEqual(self.ok('show', '--profile', 'both')['effective_html_theme'], 'system')
        self.template.write_text('## Resources\n- Repo: `<repository>`\n')
        fields = {entry['field'] for entry in self.ok('schema')['fields']}
        self.assertNotIn('HTML_THEME', fields)
        self.assertIsNone(self.ok('show', '--profile', 'one')['effective_html_theme'])

    def test_each_report_format_can_be_enabled_exclusively(self):
        self.ignore_and_init()
        formats = ('GENERATE_MARKDOWN', 'GENERATE_PDF', 'GENERATE_HTML')
        labels = ('Markdown', 'PDF', 'HTML')
        for selected in formats:
            with self.subTest(selected=selected):
                name = selected.lower().replace('_', '-')
                fields = ['REPO=service-a'] + [key + '=' + (ENABLED if key == selected else DISABLED)
                                               for key in formats]
                arguments = [part for field in fields for part in ('--field', field)]
                self.ok('set', '--profile', name, *arguments)
                shown = self.ok('show', '--profile', name)
                task = self.root / ('TASK-' + name + '.md')
                task.write_text('## Resources\n')
                self.ok('load', '--profile', name, '--task', str(task))
                for key, label in zip(formats, labels):
                    expected = ENABLED if key == selected else DISABLED
                    self.assertEqual(shown['effective_' + key.lower()], expected)
                    self.assertIn('- Generate ' + label + ': `' + expected + '`', task.read_text())
                before = task.read_bytes()
                self.ok('load', '--profile', name, '--task', str(task), '--replace')
                self.assertEqual(task.read_bytes(), before)

    def test_generate_html_default_override_validation_and_no_resource(self):
        schema = {field['field']: field for field in self.ok('schema')['fields']}
        self.assertEqual(schema['GENERATE_HTML']['default'], ENABLED)
        self.assertFalse(schema['GENERATE_HTML']['resource'])
        self.ignore_and_init()
        self.store.write_text("PROFILE__OPS__REPO='service-a'\n")
        before = self.store.read_bytes()
        self.assertEqual(self.ok('show', '--profile', 'ops')['effective_generate_html'], ENABLED)
        self.assertEqual(self.store.read_bytes(), before)
        self.ok('set', '--profile', 'ops', '--field', 'Generate HTML: ENABLED')
        self.ok('set', '--profile', 'ops', '--field', 'SLACK_CHANNEL=#ops')
        self.assertEqual(self.ok('show', '--profile', 'ops')['fields']['GENERATE_HTML'], ENABLED)
        task = self.root / 'TASK.md'
        task.write_text('## Resources\n- Generate HTML: disabled\n')
        self.ok('load', '--profile', 'ops', '--task', str(task))
        self.assertIn('- Generate HTML: `disabled`', task.read_text())
        self.ok('load', '--profile', 'ops', '--task', str(task), '--replace',
                '--field', 'GENERATE_HTML=enabled')
        self.assertIn('- Generate HTML: `enabled`', task.read_text())
        first = task.read_bytes()
        self.ok('load', '--profile', 'ops', '--task', str(task), '--replace')
        self.assertEqual(task.read_bytes(), first)
        for bad in ('off', 'T', 'false'):
            self.assertIn(TOGGLE_ERROR, self.fails('set', '--profile', 'ops',
                          '--field', 'GENERATE_HTML=' + bad))
        self.ok('set', '--profile', 'ops', '--field', 'GENERATE_HTML=')
        self.assertEqual(self.ok('show', '--profile', 'ops')['effective_generate_html'], ENABLED)
        self.assertIn('no actual resource', self.fails('set', '--profile', 'only',
                      '--field', 'GENERATE_HTML=enabled'))

    def test_grafana_assistant_schema_and_profile_roundtrip(self):
        fields = {entry['field']: entry for entry in self.ok('schema')['fields']}
        self.assertEqual(fields['GRAFANA_ASSISTANT']['enum'], [ENABLED, DISABLED])
        self.assertEqual(fields['GRAFANA_ASSISTANT']['default'], ENABLED)
        self.assertFalse(fields['GRAFANA_ASSISTANT']['resource'])
        self.ignore_and_init()
        self.ok('set', '--profile', 'ops', '--field', 'GRAFANA_CONTEXT=ops')
        self.assertEqual(self.ok('show', '--profile', 'ops')['fields']['GRAFANA_ASSISTANT'],
                         ENABLED)
        self.ok('set', '--profile', 'ops', '--field', 'GRAFANA_ASSISTANT=disabled')
        self.assertIn('- Grafana Assistant: `disabled`', self.ok('render', '--profile', 'ops'))
        self.ok('set', '--profile', 'ops', '--field', 'REPO=service-a')
        self.assertEqual(self.ok('show', '--profile', 'ops')['fields']['GRAFANA_ASSISTANT'],
                         DISABLED)
        self.ok('set', '--profile', 'ops', '--field', 'GRAFANA_ASSISTANT=')
        self.assertNotIn('GRAFANA_ASSISTANT', self.ok('show', '--profile', 'ops')['fields'])
        self.assertEqual(self.ok('show', '--profile', 'ops')['effective_grafana_assistant'],
                         ENABLED)

    def test_grafana_assistant_legacy_default_validation_and_no_resource(self):
        self.ignore_and_init()
        self.store.write_text("UNMANAGED='keep'\nPROFILE__OPS__GRAFANA_CONTEXT='ops'\n")
        before = self.store.read_bytes()
        self.assertEqual(self.ok('show', '--profile', 'ops')['effective_grafana_assistant'],
                         ENABLED)
        self.assertIn('- Grafana Assistant: `enabled`', self.ok('render', '--profile', 'ops'))
        self.assertEqual(self.store.read_bytes(), before)
        for bad in ('false', 'False', 'off', 'no', 'disable'):
            self.assertIn(TOGGLE_ERROR, self.fails('set', '--profile', 'ops',
                          '--field', 'GRAFANA_ASSISTANT=' + bad))
            self.assertEqual(self.store.read_bytes(), before)
        self.assertIn('no actual resource', self.fails('set', '--profile', 'only',
                      '--field', 'GRAFANA_ASSISTANT=disabled'))
        self.assertEqual(self.store.read_bytes(), before)
        self.store.write_text("PROFILE__OPS__GRAFANA_CONTEXT='ops'\n"
                              "PROFILE__OPS__GRAFANA_ASSISTANT='off'\n")
        task = self.root / 'TASK.md'; task.write_text('## Resources\n')
        for command in ('show', 'render', 'endpoints', 'load'):
            extra = ('--task', str(task)) if command == 'load' else ()
            self.assertIn(TOGGLE_ERROR,
                          self.fails(command, '--profile', 'ops', *extra))
        self.assertEqual(task.read_text(), '## Resources\n')

    def test_grafana_assistant_task_and_command_precedence_are_idempotent(self):
        self.ignore_and_init()
        self.ok('set', '--profile', 'ops', '--field', 'GRAFANA_CONTEXT=ops')
        task = self.root / 'TASK.md'
        task.write_text('## Resources\n- Grafana Assistant: disabled\n- Fan-out: disabled\n')
        self.ok('load', '--profile', 'ops', '--task', str(task))
        self.assertIn('- Grafana Assistant: `disabled`', task.read_text())
        self.assertIn('- Fan-out: `disabled`', task.read_text())
        first = task.read_bytes()
        self.ok('load', '--profile', 'ops', '--task', str(task), '--replace')
        self.assertEqual(task.read_bytes(), first)
        self.ok('load', '--profile', 'ops', '--task', str(task), '--replace',
                '--field', 'GRAFANA_ASSISTANT=enabled')
        self.assertIn('- Grafana Assistant: `enabled`', task.read_text())
        self.assertEqual(self.ok('show', '--profile', 'ops')['fields']['GRAFANA_ASSISTANT'],
                         ENABLED)
        for setting in ('- Grafana Assistant: `off`',
                        '- Grafana Assistant: disabled\n- Grafana Assistant: `enabled`'):
            task.write_text('## Resources\n' + setting + '\n')
            before = task.read_bytes()
            self.fails('load', '--profile', 'ops', '--task', str(task), '--replace')
            self.assertEqual(task.read_bytes(), before)

    def test_grafana_assistant_composition_conflicts_and_override(self):
        self.ignore_and_init()
        self.ok('set', '--profile', 'one', '--field', 'REPO=service-a',
                '--field', 'GRAFANA_ASSISTANT=disabled')
        self.ok('set', '--profile', 'two', '--field', 'REPO=service-b')
        before = self.store.read_bytes()
        self.assertIn('conflicting field GRAFANA_ASSISTANT',
                      self.fails('compose', '--profile', 'one', '--profile', 'two', '--into', 'out'))
        self.assertEqual(self.store.read_bytes(), before)
        self.ok('compose', '--profile', 'one', '--profile', 'two', '--into', 'out',
                '--field', 'GRAFANA_ASSISTANT=disabled')
        self.assertEqual(self.ok('show', '--profile', 'out')['fields']['GRAFANA_ASSISTANT'],
                         DISABLED)
        self.assertTrue(self.store.read_bytes().startswith(before))

    def test_generate_pdf_roundtrip_default_and_task_override(self):
        self.ignore_and_init()
        added = self.ok('set', '--profile', 'example', '--field', 'REPO=example-service')
        self.assertEqual(added['fields']['GENERATE_PDF'], DISABLED)
        self.ok('set', '--profile', 'example', '--field', 'GENERATE_PDF=disabled')
        self.assertIn('- Generate PDF: `disabled`', self.ok('render', '--profile', 'example'))
        task = self.root / 'TASK.md'
        task.write_text('# Task Title: demo\n\n## Resources\n\n- Generate PDF: `enabled`\n')
        self.ok('load', '--profile', 'example', '--task', str(task))
        self.assertIn('- Generate PDF: `enabled`', task.read_text())
        first = task.read_bytes()
        self.ok('load', '--profile', 'example', '--task', str(task), '--replace')
        self.assertEqual(task.read_bytes(), first)
        self.assertEqual(self.ok('show', '--profile', 'example')['fields']['GENERATE_PDF'], DISABLED)

    def test_generate_pdf_legacy_invalid_and_configuration_only(self):
        self.ignore_and_init()
        self.store.write_text('UNMANAGED="keep"\nPROFILE__example__REPO="example-service"\n')
        before = self.store.read_bytes()
        shown = self.ok('show', '--profile', 'example')
        self.assertEqual(shown['effective_generate_pdf'], DISABLED)
        self.assertIn('- Generate PDF: `disabled`', self.ok('render', '--profile', 'example'))
        self.assertEqual(self.store.read_bytes(), before)
        for bad in ('true', 'False', '0', 'on', 'yes', 'enable'):
            self.assertIn(TOGGLE_ERROR, self.fails('set', '--profile', 'example',
                                                       '--field', 'GENERATE_PDF=' + bad))
            self.assertEqual(self.store.read_bytes(), before)
        self.assertIn('no actual resource', self.fails('set', '--profile', 'only',
                                                      '--field', 'GENERATE_PDF=disabled'))
        task = self.root / 'TASK.md'
        task.write_text('# Task Title: demo\n\n## Resources\n\n- Generate PDF: `false`\n')
        original = task.read_bytes()
        self.assertIn(TOGGLE_ERROR, self.fails('load', '--profile', 'example',
                                                  '--task', str(task), '--replace'))
        self.assertEqual(task.read_bytes(), original)
        task.write_text('# Task Title: demo\n\n## Resources\n\n- Generate PDF: `enabled`\n- Generate PDF: `disabled`\n')
        self.assertIn('duplicate Generate PDF', self.fails('load', '--profile', 'example',
                                                        '--task', str(task), '--replace'))

    def test_shipped_guides_match_defaults_and_are_inert(self):
        pm = PROFILE_ENV
        self.assertEqual(set(pm.SETTING_HELP), pm.SETTINGS_FIELDS)
        for settings, filename, fields in (
                (True, '.settings.example', pm.SETTINGS_FIELDS),
                (False, '.env.example', pm.RESOURCE_EXAMPLES)):
            body = (HELPER.parents[1] / 'templates' / filename).read_text()
            self.assertEqual(body, pm.example_block(settings, fields)[0])
            self.assertTrue(all(not line or line.startswith('#') for line in body.splitlines()))
            if settings:
                self.assertIn("DOCUMENT_STORAGE='https://github.com/example-org/investigation-docs'", body)
                for key, value in pm.SETTING_DEFAULTS.items():
                    self.assertIn("SETTINGS__DEFAULT__" + key + "='" + value + "'", body)
                for field in ('PUBLISH', 'RHYMING_ENDPOINTS'):
                    prefix = '# SETTINGS__DEFAULT__' + field + "='"
                    value = next(line for line in body.splitlines() if line.startswith(prefix))
                    self.assertEqual(pm.check_field(field, value[len(prefix):-1]), value[len(prefix):-1])
            else:
                for field in ('PUBLISH', 'RHYMING_ENDPOINTS', pm.HISTORICAL_WINDOW):
                    self.assertNotIn('__' + field + '=', body)

    def test_settings_guide_host_defaults_and_effective_profile(self):
        self.assertNotIn('DOCUMENT_STORAGE', self.ok('settings-show')['settings'])
        with self.template.open('a') as template:
            template.write('- Document storage: `<repository or directory>`\n')
        self.ok('ignore', '--settings')
        self.ok('settings-init')
        path = self.root / '.settings'
        self.assertIn('DOCUMENT_STORAGE=', path.read_text())
        self.assertEqual(self.ok('settings-list')['groups'], {})
        shown = self.ok('settings-show')['settings']
        self.assertIsNone(shown['DOCUMENT_STORAGE']['effective'])
        self.assertEqual(shown['FAN_OUT']['effective'], 'enabled')
        self.ok('settings-set', '--group', 'team', '--field', 'FAN_OUT=disabled')
        self.ok('set', '--profile', 'app', '--settings', 'team', '--field', 'REPO=demo')
        shown = self.ok('settings-show', '--profile', 'app')['settings']
        self.assertEqual(shown['FAN_OUT']['source'], 'settings:team')
        self.assertEqual(shown['FAN_OUT']['effective'], 'disabled')
        self.assertNotIn('REPO', shown)
        self.ok('settings-set', '--group', 'default', '--field', 'FAN_OUT=enabled')
        shown = self.ok('settings-show', '--profile', 'app')['settings']
        self.assertEqual(shown['FAN_OUT']['source'], 'settings:default')
        self.assertEqual(shown['FAN_OUT']['effective'], 'enabled')

    def test_guides_preserve_local_bytes_and_repeat_safely(self):
        for init, update, name, key in (
                (('settings-init',), 'settings-update', '.settings', 'SETTINGS__DEFAULT__FAN_OUT'),
                (('init', '--examples'), 'update-env', '.env', 'PROFILE__EXAMPLE__REPO')):
            path = self.root / name
            if name == '.settings':
                self.assertIn('not ignored', self.fails(*init))
                self.ok('ignore', '--settings')
            self.assertIn('initialize', self.fails(update))
            self.ok(*init, '--dry-run')
            self.assertFalse(path.exists())
            self.ok(*init)
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            self.assertIn('# ' + key, path.read_text())
            self.assertFalse(self.ok(update)['changed'])
            original = ("# local\r\nUNMANAGED=keep\r\n" + key + "='disabled'").encode()
            path.write_bytes(original)
            self.assertFalse(self.ok(*init)['changed'])
            self.assertTrue(self.ok(update, '--dry-run')['added_examples'])
            self.assertEqual(path.read_bytes(), original)
            self.ok(update)
            result = path.read_bytes()
            self.assertTrue(result.startswith(original + b'\r\n# '))
            self.assertEqual(result.count(key.encode()), 1)
            self.assertNotIn(b'\n', result.replace(b'\r\n', b''))
            self.assertFalse(self.ok(update)['changed'])
            self.assertEqual(path.read_bytes(), result)

    def test_setup_finds_and_closes_missing_downstream_stores(self):
        settings, gitignore = self.root / '.settings', self.root / '.gitignore'
        gitignore.write_text('build/')
        gap = self.ok('setup', '--dry-run')
        self.assertEqual((gap['ready'], gap['missing'], gap['unignored'], gap['created']),
                         (False, ['.env', '.settings'], ['.env', '.settings'], []))
        self.assertFalse(self.store.exists() or settings.exists())
        self.assertEqual(gitignore.read_text(), 'build/')
        for command in (('show', '--profile', 'app'), ('load', '--profile', 'app', '--task', 'x.md')):
            self.assertIn('profile store does not exist: .env; run setup', self.fails(*command))
        closed = self.ok('setup')
        self.assertEqual((closed['ready'], closed['created'], closed['profile_count']),
                         (True, ['.env', '.settings'], 0))
        self.assertTrue(gitignore.read_text().startswith('build/\n'))
        for path in (self.store, settings):
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            self.assertTrue(all(not line or line.startswith('#')
                                for line in path.read_text().splitlines()))
        self.assertNotIn('.env', self.git('status', '--short').stdout)
        before = [path.read_bytes() for path in (self.store, settings, gitignore)]
        self.assertTrue(self.ok('setup', '--dry-run')['ready'])
        self.assertEqual(self.ok('setup')['created'], [])
        self.assertEqual(before, [path.read_bytes() for path in (self.store, settings, gitignore)])

    def test_setup_closes_a_partial_gap_and_preserves_existing_stores(self):
        settings = self.root / '.settings'
        original = b"# mine\r\nSETTINGS__DEFAULT__FAN_OUT='disabled'"
        settings.write_bytes(original)
        gap = self.ok('setup', '--dry-run')
        self.assertEqual((gap['missing'], gap['unignored']), (['.env'], ['.env', '.settings']))
        self.assertEqual(self.ok('setup')['created'], ['.env'])
        self.assertEqual(settings.read_bytes(), original)
        settings.unlink()
        self.store.write_text('UNMANAGED=keep\n')
        self.assertEqual(self.ok('setup')['created'], ['.settings'])
        self.assertEqual(self.store.read_text(), 'UNMANAGED=keep\n')

    def test_setup_refuses_before_any_write(self):
        settings, gitignore = self.root / '.settings', self.root / '.gitignore'
        self.assertIn('default', self.fails('--env', 'other.env', 'setup'))
        settings.write_text('# tracked\n')
        self.git('add', '-f', '.settings')
        for flags in ((), ('--dry-run',)):
            self.assertIn('tracked by Git', self.fails('setup', *flags))
        self.git('rm', '-q', '-f', '.settings')
        self.template.unlink()
        self.assertIn('TASK template does not exist', self.fails('setup'))
        self.assertFalse(self.store.exists() or settings.exists() or gitignore.exists())

    def test_guide_commands_run_as_written(self):
        """Every command shown in a new file works against the host's own template."""
        for bullets in (None, '- ALERT: `<name>`\n- Generate PDF: `<enabled or disabled>`\n'):
            if bullets:
                self.template.write_text('## Resources\n\n' + bullets)
                self.store.unlink()
                (self.root / '.settings').unlink()
            self.ok('setup')
            task = self.root / 'docs/tasks/TASK.md'
            task.parent.mkdir(parents=True, exist_ok=True)
            task.write_text('## Resources\n')
            ran = set()
            for name in ('.settings', '.env'):
                for line in (self.root / name).read_text().splitlines():
                    if PROFILE_ENV.HELPER_COMMAND in line:
                        command = shlex.split(line.lstrip('# '))
                        self.assertEqual(command[2], str(HELPER.relative_to(ROOT)))
                        self.ok(*command[5:])
                        ran.add(command[5])
            self.assertEqual(ran, {'settings-show', 'settings-set', 'settings-update', 'settings-remove',
                                   'schema', 'set', 'list', 'show', 'load', 'update-env', 'remove'})

    def test_publish_handoff_defaults_and_overrides(self):
        with self.template.open('a') as template:
            template.write('- Hydrate and store on publish: `<enabled or disabled>`\n')
        key = 'HYDRATE_AND_STORE_ON_PUBLISH'
        self.ok('ignore', '--settings')
        self.ok('settings-set', '--group', 'shared', '--field', 'FAN_OUT=enabled')
        self.ok('set', '--profile', 'one', '--settings', 'shared', '--field', 'REPO=one')
        task = self.root / 'TASK.md'
        task.write_text('## Resources\n')

        def resolved():
            result = self.ok('load', '--profile', 'one', '--task', str(task), '--dry-run')
            return next(line.split('`')[1] for line in result['resources']
                        if line.startswith('- Hydrate and store on publish:'))

        self.assertEqual(self.ok('show', '--profile', 'one')['effective_hydrate_and_store_on_publish'],
                         'enabled')
        self.assertEqual(resolved(), 'enabled')
        self.ok('settings-set', '--group', 'shared', '--field', key + '=disabled')
        self.assertEqual(resolved(), 'disabled')
        self.assertNotIn(key, self.store.read_text())
        self.ok('settings-set', '--group', 'default', '--field', key + '=enabled')
        self.assertEqual(resolved(), 'enabled')
        task.write_text('## Resources\n- Hydrate and store on publish: `disabled`\n')
        self.assertEqual(resolved(), 'disabled')

    def offer(self, *labels):
        self.template.write_text(TEMPLATE.read_text(encoding='utf-8') + ''.join(
            '- ' + label + ': `<enabled or disabled>`\n' for label in labels), encoding='utf-8')

    def publish_settings(self):
        shown = self.ok('settings-show')['settings']
        return {key: shown[key]['effective'] for key in PUBLISH_PAIR if key in shown}

    def test_publish_steps_default_on_and_change_independently(self):
        self.offer(*PUBLISH_LABELS)
        self.ok('ignore', '--settings')
        self.assertEqual(self.publish_settings(), dict.fromkeys(PUBLISH_PAIR, ENABLED))
        self.ok(*SET_DEFAULT, f'{ARCHIVE}={DISABLED}')
        self.assertEqual(self.publish_settings(),
                         {HYDRATE: ENABLED, ARCHIVE: DISABLED})
        self.assertIn(TOGGLE_ERROR, self.fails(*SET_DEFAULT, ARCHIVE + '=no'))

    def test_retired_publish_setting_in_settings_sets_both_replacements(self):
        self.ok('ignore', '--settings')
        settings = self.root / '.settings'
        settings.write_text('# keep\n' + RETIRED_LINE + 'PLAIN=1\n')
        self.offer(*PUBLISH_LABELS)
        self.assertEqual(self.publish_settings(), dict.fromkeys(PUBLISH_PAIR, DISABLED))
        self.assertEqual(set(self.ok('settings-show')), {'settings'})
        # A write replaces the retired line without losing its value for the other step.
        self.ok(*SET_DEFAULT, f'{ARCHIVE}={ENABLED}')
        self.assertEqual(self.publish_settings(),
                         {HYDRATE: DISABLED, ARCHIVE: ENABLED})
        body = settings.read_text()
        self.assertNotIn(RETIRED, body)
        self.assertIn('# keep\n', body)
        self.assertIn('PLAIN=1\n', body)
        # An explicit replacement wins, and a host may offer only one step.
        settings.write_text(RETIRED_LINE + WORKSPACE + ARCHIVE + "='enabled'\n")
        self.offer(ARCHIVE_LABEL)
        self.assertEqual(self.publish_settings(), {ARCHIVE: ENABLED})
        settings.write_text(RETIRED_LINE.replace(DISABLED, 'no'))
        self.assertIn(TOGGLE_ERROR, self.fails('settings-show'))
        # Without either replacement the retired line is still reported, never applied.
        settings.write_text(RETIRED_LINE)
        self.offer()
        self.assertIn([RETIRED], self.ok('settings-show').values())

    def test_retired_publish_setting_in_a_task_or_profile_sets_both_replacements(self):
        self.offer(*PUBLISH_LABELS)
        self.ignore_and_init()
        self.ok('ignore', '--settings')
        self.store.write_text("PROFILE__one__REPO='one'\nPROFILE__one__" + RETIRED_VALUE)
        shown = self.ok('show', '--profile', 'one')
        self.assertEqual((shown['effective_hydrate_on_publish'], shown['effective_doc_storage_archive']),
                         (DISABLED, DISABLED))
        self.assertEqual(shown['unknown_fields'], [])
        finding = next(item for item in json.loads(self.run_helper('lint').stdout)['findings']
                       if 'retired-setting' in item.values())
        self.assertEqual((finding['replacements'], finding['fixable']), (list(PUBLISH_PAIR), False))
        self.ok('migrate-settings', '--apply')
        self.assertNotIn(RETIRED, self.store.read_text())
        self.assertEqual(self.ok('show', '--profile', 'one')['effective_doc_storage_archive'], DISABLED)
        task = self.root / 'TASK.md'
        task.write_text('## Resources\n- ' + RETIRED_LABEL + ': `disabled`\n'
                        '- ' + ARCHIVE_LABEL + ': `enabled`\n')
        self.store.write_text("PROFILE__one__REPO='one'\n")
        fields = self.ok('load', '--profile', 'one', '--task', str(task))['fields']
        self.assertEqual((fields[HYDRATE], fields[ARCHIVE]),
                         (DISABLED, ENABLED))
        fields = self.ok('load', '--profile', 'one', '--task', str(task), '--replace')['fields']
        self.assertEqual((fields[HYDRATE], fields[ARCHIVE]),
                         (DISABLED, ENABLED))

    def test_prepare_task_reads_a_retired_publish_setting(self):
        self.offer(*PUBLISH_LABELS)
        self.ok('ignore', '--settings')
        (self.root / '.settings').write_text(RETIRED_LINE)
        task = self.root / 'TASK.md'
        task.write_text('## Resources\n')
        result = self.ok('prepare-task', '--task', str(task))
        self.assertEqual(result['warnings'], [])
        for label in PUBLISH_LABELS:
            self.assertIn('- ' + label + ': `disabled`', task.read_text())

    def test_template_cannot_mix_retired_and_replacement_settings(self):
        self.offer(RETIRED_LABEL, ARCHIVE_LABEL)
        self.assertIn('remove ' + RETIRED, self.fails('schema'))

    def test_toggle_settings_share_one_enabled_disabled_contract(self):
        for labels in ((RETIRED_LABEL,), PUBLISH_LABELS):
            with self.subTest(labels=labels):
                self.offer(*labels)
                self.check_toggle_contract({PROFILE_ENV.normalize_label(label) for label in labels})

    def check_toggle_contract(self, publish_toggles):
        if not self.store.exists():
            self.ignore_and_init()
        schema = {field['field']: field for field in self.ok('schema')['fields']}
        for toggle in set(TOGGLES) - {RETIRED, *PUBLISH_PAIR} | publish_toggles:
            self.assertEqual(schema[toggle]['type'], 'enum')
            self.assertEqual(schema[toggle]['enum'], list(PROFILE_ENV.TOGGLE_VALUES))
            self.assertEqual(schema[toggle]['default'], PROFILE_ENV.CONTROL_DEFAULTS[toggle])
            self.assertFalse(schema[toggle]['resource'])
            self.ok('set', '--profile', 'example', '--field', 'REPO=example-service',
                    '--field', toggle + '=disabled')
            self.assertIn(TOGGLE_ERROR,
                          self.fails('set', '--profile', 'example', '--field', toggle + '=off'))
        self.assertEqual(schema['GENERATE_PDF']['legacy_values'], {'T': ENABLED, 'F': DISABLED})
        task = self.root / 'TASK.md'
        task.write_text('## Resources\n\n- Generate PDF: enabled\n- Grafana Assistant: enabled\n')
        self.ok('load', '--profile', 'example', '--task', str(task))
        self.assertIn('- Generate PDF: `enabled`', task.read_text())
        self.assertIn('- Grafana Assistant: `enabled`', task.read_text())

    def test_fan_out_profile_setting_default_task_override_and_unknown_controls(self):
        self.ignore_and_init()
        added = self.ok('set', '--profile', 'example', '--field', 'REPO=example-service')
        self.assertEqual(added['fields']['FAN_OUT'], ENABLED)
        self.assertEqual(self.ok('show', '--profile', 'example')['effective_fan_out'], ENABLED)
        self.ok('set', '--profile', 'example', '--field', 'FAN_OUT=disabled')
        self.assertIn('- Fan-out: `disabled`', self.ok('render', '--profile', 'example'))
        # The saved task wins over the profile; controls outside the template are preserved.
        task = self.root / 'TASK.md'
        task.write_text('## Resources\n\n- Fan-out: enabled\n- Owner: platform\n')
        self.ok('load', '--profile', 'example', '--task', str(task))
        self.assertIn('- Fan-out: `enabled`', task.read_text())
        self.assertIn('- Owner: platform', task.read_text())
        self.assertIn('no actual resource', self.fails('set', '--profile', 'only',
                                                      '--field', 'FAN_OUT=disabled'))
        # A profile stored before the setting existed resolves the default without a rewrite.
        self.store.write_text("PROFILE__OLD__REPO='example-service'\n")
        before = self.store.read_bytes()
        self.assertEqual(self.ok('show', '--profile', 'old')['effective_fan_out'], ENABLED)
        self.assertIn('- Fan-out: `enabled`', self.ok('render', '--profile', 'old'))
        self.assertEqual(self.store.read_bytes(), before)

    def test_setting_names_and_values_accept_flexible_spelling(self):
        self.ignore_and_init()
        self.ok('set', '--profile', 'example', '--field', 'REPO=example-service')
        # Names ignore case, spaces, hyphens and underscores; "=" and ":" both delimit.
        for assignment, stored in (('fan out=disabled', DISABLED), ('fan_out=ENABLED', ENABLED),
                                   ('FAN OUT: DISABLED', DISABLED), ('Fan-out:enabled', ENABLED),
                                   ('fanout: Disabled', DISABLED), (' fan out : enabled ', ENABLED)):
            result = self.ok('set', '--profile', 'example', '--field', assignment)
            self.assertEqual(result['fields']['FAN_OUT'], stored, assignment)
        self.assertIn("PROFILE__EXAMPLE__FAN_OUT='enabled'", self.store.read_text())
        # Template labels work as names, for resources as well as settings.
        result = self.ok('set', '--profile', 'example', '--field', 'generate pdf: Disabled',
                         '--field', 'grafana assistant: DISABLED',
                         '--field', 'slack channel: #example-support',
                         '--field', 'publish: https://example.atlassian.net/wiki/spaces/OPS')
        self.assertEqual(result['fields']['GENERATE_PDF'], DISABLED)
        self.assertEqual(result['fields']['GRAFANA_ASSISTANT'], DISABLED)
        self.assertEqual(result['fields']['SLACK_CHANNEL'], '#example-support')
        self.assertEqual(result['fields']['PUBLISH'], 'https://example.atlassian.net/wiki/spaces/OPS')
        # Legacy spellings translate to the same constants in any case.
        for spelling, stored in (('T', ENABLED), ('f', DISABLED), (' t ', ENABLED)):
            result = self.ok('set', '--profile', 'example', '--field', 'generate pdf:' + spelling)
            self.assertEqual(result['fields']['GENERATE_PDF'], stored)
        # "=" first keeps a value containing ":" intact; an empty colon value clears.
        self.ok('set', '--profile', 'example', '--field', 'REPO=ssh://git@example.com/org/repo.git')
        self.ok('set', '--profile', 'example', '--field', 'slack channel:')
        shown = self.ok('show', '--profile', 'example')['fields']
        self.assertEqual(shown['REPO'], 'ssh://git@example.com/org/repo.git')
        self.assertNotIn('SLACK_CHANNEL', shown)
        before = self.store.read_bytes()
        for bad in ('fan out', 'fan out disabled', 'fanned out: disabled', ': disabled',
                    'fan out: off'):
            self.fails('set', '--profile', 'example', '--field', bad)
            self.assertEqual(self.store.read_bytes(), before)
        # Load overrides and task bullets follow the same rules.
        task = self.root / 'TASK.md'
        task.write_text('## Resources\n\n- fan out: DISABLED\n- GENERATE_PDF: `Enabled`\n')
        self.ok('load', '--profile', 'example', '--task', str(task),
                '--field', 'grafana assistant: ENABLED')
        text = task.read_text()
        self.assertIn('- Fan-out: `disabled`', text)
        self.assertIn('- Generate PDF: `enabled`', text)
        self.assertIn('- Grafana Assistant: `enabled`', text)
        self.assertEqual(text.count('- Fan-out:'), 1)
        self.assertNotIn('fan out', text)

    def lint(self, *arguments):
        result = self.run_helper('lint', *arguments)
        self.assertIn(result.returncode, (0, 1), result.stderr)
        report = json.loads(result.stdout)
        return result.returncode, report, [(item['rule'], item['location'], item['fixable'])
                                           for item in report['findings']]

    def test_lint_reports_and_fixes_hand_edited_store_settings(self):
        self.ignore_and_init()
        self.ok('set', '--profile', 'team', '--field', 'REPO=example-service',
                '--field', 'FAN_OUT=' + DISABLED)
        self.assertEqual(self.lint(), (0, self.lint()[1], []))
        with self.store.open('a') as stream:
            stream.write('OTHER="keep me"\n'
                         'PROFILE__team__generate_pdf="T"\n'               # duplicate, differs
                         "PROFILE__TEAM__Fan_Out='DISABLED'\n"             # duplicate, agrees
                         'PROFILE__team__slack_channel="#example-support"\n'
                         'export PROFILE__TEAM__AWS_REGION=us-east-1\n'
                         "PROFILE__TEAM__NOT_A_FIELD='x'\n"
                         "PROFILE__TEAM__GRAFANA_CONTEXT='<enter gcx profile>'\n")
        before = self.store.read_bytes()
        status, report, rules = self.lint()
        self.assertEqual(status, 1)
        self.assertEqual(sorted(rules), sorted([
            ('conflicting-duplicate', 'store', False), ('duplicate', 'store', True),
            ('key-spelling', 'store', True), ('formatting', 'store', True),
            ('unknown-field', 'store', False), ('invalid-value', 'store', False)]))
        self.assertFalse(report['clean'])
        self.assertEqual((report['fixable'], report['unfixable'], report['fixed']), (3, 3, 0))
        # Findings name fields and lines, never stored values.
        self.assertNotIn('example-support', json.dumps(report))
        self.assertNotIn('keep me', json.dumps(report))
        # Reporting and --dry-run never write.
        self.assertEqual(self.store.read_bytes(), before)
        self.lint('--fix', '--dry-run')
        self.assertEqual(self.store.read_bytes(), before)
        status, report, _ = self.lint('--fix')
        self.assertEqual((status, report['fixed'], report['clean']), (1, 3, False))
        text = self.store.read_text()
        self.assertIn("PROFILE__TEAM__SLACK_CHANNEL='#example-support'\n", text)
        self.assertIn("PROFILE__TEAM__AWS_REGION='us-east-1'\n", text)
        self.assertEqual(text.upper().count('__FAN_OUT='), 1)
        # Unrelated lines and findings only the user can resolve are left exactly as written.
        self.assertIn('OTHER="keep me"\n', text)
        self.assertIn('PROFILE__team__generate_pdf="T"\n', text)
        self.assertIn("PROFILE__TEAM__NOT_A_FIELD='x'\n", text)
        self.assertEqual(oct(self.store.stat().st_mode & 0o777), '0o600')
        # A second pass finds only what needs a decision, and is idempotent.
        fixed = self.store.read_bytes()
        status, _, rules = self.lint('--fix')
        self.assertEqual(status, 1)
        self.assertTrue(all(not fixable for _, _, fixable in rules))
        self.assertEqual(self.store.read_bytes(), fixed)
        # --profile limits findings to that profile.
        self.assertEqual(self.lint('--profile', 'other')[2], [])

    def test_lint_updates_legacy_values_and_other_commands_ask_for_it(self):
        self.ignore_and_init()
        self.ok('set', '--profile', 'new', '--field', 'REPO=example-service')
        self.assertNotIn('lint_notice', self.ok('show', '--profile', 'new'))
        # A store written before the settings contract holds T and F.
        self.store.write_text("# profile: old\nPROFILE__OLD__GENERATE_PDF='F'\n"
                              "PROFILE__OLD__REPO='example-service'\n"
                              "\n# profile: older\nPROFILE__OLDER__GENERATE_PDF='T'\n"
                              "PROFILE__OLDER__REPO='other-service'\n")
        before = self.store.read_bytes()
        # Every other command still works, reports the store, and leaves it untouched.
        shown = self.ok('show', '--profile', 'old')
        self.assertEqual(shown['fields']['GENERATE_PDF'], DISABLED)
        notice = shown['lint_notice']
        self.assertEqual((notice['findings'], notice['fixable'], notice['needs_decision']),
                         (2, 2, 0))
        self.assertEqual(notice['rules'], ['legacy-value'])
        self.assertIn('lint profiles', notice['message'])
        self.assertIn('lint_notice', self.ok('list'))
        rendered = self.run_helper('render', '--profile', 'old')
        self.assertEqual(rendered.returncode, 0)
        self.assertIn('lint profiles', rendered.stderr)
        self.assertIn('- Generate PDF: `' + DISABLED + '`', rendered.stdout)
        self.assertEqual(self.store.read_bytes(), before)
        status, report, rules = self.lint()
        self.assertEqual((status, rules), (1, [('legacy-value', 'store', True)] * 2))
        self.assertEqual([item['canonical'] for item in report['findings']], [DISABLED, ENABLED])
        status, report, _ = self.lint('--fix')
        self.assertEqual((status, report['clean'], report['fixed']), (0, True, 2))
        self.assertEqual(self.store.read_text(),
                         "# profile: old\nPROFILE__OLD__GENERATE_PDF='" + DISABLED + "'\n"
                         "PROFILE__OLD__REPO='example-service'\n"
                         "\n# profile: older\nPROFILE__OLDER__GENERATE_PDF='" + ENABLED + "'\n"
                         "PROFILE__OLDER__REPO='other-service'\n")
        self.assertNotIn('lint_notice', self.ok('show', '--profile', 'old'))

    def test_store_lint_prompts_for_tasks_with_illegal_values_without_editing_them(self):
        self.ignore_and_init()
        self.ok('set', '--profile', 'team', '--field', 'REPO=example-service')
        self.assertNotIn('task_notice', self.lint()[1])
        tasks = self.root / 'docs' / 'tasks'
        tasks.mkdir(parents=True)
        (tasks / 'TASK.md').write_text('## Resources\n\n- Fan-out: `off`\n- generate pdf: T\n')
        (tasks / 'TASK-clean.md').write_text('## Resources\n\n- Fan-out: `' + DISABLED + '`\n')
        (tasks / 'notes.md').write_text('## Resources\n\n- Fan-out: `off`\n')
        before = (tasks / 'TASK.md').read_bytes()
        status, report, rules = self.lint('--fix')
        # The store is clean; the task findings are a prompt, not part of this lint.
        self.assertEqual((status, rules, report['clean']), (0, [], True))
        notice = report['task_notice']
        self.assertEqual(notice['tasks'], [{
            'task': 'docs/tasks/TASK.md', 'findings': 3, 'fixable': 2, 'needs_decision': 1,
            'rules': ['invalid-value', 'label-spelling', 'legacy-value']}])
        self.assertIn('lint task', notice['message'])
        self.assertIn('legal', notice['message'])
        self.assertEqual((tasks / 'TASK.md').read_bytes(), before)
        # Linting the named task fixes what it can and leaves the illegal value for the user.
        status, report, _ = self.lint('--task', 'docs/tasks/TASK.md', '--fix')
        self.assertEqual((status, report['fixed'], report['unfixable']), (1, 2, 1))
        self.assertNotIn('task_notice', report)
        self.assertEqual((tasks / 'TASK.md').read_text(),
                         '## Resources\n\n- Fan-out: `off`\n- Generate PDF: `' + ENABLED + '`\n')
        (tasks / 'TASK.md').write_text('## Resources\n\n- Fan-out: `' + DISABLED + '`\n')
        self.assertNotIn('task_notice', self.lint()[1])

    def test_lint_reports_and_fixes_hand_edited_task_settings(self):
        self.ignore_and_init()
        task = self.root / 'TASK.md'
        task.write_text('# Task Title: demo\n\n## Resources\n\n- fan out: DISABLED\n'
                        '- generate_pdf: `F`\n- Slack Channel: `#example-support`\n'
                        '- Owner: platform\n\n## Notes\n\n- fan out: untouched\n')
        before = task.read_bytes()
        status, report, rules = self.lint('--task', str(task))
        self.assertEqual(status, 1)
        self.assertEqual(sorted(rules), sorted([('label-spelling', 'task', True)] * 3
                                               + [('value-spelling', 'task', True),
                                                  ('legacy-value', 'task', True)]))
        self.assertEqual(task.read_bytes(), before)
        status, report, _ = self.lint('--task', str(task), '--fix')
        self.assertEqual((status, report['clean'], report['fixed']), (0, True, 5))
        self.assertEqual(task.read_text(),
                         '# Task Title: demo\n\n## Resources\n\n- Fan-out: `' + DISABLED + '`\n'
                         '- Generate PDF: `' + DISABLED + '`\n- Slack channel: `#example-support`\n'
                         '- Owner: platform\n\n## Notes\n\n- fan out: untouched\n')
        self.assertEqual(self.lint('--task', str(task)), (0, self.lint('--task', str(task))[1], []))
        # A value that is not a setting value needs the user and is never guessed.
        task.write_text('## Resources\n\n- Fan-out: `off`\n- Generate PDF: `' + ENABLED + '`\n'
                        '- Generate PDF: `' + DISABLED + '`\n')
        before = task.read_bytes()
        status, _, rules = self.lint('--task', str(task), '--fix')
        self.assertEqual(status, 1)
        self.assertEqual(sorted(rules), [('conflicting-duplicate', 'task', False),
                                         ('invalid-value', 'task', False)])
        self.assertEqual(task.read_bytes(), before)

    def test_generate_pdf_legacy_values_resolve_and_normalize_on_write(self):
        self.ignore_and_init()
        self.store.write_text("PROFILE__OLD__REPO='example-service'\n"
                              "PROFILE__OLD__GENERATE_PDF='F'\n")
        before = self.store.read_bytes()
        shown = self.ok('show', '--profile', 'old')
        self.assertEqual(shown['fields']['GENERATE_PDF'], DISABLED)
        self.assertEqual(shown['effective_generate_pdf'], DISABLED)
        self.assertIn('- Generate PDF: `disabled`', self.ok('render', '--profile', 'old'))
        # Reads never migrate the store.
        self.assertEqual(self.store.read_bytes(), before)
        task = self.root / 'TASK.md'
        task.write_text('## Resources\n\n- Generate PDF: `T`\n')
        self.ok('load', '--profile', 'old', '--task', str(task))
        self.assertIn('- Generate PDF: `enabled`', task.read_text())
        # A legacy value supplied on a command is stored in canonical form.
        self.assertEqual(self.ok('set', '--profile', 'new', '--field', 'REPO=repo',
                                 '--field', 'GENERATE_PDF=F')['fields']['GENERATE_PDF'], DISABLED)
        # The next update of a legacy profile rewrites its stored toggle canonically.
        self.ok('set', '--profile', 'old', '--field', 'AWS_REGION=us-east-1')
        self.assertIn("PROFILE__OLD__GENERATE_PDF='disabled'", self.store.read_text())
        self.assertNotIn("GENERATE_PDF='F'", self.store.read_text())

    def test_schema_is_derived_from_the_template_labels(self):
        schema = self.ok('schema')
        fields = {field['field']: field for field in schema['fields']}
        self.assertEqual(schema['template'], 'templates/TASK.md')
        self.assertEqual(set(fields), {'REPO', 'SLACK_CHANNEL', 'AWS_ACCOUNT', 'AWS_REGION',
                                       'GRAFANA_CONTEXT', 'GRAFANA_IRM_CONTEXT', 'ALERT', 'ALERT_UID', 'PUBLISH', 'RHYMING_ENDPOINTS', 'RHYMING_HISTORICAL_WINDOW_DAYS', 'GENERATE_HTML', 'GENERATE_MARKDOWN', 'GENERATE_PDF', 'GRAFANA_ASSISTANT', 'FAN_OUT', 'HTML_THEME'})
        self.assertEqual(fields['REPO']['label'], 'Repo (Bitbucket/Github)')
        self.assertEqual(fields['ALERT_UID']['requires'], 'ALERT')
        self.assertIsNone(fields['ALERT']['requires'])

    def test_schema_follows_a_changed_template_and_rejects_its_unknown_field(self):
        self.template.write_text('# Task Title:\n\n## Resources\n\n'
                                 '- Datadog dashboard: `<enter dashboard>`\n', encoding='utf-8')
        schema = self.ok('schema')
        self.assertEqual([field['field'] for field in schema['fields']], ['DATADOG_DASHBOARD'])
        self.ignore_and_init()
        self.ok('set', '--profile', 'custom', '--field', 'DATADOG_DASHBOARD=dashboard-a')
        shown = self.ok('show', '--profile', 'custom')
        self.assertIsNone(shown['effective_grafana_assistant'])
        self.assertNotIn('GRAFANA_ASSISTANT', shown['fields'])
        self.assertNotIn('Grafana Assistant:', self.ok('render', '--profile', 'custom'))
        self.assertIn('unknown field REPO',
                      self.fails('set', '--profile', 'example', '--field', 'REPO=example-service'))

    def test_store_is_refused_until_git_ignores_it(self):
        self.assertIn('not ignored by Git',
                      self.fails('set', '--profile', 'example', '--field', 'REPO=example-service'))
        self.assertFalse(self.store.exists())
        self.assertIn('not ignored by Git', self.fails('init'))
        ignored = self.ok('ignore')
        self.assertTrue(ignored['verified'])
        self.assertIn('.env', (self.root / '.gitignore').read_text(encoding='utf-8').splitlines())
        created = self.ok('init')
        self.assertTrue(created['created'])
        self.assertEqual(created['mode'], '0o600')
        self.assertEqual(oct(self.store.stat().st_mode & 0o777), '0o600')

    def test_ignore_is_idempotent_and_dry_run_writes_nothing(self):
        self.assertEqual(self.ok('ignore', '--dry-run')['appended'][1], '.env')
        self.assertFalse((self.root / '.gitignore').exists())
        self.ok('ignore')
        repeated = self.ok('ignore')
        self.assertTrue(repeated['already_ignored'])
        self.assertEqual(repeated['appended'], [])

    def test_set_merges_fields_and_preserves_unmanaged_lines(self):
        self.ignore_and_init()
        with self.store.open('a', encoding='utf-8') as stream:
            stream.write('# local only\nUNRELATED_TOKEN="keep me"\n')
        self.ok('set', '--profile', 'example', '--field', 'REPO=example-service')
        merged = self.ok('set', '--profile', 'example', '--field', 'GRAFANA_CONTEXT=example')
        self.assertEqual(merged['fields'], {'REPO': 'example-service',
                                            'GRAFANA_CONTEXT': 'example', 'RHYMING_HISTORICAL_WINDOW_DAYS': '7', 'GENERATE_MARKDOWN': DISABLED, 'GENERATE_HTML': ENABLED, 'HTML_THEME': 'light, dark', 'GENERATE_PDF': DISABLED, 'GRAFANA_ASSISTANT': ENABLED, 'FAN_OUT': ENABLED})
        self.assertEqual(merged['added'], ['GRAFANA_CONTEXT'])
        contents = self.store.read_text(encoding='utf-8')
        self.assertIn('# local only\nUNRELATED_TOKEN="keep me"\n', contents)
        self.assertIn("PROFILE__EXAMPLE__REPO='example-service'", contents)
        replaced = self.ok('set', '--profile', 'example', '--replace',
                           '--field', 'REPO=example-service')
        self.assertEqual(replaced['fields'], {'REPO': 'example-service', 'GENERATE_MARKDOWN': DISABLED, 'GENERATE_HTML': ENABLED, 'HTML_THEME': 'light, dark', 'GENERATE_PDF': DISABLED, 'GRAFANA_ASSISTANT': ENABLED, 'FAN_OUT': ENABLED})
        self.assertEqual(replaced['cleared'], ['GRAFANA_CONTEXT', 'RHYMING_HISTORICAL_WINDOW_DAYS'])
        cleared = self.ok('set', '--profile', 'example', '--field', 'REPO=other-service',
                          '--field', 'GRAFANA_CONTEXT=')
        self.assertEqual(cleared['fields'], {'REPO': 'other-service', 'GENERATE_MARKDOWN': DISABLED, 'GENERATE_HTML': ENABLED, 'HTML_THEME': 'light, dark', 'GENERATE_PDF': DISABLED, 'GRAFANA_ASSISTANT': ENABLED, 'FAN_OUT': ENABLED})
        self.assertIn('UNRELATED_TOKEN="keep me"', self.store.read_text(encoding='utf-8'))

    def test_dependent_field_requires_its_primary_field(self):
        self.ignore_and_init()
        self.assertIn('ALERT_UID requires ALERT',
                      self.fails('set', '--profile', 'example', '--field', 'ALERT_UID=abc123'))
        self.ok('set', '--profile', 'example', '--field', 'ALERT=Checkout latency',
                '--field', 'ALERT_UID=abc123')
        self.assertIn('- Alert: `Checkout latency`; UID `abc123`',
                      self.ok('render', '--profile', 'example'))

    def test_placeholder_example_and_credential_values_are_refused(self):
        self.ignore_and_init()
        self.assertIn('placeholders and examples are not resources',
                      self.fails('set', '--profile', 'example', '--field', 'PUBLISH=<Parent page>'))
        self.assertIn('looks like a credential',
                      self.fails('set', '--profile', 'example',
                                 '--field', 'PUBLISH=' + 'xoxb' + '-1234567890-abcdefabcdef'))
        self.assertIn('single quote',
                      self.fails('set', '--profile', 'example', '--field', "REPO=it's-a-repo"))
        self.assertFalse(self.store.read_text(encoding='utf-8'))

    def test_list_and_show_report_status_without_leaking_unmanaged_values(self):
        self.ignore_and_init()
        with self.store.open('a', encoding='utf-8') as stream:
            stream.write('UNRELATED_TOKEN="keep me"\n')
        self.ok('set', '--profile', 'example', '--field', 'REPO=example-service')
        self.ok('set', '--profile', 'other-team', '--field', 'GRAFANA_CONTEXT=other')
        listed = self.ok('list')
        self.assertEqual(listed['profiles'], ['example', 'other-team'])
        self.assertTrue(listed['ignored'])
        self.assertFalse(listed['tracked'])
        self.assertNotIn('keep me', json.dumps(listed))
        shown = self.ok('show', '--profile', 'example')
        self.assertEqual(shown['fields'], {'REPO': 'example-service',
                                           'RHYMING_HISTORICAL_WINDOW_DAYS': '7', 'GENERATE_MARKDOWN': DISABLED, 'GENERATE_HTML': ENABLED, 'HTML_THEME': 'light, dark', 'GENERATE_PDF': DISABLED, 'GRAFANA_ASSISTANT': ENABLED, 'FAN_OUT': ENABLED})
        self.assertIn('PUBLISH', shown['missing_fields'])
        self.assertEqual(shown['unknown_fields'], [])
        self.assertNotIn('keep me', json.dumps(shown))
        self.assertIn('is not in the store', self.fails('show', '--profile', 'absent'))

    def test_remove_deletes_one_profile_and_keeps_the_rest(self):
        self.ignore_and_init()
        self.ok('set', '--profile', 'example', '--field', 'REPO=example-service')
        self.ok('set', '--profile', 'other-team', '--field', 'GRAFANA_CONTEXT=other')
        preview = self.ok('remove', '--profile', 'example', '--dry-run')
        self.assertEqual(preview['remaining_profiles'], ['other-team'])
        self.assertIn('PROFILE__EXAMPLE__REPO', self.store.read_text(encoding='utf-8'))
        removed = self.ok('remove', '--profile', 'example')
        self.assertEqual(removed['remaining_profiles'], ['other-team'])
        contents = self.store.read_text(encoding='utf-8')
        self.assertNotIn('EXAMPLE', contents)
        self.assertIn("PROFILE__OTHER_TEAM__GRAFANA_CONTEXT='other'", contents)
        self.assertIn('is not in the store', self.fails('remove', '--profile', 'example'))

    def test_remove_env_protects_unmanaged_keys_until_forced(self):
        self.ignore_and_init()
        self.ok('set', '--profile', 'example', '--field', 'REPO=example-service')
        with self.store.open('a', encoding='utf-8') as stream:
            stream.write('UNRELATED_TOKEN="keep me"\n')
        self.assertIn('unmanaged keys (UNRELATED_TOKEN)', self.fails('remove-env'))
        self.assertTrue(self.store.exists())
        preview = self.ok('remove-env', '--force', '--dry-run')
        self.assertFalse(preview['deleted'])
        self.assertEqual(preview['unmanaged_keys'], ['UNRELATED_TOKEN'])
        self.assertTrue(self.store.exists())
        deleted = self.ok('remove-env', '--force')
        self.assertTrue(deleted['deleted'])
        self.assertFalse(self.store.exists())
        self.assertIn('does not exist', self.fails('remove-env'))

    def test_host_template_stays_inside_repository_unless_explicit(self):
        outside = self.root.parent / 'external.md'
        outside.write_bytes(self.template.read_bytes())
        (self.root / 'escape').symlink_to(self.root.parent, target_is_directory=True)
        for selected in ('../external.md', 'escape/external.md', str(outside)):
            with self.subTest(selected=selected):
                (self.root / 'config-manager.json').write_text(json.dumps({
                    'schema': 'config-manager-host/v1', 'template': selected}))
                self.assertIn('inside the repository root', self.fails('setup'))
                self.assertFalse(self.store.exists())
                self.assertEqual(self.ok('--template', str(outside), 'schema')['template'],
                                 '../external.md')

    def test_reader_checks_file_type_and_size_on_the_open_file(self):
        path = self.root / 'data'
        path.write_bytes(b'a\r\nb')
        self.assertEqual(PROFILE_ENV.read_text(path, 'test', 4), 'a\nb')
        self.assertEqual(PROFILE_ENV.read_text(path, 'test', 4, newline=''), 'a\r\nb')
        with self.assertRaisesRegex(PROFILE_ENV.ProfileError, 'exceeds'):
            PROFILE_ENV.read_text(path, 'test', 3)
        link = self.root / 'link'
        link.symlink_to(path)
        with self.assertRaisesRegex(PROFILE_ENV.ProfileError, 'regular non-symlink'):
            PROFILE_ENV.read_text(link, 'test', 4)
        fifo = self.root / 'pipe'
        os.mkfifo(fifo)
        with self.assertRaisesRegex(PROFILE_ENV.ProfileError, 'regular non-symlink'):
            PROFILE_ENV.read_text(fifo, 'test', 4)

    def test_store_outside_repository_root_is_refused(self):
        outside = self.root.parent / 'outside.env'
        outside.write_text('UNRELATED_TOKEN="keep me"\n', encoding='utf-8')
        (self.root / 'nested').mkdir()
        (self.root / 'escape').symlink_to(self.root.parent, target_is_directory=True)
        for env in (str(outside), '../outside.env', 'nested/../../outside.env',
                    'escape/outside.env', '.', 'nested/..'):
            with self.subTest(env=env):
                self.assertIn('inside the repository root',
                              self.fails('--env', env, 'remove-env', '--force'))
        self.assertEqual(outside.read_text(encoding='utf-8'), 'UNRELATED_TOKEN="keep me"\n')

    def test_tracked_or_symlinked_store_is_refused(self):
        self.ignore_and_init()
        self.ok('set', '--profile', 'example', '--field', 'REPO=example-service')
        self.git('add', '-f', '.env')
        self.assertIn('tracked by Git',
                      self.fails('set', '--profile', 'example', '--field', 'REPO=other-service'))
        self.assertIn('tracked by Git', self.fails('remove', '--profile', 'example'))
        self.git('rm', '--cached', '-q', '.env')
        target = self.root / '.env.real'
        self.store.rename(target)
        os.symlink(target.name, self.store)
        self.assertIn('regular non-symlink file', self.fails('list'))

    def test_load_fills_task_resources_and_protects_supplied_values(self):
        self.ignore_and_init()
        self.ok('set', '--profile', 'example', '--field', 'REPO=example-service',
                '--field', 'SLACK_CHANNEL=#example-support')
        task = self.root / 'docs' / 'tasks' / 'TASK.md'
        task.parent.mkdir(parents=True)
        task.write_text(self.template.read_text(encoding='utf-8'), encoding='utf-8')
        original = task.read_text(encoding='utf-8')
        preview = self.ok('load', '--profile', 'example', '--task', 'docs/tasks/TASK.md',
                          '--dry-run')
        self.assertEqual(preview['resources'],
                         ['- Repo (Bitbucket/Github): `example-service`',
                          '- Slack channel: `#example-support`', '- Grafana Assistant: `enabled`',
                          '- Generate Markdown: `disabled`', '- Generate HTML: `enabled`', '- HTML theme: `light, dark`', '- Generate PDF: `disabled`',
                          '- Fan-out: `enabled`'])
        self.assertFalse(preview['replaced'])
        self.assertEqual(task.read_text(encoding='utf-8'), original)
        loaded = self.ok('load', '--profile', 'example', '--task', 'docs/tasks/TASK.md')
        self.assertTrue(loaded['verified'])
        body = task.read_text(encoding='utf-8')
        self.assertIn('- Repo (Bitbucket/Github): `example-service`\n'
                      '- Slack channel: `#example-support`\n', body)
        self.assertEqual([line for line in body.splitlines() if not line.startswith('- ')],
                         [line for line in original.splitlines() if not line.startswith('- ')])
        self.assertNotIn('<enter repo name>', body)
        self.assertIn('## Acceptance Tests', body)
        self.assertIn('already supplies example-service',
                      self.fails('load', '--profile', 'example', '--task', 'docs/tasks/TASK.md'))
        self.assertTrue(self.ok('load', '--profile', 'example', '--task',
                                'docs/tasks/TASK.md', '--replace')['replaced'])

    def test_load_preserves_resource_layout_and_is_repeatable(self):
        self.ignore_and_init()
        self.ok('set', '--profile', 'example', '--field', 'REPO=service-a',
                '--field', 'SLACK_CHANNEL=["#ops-a","#ops-b"]')
        task = self.root / 'TASK.md'
        original = ('# Task Title: layout\n\n## Resources\n\n'
                    'Each setting is optional.\n\n'
                    '- Repo (Bitbucket/Github): `<enter repo name>`\n'
                    '\n<!-- Keep channel guidance here. -->\n'
                    '- Slack channel: `<enter channel>`\n'
                    '- Owner: platform\n\n'
                    '<!-- Keep this footer. -->\n\n## Notes\n\nKeep me.\n')
        task.write_text(original)
        self.ok('load', '--profile', 'example', '--task', 'TASK.md')
        loaded = task.read_text()
        self.assertIn('## Resources\n\nEach setting is optional.\n\n'
                      '- Repo (Bitbucket/Github): `service-a`\n'
                      '\n<!-- Keep channel guidance here. -->\n'
                      '- Slack channel: `#ops-a`\n'
                      '- Slack channel: `#ops-b`\n', loaded)
        self.assertIn('- Owner: platform\n\n<!-- Keep this footer. -->'
                      '\n\n## Notes\n\nKeep me.\n', loaded)
        self.ok('load', '--profile', 'example', '--task', 'TASK.md', '--replace')
        self.assertEqual(task.read_text(), loaded)

    def test_render_ranks_resources_before_window_and_display_settings(self):
        template = self.template.read_text()
        assistant = '- Grafana Assistant: `<enabled or disabled>`\n'
        window = '- Rhyming historical window days: `<positive integer days>`\n'
        template = template.replace(assistant, '').replace(window, '')
        self.template.write_text(template.replace('## Resources\n',
                                                 '## Resources\n' + assistant + window))
        self.ignore_and_init()
        self.ok('set', '--profile', 'ordered', '--field', 'REPO=["service-a","service-b"]',
                '--field', 'AWS_ACCOUNT=team-eu', '--field', 'AWS_REGION=eu-central-1',
                '--field', 'GRAFANA_CONTEXT=metrics-lab', '--field', 'ALERT=CPU pressure',
                '--field', 'ALERT_UID=cpu-rule', '--field',
                'RHYMING_ENDPOINTS=[{"id":"prior","kind":"grafana-investigations",'
                '"target":"service-a","context":"metrics-lab"}]',
                '--field', 'RHYMING_HISTORICAL_WINDOW_DAYS=21')
        bullets = self.ok('render', '--profile', 'ordered').splitlines()[2:]
        labels = [line.split(':', 1)[0] for line in bullets]
        self.assertEqual(labels, ['- Repo (Bitbucket/Github)', '- Repo (Bitbucket/Github)',
                                 '- AWS account', '- AWS region', '- Grafana context',
                                 '- Alert', '- Rhyming endpoints',
                                 '- Rhyming historical window days', '- Grafana Assistant',
                                 '- Generate Markdown', '- Generate HTML', '- HTML theme',
                                 '- Generate PDF', '- Fan-out'])
        self.assertIn('- Alert: `CPU pressure`; UID `cpu-rule`', bullets)
        self.assertLess(bullets.index('- Repo (Bitbucket/Github): `service-a`'),
                        bullets.index('- Repo (Bitbucket/Github): `service-b`'))

    def test_task_template_places_alert_and_resources_above_settings(self):
        labels = [line[2:].split(':', 1)[0] for line in TEMPLATE.read_text().splitlines()
                  if line.startswith('- ') and not line.startswith('- [')]
        self.assertEqual(labels, [
            'Repo (Bitbucket/Github)', 'Slack channel', 'AWS account', 'AWS region',
            'Grafana context', 'Grafana IRM context', 'Alert', 'Publish',
            'Rhyming endpoints', 'Rhyming historical window days', 'Grafana Assistant',
            'Generate Markdown', 'Generate HTML', 'HTML theme', 'Generate PDF', 'Fan-out'])

    def test_load_reorders_interleaved_settings_without_losing_task_content(self):
        self.ignore_and_init()
        self.ok('set', '--profile', 'ordered', '--field', 'REPO=profile-service',
                '--field', 'SLACK_CHANNEL=["#ops-a","#ops-b"]', '--field',
                'RHYMING_ENDPOINTS=[{"id":"prior","kind":"grafana-investigations",'
                '"target":"service-a","context":"metrics-lab"}]')
        task = self.root / 'TASK.md'
        original = ('# Task Title: preserve\n\n## Resources\n\n'
                    '- HTML theme: `system`\n<!-- Keep this guidance. -->\n'
                    '- Rhyming historical window days: `21`\n'
                    '- Repo (Bitbucket/Github): `task-service`\n- Owner: platform\n'
                    '- Grafana context: `task-context`\n- Grafana Assistant: `disabled`\n'
                    '\n## Notes\n\nKeep these notes.\n')
        task.write_text(original)
        store = self.store.read_bytes()
        preview = self.ok('load', '--profile', 'ordered', '--task', 'TASK.md',
                          '--replace', '--dry-run')
        self.assertEqual(task.read_text(), original)
        self.ok('load', '--profile', 'ordered', '--task', 'TASK.md', '--replace')
        loaded = task.read_text()
        resources = [line for line in loaded.splitlines() if line.startswith('- ')]
        self.assertEqual(resources, preview['resources'])
        self.assertEqual([line for line in loaded.splitlines() if not line.startswith('- ')],
                         [line for line in original.splitlines() if not line.startswith('- ')])
        window = resources.index('- Rhyming historical window days: `21`')
        for resource in ['- Repo (Bitbucket/Github): `task-service`',
                         '- Grafana context: `task-context`', '- Slack channel: `#ops-a`',
                         '- Slack channel: `#ops-b`']:
            self.assertLess(resources.index(resource), window)
        for setting in ['- HTML theme: `system`', '- Grafana Assistant: `disabled`',
                        '- Generate HTML: `enabled`']:
            self.assertGreater(resources.index(setting), window)
        self.assertIn('- Owner: platform', resources)
        self.assertEqual(self.store.read_bytes(), store)
        self.ok('load', '--profile', 'ordered', '--task', 'TASK.md', '--replace')
        self.assertEqual(task.read_text(), loaded)

    def test_load_preserves_commented_bullets_without_using_them_as_slots(self):
        self.ignore_and_init()
        self.ok('set', '--profile', 'ordered', '--field', 'REPO=profile-service')
        task = self.root / 'TASK.md'
        comment = ('<!-- note\n## Commented heading\n- Grafana Assistant: `<enabled or disabled>`\n'
                   '- Repo (Bitbucket/Github): `commented-service`\n-->\n')
        task.write_text('# Task\n\n## Resources\n\n' + comment +
                        '- Repo (Bitbucket/Github): `active-service`\n')
        loaded = self.ok('load', '--profile', 'ordered', '--task', 'TASK.md', '--replace')
        body = task.read_text()
        self.assertIn(comment, body)
        self.assertIn('-->\n- Repo (Bitbucket/Github): `active-service`\n', body)
        self.assertEqual(loaded['resources'][0],
                         '- Repo (Bitbucket/Github): `active-service`')
        self.assertNotIn('- Repo (Bitbucket/Github): `commented-service`', loaded['resources'])
        self.ok('load', '--profile', 'ordered', '--task', 'TASK.md', '--replace')
        self.assertEqual(task.read_text(), body)

    def test_load_keeps_comment_markers_inside_alert_values(self):
        self.ignore_and_init()
        self.ok('set', '--profile', 'ordered', '--field', 'REPO=profile-service',
                '--field', 'ALERT=profile-alert')
        task = self.root / 'TASK.md'
        for marker in ('<!--', '-->'):
            with self.subTest(marker=marker):
                alert = '- Alert: `CPU ' + marker + ' pressure`'
                task.write_text('# Task\n\n## Resources\n\n' + alert + '\n'
                                '- Repo (Bitbucket/Github): `active-service`\n')
                loaded = self.ok('load', '--profile', 'ordered', '--task', 'TASK.md',
                                 '--replace')
                self.assertEqual(loaded['resources'].count(alert), 1)
                self.assertNotIn('- Alert: `profile-alert`', loaded['resources'])
                self.assertIn('- Repo (Bitbucket/Github): `active-service`',
                              loaded['resources'])

    def test_load_rejects_unterminated_comment_before_writing(self):
        self.ignore_and_init()
        self.ok('set', '--profile', 'ordered', '--field', 'REPO=profile-service')
        task = self.root / 'TASK.md'
        original = '# Task\n\n## Resources\n\n<!-- unfinished\n'
        task.write_text(original)
        result = self.run_helper('load', '--profile', 'ordered', '--task', 'TASK.md')
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(task.read_text(), original)

    def test_load_requires_an_actual_resource_and_an_existing_section(self):
        self.ignore_and_init()
        self.ok('set', '--profile', 'empty', '--field', 'REPO=example-service')
        self.ok('set', '--profile', 'empty', '--replace', '--field', 'REPO=')
        self.assertEqual(self.ok('list')['profiles'], [])
        self.assertIn('is not in the store',
                      self.fails('render', '--profile', 'empty'))
        task = self.root / 'TASK.md'
        task.write_text('# Task Title: no resources\n', encoding='utf-8')
        self.ok('set', '--profile', 'example', '--field', 'REPO=example-service')
        self.assertIn('exactly one "## Resources" section',
                      self.fails('load', '--profile', 'example', '--task', 'TASK.md'))
        self.assertIn('task does not exist',
                      self.fails('load', '--profile', 'example', '--task', 'absent/TASK.md'))

    def test_malformed_managed_key_fails_closed(self):
        self.ignore_and_init()
        self.store.write_text("PROFILE__BROKEN='value'\n", encoding='utf-8')
        self.assertIn('not PROFILE__NAME__FIELD', self.fails('list'))

    def test_store_is_tightened_while_other_files_keep_their_mode(self):
        self.ok('ignore')
        (self.root / '.gitignore').chmod(0o644)
        self.store.write_text('UNRELATED_TOKEN="keep me"\n', encoding='utf-8')
        self.store.chmod(0o644)
        self.ok('set', '--profile', 'example', '--field', 'REPO=example-service')
        self.assertEqual(oct(self.store.stat().st_mode & 0o777), '0o600')
        self.assertIn('UNRELATED_TOKEN="keep me"', self.store.read_text(encoding='utf-8'))
        self.store.chmod(0o644)
        self.ok('remove', '--profile', 'example')
        self.assertEqual(oct(self.store.stat().st_mode & 0o777), '0o600')
        # The .gitignore and the task are ordinary repository files, not the store.
        self.assertEqual(oct((self.root / '.gitignore').stat().st_mode & 0o777), '0o644')
        self.ok('set', '--profile', 'example', '--field', 'REPO=example-service')
        task = self.root / 'TASK.md'
        task.write_text(self.template.read_text(encoding='utf-8'), encoding='utf-8')
        task.chmod(0o644)
        self.ok('load', '--profile', 'example', '--task', 'TASK.md')
        self.assertEqual(oct(task.stat().st_mode & 0o777), '0o644')

    def test_profile_name_and_field_syntax_are_validated(self):
        self.ignore_and_init()
        self.assertIn('lowercase kebab-case',
                      self.fails('set', '--profile', 'Example', '--field', 'REPO=example-service'))
        self.assertIn('FIELD=value',
                      self.fails('set', '--profile', 'example', '--field', 'REPO'))
        self.assertIn('at least one FIELD=value', self.fails('set', '--profile', 'example'))


    def test_repository_array_roundtrip_and_repeated_load(self):
        self.ignore_and_init()
        repositories = ['org/service-a', 'https://bitbucket.example/team/library']
        value = json.dumps(repositories)
        fields = self.ok('set', '--profile', 'app-alpha', '--field', 'REPO=' + value)['fields']
        self.assertEqual(fields['REPO'], value)
        self.assertEqual(self.ok('show', '--profile', 'app-alpha')['fields']['REPO'], value)
        schema = {field['field']: field for field in self.ok('schema')['fields']}
        self.assertEqual(schema['REPO']['type'], 'repository-or-array')
        self.assertEqual(schema['REPO']['max_items'], 16)
        before = self.store.read_bytes()
        rendered = self.ok('render', '--profile', 'app-alpha')
        self.assertEqual(rendered.count('- Repo (Bitbucket/Github):'), 2)
        self.assertNotIn('`[', rendered)
        task = self.root / 'TASK.md'
        task.write_text('# Task Title: case\n\n## Resources\n\n## Other\nKeep me.\n')
        self.ok('load', '--profile', 'app-alpha', '--task', str(task))
        loaded = task.read_bytes()
        self.assertIn('## Other\nKeep me.', task.read_text())
        for repo in repositories:
            self.assertIn('- Repo (Bitbucket/Github): `' + repo + '`', task.read_text())
        self.assertIn('already supplies', self.fails('load', '--profile', 'app-alpha',
                                                  '--task', str(task)))
        self.ok('load', '--profile', 'app-alpha', '--task', str(task), '--replace')
        self.assertEqual(loaded, task.read_bytes())
        self.assertEqual(before, self.store.read_bytes())

    def test_repository_array_validation_fails_without_writes_or_value_leaks(self):
        self.ignore_and_init()
        invalid = ['[\n\"a\"]', '[]', '[1]', '[null]', '[true]', '[{}]', '["a", "a"]',
                   '["a",]', '["<repo>"]', '["a`b"]', '["a\\nb"]',
                   json.dumps(['a' * 513]), json.dumps([chr(0xd800)]),
                   json.dumps(['a' + chr(0x2028) + 'b']), json.dumps(['r' + str(i) for i in range(17)]),
                   json.dumps(['r' + str(i) + 'x' * 510 for i in range(16)]),
                   json.dumps(['xox' + 'b-1234567890-abcdefabcdef']),
                   json.dumps(['https://' + 'name:private' + '@' + 'example.com/org/repo'])]
        for value in invalid:
            with self.subTest(value=value[:20]):
                before = self.store.read_bytes()
                error = self.fails('set', '--profile', 'app', '--field', 'REPO=' + value)
                self.assertIn('invalid REPO', error)
                self.assertNotIn(value, error)
                self.assertEqual(before, self.store.read_bytes())

    def test_repository_array_readers_validate_manual_values(self):
        self.ignore_and_init()
        self.store.write_text("PROFILE__APP__REPO='[1]'\n")
        task = self.root / 'TASK.md'
        task.write_text('## Resources\n')
        for args in [('show',), ('render',), ('load', '--task', str(task))]:
            self.assertIn('invalid REPO', self.fails(args[0], '--profile', 'app', *args[1:]))
        self.assertEqual(task.read_text(), '## Resources\n')

    def test_repository_replacement_clearing_and_legacy_compatibility(self):
        self.ignore_and_init()
        self.ok('set', '--profile', 'app', '--field', 'REPO=["a","b"]')
        self.ok('set', '--profile', 'app', '--field', 'REPO=legacy-service')
        self.assertEqual(self.ok('show', '--profile', 'app')['fields']['REPO'], 'legacy-service')
        self.assertIn('- Repo (Bitbucket/Github): `legacy-service`',
                      self.ok('render', '--profile', 'app'))
        self.ok('set', '--profile', 'app', '--field', 'GRAFANA_CONTEXT=ops', '--field', 'REPO=')
        self.assertNotIn('REPO', self.ok('show', '--profile', 'app')['fields'])

    def test_compose_persists_ordered_union_and_preserves_sources(self):
        self.ignore_and_init()
        self.store.write_text('# untouched\nUNMANAGED="keep me exactly"\n')
        self.ok('set', '--profile', 'prod-us', '--field', 'AWS_ACCOUNT=ops-readonly',
                '--field', 'AWS_REGION=us-east-1', '--field', 'REPO=org/shared')
        self.ok('set', '--profile', 'app-alpha',
                '--field', 'REPO=["org/service-a","org/shared","org/service-b"]')
        before = self.store.read_bytes()
        dry = self.ok('compose', '--profile', 'prod-us', '--profile', 'app-alpha',
                      '--into', 'combined', '--dry-run')
        self.assertEqual(before, self.store.read_bytes())
        self.assertEqual(json.loads(dry['fields']['REPO']),
                         ['org/shared', 'org/service-a', 'org/service-b'])
        self.ok('compose', '--profile', 'prod-us', '--profile', 'app-alpha', '--into', 'combined')
        self.assertTrue(self.store.read_bytes().startswith(before))
        shown = self.ok('show', '--profile', 'combined')['fields']
        self.assertEqual(shown['AWS_ACCOUNT'], 'ops-readonly')
        self.assertEqual(shown['AWS_REGION'], 'us-east-1')
        self.assertEqual(shown['GENERATE_PDF'], DISABLED)
        self.assertEqual(oct(self.store.stat().st_mode & 0o777), '0o600')
        target_before = self.store.read_bytes()
        self.assertIn('already exists', self.fails('compose', '--profile', 'prod-us',
                      '--profile', 'app-alpha', '--into', 'combined'))
        self.assertEqual(self.store.read_bytes(), target_before)
        self.ok('compose', '--profile', 'prod-us', '--profile', 'app-alpha',
                '--into', 'combined', '--replace')
        self.assertEqual(self.store.read_bytes(), target_before)
        task = self.root / 'TASK.md'
        task.write_text('## Resources\n- Generate PDF: `disabled`\n')
        self.ok('load', '--profile', 'combined', '--task', str(task))
        self.assertEqual(task.read_text().count('- Repo (Bitbucket/Github):'), 3)
        self.assertIn('- AWS region: `us-east-1`', task.read_text())
        self.assertIn('- Generate PDF: `disabled`', task.read_text())

    def test_compose_scalar_conflicts_are_atomic_and_sanitized(self):
        self.ignore_and_init()
        self.ok('set', '--profile', 'one', '--field', 'REPO=repo-a',
                '--field', 'GRAFANA_CONTEXT=first-private-value')
        self.ok('set', '--profile', 'two', '--field', 'REPO=repo-b',
                '--field', 'GRAFANA_CONTEXT=second-private-value')
        before = self.store.read_bytes()
        error = self.fails('compose', '--profile', 'one', '--profile', 'two', '--into', 'out')
        self.assertIn('conflicting field GRAFANA_CONTEXT', error)
        self.assertNotIn('private-value', error)
        self.assertEqual(before, self.store.read_bytes())

    def test_compose_guards_sources_and_target_and_revalidates_union(self):
        self.ignore_and_init()
        self.ok('set', '--profile', 'one', '--field', 'REPO=a')
        self.ok('set', '--profile', 'two', '--field', 'REPO=b')
        before = self.store.read_bytes()
        for sources, target in [(['one'], 'out'), (['one', 'one'], 'out'),
                                (['one', 'two'], 'one'), (['one', 'missing'], 'out')]:
            args = [item for name in sources for item in ('--profile', name)]
            self.fails('compose', *args, '--into', target, '--replace')
            self.assertEqual(before, self.store.read_bytes())
        self.ok('set', '--profile', 'one',
                '--field', 'REPO=' + json.dumps(['r' + str(i) for i in range(16)]))
        before = self.store.read_bytes()
        self.assertIn('invalid REPO', self.fails('compose', '--profile', 'one',
                      '--profile', 'two', '--into', 'out'))
        self.assertEqual(before, self.store.read_bytes())

    def test_compose_defaults_unknown_fields_and_whole_target_replacement(self):
        self.ignore_and_init()
        self.store.write_text("PROFILE__ONE__REPO='a'\nPROFILE__TWO__REPO='b'\n"
                              "PROFILE__TWO__GENERATE_PDF='F'\n")
        self.ok('compose', '--profile', 'one', '--profile', 'two', '--into', 'out')
        self.assertEqual(self.ok('show', '--profile', 'out')['fields']['GENERATE_PDF'], DISABLED)
        self.ok('set', '--profile', 'out', '--field', 'SLACK_CHANNEL=#stale')
        self.ok('compose', '--profile', 'one', '--profile', 'two', '--into', 'out', '--replace')
        self.assertNotIn('SLACK_CHANNEL', self.ok('show', '--profile', 'out')['fields'])
        with self.store.open('a') as stream:
            stream.write("PROFILE__ONE__UNKNOWN='unknown'\n")
        before = self.store.read_bytes()
        self.assertIn('unknown fields', self.fails('compose', '--profile', 'one',
                      '--profile', 'two', '--into', 'out', '--replace'))
        self.assertEqual(before, self.store.read_bytes())


    def test_compose_preserves_unmanaged_newline_bytes(self):
        self.ignore_and_init()
        self.ok('set', '--profile', 'one', '--field', 'REPO=a')
        self.ok('set', '--profile', 'two', '--field', 'REPO=b')
        prefix = b'# local settings\r\nUNMANAGED="unchanged"\r\n'
        original = prefix + self.store.read_bytes()
        self.store.write_bytes(original)
        self.ok('compose', '--profile', 'one', '--profile', 'two', '--into', 'out')
        self.assertTrue(self.store.read_bytes().startswith(original))
        self.ok('compose', '--profile', 'one', '--profile', 'two', '--into', 'out', '--replace')
        self.assertTrue(self.store.read_bytes().startswith(original))


    def test_repository_ssh_identity_is_not_a_credential(self):
        self.ignore_and_init()
        for repo in ('git@example.com:org/repo.git', 'ssh://git@example.com/org/repo.git'):
            self.ok('set', '--profile', 'app', '--field', 'REPO=' + repo)
            self.assertEqual(self.ok('show', '--profile', 'app')['fields']['REPO'], repo)
            self.assertIn('`' + repo + '`', self.ok('render', '--profile', 'app'))


    def test_compose_replaces_manually_lowercase_target_keys(self):
        self.ignore_and_init()
        self.store.write_text("PROFILE__ONE__REPO='a'\nPROFILE__TWO__REPO='b'\n"
                             "PROFILE__out__REPO='old'\nPROFILE__out__SLACK_CHANNEL='#stale'\n")
        self.ok('compose', '--profile', 'one', '--profile', 'two', '--into', 'out', '--replace')
        shown = self.ok('show', '--profile', 'out')['fields']
        self.assertEqual(json.loads(shown['REPO']), ['a', 'b'])
        self.assertNotIn('SLACK_CHANNEL', shown)
        self.assertNotIn('PROFILE__out__', self.store.read_text())


    def test_load_preserves_user_task_fields_above_injected_profile_values(self):
        self.ignore_and_init()
        self.ok('set', '--profile', 'env', '--field', 'REPO=profile-repo',
                '--field', 'SLACK_CHANNEL=#profile', '--field', 'AWS_REGION=us-east-1')
        task = self.root / 'TASK.md'
        task.write_text('## Resources\n- Slack channel: `#user`\n'
                        '- AWS region: `eu-central-1`\n- Fan-out: disabled\n')
        before = self.store.read_bytes()
        self.ok('load', '--profile', 'env', '--task', str(task), '--replace')
        self.assertIn('- Slack channel: `#user`', task.read_text())
        self.assertIn('- AWS region: `eu-central-1`', task.read_text())
        self.assertIn('- Repo (Bitbucket/Github): `profile-repo`', task.read_text())
        self.assertIn('- Fan-out: `disabled`', task.read_text())
        self.assertNotIn('`#profile`', task.read_text())
        self.assertEqual(before, self.store.read_bytes())
        first = task.read_bytes()
        self.ok('load', '--profile', 'env', '--task', str(task), '--replace')
        self.assertEqual(first, task.read_bytes())

    def test_explicit_compose_and_load_fields_win_without_changing_sources(self):
        self.ignore_and_init()
        for name in ('one', 'two'):
            self.ok('set', '--profile', name, '--field', 'REPO=' + name,
                    '--field', 'SLACK_CHANNEL=#' + name)
        before = self.store.read_bytes()
        result = self.ok('compose', '--profile', 'one', '--profile', 'two', '--into', 'out',
                         '--field', 'SLACK_CHANNEL=#user', '--field', 'REPO=chosen-repo')
        self.assertEqual(result['fields']['SLACK_CHANNEL'], '#user')
        self.assertEqual(result['fields']['REPO'], 'chosen-repo')
        self.assertTrue(self.store.read_bytes().startswith(before))
        task = self.root / 'TASK.md'
        task.write_text('## Resources\n- Slack channel: `#saved`\n- Generate PDF: `enabled`\n')
        profile_before = self.store.read_bytes()
        self.ok('load', '--profile', 'out', '--task', str(task), '--replace',
                '--field', 'SLACK_CHANNEL=#latest', '--field', 'GENERATE_PDF=disabled')
        self.assertIn('- Slack channel: `#latest`', task.read_text())
        self.assertIn('- Generate PDF: `disabled`', task.read_text())
        self.assertEqual(self.store.read_bytes(), profile_before)

    def test_invalid_or_duplicate_user_task_fields_fail_before_mutation(self):
        self.ignore_and_init()
        self.ok('set', '--profile', 'env', '--field', 'REPO=profile-repo')
        task = self.root / 'TASK.md'
        for body in ('- AWS region: `us-east-1`\n- AWS region: `eu-central-1`\n',
                     '- Slack channel: `#one`\n- Slack channel: `#one`\n',
                     '- Slack channel: malformed\n',
                     '- Repo (Bitbucket/Github): `[1]`\n'):
            task.write_text('## Resources\n' + body)
            before = task.read_bytes()
            self.fails('load', '--profile', 'env', '--task', str(task), '--replace')
            self.assertEqual(task.read_bytes(), before)
        task.write_text('## Resources\n')
        self.assertIn('unknown field', self.fails('load', '--profile', 'env', '--task', str(task),
                      '--field', 'UNKNOWN=anything'))
        self.assertEqual(task.read_text(), '## Resources\n')


    def test_near_byte_limit_repository_list_loads_repeatedly(self):
        self.ignore_and_init()
        entries = [str(i) + 'a' * (508 + (i < 3) - len(str(i))) for i in range(16)]
        value = json.dumps(entries, separators=(',', ':'))
        self.assertEqual(len(value.encode()), 8180)
        self.ok('set', '--profile', 'app', '--field', 'REPO=' + value)
        task = self.root / 'TASK.md'
        task.write_text('## Resources\n')
        self.ok('load', '--profile', 'app', '--task', str(task))
        before = task.read_bytes()
        self.ok('load', '--profile', 'app', '--task', str(task), '--replace')
        self.assertEqual(task.read_bytes(), before)


    def test_slack_channel_array_roundtrip_and_repeated_load(self):
        self.ignore_and_init()
        value = '["#ops-alpha","C000000002"]'
        self.ok('set', '--profile', 'channels', '--field', 'SLACK_CHANNEL=' + value)
        schema = {field['field']: field for field in self.ok('schema')['fields']}
        self.assertEqual(schema['SLACK_CHANNEL']['type'], 'channel-or-array')
        self.assertEqual(self.ok('show', '--profile', 'channels')['fields']['SLACK_CHANNEL'], value)
        before = self.store.read_bytes()
        rendered = self.ok('render', '--profile', 'channels')
        self.assertIn('- Slack channel: `#ops-alpha`\n- Slack channel: `C000000002`', rendered)
        task = self.root / 'TASK.md'
        task.write_text('## Resources\n')
        self.ok('load', '--profile', 'channels', '--task', str(task))
        first = task.read_bytes()
        self.ok('load', '--profile', 'channels', '--task', str(task), '--replace')
        self.assertEqual(first, task.read_bytes())
        self.assertEqual(before, self.store.read_bytes())
        self.ok('set', '--profile', 'channels', '--field', 'SLACK_CHANNEL=#legacy')
        self.assertIn('- Slack channel: `#legacy`', self.ok('render', '--profile', 'channels'))
        self.ok('set', '--profile', 'channels', '--field', 'REPO=repo', '--field', 'SLACK_CHANNEL=')
        self.assertNotIn('SLACK_CHANNEL', self.ok('show', '--profile', 'channels')['fields'])

    def test_publish_destination_array_roundtrip_load_and_task_precedence(self):
        self.ignore_and_init()
        page = 'https://example.atlassian.net/wiki/spaces/OPS/pages/123/Investigations'
        repo = 'https://github.com/example-org/example-reports'
        value = json.dumps([page, repo], separators=(',', ':'))
        self.ok('set', '--profile', 'out', '--field', 'REPO=repo', '--field', 'PUBLISH=' + value)
        schema = {field['field']: field for field in self.ok('schema')['fields']}
        self.assertEqual(schema['PUBLISH']['type'], 'destination-or-array')
        self.assertEqual(self.ok('show', '--profile', 'out')['fields']['PUBLISH'], value)
        before = self.store.read_bytes()
        self.assertIn('- Publish: `' + page + '`\n- Publish: `' + repo + '`',
                      self.ok('render', '--profile', 'out'))
        task = self.root / 'TASK.md'
        task.write_text('## Resources\n')
        self.ok('load', '--profile', 'out', '--task', str(task))
        first = task.read_bytes()
        self.ok('load', '--profile', 'out', '--task', str(task), '--replace')
        self.assertEqual(first, task.read_bytes())
        self.assertEqual(before, self.store.read_bytes())
        # Destinations the user wrote in the task replace the profile list.
        chosen = 'Confluence page "Investigations"'
        task.write_text('## Resources\n\n- Publish: `' + chosen + '`\n')
        result = self.ok('load', '--profile', 'out', '--task', str(task), '--replace')
        self.assertEqual(result['fields']['PUBLISH'], chosen)
        self.assertEqual(task.read_text().count('- Publish:'), 1)
        # A scalar remains valid, and an empty assignment clears the field.
        self.ok('set', '--profile', 'out', '--field', 'PUBLISH=' + page)
        self.assertIn('- Publish: `' + page + '`', self.ok('render', '--profile', 'out'))
        self.ok('set', '--profile', 'out', '--field', 'PUBLISH=')
        self.assertNotIn('PUBLISH', self.ok('show', '--profile', 'out')['fields'])

    def test_compose_publish_destinations_uses_ordered_union(self):
        self.ignore_and_init()
        page = 'https://example.atlassian.net/wiki/pages/viewpage.action?pageId=123'
        repo = 'https://bitbucket.example/example-workspace/example-reports'
        self.ok('set', '--profile', 'environment', '--field', 'AWS_REGION=us-east-1',
                '--field', 'PUBLISH=' + page)
        self.ok('set', '--profile', 'application', '--field', 'REPO=repo',
                '--field', 'PUBLISH=' + json.dumps([page, repo]))
        result = self.ok('compose', '--profile', 'environment', '--profile', 'application',
                         '--into', 'combined')
        self.assertEqual(json.loads(result['fields']['PUBLISH']), [page, repo])

    def test_publish_destinations_are_validated_before_any_write(self):
        self.ignore_and_init()
        self.ok('set', '--profile', 'out', '--field', 'REPO=repo')
        before = self.store.read_bytes()
        secret = 'https://' + 'user:hunter2' + '@' + 'example.atlassian.net/wiki/spaces/OPS'
        for value in ('["a","a"]', '[]', '["<Parent page>"]', secret,
                      json.dumps(['ok', secret]), json.dumps(['d%d' % i for i in range(17)])):
            error = self.fails('set', '--profile', 'out', '--field', 'PUBLISH=' + value)
            self.assertNotIn('hunter2', error)
            self.assertEqual(before, self.store.read_bytes())

    def test_compose_channels_uses_ordered_union_and_user_list_replaces_it(self):
        self.ignore_and_init()
        self.ok('set', '--profile', 'env', '--field', 'SLACK_CHANNEL=#ops')
        self.ok('set', '--profile', 'app', '--field', 'SLACK_CHANNEL=["#app","#ops"]')
        self.ok('compose', '--profile', 'env', '--profile', 'app', '--into', 'out')
        self.assertEqual(json.loads(self.ok('show', '--profile', 'out')['fields']['SLACK_CHANNEL']),
                         ['#ops', '#app'])
        self.ok('compose', '--profile', 'env', '--profile', 'app', '--into', 'chosen',
                '--field', 'SLACK_CHANNEL=["#user-one","#user-two"]')
        task = self.root / 'TASK.md'
        task.write_text('## Resources\n- Slack channel: `#saved-one`\n'
                        '- Slack channel: `#saved-two`\n')
        self.ok('load', '--profile', 'out', '--task', str(task), '--replace')
        self.assertIn('`#saved-one`', task.read_text())
        self.assertIn('`#saved-two`', task.read_text())
        self.assertNotIn('`#ops`', task.read_text())
        self.ok('load', '--profile', 'out', '--task', str(task), '--replace',
                '--field', 'SLACK_CHANNEL=["#latest-one","#latest-two"]')
        self.assertIn('`#latest-one`', task.read_text())
        self.assertNotIn('`#saved-one`', task.read_text())
        self.assertEqual(json.loads(self.ok('show', '--profile', 'chosen')['fields']['SLACK_CHANNEL']),
                         ['#user-one', '#user-two'])

    def test_slack_arrays_are_validated_before_any_write(self):
        self.ignore_and_init()
        bad = ['[]', '[1]', '[null]', '["#one","#one"]', '["<channel>"]', '["#bad`name"]',
               json.dumps(['#' + str(i) for i in range(17)]),
               json.dumps(['#' + 'x' * 512]), json.dumps([chr(0xd800)]),
               json.dumps(['#' + str(i) + 'x' * 510 for i in range(16)])]
        for value in bad:
            before = self.store.read_bytes()
            self.assertIn('invalid SLACK_CHANNEL', self.fails('set', '--profile', 'channels',
                          '--field', 'SLACK_CHANNEL=' + value))
            self.assertEqual(before, self.store.read_bytes())
        self.store.write_text("PROFILE__BAD__SLACK_CHANNEL='[1]'\n")
        self.assertIn('invalid SLACK_CHANNEL', self.fails('show', '--profile', 'bad'))
        self.assertIn('invalid SLACK_CHANNEL', self.fails('render', '--profile', 'bad'))

    def test_channel_union_limit_and_near_limit_repeated_loading(self):
        self.ignore_and_init()
        values = [str(i) + 'a' * (508 + (i < 3) - len(str(i))) for i in range(16)]
        self.ok('set', '--profile', 'one', '--field', 'SLACK_CHANNEL=' +
                json.dumps(values, separators=(',', ':')))
        self.ok('set', '--profile', 'two', '--field', 'SLACK_CHANNEL=#extra')
        before = self.store.read_bytes()
        self.assertIn('invalid SLACK_CHANNEL', self.fails('compose', '--profile', 'one',
                      '--profile', 'two', '--into', 'out'))
        self.assertEqual(before, self.store.read_bytes())
        task = self.root / 'TASK.md'
        task.write_text('## Resources\n')
        self.ok('load', '--profile', 'one', '--task', str(task))
        first = task.read_bytes()
        self.ok('load', '--profile', 'one', '--task', str(task), '--replace')
        self.assertEqual(first, task.read_bytes())

    def test_only_a_trailing_example_note_is_dropped(self):
        for line, expected in (
                ('- Label: `<x>`  (example: `a (b)`) ', '- Label: `<x>`'),
                ('- Label: `x` (examples: a) (example: b)', '- Label: `x`'),
                ('- Label: `x` (example: a) more', '- Label: `x` (example: a) more'),
                ('- Label: `x` (note)', '- Label: `x` (note)')):
            with self.subTest(line=line):
                self.assertEqual(PROFILE_ENV.without_examples(line), expected)


if __name__ == '__main__':
    unittest.main()
