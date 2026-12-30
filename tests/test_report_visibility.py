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
globalThis.window = {scrollY: 0, innerHeight: 800, scrollTo() { this.scrollY = 0; }};
let top = 40, tabTop = 0;
const rect = () => ({top: top - window.scrollY});
const button = {
  checkVisibility: () => true, getClientRects: () => [1], matches: () => false,
  click: () => { open = !open; }, getAttribute: () => String(open)
};
const row = {checkVisibility: () => open && nested, getClientRects: () => [1], innerText: 'Team totals'};
row.closest = row.querySelector = () => null;
const tab = {...button, getBoundingClientRect: () => ({top:tabTop - window.scrollY}), matches: () => true, hash: '#evidence', click() {}};
globalThis.location = {hash: '#evidence'};
let controls = [button];
let offset = 0, wrap = false, missing = false, closedOffset = 0;
const link = {checkVisibility: () => true, getClientRects: () => [{
  left: 65 + offset + (open ? 0 : closedOffset), top: wrap ? 40 : 20, bottom: wrap ? 60 : 40
}]};
button.closest = () => ({getBoundingClientRect: rect, querySelector: () => link, querySelectorAll: () => missing ? [] : [link], matches: () => false});
globalThis.getComputedStyle = () => ({paddingLeft: '8px'});
globalThis.document = {createRange: () => ({
  selectNodeContents() {}, setEndBefore() {},
  getClientRects: () => [{width: 300, right: 300, top: 0, bottom: 20}, {width: 65, right: 65, top: 20, bottom: 40}]
}), querySelectorAll: s => s.startsWith('details >') ? controls :
  s === 'tab' ? [tab] : s === 'button' ? [button] : [row]};
const plan = [{tab:'tab',toggle:'button',content:[{selector:'tbody tr',count:1,text:'Team totals'}]}];
await assert.rejects(check(plan), /Visible content mismatch/);
open = false; nested = true;
assert.equal((await check(plan))[0].counts[0], 1);
for (const [width,height] of [[1280,800],[390,844],[320,640]]) {
  window.innerWidth = width;
  window.innerHeight = height;
  tab.click = () => { window.scrollY = height; };
  top = 2 * height;
  const [result] = await check(plan);
  assert.equal(result.screens, 2);
  assert.equal(result.expandedScreens, 2);
  top++;
  await assert.rejects(check(plan), /two viewports/);
  tabTop = top;
  top = 25;
  await assert.rejects(check(plan), /two viewports/);
  tabTop = 0;
}
window.scrollY = 0;
let activations = 0;
tab.click = () => { if (++activations === 2) top = 2000; };
await assert.rejects(check(plan), /two viewports/);
top = 40;
tab.click = () => {};
tab.matches = () => false;
tab.getAttribute = () => 'false';
plan[0].tab = ['tab'];
plan[0].arrival = true;
plan[0].permalink = 'https://example.org/pages/saved?section=totals';
link.href = 'https://example.org/pages/draft?section=totals';
await assert.rejects(check(plan), /Inactive tab/);
tab.getAttribute = () => 'true';
await assert.rejects(check(plan), /Wrong saved permalink/);
link.href = plan[0].permalink;
open = false;
await assert.rejects(check(plan), /Linked section is closed/);
open = true;
await check(plan);
delete plan[0].arrival;
delete plan[0].permalink;
tab.matches = () => true;
location.hash = '#other';
await assert.rejects(check(plan), /Inactive tab/);
location.hash = tab.hash;
for (offset of [-3, 465]) await assert.rejects(check(plan), /8px permalink gap/);
offset = 0;
wrap = true;
await assert.rejects(check(plan), /final title line/);
wrap = false;
missing = true;
await assert.rejects(check(plan), /Missing or ambiguous permalink/);
missing = false;
closedOffset = 6;
await assert.rejects(check(plan), /8px permalink gap/);
closedOffset = 0;
controls.push({matches: () => true});
await assert.rejects(check(plan), /Incomplete disclosure coverage/);
controls.pop();
await assert.rejects(check([...plan, ...plan]), /Incomplete disclosure coverage/);
row.closest = () => button;
await assert.rejects(check(plan), /Expected body content/);
row.closest = () => null;
row.querySelector = () => button;
await assert.rejects(check(plan), /Expected body content/);
row.querySelector = () => null;
plan[0].content[0].count = 2;
await assert.rejects(check(plan), /Visible content mismatch/);
"""
        subprocess.run(['node', '--input-type=module', '-e', script],
                       cwd=Path(__file__).resolve().parents[1], check=True)
