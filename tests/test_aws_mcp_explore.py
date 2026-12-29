"""Boundary checks for the read-only investigation client (no AWS calls)."""
from argparse import Namespace
import importlib.util
import json
from pathlib import Path
import shlex
import tempfile
from types import ModuleType
import unittest
from unittest.mock import patch

SPEC = importlib.util.spec_from_file_location(
    "aws_mcp_explore", Path(__file__).parents[1] / "skills/aws-mcp/scripts/aws_mcp_explore.py")
explorer = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(explorer)


class ExplorerTests(unittest.TestCase):
    def test_log_queries_require_final_metadata_projection(self):
        for query in ("fields jsonParse(@message) as e | fields e.verb", "display @message"):
            with self.assertRaises(ValueError):
                explorer.command("aws logs start-query --query-string " + shlex.quote(query), "eu-central-1")
        explorer.command("aws logs start-query --query-string 'fields @timestamp | display @timestamp'", "eu-central-1")

    def test_log_query_projection_cannot_be_replaced(self):
        # The AWS CLI keeps the last value of a repeated option and accepts abbreviations.
        reviewed = "--query-string 'display @timestamp'"
        for extra in ("--query-string 'fields @message'", "--query-string='fields @message'",
                      "--query-str 'fields @message'", "--query-str='fields @message'",
                      "--query-language SQL", "--query-lang PPL"):
            for options in (reviewed + " " + extra, extra + " " + reviewed):
                with self.subTest(options=options), self.assertRaises(ValueError):
                    explorer.command("aws logs start-query " + options, "eu-central-1")

    def test_log_query_projection_must_be_an_active_plain_field_list(self):
        for query in ("fields @message # | display @timestamp",
                      'fields @message | filter a = "| display b"',
                      "fields @message | filter a like /| display b/", "display *"):
            with self.subTest(query=query), self.assertRaises(ValueError):
                explorer.command("aws logs start-query --query-string " + shlex.quote(query), "eu-central-1")

    def test_log_query_accepts_field_lists_and_client_side_query(self):
        result = explorer.command(
            "aws logs start-query --query queryId --query-string "
            "'filter a = \"x\" | display @timestamp, e.verb, user_name'", "eu-central-1")
        self.assertIn("display @timestamp, e.verb, user_name", result)

    def test_identity_requires_structured_exact_account_and_role(self):
        def result(account, role):
            identity = {"Account": account, "Arn": "arn:aws:sts::" + account + ":assumed-role/AWSReservedSSO_" + role + "_0123456789abcdef/user"}
            return {"structuredContent": {"result": [{"response": {
                "status_code": 200, "error": None, "as_json": json.dumps(identity)}}]}}
        # Clearly synthetic values; keep account-like literals out of public fixtures.
        account, other_account = "0" * 12, "1" * 12
        explorer.verify_identity(result(account, "operations"), account, "operations")
        for data in (result(other_account, "operations"), result(account, "developer"),
                     result(account, "operations_admin"),
                     {"isError": True, "content": account + " operations"}):
            with self.assertRaises(ValueError):
                explorer.verify_identity(data, account, "operations")

    def test_failed_reads_are_detected_without_is_error(self):
        def data(**record):
            return {"isError": False, "structuredContent": {"result": [record]}}
        self.assertFalse(explorer.failed_read(data(response={"status_code": 200, "error": None})))
        for failed in (data(error="denied by security policy"), data(),
                       data(response={"status_code": 404, "error": "missing"}),
                       {"isError": True}, {"isError": False, "structuredContent": None}):
            with self.subTest(data=failed):
                self.assertTrue(explorer.failed_read(failed))

    def test_every_read_has_a_result_limit(self):
        for options, limit in (("", 100), ("--max-items 5", 5), ("--limit=7", 7), ("--max-results 500", 500),
                               ("--limit 5000", 1000), ("--limit 50 --max-items 5", 5), ("--max-items 0", 1),
                               ("--filter-pattern '--limit 5'", 100)):
            with self.subTest(options=options):
                command = explorer.command("aws logs filter-log-events " + options, "eu-central-1")
                self.assertEqual(explorer.result_limit(command), limit)

    def test_truncated_reads_are_detected(self):
        def data(body):
            return {"structuredContent": {"result": [{"response": {"as_json": body}}]}}
        self.assertTrue(explorer.truncated_read(data(json.dumps({"logGroups": [], "pagination_token": "x"}))))
        for complete in (data(json.dumps({"logGroups": []})), data(None), data("[]"), {"structuredContent": None}):
            with self.subTest(data=complete):
                self.assertFalse(explorer.truncated_read(complete))

    def test_requires_the_task_profile_and_region(self):
        task = "## Resources\n- AWS account: `prod`\n- AWS region: `eu-central-1`\n"
        self.assertEqual(explorer.scope(task, "prod", "eu-central-1"), None)
        for profile, region in [("default", "eu-central-1"), ("prod", "us-east-1")]:
            with self.assertRaises(ValueError):
                explorer.scope(task, profile, region)

    def test_duplicate_scope_fails_closed(self):
        task = "## Resources\n- AWS account: `prod`\n- AWS account: `other`\n- AWS region: `eu-central-1`\n"
        with self.assertRaises(ValueError):
            explorer.scope(task, "prod", "eu-central-1")

    def test_refuses_mutations_region_overrides_and_file_loading(self):
        for command in ["aws eks delete-cluster --name x", "aws eks list-clusters --region us-east-1",
                        "aws eks describe-cluster --cli-input-json file:///tmp/input",
                        "aws eks list-clusters; aws s3 ls", "aws eks list-clusters --endpoint-url https://example.com"]:
            with self.assertRaises(ValueError, msg=command):
                explorer.command(command, "eu-central-1")

    def test_adds_authorized_region_and_preserves_quoted_query(self):
        result = explorer.command("aws eks list-clusters --query 'clusters'", "eu-central-1")
        self.assertEqual(result, "aws eks list-clusters --query clusters --region eu-central-1 --output json")

    def test_refuses_abbreviated_identity_and_transport_overrides(self):
        for option in ("--prof other", "--reg us-east-1", "--endp https://example.com",
                       "--cli-in {}", "--no-sig", "--no-ver"):
            with self.assertRaises(ValueError, msg=option):
                explorer.command("aws eks list-clusters " + option, "eu-central-1")

    def test_server_environment_ignores_configured_endpoints(self):
        """A shared config file can set endpoint_url, which could forge identity and evidence."""
        environment = explorer.server_environment(
            "example", "eu-central-1", {"HOME": "/home/example-user", "AWS_CONFIG_FILE": "/tmp/config", "OTHER": "x"})
        self.assertEqual(environment["AWS_IGNORE_CONFIGURED_ENDPOINT_URLS"], "true")
        self.assertEqual(environment["READ_OPERATIONS_ONLY"], "true")
        self.assertEqual(environment["AWS_CONFIG_FILE"], "/tmp/config")
        self.assertNotIn("OTHER", environment)

    def test_server_environment_refuses_ambient_overrides(self):
        for key in ("AWS_ACCESS_KEY_ID", "AWS_SESSION_TOKEN", "AWS_ENDPOINT_URL", "AWS_ENDPOINT_URL_STS",
                    "AWS_MCP_PROXY_PROFILES"):
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "override"):
                explorer.server_environment("example", "eu-central-1", {key: "value"})

    def test_receipt_is_saved_when_the_reads_fail(self):
        async def fail(args, commands, env, receipt):
            receipt["results"].append("partial")
            raise TimeoutError

        modules = {name: ModuleType(name) for name in ("mcp", "mcp.client", "mcp.client.stdio")}
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "TASK.md").write_text(
                "## Resources\n- AWS account: `example`\n- AWS region: `eu-central-1`\n")
            (root / "plan.json").write_text('["aws eks list-clusters"]')
            args = Namespace(task=root / "TASK.md", plan=root / "plan.json", output=root / "out.json",
                             profile="example", region="eu-central-1")
            with patch.dict("sys.modules", modules), patch.dict("os.environ", {}, clear=True), \
                    patch.object(explorer, "explore", fail), self.assertRaises(TimeoutError):
                explorer.run(args)
            receipt = json.loads(args.output.read_text())
            self.assertEqual(args.output.stat().st_mode & 0o777, 0o600)
        self.assertEqual(receipt["failure_type"], "TimeoutError")
        self.assertEqual(receipt["results"], ["partial"])
        self.assertIn("finished_at", receipt)


if __name__ == "__main__":
    unittest.main()
