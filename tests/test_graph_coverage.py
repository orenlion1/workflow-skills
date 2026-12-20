"""Exercise the carried command without importing the host's report tooling."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / 'skills/publish-it/scripts/check_graph_coverage.py'


class GraphCoverage(unittest.TestCase):
    def setUp(self):
        target = {'datasourceUid': 'metrics', 'query': {'expr': 'sum by (site) (up)', 'range': True}}
        windows = {'first': {'from': '2026-01-01T01:00Z', 'to': '2026-01-01T03:00Z'},
                   'later': {'from': '2026-01-01T05:00Z', 'to': '2026-01-01T06:00Z'}}
        self.graph = {'source': 'panel 1', 'mode': 'live', 'target': target, 'windows': windows}
        self.inventory = {'reviewed': True, 'graphs': {'traffic': self.graph}}
        self.panel = {'mode': 'live', 'binding': 'traffic-query'}
        self.layout = {'panels': {'traffic': self.panel}, 'windows': deepcopy(windows)}
        self.bindings = {'traffic-query': dict(deepcopy(target), title='Active sites')}

    def check(self, result, strict=False):
        with tempfile.TemporaryDirectory() as tmp:
            cmd = [sys.executable, str(SCRIPT)]
            if strict:
                cmd.append('--require-reading')
            for key in ('inventory', 'layout', 'bindings'):
                data = getattr(self, key)
                if data is not None:
                    path = Path(tmp) / key
                    path.write_text(data if isinstance(data, str) else json.dumps(data))
                    cmd.extend(['--' + key, str(path)])
            run = subprocess.run(cmd, capture_output=True, text=True)
            self.assertEqual(run.returncode, result, run.stderr)
            self.assertNotIn('sum by', run.stderr + run.stdout)

    def test_live_and_linked(self):
        self.check(0)
        self.panel['mode'] = 'linked'
        self.check(1)
        self.graph['mode'] = 'linked'
        self.check(0)
        self.bindings = None
        self.check(1)

    def test_orphan_binding_and_missing_window(self):
        self.layout['windows'].pop('later')
        self.check(1)
        self.layout['windows'] = self.graph['windows']
        self.layout['panels'].clear()
        self.check(1)

    def test_wrong_target(self):
        for change in [{'datasourceUid': 'wrong'}, {'query': {'expr': 'sum by (host) (up)'}},
                       {'query': dict(self.graph['target']['query'], range=1)}, {'transform': 'sum'}]:
            with self.subTest(change=change):
                self.bindings['traffic-query'] = dict(self.graph['target'], **change)
                self.check(1)

    def test_static_requires_reviewed_reason_and_matching_graph(self):
        self.panel.clear()
        self.panel.update(mode='static', sha256='a' * 64)
        self.bindings = None
        self.check(1)
        self.graph.clear()
        self.graph.update(mode='static', source='saved figure', sha256='a' * 64)
        self.check(2)
        self.graph['reason'] = 'No supported integration'
        self.check(0)
        self.panel['sha256'] = 'b' * 64
        self.check(1)

    def test_unreviewed_empty_and_ambiguous_fail_closed(self):
        self.inventory['reviewed'] = False
        self.check(2)
        self.inventory = {'reviewed': True, 'graphs': {}}
        self.check(2)
        self.inventory = '{"graphs": {}, "graphs": {}}'
        self.check(2)

    def test_reading_survives_all_modes_and_legacy_checks(self):
        self.check(2, strict=True)
        reading = dict(measure='Series', population='Fleet', window='Rolling', limits='No duration')
        self.graph['reading'] = reading
        for mode in ('live', 'linked', 'static'):
            with self.subTest(mode=mode):
                self.panel['mode'] = self.graph['mode'] = mode
                if mode == 'static':
                    del self.panel['binding']
                    self.panel['sha256'] = self.graph['sha256'] = 'a' * 64
                    self.graph['reason'] = 'Offline'
                self.panel.pop('reading', None)
                self.check(1)
                self.panel['reading'] = dict(reading, measure='Events')
                self.check(1, strict=True)
                self.panel['reading'] = deepcopy(reading)
                self.check(0, strict=True)
        for bad in [None, {}, dict(reading, limits=' '), dict(reading, population=True)]:
            self.panel['reading'] = self.graph['reading'] = bad
            self.check(2, strict=True)
        self.graph['reading'] = reading
        self.inventory['graphs']['second'] = dict(self.graph)
        del self.inventory['graphs']['second']['reading']
        self.check(2, strict=True)
