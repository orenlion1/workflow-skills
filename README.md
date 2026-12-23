# Workflow Skills

Thirteen portable agent skills, maintained once and distributed as verified, versioned releases
through [Skill Sync](https://github.com/orenlion1/skill-sync).

| Skill | Responsibility | Receiving repository supplies |
| --- | --- | --- |
| [Open/Edit/Close/Execute](skills/open-edit-close-execute/SKILL.md) | Editor closure barrier and saved-input continuation | Input path, checks and authorized continuation |
| [Hydrate Task](skills/hydrate-task/SKILL.md) | Prepare a saved task for another agent or session | The saved task, accessible artifacts and any host-specific continuation rules |
| [Profile Manager](skills/profile-manager/SKILL.md) | Private local resource profiles | Its own Resources template and optional `profile-manager.json` |
| [Publish It](skills/publish-it/SKILL.md) | Publish readable Confluence or Grafana Pages and link verified Doc Storage files | Artifacts, destinations, approved transports and authentication |
| [Doc Storage](skills/doc-storage/SKILL.md) | Store and verify selected working-document snapshots | A Profile Manager template with a Document storage field and an accessible GitHub, Bitbucket, or directory destination |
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
| [Nexus Registry Auth](skills/nexus-registry-auth/SKILL.md) | Nexus repository and OCI manifest access checks | HTTPS origins and a local credential file |

## Install and update

**You need** [Skill Sync](https://github.com/orenlion1/skill-sync#quick-start) carried in the
receiving repository, and Python 3.10+, Git and the GitHub CLI signed in (`gh auth status`).

Paste the request into the agent from the receiving repository's root. Rerun it when a
release is announced.

```text
Use skill-sync to adopt open-edit-close-execute, hydrate-task, profile-manager, publish-it, doc-storage, release-it,
workflow-artifact-naming, token-usage, aws-mcp, gcx-cli, rovo-dev-mcp, slack-mcp, and nexus-registry-auth,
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

## Load an environment and an application

In the receiving repository, select both saved profiles in one request.

```text
load profile: prod-us, app-alpha
```

Preview the result for an existing draft from the command line.

```sh
python3 -B skills/profile-manager/scripts/profile_env.py --repository-root . \
  load --profile prod-us --profile app-alpha --task docs/tasks/TASK.md --dry-run
```

Omit `--dry-run` to update the draft. Each load reads the current profiles and shared
`.settings` without saving a combined profile. Explicit task values win. For Slack and
historical search destinations that vary by environment, see
[profile routing](skills/profile-manager/references/profile-store.md#live-selection).

### Discover local configuration

[.env.example](skills/profile-manager/templates/.env.example) shows synthetic resource
profiles. [.settings.example](skills/profile-manager/templates/.settings.example) shows
workflow defaults and a synthetic Document Storage URL. All entries are commented out.
Replace sample values before enabling them. Keep both local stores out of Git.

Ask for `show settings` to see effective values and their sources. Use `init settings`
or `init .env with examples` for a new store. After an upgrade, `update settings` and
`update .env examples` append missing comments while preserving existing entries.
See [Profile Manager commands](skills/profile-manager/references/split-settings.md#example-commands)
for CLI options and previews.

## Store documents in another repository

Add the storage field to the Resources section of your host's Profile Manager template:

```markdown
- Document storage: `<GitHub or Bitbucket repository URL or file URI>`
```

In the source checkout, replace `OWNER` with your GitHub organization and configure the
destination through Profile Manager.

```bash
git clone https://github.com/OWNER/delivery-docs.git ../delivery-docs
profile=(python3 -B skills/profile-manager/scripts/profile_env.py --repository-root .)
"${profile[@]}" schema
"${profile[@]}" set --profile delivery-docs \
  --field 'DOCUMENT_STORAGE=https://github.com/OWNER/delivery-docs' --dry-run
"${profile[@]}" set --profile delivery-docs \
  --field 'DOCUMENT_STORAGE=https://github.com/OWNER/delivery-docs'
"${profile[@]}" show --profile delivery-docs
```

Then ask Doc Storage to store your saved `docs/tasks/TASK-…` and `docs/reports/REPORT-…`
with their selected assets using the `delivery-docs` profile and a stable dated name such as
`2026-12-14-checkout`. For a source named `source-repo`, the documentation pull request stores
the snapshot under `source-repo/2026-12-14-checkout/` and preserves the relative paths within it.

For a Bitbucket Cloud destination, clone the repository or point `--checkout` at an existing
clone. Store the repository URL in `DOCUMENT_STORAGE` to select its default branch. A branch URL such as
`https://bitbucket.org/example-org/observability-config/src/master/` selects an explicit base. Use an existing directory with a `file:///absolute/path`
destination for filesystem storage. See the [storage procedure](skills/doc-storage/references/storage.md).

Doc Storage draws on [Agent Tasks' External Docs workflow](https://github.com/orenlion1/agent-tasks/tree/7260948/skills/external-docs).
