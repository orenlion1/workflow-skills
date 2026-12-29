# Versioning and release

The GitHub repository is `orenlion1/workflow-skills`. `VERSION` and `package.json`
hold the same stable, unprefixed SemVer. The catalog has one version and fourteen selectable native
packages. The carried Skill Ownership dependency has its own locked version.
No package registry publication or deployment is part of a release.

## Bootstrap

For this new repository only, seed `main` with README and LICENSE before branch rules exist.
Deliver the remaining setup through a squash pull request. Initialize the version to `0.1.0`
in that setup, enable required checks and immutable tag rules, then tag its verified merge
without another bump. This exception does not permit later direct default-branch writes.

## Preparation

An explicit release request authorizes the following lifecycle within its scope. Start on a clean
default branch synchronized to `origin/main`; verify the remote, authentication, tags, releases,
open PRs and live protection. Preserve unrelated work. Deliver pending authorized functionality
through its own PR before a subsequent version-preparation PR.

```sh
python3 scripts/release.py --version 0.1.1 --check
python3 scripts/release.py --version 0.1.1
bash scripts/check.sh
bash scripts/run-skill-quality-gate.sh
bash scripts/check-disclosure.sh
```

Use the next patch unless the user supplies a greater stable version. Refuse existing target
tags/releases and require the current version to match the greatest reachable stable tag.
`Tests` passes only when both the test suite and the AWS Emulator tests pass.
Commit reviewed files on `release/<version>` and open a PR. Require `Tests`, `Skill Quality Gate`,
`Secret scan`, `Institutional policy`, `Trusted institutional data`, `CodeQL` and
`SonarCloud Code Analysis` on the exact reviewed head. Re-read checks, review
threads, mergeability and protection immediately before
`gh pr merge --squash --match-head-commit <reviewed-head>`; never bypass protections.

## Tag and publication

Fast-forward main to the verified merge, rerun local checks on that clean revision and wait for
all required checks, including SonarCloud, on the merged SHA. Create an annotated tag equal to
VERSION on that SHA, push it and compare the remote tag object and peeled commit. Tags cannot be updated or deleted.
Require the push-triggered `Verify Release` and `Security` workflows to succeed on the exact
tag and SHA. `Verify Release` validates metadata, package boundaries, tests and the skill gate.

Create a draft with `gh release create --verify-tag --generate-notes --draft`; curate concise
notes from the actual tag range using a notes file. Use title `Workflow Skills <version>` and
end with `Full Changelog: https://github.com/orenlion1/workflow-skills/compare/<old>...<new>`.
For 0.1.0 use `https://github.com/orenlion1/workflow-skills/commits/0.1.0` instead.
Publish only after draft verification. Read back the exact tag, title, target, body, publication
timestamp, `isDraft: false` and `isPrerelease: false`. Never move a failed published tag; fix
forward with a new version. Report PR/head, merge/tag/peeled SHAs, checks and release URL.

The institutional-policy scanner always runs with the checked-in policy. Existing approved
local private fingerprints add coverage when available; no private value is required or copied
from another repository by this release contract. Gitleaks scans complete reachable history.
