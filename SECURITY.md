# Security Policy

## Supported versions

Only the latest release receives security fixes.

## Reporting a vulnerability

Report vulnerabilities privately through
[GitHub private vulnerability reporting](https://github.com/orenlion1/workflow-skills/security/advisories/new).
Do not open a public issue, pull request or discussion for a suspected vulnerability.

Include the affected skill or script, the release or commit, reproduction steps and the impact
you observed. Never include real credentials, tokens or personal data; use placeholders.

Reports are acknowledged within 7 days. Fixes ship in a new release, with an advisory
crediting the reporter unless they ask otherwise.

## Publication checks

Enable the pre-push hook in each clone, so commits are scanned before they reach GitHub:

```sh
git config --local core.hooksPath .githooks
```

The scans block home directory paths that name a person, except placeholder accounts. Leave agent
session links out of commits and GitHub text; the GitHub text scan blocks them.

[Trusted disclosure](.github/workflows/trusted-disclosure.yml) reruns `main`'s scanners over
every pushed branch and tag, with the private fingerprints held in the protected
`disclosure-scan` environment. A change therefore cannot pass by weakening its own scanner.

## GitHub text and code scanning

[GitHub text](.github/workflows/github-text.yml) scans pull request, issue and comment text
from the owner and collaborators, plus a daily sweep that adds reviews and releases. It runs
`main`'s scanner in the protected `disclosure-scan` environment, never checks out pull request
code and never logs what matched. Text from anyone else is skipped, so nobody can test guesses
against the private fingerprints. GitHub publishes text before this scan runs, so treat it as
detection, not prevention. To locate a finding, run
`scripts/scan-github-text.py --repository OWNER/REPO --show-locations` locally.

[CodeQL](.github/workflows/codeql.yml) scans the workflows and code. The **Require CodeQL** ruleset blocks a merge
to `main` until CodeQL has analyzed the change, and while it adds an error-level alert or a
security alert rated high or critical. Dismiss a false positive on GitHub with a reason. Remove
the ruleset before making the repository private, because CodeQL may stop running there.

The workflow runs `security-and-quality` for every configured language. The
[Python queries](.github/codeql) also flag functions above 15 cognitive complexity
points and nontrivial strings used at least three times in one file. Both report
errors so the existing CodeQL rule blocks new alerts on pull requests. Review
existing alerts separately. Keep default setup off while this workflow uploads
analysis results.

The **Require SonarCloud** ruleset requires the SonarQube Cloud app's `SonarCloud Code Analysis`
check on each pull request to `main`. Review findings against the affected code and verify the
branch analysis after merging. A passing pull request only covers changes relative to its base.

Replacement refs, local secret files and any Gitleaks version other than 8.30.1 fail the scans.

## Dependabot merges

[Merge Dependabot updates](.github/workflows/merge-dependabot.yml) merges Dependabot pull requests
without a review once every check passes, including checks the branch rules don't require. It runs
only `main`'s own script, never pull request code, and refuses a pull request unless Dependabot
wrote every commit and GitHub signed it. A daily run fails, and GitHub emails the owner, when one
cannot merge. GitHub starts no push workflows for these merges, so the merged commit on `main` has
no checks of its own; a release needs its usual preparation pull request.
