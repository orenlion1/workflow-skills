# Workflow Skills

**Maintain the workflow and access skills your agent relies on in one place; every repository
carries a verified, versioned copy instead of a hand-edited one.**

## The problem

Opening a task, loading a resource profile, publishing a report and signing in to AWS or Grafana
are the same work in every repository. Copied by hand, each copy is edited where it lands, the
copies drift, and a fix made in one never reaches the others.

## How it works

This repository is the upstream for those skills. Each one is an independent package in a single
[Skill Sync](https://github.com/orenlion1/skill-sync) [catalog](skill-sync-catalog.json):

1. **Adopt.** A receiving repository selects any subset. Skill Sync previews the release, then
   copies each selected skill's complete runtime folder.
2. **Lock.** The repository commits those folders plus `policy/skill-sync/workflow-skills.json`.
   Ordinary tests validate the files offline.
3. **Supply.** Each skill reads its inputs from the receiving repository — templates,
   destinations, authentication, required checks — rather than inventing them.
4. **Update.** The catalog has one version; selected packages update together. Checking for
   releases and updating reads this public repository through the signed-in GitHub CLI; no
   access grant is needed.

Installing a skill activates no investigation, publication or release, and importing an access
skill grants no live operation authority.

## Why use it

| Benefit | Because |
| --- | --- |
| **One source of truth** | A fix lands here once and reaches every repository as a release. |
| **Verified copies** | The lock records what was taken, and ordinary tests validate the carried files offline. |
| **Take only what you need** | Runtime folders are independent packages; select any subset. |
| **Your settings stay yours** | Configuration, templates, authentication and required checks live outside carried folders, and updates preserve declared adaptations. |
| **You keep authorization** | A carried skill describes work; the receiving repository and its user authorize it. |

## Quick start

**You talk to the agent; the agent runs the tools.** Text shown as `text` below is a request to
your coding agent, pasted from the receiving repository's root, not a shell command.

**You need** [Skill Sync](https://github.com/orenlion1/skill-sync#quick-start) carried in the
receiving repository, and Python 3.10+, Git and the GitHub CLI signed in (`gh auth status`).

1. **Adopt or update.** Rerun this when a release is announced.

   ```text
   Use skill-sync to adopt open-edit-close-execute, hydrate-task, profile-manager, publish-it, doc-storage, release-it,
   workflow-artifact-naming, token-usage, aws-mcp, gcx-cli, rovo-dev-mcp, slack-mcp, and nexus-registry-auth,
   or update the carried copies to the latest release if they already exist. Preview the selected release and commit before applying. Preserve
   this repository's own configuration, templates, authentication and required checks.

   skill-sync: https://github.com/orenlion1/skill-sync
   workflow-skills: https://github.com/orenlion1/workflow-skills
   ```

   Name fewer skills to carry a subset.

2. **Keep host settings outside carried folders.** Declare any necessary local adaptation with
   its path and reason in the lock. Updates preserve those bytes, so review adaptations for
   compatibility whenever upstream changes.

3. **Use a skill.** For example, prepare a saved task for handoff:

   ```text
   hydrate task docs/tasks/TASK-example.md
   ```

   [Hydrate Task](skills/hydrate-task/SKILL.md) records the last verified status, evidence
   links, the next action, and any missing prerequisite.

## Configure

### Reuse resources with profiles

In the receiving repository, select an environment and an application — both saved profiles —
in one request.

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

### Use `.env` and `.settings`

[Profile Manager](skills/profile-manager/SKILL.md) keeps two local stores at the receiving
repository's root. Its templates live in
[skills/profile-manager/templates/](skills/profile-manager/templates/).

| Store | Put here | Example line | Template |
| --- | --- | --- | --- |
| `.env` | Named resource profiles: what a task points at, such as a repository, Slack channel, AWS account and Region, Grafana context, alert or dashboard | `PROFILE__PROD_US__AWS_REGION='us-east-1'` | [.env.example](skills/profile-manager/templates/.env.example) |
| `.settings` | Workflow settings: how a run behaves and where its output goes, such as report formats, fan-out and document storage | `SETTINGS__DEFAULT__FAN_OUT='disabled'` | [.settings.example](skills/profile-manager/templates/.settings.example) |

1. **Create the stores.** Ask for `init .env with examples` and `init settings`. Each creates
   a private file with every entry commented out, so nothing takes effect yet. Leave the
   shipped templates inside the skill folder rather than copying them by hand.
2. **Enable what you need.** In `.env`, replace `EXAMPLE` with your profile name, replace the
   synthetic values, then uncomment the lines. In `.settings`, uncomment only the defaults you
   want to override; toggles take `enabled` or `disabled`, and destinations have no default.
3. **Check the result.** Ask for `show settings` to see each effective value and its source,
   or `show .env` for the available fields and saved profiles.
4. **Refresh after an upgrade.** `update .env examples` and `update settings` append newly
   supported entries as comments and leave your existing lines intact.

A `SETTINGS__DEFAULT__…` value applies to every profile and takes precedence over the same
field saved in a profile; an explicit value in the task takes precedence over both. Keep both
stores out of Git, and keep credentials in each integration's own credential store, not in
either file. Configuring a value never authorizes a query, transfer or publication. See
[Profile Manager commands](skills/profile-manager/references/split-settings.md#example-commands)
for CLI options and previews, and
[named settings groups](skills/profile-manager/references/split-settings.md#select-and-edit-a-group)
for defaults shared by only some profiles.

## Store working documents in a separate repository

Use [Doc Storage](skills/doc-storage/SKILL.md) to keep selected task and report snapshots in a
repository such as `delivery-docs`. Add the storage field to the Resources section of your
host's Profile Manager template:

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

## Skills

Workflow skills:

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

Access skills, maintained here after migration from
[Investigation Skills](https://github.com/orenlion1/investigation-skills):

| Skill | Responsibility | Receiving repository supplies |
| --- | --- | --- |
| [AWS MCP](skills/aws-mcp/SKILL.md) | AWS authentication and bounded read-only MCP queries | Explicit profile, allowed Regions, resources and authorization |
| [Grafana CLI](skills/gcx-cli/SKILL.md) | gcx installation, authentication and command mechanics | Explicit context and selected query workflow |
| [Rovo Dev MCP](skills/rovo-dev-mcp/SKILL.md) | Atlassian MCP connectivity and scoped access checks | Product grants and requested resources |
| [Greenhouse API](skills/greenhouse-api/SKILL.md) | Harvest v3 access and approved scorecard submission with read-back | Secure API helper, scoped resources and workflow approvals |
| [Slack MCP](skills/slack-mcp/SKILL.md) | Slack MCP connectivity and OAuth diagnosis | Connection and scoped read authorization |
| [Nexus Registry Auth](skills/nexus-registry-auth/SKILL.md) | Nexus repository and OCI manifest access checks | HTTPS origins and a local credential file |

## Skill philosophy

Each capability is treated like a code module — "skill as code". It has exactly one owner (its
skill), a clear interface (the `description` the router matches), and its own tests (an eval
case in `skill_evals/cases/`). The root [AGENTS.md](AGENTS.md) and [CLAUDE.md](CLAUDE.md) are a
router, not a manual, so follow the skill link above rather than a summary here.

The principle and its checks come from the upstream
[skill-ownership](https://github.com/orenlion1/skill-ownership) repository. This repository
carries a versioned copy in [skills/skill-ownership](skills/skill-ownership/SKILL.md), locked in
[policy/skill-sync/skill-ownership.json](policy/skill-sync/skill-ownership.json).

## Contributing

Run the checks from the repository root.

```sh
bash scripts/check.sh                    # tests and the carried ownership checks
bash scripts/run-skill-quality-gate.sh   # also required after changing a skill or eval case
bash scripts/check-disclosure.sh         # disclosure preflight before pushing
```

- [AGENTS.md](AGENTS.md) and [CLAUDE.md](CLAUDE.md) are byte-identical; change policy in both.
- Every skill needs three positive triggers, two negatives and a behavioral eval
  ([Skill Quality Gate](AGENTS.md#skill-quality-gate)). Model execution is opt-in.
- [SECURITY.md](SECURITY.md) covers supported versions and vulnerability reporting.
- [VERSION](VERSION) holds the release version. Ask the agent to `run release-it`;
  [VERSIONING.md](VERSIONING.md) holds the contract.

## License

[MIT License](LICENSE). External tools retain their own licenses.
