"""Check the shell entry points with stub scanners and gates."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class EntryPointTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve()
        (self.root / "scripts").mkdir()

    def stub(self, path, text):
        target = self.root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text)
        target.chmod(0o755)

    def run_script(self, name, *arguments, **environment):
        shutil.copy2(ROOT / "scripts" / name, self.root / "scripts" / name)
        base = {key: value for key, value in os.environ.items() if not key.startswith("DISCLOSURE_")}
        return subprocess.run(["bash", str(self.root / "scripts" / name), *arguments], text=True,
                              capture_output=True, env=dict(base, HOME=str(self.root), **environment))

    def test_check_disclosure_scans_its_own_repository_with_private_fingerprints(self):
        self.stub("scripts/scan-secrets.sh", 'echo "secrets $1 ${GIT_DIR-unset}"\n')
        self.stub("scripts/scan-institutional-data.py",
                  "import os, sys\nprint('policy', sys.argv[2], os.environ['DISCLOSURE_PRIVATE_FINGERPRINTS'])\n")
        self.stub("private.json", "synthetic")
        result = self.run_script("check-disclosure.sh", GIT_DIR="/elsewhere",
                                 DISCLOSURE_PRIVATE_FINGERPRINTS_FILE=str(self.root / "private.json"))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.splitlines(),
                         [f"secrets {self.root} unset", f"policy {self.root} synthetic"])

    def test_check_disclosure_fails_when_either_scan_fails(self):
        for secrets, policy in ((1, 0), (0, 1)):
            with self.subTest(secrets=secrets, policy=policy):
                self.stub("scripts/scan-secrets.sh", f"exit {secrets}\n")
                self.stub("scripts/scan-institutional-data.py", f"raise SystemExit({policy})\n")
                self.assertNotEqual(self.run_script("check-disclosure.sh").returncode, 0)

    def test_quality_gate_forwards_the_repository_arguments_and_status(self):
        self.stub("skills/skill-ownership/scripts/run-skill-quality-gate.sh",
                  '#!/usr/bin/env bash\nprintf "%s\\n" "$@"\nexit 7\n')
        result = self.run_script("run-skill-quality-gate.sh", "--extra")
        self.assertEqual(result.returncode, 7)
        self.assertEqual(result.stdout.splitlines(), ["--repository", str(self.root), "--extra"])


if __name__ == "__main__":
    unittest.main()
