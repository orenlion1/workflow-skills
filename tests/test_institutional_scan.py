"""Regression tests with synthetic fingerprints only."""
import hashlib
import json
import os
from pathlib import Path
import runpy
import unittest
from unittest.mock import patch


SCAN = runpy.run_path(str(Path(__file__).resolve().parents[1] / 'scripts/scan-institutional-data.py'))
RULE = 'institution-fingerprint'


def fingerprint(value, **options):
    return {'length': len(value), 'sha256': hashlib.sha256(value.encode()).hexdigest(), **options}


def load(*entries):
    with patch.dict(os.environ, {SCAN['PRIVATE_FINGERPRINTS']: json.dumps(entries)}):
        return SCAN['load_policy'](SCAN['DEFAULT_POLICY'], require_private=True)


class MatchingTests(unittest.TestCase):
    def test_token_mode_requires_complete_alphanumeric_tokens(self):
        policy = load(fingerprint('xyz', match='token'), fingerprint('widget', match='token'))
        for text in ('preXyzPost', 'xyz2', '1xyz', 'widgets', 'myWidget', 'x y z'):
            self.assertNotIn(RULE, SCAN['content_rules'](text, policy), text)
        for text in ('xyz', 'a_XYZ-b', 'ＸＹＺ', 'a/WIDGET', 'https://example.com/%78yz'):
            self.assertIn(RULE, SCAN['content_rules'](text, policy), text)

    def test_substring_and_token_rules_coexist(self):
        policy = load(fingerprint('xyz', match='token'), fingerprint('abc'),
                      fingerprint('widget', match='substring'))
        for text in ('preAbcPost', 'a-b-c', 'myWidgetName', 'my wid-get', 'XYZ'):
            self.assertIn(RULE, SCAN['content_rules'](text, policy), text)
        self.assertNotIn(RULE, SCAN['content_rules']('preXyzPost', policy))
        both = load(fingerprint('xyz', match='token'), fingerprint('xyz'))
        self.assertIn(RULE, SCAN['content_rules']('preXyzPost', both))

    def test_invalid_matching_policy_fails_closed(self):
        for options in ({'match': 'unknown'}, {'match': None}, {'mode': 'token'}):
            with self.assertRaises(ValueError):
                load(fingerprint('xyz', **options))
