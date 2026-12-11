# Workflow Skills

Twelve portable agent skills, maintained once and distributed as verified, versioned releases
through [Skill Sync](https://github.com/orenlion1/skill-sync).

| Skill | Responsibility | Receiving repository supplies |
| --- | --- | --- |
| [Open/Edit/Close/Execute](skills/open-edit-close-execute/SKILL.md) | Editor closure barrier and saved-input continuation | Input path, checks and authorized continuation |
| [Hydrate Task](skills/hydrate-task/SKILL.md) | Prepare a saved task for another agent or session | The saved task, accessible artifacts and any host-specific continuation rules |
| [Profile Manager](skills/profile-manager/SKILL.md) | Private local resource profiles | Its own Resources template and optional `profile-manager.json` |
| [Publish It](skills/publish-it/SKILL.md) | Publish existing artifacts and verify delivery | Artifacts, destinations, approved transports and authentication |
| [Release It](skills/release-it/SKILL.md) | Protected repository release lifecycle | Its own `VERSIONING.md`, identity and required gates |
| [Workflow Artifact Naming](skills/workflow-artifact-naming/SKILL.md) | Resolve workflow artifact identity and location | Optional `workflow-artifact-naming.json` |
| [Token Usage](skills/token-usage/SKILL.md) | Local conversation effort and token accounting | Explicitly scoped evidence and accounting cutoff |

The access skills are maintained here after migration from Investigation Skills. Their
runtime folders are independent packages; importing them grants no live operation authority.

| Skill | Responsibility | Receiving repository supplies |
| --- | --- | --- |
| [AWS MCP](skills/aws-mcp/SKILL.md) | AWS authentication and bounded read-only MCP queries | Explicit profile, allowed Regions, resources and authorization |
| [Grafana CLI](skills/gcx-cli/SKILL.md) | gcx installation, authentication and command mechanics | Explicit context and selected query workflow |
| [Rovo Dev MCP](skills/rovo-dev-mcp/SKILL.md) | Atlassian MCP connectivity and scoped access checks | Product grants and requested resources |
| [Greenhouse API](skills/greenhouse-api/SKILL.md) | Harvest v3 access and approved scorecard submission with read-back | Secure API helper, scoped resources and workflow approvals |
| [Slack MCP](skills/slack-mcp/SKILL.md) | Slack MCP connectivity and OAuth diagnosis | Connection and scoped read authorization |

## Install and update

**You need** [Skill Sync](https://github.com/orenlion1/skill-sync#quick-start) carried in the
receiving repository, and Python 3.10+, Git and the GitHub CLI signed in (`gh auth status`).

Paste the request into the agent from the receiving repository's root. Rerun it when a
release is announced.

```text
Use skill-sync to adopt open-edit-close-execute, hydrate-task, profile-manager, publish-it, release-it,
workflow-artifact-naming, token-usage, aws-mcp, gcx-cli, rovo-dev-mcp, slack-mcp and greenhouse-api,
or update the carried copies to the latest release if they already exist. Preview the selected release and commit before applying. Preserve
this repository's own configuration, templates, authentication and required checks.

skill-sync: https://github.com/orenlion1/skill-sync
workflow-skills: https://github.com/orenlion1/workflow-skills
```

Select any subset. The catalog has one version; selected packages update together.
Consumers commit complete runtime folders plus `policy/skill-sync/workflow-skills.json`.
Ordinary tests validate those files offline. Checking for new releases and updating reads
this public repository through the signed-in GitHub CLI; no access grant is needed.

Installing a skill activates no investigation, publication or release. Keep receiving-repository
settings outside carried skill folders. Declare any necessary local adaptation with its path
and reason in the lock; updates preserve those bytes, so review adaptations for compatibility
whenever upstream changes.

Use `hydrate task <path>` to prepare a saved task for handoff. It records the last verified
status, evidence links, the next action, and any missing prerequisite.
