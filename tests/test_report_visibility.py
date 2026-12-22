"""Exercise the publication gate with a closed nested table and a working sibling."""
from pathlib import Path
import subprocess
import unittest


class VisibilityGate(unittest.TestCase):
    def test_requires_visible_content_on_first_expansion_and_reopen(self):
        script = """
import {checkReportVisibility as check} from './skills/publish-it/scripts/check_report_visibility.mjs';
import assert from 'node:assert/strict';
globalThis.requestAnimationFrame = fn => fn();
let open = false, nested = false;
const button = {
  checkVisibility: () => true, getClientRects: () => [1], matches: () => false,
  click: () => { open = !open; }, getAttribute: () => String(open)
};
const row = {checkVisibility: () => open && nested, getClientRects: () => [1], innerText: 'Team totals'};
globalThis.document = {querySelectorAll: s => s === 'button' ? [button] : [row]};
const plan = [{toggle:'button',content:[{selector:'tbody tr',count:1,text:'Team totals'}]}];
await assert.rejects(check(plan), /Visible content mismatch/);
open = false; nested = true;
assert.equal((await check(plan))[0].counts[0], 1);
plan[0].content[0].count = 2;
await assert.rejects(check(plan), /Visible content mismatch/);
"""
        subprocess.run(['node', '--input-type=module', '-e', script],
                       cwd=Path(__file__).resolve().parents[1], check=True)
