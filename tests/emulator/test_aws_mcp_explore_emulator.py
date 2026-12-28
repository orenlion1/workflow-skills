"""Run aws_mcp_explore.py and its pinned MCP server against a local AWS Emulator.

Needs Linux, .github/emulator-requirements.txt and AWS_EMULATOR_BIN. Nothing here calls AWS.
"""
from contextlib import redirect_stdout
import importlib.util
import io
import json
import os
from pathlib import Path
import socket
import subprocess
import tempfile
import time
import unittest
import uuid
from unittest.mock import patch

import boto3
from botocore.config import Config

SPEC = importlib.util.spec_from_file_location(
    "aws_mcp_explore", Path(__file__).parents[2] / "skills/aws-mcp/scripts/aws_mcp_explore.py")
explorer = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(explorer)
SERVER_ENVIRONMENT = explorer.server_environment
REGION, ACCOUNT, ROLE = "us-east-1", "0" * 12, "operations"
SSO_ROLE = "AWSReservedSSO_" + ROLE + "_0123456789abcdef"


class ExplorerEmulatorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        directory = tempfile.TemporaryDirectory()
        cls.addClassCleanup(directory.cleanup)
        cls.root = Path(directory.name)
        with socket.socket() as probe:
            probe.bind(("localhost", 0))
            port = str(probe.getsockname()[1])
        # A fresh environment: no ambient AWS profile, credential or endpoint can be used.
        base = {key: os.environ[key] for key in ("PATH", "LANG") if key in os.environ}
        base["HOME"] = str(cls.root)
        log = (cls.root / "emulator.log").open("w")
        cls.addClassCleanup(log.close)
        process = subprocess.Popen(
            [os.environ["AWS_EMULATOR_BIN"], "-p", port, "--telemetry", "off", "--idle-timeout", "300"],
            env=base, stdout=log, stderr=subprocess.STDOUT)
        cls.addClassCleanup(process.wait, 30)
        cls.addClassCleanup(process.terminate)
        home = cls.root / ".aws/emulator" / port
        cls.url = "https://localhost:" + port
        deadline = time.monotonic() + 60
        while True:
            try:
                socket.create_connection(("localhost", int(port)), 1).close()
                if (home / "emulator_credentials").is_file():
                    break
            except OSError:
                pass
            if process.poll() is not None or time.monotonic() > deadline:
                raise RuntimeError("emulator did not start: " + (cls.root / "emulator.log").read_text())
            time.sleep(0.2)
        cls.environment = dict(
            base, AWS_CONFIG_FILE=str(cls.root / "config"), AWS_CA_BUNDLE=str(home / "ca.pem"),
            AWS_SHARED_CREDENTIALS_FILE=str(home / "emulator_credentials"), AWS_EC2_METADATA_DISABLED="true")
        with patch.dict(os.environ, dict(cls.environment, AWS_CONFIG_FILE=str(home / "config")), clear=True):
            cls.seed()
        (cls.root / "TASK.md").write_text(
            "## Resources\n- AWS account: `emulated`\n- AWS region: `" + REGION + "`\n")

    @classmethod
    def client(cls, service):
        return boto3.client(service, region_name=REGION, endpoint_url=cls.url,
                            config=Config(inject_host_prefix=False))

    @classmethod
    def seed(cls):
        cls.logs, cls.ecr, sts, iam = map(cls.client, ("logs", "ecr", "sts", "iam"))
        trust = {"Version": "2012-10-17", "Statement": [{
            "Effect": "Allow", "Action": "sts:AssumeRole",
            "Principal": {"AWS": sts.get_caller_identity()["Arn"]}}]}
        role = iam.create_role(RoleName=SSO_ROLE, AssumeRolePolicyDocument=json.dumps(trust))
        iam.attach_role_policy(RoleName=SSO_ROLE, PolicyArn="arn:aws:iam::aws:policy/AdministratorAccess")
        (cls.root / "config").write_text(
            "[profile emulated]\nregion=" + REGION + "\nrole_arn=" + role["Role"]["Arn"]
            + "\nrole_session_name=user\nsource_profile=default\n")
        cls.ecr.create_repository(repositoryName="app")
        for name in ("/app", "/page-1", "/page-2"):
            cls.logs.create_log_group(logGroupName=name)
        cls.logs.create_log_stream(logGroupName="/app", logStreamName="stream")
        cls.now = int(time.time())
        cls.logs.put_log_events(logGroupName="/app", logStreamName="stream", logEvents=[
            {"timestamp": cls.now * 1000 - 1000 + index, "message": "SENSITIVE-" + str(index)}
            for index in range(3)])

    def emulator_environment(self, *arguments):
        """Send the real child environment to the emulator; the explorer has no such option."""
        environment = SERVER_ENVIRONMENT(*arguments)
        # This flag also suppresses AWS_ENDPOINT_URL. STS AssumeRole needs the endpoint too.
        self.assertEqual(environment.pop("AWS_IGNORE_CONFIGURED_ENDPOINT_URLS"), "true")
        return dict(environment, AWS_ENDPOINT_URL=self.url, AWS_EC2_METADATA_DISABLED="true")

    def explore(self, commands, account=ACCOUNT, role=ROLE):
        """Run the real CLI entry point; return its error, receipt and progress lines."""
        plan, output = self.root / (self.id() + ".plan"), self.root / (self.id() + ".json")
        plan.write_text(json.dumps(commands))
        output.unlink(missing_ok=True)
        argv = ["aws_mcp_explore.py", "--task", str(self.root / "TASK.md"), "--profile", "emulated",
                "--region", REGION, "--expected-account", account, "--expected-role", role,
                "--plan", str(plan), "--output", str(output)]
        error, printed = None, io.StringIO()
        with patch.dict(os.environ, self.environment, clear=True), patch("sys.argv", argv), \
                patch.object(explorer, "server_environment", self.emulator_environment), \
                redirect_stdout(printed):
            try:
                explorer.main()
            except (Exception, SystemExit) as caught:
                error = caught
        return error, json.loads(output.read_text()), printed.getvalue()

    @staticmethod
    def payload(receipt, index):
        record = receipt["results"][index]["response"]["structuredContent"]["result"][0]
        return json.loads(record["response"]["as_json"])

    SUCCEEDS = [
        "aws logs describe-log-groups", "aws logs describe-log-streams --log-group-name /app",
        "aws logs filter-log-events --log-group-name /app --filter-pattern NOMATCH",
        "aws ecr describe-repositories --repository-names app",
        "aws ecr describe-images --repository-name app", "aws eks list-clusters",
        "aws ec2 describe-instances", "aws cloudtrail lookup-events --max-items 5"]
    FAILS = [
        "aws ecr describe-repositories --repository-names missing",
        "aws eks describe-cluster --name missing", "aws eks list-updates --name missing",
        "aws eks describe-update --name missing --update-id " + str(uuid.uuid4())]

    def test_successful_and_empty_reads(self):
        error, receipt, _ = self.explore(self.SUCCEEDS)
        self.assertIsNone(error)
        self.assertEqual(receipt["failed_reads"], [])
        self.assertEqual(len(receipt["results"]), len(self.SUCCEEDS) + 1)
        self.assertEqual(self.payload(receipt, 3)["events"], [])
        self.assertEqual(self.payload(receipt, 4)["repositories"][0]["repositoryName"], "app")

    def test_reads_stop_at_the_result_limit_and_say_so(self):
        groups = "aws logs describe-log-groups"
        error, receipt, printed = self.explore([groups + " --limit 2", groups + " --max-items 2", groups])
        self.assertIsNone(error)
        self.assertEqual([len(self.payload(receipt, index)["logGroups"]) for index in (1, 2, 3)], [2, 2, 3])
        self.assertEqual(receipt["truncated_reads"], [1, 2])
        self.assertEqual(printed.count("(more results remain)"), 2)
        with patch.object(explorer, "DEFAULT_RESULTS", 1):
            _, receipt, _ = self.explore([groups])
        self.assertEqual(len(self.payload(receipt, 1)["logGroups"]), 1)
        self.assertEqual(receipt["truncated_reads"], [1])

    def test_failed_reads_are_all_attempted_and_reported(self):
        error, receipt, printed = self.explore(self.FAILS)
        self.assertIsInstance(error, SystemExit)
        self.assertEqual(receipt["failed_reads"], [1, 2, 3, 4])
        self.assertEqual(printed.count("(read failed)"), 4)

    def test_wrong_identity_stops_before_the_plan(self):
        for account, role in (("1" * 12, ROLE), (ACCOUNT, "developer")):
            with self.subTest(account=account, role=role):
                error, receipt, _ = self.explore(["aws eks list-clusters"], account, role)
                self.assertIsNotNone(error)
                self.assertEqual(len(receipt["results"]), 1)

    def test_log_query_returns_only_the_reviewed_fields(self):
        error, receipt, _ = self.explore([
            "aws logs start-query --log-group-name /app --start-time " + str(self.now - 600)
            + " --end-time " + str(self.now + 600) + " --query-string 'fields @message | display @timestamp'"])
        self.assertIsNone(error)
        query = self.payload(receipt, 1)["queryId"]
        for _ in range(20):
            error, receipt, _ = self.explore(["aws logs get-query-results --query-id " + query])
            self.assertIsNone(error)
            result = self.payload(receipt, 1)
            if result["status"] == "Complete":
                break
            time.sleep(0.5)
        self.assertEqual(len(result["results"]), 3)
        fields = {cell["field"] for row in result["results"] for cell in row}
        self.assertLessEqual(fields, {"@timestamp", "@ptr"})
        self.assertNotIn("SENSITIVE", json.dumps(receipt))

    def test_server_refuses_a_write_even_if_the_allowlist_admits_it(self):
        with patch.object(explorer, "READS", explorer.READS | {("ecr", "create-repository")}):
            error, receipt, _ = self.explore(["aws ecr create-repository --repository-name forbidden"])
        self.assertIsInstance(error, SystemExit)
        self.assertEqual(receipt["failed_reads"], [1])
        names = [item["repositoryName"] for item in self.ecr.describe_repositories()["repositories"]]
        self.assertEqual(names, ["app"])

    def test_every_allowlisted_read_is_exercised(self):
        elsewhere = {("sts", "get-caller-identity"), ("logs", "start-query"), ("logs", "get-query-results")}
        covered = {tuple(command.split()[1:3]) for command in self.SUCCEEDS + self.FAILS}
        self.assertEqual(covered | elsewhere, explorer.READS)


if __name__ == "__main__":
    unittest.main()
