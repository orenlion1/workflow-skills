"""Fail when a shipped script, an AWS caller or a workflow falls outside CI coverage."""
import json
from pathlib import Path
import re
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]
CALLS_AWS = re.compile(r"\bboto3\b|\bawslabs\.|amazonaws\.com|[\"']aws[\"' ]")


def carried_files():
    """Files locked to another catalog, which tests its own releases."""
    return {path for lock in (ROOT / "policy/skill-sync").glob("*.json")
            for path in json.loads(lock.read_text())["files"]}


def minimum_python():
    job = (ROOT / ".github/workflows/validate.yml").read_text().split("\n  minimum:\n", 1)[1]
    return re.search(r"python-version: *'([^']+)'", job).group(1)


def owned_scripts():
    carried = carried_files()
    paths = subprocess.check_output(
        ["git", "ls-files", "scripts/*", "skills/*/scripts/*"], cwd=ROOT, text=True).split()
    return [Path(path) for path in paths
            if path not in carried and Path(path).suffix in {".py", ".mjs", ".js", ".sh"}]


def sources(directory, pattern):
    return "\n".join(path.read_text() for path in directory.glob(pattern) if path != Path(__file__).resolve())


class CoverageGapTests(unittest.TestCase):
    def test_every_script_is_named_by_a_test_or_run_by_ci(self):
        covered = sources(ROOT / "tests", "test_*.py") + sources(ROOT / ".github/workflows", "*.yml")
        missing = [str(path) for path in owned_scripts()
                   if not re.search(r"(?<![\w-])" + re.escape(path.name) + r"|^ *import "
                                    + re.escape(path.stem) + r"\b", covered, re.M)]
        self.assertEqual(missing, [], "Add a test for each script")

    def test_every_script_that_calls_aws_has_an_emulator_test(self):
        callers = [path for path in owned_scripts() if CALLS_AWS.search((ROOT / path).read_text())]
        self.assertIn(Path("skills/aws-mcp/scripts/aws_mcp_explore.py"), callers)
        covered = sources(ROOT / "tests/emulator", "test_*.py")
        missing = [str(path) for path in callers if path.name not in covered]
        self.assertEqual(missing, [], "Add tests under tests/emulator")

    def test_required_check_depends_on_every_validation_job(self):
        workflow = (ROOT / ".github/workflows/validate.yml").read_text()
        jobs = re.findall(r"^  ([\w-]+):$", workflow.split("\njobs:\n", 1)[1], re.M)
        self.assertIn("discover -s tests/emulator", workflow)
        needs = re.search(r"^    needs: \[(.+)\]$", workflow, re.M).group(1).split(", ")
        self.assertEqual(sorted(needs), sorted(set(jobs) - {"tests"}))
        self.assertIn("= '" + " ".join(["success"] * len(needs)) + "'", workflow)

    def test_workflows_use_one_python_version_besides_the_minimum(self):
        versions = re.findall(r"python-version: *'([^']+)'", sources(ROOT / ".github/workflows", "*.yml"))
        self.assertEqual(versions.count(minimum_python()), 1)
        self.assertEqual(len(set(versions)), 2, versions)

    def test_each_skill_with_python_states_the_minimum_ci_runs(self):
        expected = f'compatibility: "Requires Python {minimum_python()}+"'
        skills = {ROOT.joinpath(*path.parts[:2], "SKILL.md") for path in owned_scripts()
                  if path.suffix == ".py" and path.parts[0] == "skills"}
        self.assertTrue(skills)
        for skill in sorted(skills):
            with self.subTest(skill=skill.parent.name):
                header = skill.read_text().split("\n---\n", 1)[0]
                self.assertEqual(re.findall(r"^compatibility:.*$", header, re.M), [expected])
        self.assertIn(f"Python {minimum_python()}+", (ROOT / "README.md").read_text())


if __name__ == "__main__":
    unittest.main()
