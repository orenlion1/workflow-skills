# Workflow Skills

Six portable agent skills, maintained once and distributed as verified, versioned releases
through [Skill Sync](https://github.com/orenlion1/skill-sync).

| Skill | Responsibility | Receiving repository supplies |
| --- | --- | --- |
| [Open/Edit/Close/Execute](skills/open-edit-close-execute/SKILL.md) | Editor closure barrier and saved-input continuation | Input path, checks and authorized continuation |
| [Profile Manager](skills/profile-manager/SKILL.md) | Private local resource profiles | Its own Resources template and optional `profile-manager.json` |
| [Publish It](skills/publish-it/SKILL.md) | Publish existing artifacts and verify delivery | Artifacts, destinations, approved transports and authentication |
| [Release It](skills/release-it/SKILL.md) | Protected repository release lifecycle | Its own `VERSIONING.md`, identity and required gates |
| [Workflow Artifact Naming](skills/workflow-artifact-naming/SKILL.md) | Resolve workflow artifact identity and location | Optional `workflow-artifact-naming.json` |
| [Token Usage](skills/token-usage/SKILL.md) | Local conversation effort and token accounting | Explicitly scoped evidence and accounting cutoff |

## Install and update

**You need** [Skill Sync](https://github.com/orenlion1/skill-sync#quick-start) carried in the
receiving repository, and Python 3.10+, Git and the GitHub CLI signed in (`gh auth status`).

Paste the request into the agent from the receiving repository's root. Rerun it when a
release is announced.

```text
Use skill-sync to adopt open-edit-close-execute, profile-manager, publish-it, release-it,
workflow-artifact-naming and token-usage, or update the carried copies to the latest release
if they already exist. Preview the selected release and commit before applying. Preserve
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
