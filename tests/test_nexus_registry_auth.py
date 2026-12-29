"""Verify Nexus authentication with synthetic inputs and mocked responses."""
import base64
import contextlib
import hashlib
import importlib.util
import io
import json
import os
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


NEXUS_ORIGIN = "https://nexus.example.com"
DOCKER_ORIGIN = "https://docker.example.com:5000"
LOGIN = "username=fixture\npassword=placeholder\n"
APPROVED = f"{LOGIN}url={NEXUS_ORIGIN}\nurl={DOCKER_ORIGIN}\n"


class NexusAuthTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.workspace = root / "workspace"
        self.workspace.mkdir()
        self.enterContext(contextlib.chdir(self.workspace))

    def secrets(self, text, mode=0o600):
        directory = tempfile.TemporaryDirectory(dir=self.workspace)
        self.addCleanup(directory.cleanup)
        path = Path(directory.name) / ".secrets"
        path.write_text(text)
        path.chmod(mode)
        return path

    def run_main(self, path, *arguments):
        """Return the exit status, the text shown and every request the helper tried to send."""
        sent, shown = [], io.StringIO()

        def request(opener, url, accept, authorization=None):
            sent.append((url, authorization))
            return 401, b""

        with (patch.object(NEXUS, "request", request),
              patch("sys.argv", ["nexus_auth.py", "--secrets-file", str(path), *arguments]),
              contextlib.redirect_stdout(shown), contextlib.redirect_stderr(shown)):
            return NEXUS.main(), shown.getvalue(), sent

    def test_reads_literal_secret_without_shell_expansion(self):
        path = self.secrets(
            f"username=fixture\npassword='literal $HOME = # value'\nurl={NEXUS_ORIGIN}\n")
        auth, approved = NEXUS.credentials(path)
        self.assertEqual(base64.b64decode(auth.split()[1]), b"fixture:literal $HOME = # value")
        self.assertEqual(approved, {("nexus.example.com", 443)})
        path.write_text(APPROVED + "password=duplicate\n")
        with self.assertRaises(NEXUS.ProbeError):
            NEXUS.credentials(path)

    def test_rejects_paths_outside_the_working_directory_and_symlinks(self):
        path = self.secrets(APPROVED)
        outside = self.workspace.parent / ".secrets"
        outside.write_text(APPROVED)
        outside.chmod(0o600)
        Path("link").symlink_to(path)
        Path("alias").symlink_to(path.parent, target_is_directory=True)
        for candidate in (outside, Path("../.secrets"), Path("link"), Path("alias/.secrets"),
                          path.parent / ".." / path.parent.name / ".secrets"):
            with self.subTest(candidate=candidate):
                status, _, sent = self.run_main(candidate, "--repository-url", NEXUS_ORIGIN)
                self.assertEqual((status, sent), (2, []))

    def test_default_file_in_the_working_directory(self):
        self.secrets(APPROVED).rename(".secrets")
        with (patch("sys.argv", ["nexus_auth.py", "--repository-url", NEXUS_ORIGIN]),
              patch.object(NEXUS, "request", return_value=(401, b"")) as request,
              contextlib.redirect_stdout(io.StringIO())):
            self.assertEqual(NEXUS.main(), 1)
            self.assertEqual(request.call_count, 2)

    def test_selection_requires_an_exact_name_and_a_regular_file(self):
        path = self.secrets(APPROVED)
        for candidate in (path.parent, path.with_name(".secret"), path.with_name(".SECRETS")):
            with self.subTest(candidate=candidate), self.assertRaises(NEXUS.ProbeError):
                NEXUS.credentials(candidate)

    def test_relative_and_absolute_local_paths_use_the_same_private_file(self):
        path = self.secrets(APPROVED)
        self.assertEqual(NEXUS.credentials(path.relative_to(self.workspace)), NEXUS.credentials(path))

    def test_unapproved_origins_get_no_request(self):
        digest = "image@sha256:" + "a" * 64
        nexus = ("--repository-url", "https://nexus.example.com")
        for arguments in (("--repository-url", "https://attacker.example.net"),
                          ("--repository-url", "https://nexus.example.com:8443"),
                          ("--repository-url", "https://nexus.example.com.attacker.example.net"),
                          (*nexus, "--registry-url", "https://attacker.example.net", "--image", digest),
                          (*nexus, "--registry-url", "https://docker.example.com", "--image", digest)):
            with self.subTest(arguments=arguments):
                status, shown, sent = self.run_main(self.secrets(APPROVED), *arguments)
                self.assertEqual((status, sent), (2, []))
                self.assertIn("not approved", shown)
                self.assertNotIn("placeholder", shown)

    def test_approved_origins_ignore_case_and_the_default_port(self):
        digest = "image@sha256:" + "a" * 64
        status, _, sent = self.run_main(
            self.secrets(APPROVED), "--repository-url", "https://NEXUS.example.com:443/",
            "--registry-url", "https://docker.example.com:5000", "--image", digest)
        self.assertEqual(status, 1)
        self.assertEqual([authorization is not None for _, authorization in sent], [False, True] * 2)

    def test_credentials_without_an_approved_origin_are_refused(self):
        lines = ["", "url=http://nexus.example.com", f"url={NEXUS_ORIGIN}/path", "url=https://*.example.com"]
        for line in lines:
            with self.subTest(line=line):
                status, _, sent = self.run_main(
                    self.secrets(LOGIN + line), "--repository-url", "https://nexus.example.com")
                self.assertEqual((status, sent), (2, []))

    @unittest.skipUnless(hasattr(os, "getuid"), "POSIX file permissions")
    def test_credentials_other_users_can_reach_are_refused(self):
        for mode in (0o640, 0o604, 0o620, 0o644):
            with self.subTest(mode=oct(mode)), self.assertRaisesRegex(NEXUS.ProbeError, "chmod 600"):
                NEXUS.credentials(self.secrets(APPROVED, mode))
        path = self.secrets(APPROVED)
        with patch.object(NEXUS.os, "getuid", return_value=os.getuid() + 1), \
                self.assertRaises(NEXUS.ProbeError):
            NEXUS.credentials(path)

    @unittest.skipUnless(hasattr(os, "mkfifo"), "POSIX named pipes")
    def test_a_named_pipe_is_refused_without_waiting(self):
        path = self.secrets(APPROVED).with_name("pipe")
        os.mkfifo(path, 0o600)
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
