"""Verify Nexus authentication with synthetic inputs and mocked responses."""
import base64
import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from urllib.parse import urlunsplit
from unittest.mock import patch

SCRIPT = (Path(__file__).resolve().parents[1] / "skills" / "nexus-registry-auth"
          / "scripts" / "nexus_auth.py")
SPEC = importlib.util.spec_from_file_location("nexus_auth", SCRIPT)
NEXUS = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(NEXUS)


class NexusAuthTests(unittest.TestCase):
    def test_reads_literal_secret_without_shell_expansion(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / ".secrets"
            path.write_text("username=fixture\npassword='literal $HOME = # value'\n")
            auth = NEXUS.credentials(path)
            self.assertEqual(base64.b64decode(auth.split()[1]), b"fixture:literal $HOME = # value")
            path.write_text("username=fixture\npassword=placeholder\npassword=duplicate\n")
            with self.assertRaises(NEXUS.ProbeError):
                NEXUS.credentials(path)

    def test_origin_and_manifest_validate_before_requests(self):
        userinfo_url = urlunsplit(("https", "name@example.com", "", "", ""))
        for url in ("http://example.com", userinfo_url, "https://example.com/path"):
            with self.subTest(url=url), self.assertRaises(NEXUS.ProbeError):
                NEXUS.origin(url)
        with self.assertRaises(NEXUS.ProbeError):
            NEXUS.image_path("../image@sha256:" + "a" * 64)
        digest = "sha256:" + "a" * 64
        self.assertEqual(NEXUS.image_path(f"group/image@{digest}"),
                         (f"/v2/group/image/manifests/{digest}", digest))

    def test_catalog_verifies_only_a_credentialed_access_difference(self):
        data = json.dumps([{"name": "fixture", "format": "docker"}]).encode()
        for prior, verified in (((200, b"[]"), True), ((200, data), False), ((503, b""), False)):
            with self.subTest(prior=prior), patch.object(
                    NEXUS, "request", side_effect=[prior, (200, data)]):
                result = NEXUS.check_catalog(None, "https://example.com", "authorization-fixture")
                self.assertEqual(result["verified"], verified)
                self.assertEqual(result["dockerRepositoryCount"], 1)
                self.assertNotIn("fixture", json.dumps(result))

    def test_manifest_checks_actual_digest_and_anonymous_status(self):
        body = b'{"schemaVersion":2}'
        digest = "sha256:" + hashlib.sha256(body).hexdigest()
        path = "/v2/group/image/manifests/" + digest
        for anonymous, payload, verified in ((401, body, True), (200, body, False),
                                             (401, b"wrong", False)):
            with self.subTest(anonymous=anonymous, payload=payload), patch.object(
                    NEXUS, "request", side_effect=[(anonymous, b""), (200, payload)]):
                result = NEXUS.check_manifest(
                    None, "https://example.com", path, digest, "authorization-fixture")
                self.assertEqual(result["verified"], verified)

    def test_redirects_are_declined(self):
        handler = NEXUS.NoRedirect()
        self.assertIsNone(handler.redirect_request(None, None, 302, "", {},
                                                   "https://other.example.com"))
