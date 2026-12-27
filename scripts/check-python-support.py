#!/usr/bin/env python3
"""Fail when the minimum Python that CI tests is about to lose security fixes.

The dates come from python-releases.toml in https://github.com/python/peps.
"""
import argparse
from datetime import date, timedelta
from pathlib import Path
import re
import tomllib

ROOT = Path(__file__).resolve().parents[1]
NOTICE = timedelta(days=90)


def minimum_python(workflow):
    job = workflow.split("\n  minimum:\n", 1)[1]
    return re.search(r"python-version: *'([^']+)'", job).group(1)


def check(releases, version, today):
    """Return whether the version is safe to keep, and a message."""
    end = releases["metadata"][version]["end-of-life"]
    if not isinstance(end, date):
        raise ValueError("end-of-life must be a date")
    if today < end - NOTICE:
        return True, f"Python {version} gets security fixes until {end}."
    return False, (f"Python {version} security fixes end on {end}. Raise the version in the Minimum "
                   "Python job, each skill's compatibility field and the README.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--releases", type=Path, required=True, help="path to python-releases.toml")
    args = parser.parse_args()
    version = minimum_python((ROOT / ".github/workflows/validate.yml").read_text())
    supported, message = check(tomllib.loads(args.releases.read_text()), version, date.today())
    print(message)
    raise SystemExit(0 if supported else 1)


if __name__ == "__main__":
    main()
