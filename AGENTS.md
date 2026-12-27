# Repository Policy

This document routes requests to their owners. Each owner holds its workflow, guidance, and verification; follow the owner rather than restating or overriding it here. Everything else here is policy that no owner covers, and where such a policy limits an owner, the limit holds.

## Routing

| Request | Owner |
| --- | --- |
| open-edit-close-execute | [open-edit-close-execute](skills/open-edit-close-execute/SKILL.md) |
| `hydrate task`, prepare a saved task for handoff | [Hydrate Task](skills/hydrate-task/SKILL.md) |
| config-manager | [config-manager](skills/config-manager/SKILL.md) |
| publish-it | [publish-it](skills/publish-it/SKILL.md) |
| Store selected task, report, log and asset snapshots | [Doc Storage](skills/doc-storage/SKILL.md) |
| release-it | [release-it](skills/release-it/SKILL.md) |
| workflow-artifact-naming | [workflow-artifact-naming](skills/workflow-artifact-naming/SKILL.md) |
| skill-ownership | [skill-ownership](skills/skill-ownership/SKILL.md) |
| aws-mcp | [aws-mcp](skills/aws-mcp/SKILL.md) |
| gcx-cli | [gcx-cli](skills/gcx-cli/SKILL.md) |
| rovo-dev-mcp | [rovo-dev-mcp](skills/rovo-dev-mcp/SKILL.md) |
| greenhouse-api | [greenhouse-api](skills/greenhouse-api/SKILL.md) |
| slack-mcp | [slack-mcp](skills/slack-mcp/SKILL.md) |
| Nexus Repository authentication and Docker manifest verification | [Nexus Registry Auth](skills/nexus-registry-auth/SKILL.md) |
| Token usage and effort accounting | [Token Usage](skills/token-usage/SKILL.md) |

## Required Dependencies

Use Python at the version in the [README](README.md#quick-start), Git, Bash, Node.js 22+,
GitHub CLI and Gitleaks. Required user-scoped setup is authorized within the global tooling
safeguards. Report changes and versions.

## CodeGraph

Run `codegraph init` at the verified root before inspection; use `codegraph explore` before
source searches and reads. Keep generated `.codegraph/` local and unstaged.

## Skill Quality Gate

After changing a skill or eval, run `scripts/run-skill-quality-gate.sh`. Every skill needs
3 positive triggers, 2 negatives and a behavioral eval. Model execution is opt-in.

## Policy Synchronization

Keep AGENTS.md and CLAUDE.md byte-identical. Never weaken gates or overwrite unrelated work.
