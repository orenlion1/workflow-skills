"""Exercise portable timeline examples even in a receiver without a report generator."""
import importlib.util
from pathlib import Path
import re
import unittest

from markdown_it import MarkdownIt


SKILL = Path(__file__).resolve().parents[1] / 'skills/publish-it'
CONTRACT = (SKILL / 'references/timelines.md').read_text()
CSS = (SKILL / 'assets/timeline.css').read_text()
SPEC = importlib.util.spec_from_file_location(
    'portable', SKILL / 'scripts/package_confluence_html.py')
portable = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(portable)


class PublicationTimelines(unittest.TestCase):
    def test_every_surface_loads_the_same_contract(self):
        self.assertIn('(references/timelines.md)', (SKILL / 'SKILL.md').read_text())
        for name in ('confluence-publication', 'confluence-html-only', 'grafana-pages-publication',
                     'html-packaging', 'pdf-anchoring'):
            text = (SKILL / 'references' / (name + '.md')).read_text()
            self.assertIn('(timelines.md)', text, name)
        self.assertIn('(../assets/timeline.css)', CONTRACT)
        for kind in ('human', 'status', 'automated', 'record'):
            self.assertIn('timeline-' + kind, CONTRACT)
            self.assertIn('var(--' + kind + ')', CSS)
        self.assertIn('break-inside: avoid', CSS)
        self.assertIn('break-after: avoid', CSS)

    def test_native_example_has_visible_connectors_and_real_links(self):
        source = re.search(r'```markdown\n(.*?)```', CONTRACT, re.S)[1]
        rendered = MarkdownIt('commonmark', {'html': False}).render(source)
        self.assertEqual(rendered.count('●'), 2)
        self.assertRegex(rendered, r'<br />\s*│<br />')
        self.assertEqual(re.findall(r'href="([^"]+)"', rendered), ['#request', '#response'])
        self.assertIn('<strong>Slack</strong>', rendered)
        self.assertIn('<strong>Incident status</strong>', rendered)

    def test_portable_contents_and_remediation_permalinks_are_preserved(self):
        source = ('<nav class="report-section-menu" aria-label="In this report">'
                  '<details open><summary>In this report</summary>'
                  '<details><summary>Supporting sections</summary><ul>'
                  '<li><a href="#remediation-test-capacity">Capacity</a></li></ul></details></details></nav>'
                  '<table><tbody><tr id="remediation-test-capacity">'
                  '<td><a href="#remediation-test-capacity" aria-label="Link to test capacity">#</a>'
                  '</td></tr></tbody></table>')
        parser = portable.PackageHTML(SKILL / 'report.html', [SKILL])
        parser.feed(source)
        parser.close()
        self.assertEqual(''.join(parser.parts), source)

    def test_portable_markup_preserves_semantics_without_accepting_custom_styles(self):
        source = re.search(r'```html\n(.*?)```', CONTRACT, re.S)[1]
        chart = '<details class="timeline-chart"><summary>Show chart</summary>Rate</details>'
        parser = portable.PackageHTML(SKILL / 'report.html', [SKILL])
        parser.feed(source + chart)
        parser.close()
        self.assertEqual(''.join(parser.parts), source + chart)
        for unsafe in ('<style>' + CSS + 'body{display:none}</style>',
                       '<summary onclick="run()">Chart</summary>', '<caption style="display:none">'):
            with self.assertRaises(ValueError):
                portable.PackageHTML(SKILL / 'report.html', [SKILL]).feed(unsafe)
