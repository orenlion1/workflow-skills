"""Offline checks for dispatch_skills.py and update_skills.py."""
import contextlib
import io
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import dispatch_skills as dispatch
import update_skills as update
sys.path.pop(0)

VERSION = '1.2.3'
COMMIT = 'a' * 40


class DispatchTests(unittest.TestCase):
    def test_rejects_bad_target_configuration(self):
        for bad in ('', 'not/a-repo', 'workflow-skills', 'first,first', 'x,', '../other'):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                dispatch.targets(bad)

    @patch.object(dispatch, 'api')
    def test_requires_stable_annotated_tag_with_both_exact_runs(self, api):
        release = dict(tag_name=VERSION, published_at='today', draft=False, prerelease=False)
        tag = dict(object=dict(type='tag', sha='b' * 40))
        obj = dict(object=dict(type='commit', sha=COMMIT))
        run = dict(head_sha=COMMIT, event='push', head_branch=VERSION, conclusion='success')
        runs = dict(workflow_runs=[run])
        api.side_effect = [release, tag, obj, runs, runs]
        self.assertEqual(dispatch.verify(VERSION), COMMIT)
        for sequence in ([dict(release, draft=True)], [dict(release, prerelease=True)],
                         [dict(release, tag_name='2.0.0')], [release, obj],
                         [release, tag, obj, runs, dict(workflow_runs=[dict(run, head_sha='c' * 40)])]):
            api.side_effect = sequence
            with self.assertRaises(ValueError):
                dispatch.verify(VERSION)

    @patch.object(dispatch.time, 'sleep')
    @patch.object(dispatch, 'api')
    def test_one_failed_dispatch_does_not_skip_others_or_print_names(self, api, sleep):
        api.side_effect = [subprocess.CalledProcessError(1, 'sensitive'), dict(workflow_run_id=2),
                           dict(status='completed', event='workflow_dispatch', head_branch='main',
                                id=2, conclusion='success')]
        log = io.StringIO()
        with contextlib.redirect_stdout(log), self.assertRaisesRegex(ValueError, r'\[1\]'):
            dispatch.dispatch('sensitive,another', VERSION, COMMIT)
        self.assertNotIn('sensitive', log.getvalue())
        self.assertNotIn('another', log.getvalue())
        self.assertEqual(api.call_args.args[1], 'actions/runs/2')
        self.assertEqual(api.call_args_list[1].args[2]['inputs'], dict(version=VERSION, commit=COMMIT))


class ReceiverTests(unittest.TestCase):
    def test_drift_renames_wrong_release_and_stale_inputs_stop(self):
        plan = dict(catalog='workflow-skills', latest=VERSION, target=VERSION, commit=COMMIT,
                    drift=[], renamed={}, host_references=[], status='update-available')
        self.assertTrue(update.check_preview(plan, VERSION, COMMIT))
        self.assertFalse(update.check_preview(dict(plan, status='current'), VERSION, COMMIT))
        for key in ('latest', 'target', 'commit', 'drift', 'renamed', 'host_references', 'status'):
            with self.subTest(key=key), self.assertRaises(ValueError):
                update.check_preview({**plan, key: 'unexpected'}, VERSION, COMMIT)

    def test_missing_skipped_pending_or_failed_checks_block(self):
        for state in (None, 'skipped', 'pending', 'neutral'):
            self.assertFalse(update.checks_ready({'Tests': state} if state else {}, {'Tests'}))
        self.assertTrue(update.checks_ready({'Tests': 'success'}, {'Tests'}))
        with self.assertRaises(ValueError):
            update.checks_ready({'Tests': 'success', 'additional': 'failure'}, {'Tests'})

    def test_patch_never_accepts_unstable_versions(self):
        self.assertEqual(update.patch('1.2.99'), '1.2.100')
        for invalid in ('v1.2.3', '1.2.3-rc1', '1.02.03', '1.2.3\n'):
            with self.assertRaises(ValueError):
                update.patch(invalid)

    @patch.object(update, 'git', return_value='')
    def test_current_and_merge_only_do_not_release(self, git):
        host = update.Receiver('orenlion1/example', '', 'bot')
        host.require_main = Mock()
        host.update = Mock(side_effect=[[], ['config-manager']])
        host.deliver = Mock()
        host.publish = Mock()
        host.run(VERSION, COMMIT, 'merge-only')
        host.deliver.assert_not_called()
        host.run(VERSION, COMMIT, 'merge-only')
        host.deliver.assert_called_once()
        host.publish.assert_not_called()

    @patch.object(update, 'git', return_value='')
    @patch.object(Path, 'read_text', return_value='1.0.0')
    def test_release_only_after_both_protected_merges(self, read, git):
        host = update.Receiver('orenlion1/agent-tasks', '', 'bot')
        host.require_main = Mock()
        host.update = Mock(return_value=['config-manager'])
        host.api = Mock(return_value=dict(tag_name='1.0.0'))
        host.remote = Mock(return_value='')
        host.deliver = Mock(side_effect=['sync', 'release', 'sync', ValueError('CI')])
        host.publish = Mock()
        host.bump = Mock()
        host.run(VERSION, COMMIT, 'release')
        self.assertEqual(host.publish.call_args.args[:3], ('1.0.0', '1.0.1', 'release'))
        with self.assertRaises(ValueError):
            host.run(VERSION, COMMIT, 'release')
        host.publish.assert_called_once()
