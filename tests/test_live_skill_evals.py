"""Keep the paid live evals manual, limited to main, and the only user of their key."""
import json
from pathlib import Path
import re
import subprocess
import unittest

WORKFLOWS = Path(__file__).resolve().parents[1] / ".github/workflows"
RELAY = WORKFLOWS.parent / "skill-eval-image/relay.mjs"
KEY = "secrets.ANTHROPIC_API_KEY"


class LiveSkillEvalTests(unittest.TestCase):
    def setUp(self):
        self.text = (WORKFLOWS / "live-skill-evals.yml").read_text()

    def test_only_a_manual_run_on_main_can_start(self):
        triggers = self.text.split("\non:\n", 1)[1].split("\nconcurrency:", 1)[0]
        self.assertEqual(re.findall(r"^  (\w+):", triggers, re.M), ["workflow_dispatch"])
        self.assertIn("if: github.ref == 'refs/heads/main'", self.text)
        self.assertIn("environment: skill-evals", self.text)

    def test_only_the_relay_receives_the_key(self):
        users = [path.name for path in WORKFLOWS.glob("*.yml") if KEY in path.read_text()]
        self.assertEqual(users, ["live-skill-evals.yml"])
        steps = [step for step in self.text.split("\n      - ") if KEY in step]
        self.assertEqual(len(steps), 1)
        self.assertIn("relay.mjs", steps[0])
        self.assertNotIn("--execute-behavioral", steps[0])

    def test_relay_replaces_credentials_and_only_reaches_the_messages_api(self):
        script = f"""
import {{ allowed, upstreamHeaders }} from {json.dumps(RELAY.as_uri())};
console.log(JSON.stringify([
  upstreamHeaders({{'x-api-key': 'dummy', authorization: 'dummy', cookie: 'a', host: 'evil.example.org',
    'content-type': 'application/json', 'anthropic-version': '1'}}, 'real'),
  allowed('POST', '/v1/messages?beta=true'), allowed('POST', '/v1/messages/count_tokens'),
  allowed('GET', '/v1/messages'), allowed('POST', '/v1/files'), allowed('POST', '/v1/messages/../files'),
  allowed('POST', 'http://evil.example.org/v1/messages')]))"""
        result = json.loads(subprocess.check_output(["node", "--input-type=module", "-e", script], text=True))
        self.assertEqual(result[0], {"content-type": "application/json", "anthropic-version": "1",
                                     "host": "api.anthropic.com", "x-api-key": "real"})
        self.assertEqual(result[1:], [True, True, False, False, False, False])

    def test_input_reaches_the_shell_only_through_the_environment(self):
        uses = [line.strip() for line in self.text.splitlines() if "inputs.skill" in line]
        self.assertEqual(set(uses), {"SKILL: ${{ inputs.skill }}"})


if __name__ == "__main__":
    unittest.main()
