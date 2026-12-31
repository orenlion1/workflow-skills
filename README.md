# Workflow Skills

**Ask your coding agent to open a task, load your resources, sign in to a system or publish a
report — and have it work the same way in every repository.**

These skills are maintained here once. Each repository carries a verified, versioned copy
instead of a hand-edited one.

## Quick start

**You talk to the agent; the agent runs the tools.** Every block below is a request to paste
into your coding agent, opened at the root of the repository that will use the skills.

**You need** a coding agent that reads AGENTS.md or CLAUDE.md, such as Claude Code or Codex;
Python 3.11+, Git and the GitHub CLI signed in; and
[Skill Sync](https://github.com/orenlion1/skill-sync#quick-start) carried in the repository.

1. **Adopt the skills you want.** Customize this starter set with names from [Skills](#skills).

   ```text
   Use skill-sync to adopt open-edit-close-execute, config-manager, hydrate-task,
   doc-storage, publish-it, release-it, workflow-artifact-naming, aws-mcp, gcx-cli,
   rovo-dev-mcp, slack-mcp and token-usage.
   Preview the release before applying, and keep this repository's own configuration.
   Then check for missing .env and .settings files and set them up.

   skill-sync: https://github.com/orenlion1/skill-sync
   workflow-skills: https://github.com/orenlion1/workflow-skills
   ```

2. **Save your resources once.** A profile names the systems your tasks use, so you never
   retype them. The agent asks for anything it needs.

   ```text
   add profile prod-us
   add profile app-alpha
   ```

   Here `prod-us` is an environment and `app-alpha` an application; use your own names.
   Profiles need a [Resources template](#set-up-profiles) in your repository.

3. **Work on a task.** When creating or editing a TASK with Config Manager, the agent loads
   repository `.settings` automatically before opening the editor. Profiles are optional.
   It warns about malformed entries and asks before repairing them. Declining keeps valid
   settings. Approving reloads the file without duplicating fields. See
   [automatic TASK loading](skills/config-manager/references/split-settings.md#automatic-task-loading).

   ```text
   open task docs/tasks/TASK.md
   load profile: prod-us, app-alpha
   ```

   Edit the file, then save and close it. Closing starts the work; saving alone does not.

4. **Hand it off.** Before switching agents or clearing the conversation:

   ```text
   hydrate task docs/tasks/TASK.md
   ```

   The saved task then records verified progress, evidence links and the next action.

## What to ask for

| To | Ask the agent | Skill |
| --- | --- | --- |
| Edit a task, then run it | `open task docs/tasks/TASK.md` | [Open/Edit/Close/Execute](skills/open-edit-close-execute/SKILL.md) |
| Fill in a task's resources | `load profile: prod-us, app-alpha` | [Config Manager](skills/config-manager/SKILL.md) |
| Prepare a handoff | `hydrate task docs/tasks/TASK.md` | [Hydrate Task](skills/hydrate-task/SKILL.md) |
| Publish a report as a page | `publish it: docs/reports/REPORT-checkout.md to <page URL>` | [Publish It](skills/publish-it/SKILL.md) |
| Archive a task and its report | `use doc-storage with profile delivery-docs to store this task and its report` | [Doc Storage](skills/doc-storage/SKILL.md) |
| Report effort | `report the token usage and duration of this task` | [Token Usage](skills/token-usage/SKILL.md) |
| Sign in to AWS | `sign in to AWS with profile example and verify access` | [AWS MCP](skills/aws-mcp/SKILL.md) |
| Fix a Slack connection | `check my Slack MCP connection` | [Slack MCP](skills/slack-mcp/SKILL.md) |
| Cut a release | `run release-it` | [Release It](skills/release-it/SKILL.md) |

A request works once its skill is adopted. Adopting a skill or saving a destination never
authorizes a query, transfer, publication or release; you do that when you ask. If your task
template has the `Hydrate on publish` setting, publishing a task also needs Hydrate Task. With
`Doc storage archive`, it also needs Doc Storage. Each is on unless you disable it.

## Configure

### Set up profiles

[Config Manager](skills/config-manager/SKILL.md) takes its fields from the `## Resources`
section of your repository's task template, `templates/TASK.md` by default. To check the
template and see the available fields, ask:

```text
Set up config-manager with this repository's task template and show me the available fields.
```

Settings live in two local files, which the agent creates and keeps out of Git:

| File | Holds | Create | Inspect | Refresh after an upgrade |
| --- | --- | --- | --- | --- |
| `.env` | What a task points at: repositories, Slack channels, AWS accounts and Regions, Grafana contexts | `init .env with examples` | `show .env` | `update .env examples` |
| `.settings` | Report formats, fan-out, document storage, publication destinations and historical search | `init settings` | `show settings` | `update settings` |

Skill Sync never carries these files, so a repository that has just adopted the skills has
neither. To check for the gap and close it, ask:

```text
Check whether this repository is missing .env or .settings, then set up what is missing.
```

New files contain only comments: example values and the commands that manage them. Nothing takes
effect until you choose it. Refreshing adds new examples and leaves your entries alone. To change a value, say so:

```text
add Slack channel #app-alpha to profile app-alpha
set fan-out to disabled for every profile
```

Set shared `PUBLISH`, `RHYMING_ENDPOINTS` and `RHYMING_HISTORICAL_WINDOW_DAYS` in the
`.settings` default group. [This example](skills/config-manager/references/profile-composition-example.md)
shows two page destinations and a seven-day search window. Ask for the configured destinations
or historical endpoints even when there is no `.env`. A saved task value wins over the
workspace setting, which wins over a profile. Keep credentials
in each integration's own store; Config Manager refuses them. For destinations that depend on
both environment and application, see
[profile routing](skills/config-manager/references/profile-store.md#live-selection). To share
defaults among only some profiles, see
[settings groups](skills/config-manager/references/split-settings.md#select-and-edit-a-group).

### Store documents in another repository

[Doc Storage](skills/doc-storage/SKILL.md) keeps snapshots of selected tasks and reports in a
separate GitHub or Bitbucket repository, or in an existing directory. Set the destination up
once, using your own URL:

```text
Set Document storage in the default settings group to
https://github.com/<your-org>/delivery-docs. Add the Document storage field to our task template
if it is missing, and clone the repository beside this one if needed.
```

Then ask whenever you want a snapshot stored:

```text
Use doc-storage to store docs/tasks/TASK-checkout.md and docs/reports/REPORT-checkout.md
with the report's linked assets.
```

For a repository, the agent opens a pull request that places the files under
`<source-repository>/` with their paths intact, such as
`<source-repository>/docs/tasks/TASK-checkout.md`, and merges it only if you ask. A saved profile
can select another destination, and a destination can keep one dated folder per task. Bitbucket branches and directory destinations
are covered in the [storage procedure](skills/doc-storage/references/storage.md).

## Stay up to date

| Ask the agent | Result |
| --- | --- |
| `check upstream` | Reports available releases and local drift. Changes nothing. |
| `get latest upstream` | Previews, applies and validates updates. Leaves them uncommitted. |
| `get latest upstream; push and merge` | Does the same on a branch and delivers it through a pull request. |

These requests cover every catalog the repository carries. The skills here share one version
and update together.

## How it works

1. **Adopt.** [Skill Sync](https://github.com/orenlion1/skill-sync) copies the complete folder
   of each skill you select from this repository's [catalog](skill-sync-catalog.json).
2. **Lock.** `policy/skill-sync/workflow-skills.json` records the release and file checksums, so
   your ordinary tests can verify the copies offline.
3. **Supply.** Your repository provides the templates, destinations, authentication and required
   checks. They stay outside the carried folders.
4. **Update.** A fix lands here once and reaches each repository as a release. Local adaptations
   declared in the lock, each with its path and reason, are preserved; review them when
   upstream changes.

Config Manager was named Profile Manager (`profile-manager`). [`skill-sync-renames.json`](skill-sync-renames.json)
records the rename, so a Skill Sync release with rename support moves a carried copy on the next
update. Older Skill Sync releases stop without changing files.

## Skills

Each skill is independently selectable. Publish It and Doc Storage both bring Config Manager.

**Workflow**

| Skill | What it does | Your repository supplies |
| --- | --- | --- |
| [Open/Edit/Close/Execute](skills/open-edit-close-execute/SKILL.md) | Opens a file, waits for you to close it, then carries out what you saved | The input file and any checks |
| [Config Manager](skills/config-manager/SKILL.md) | Saves named resources and loads them into tasks | A Resources template; optional `config-manager.json` |
| [Hydrate Task](skills/hydrate-task/SKILL.md) | Prepares a saved task for another agent or session | The saved task and its artifacts |
| [Workflow Artifact Naming](skills/workflow-artifact-naming/SKILL.md) | Names and places tasks, reports, logs and assets | Optional `workflow-artifact-naming.json` |
| [Publish It](skills/publish-it/SKILL.md) | Publishes a report as a Confluence or Grafana Page | The report, destination and access |
| [Doc Storage](skills/doc-storage/SKILL.md) | Stores and verifies document snapshots | A Document storage field and a destination |
| [Token Usage](skills/token-usage/SKILL.md) | Reports duration and token totals from local conversations | The conversations to count and a cutoff |
| [Release It](skills/release-it/SKILL.md) | Releases a repository through its protected process | `VERSIONING.md`, identity and required checks |

**Access**

| Skill | What it does | Your repository supplies |
| --- | --- | --- |
| [AWS MCP](skills/aws-mcp/SKILL.md) | AWS sign-in and read-only queries | Profile, allowed Regions and resources |
| [Grafana CLI](skills/gcx-cli/SKILL.md) | `gcx` installation, sign-in and commands | Grafana context and query workflow |
| [Rovo Dev MCP](skills/rovo-dev-mcp/SKILL.md) | Bitbucket, Jira and Confluence access | Product grants and requested resources |
| [Slack MCP](skills/slack-mcp/SKILL.md) | Slack connection and sign-in diagnosis | Connection and read authorization |
| [Greenhouse API](skills/greenhouse-api/SKILL.md) | Greenhouse reads and approved scorecard submission | API helper, scoped resources and approvals |
| [Nexus Registry Auth](skills/nexus-registry-auth/SKILL.md) | Nexus repository and image manifest checks | HTTPS origins and a local credential file |

## Related repositories

| Repository | Use it to |
| --- | --- |
| [Investigation Skills](https://github.com/orenlion1/investigation-skills) | Investigate production problems from a task file; it carries many of these skills and shows them working together |
| [Skill Ownership](https://github.com/orenlion1/skill-ownership) | Give each capability one owning skill and keep AGENTS.md and CLAUDE.md a short router |
| [Skill Sync](https://github.com/orenlion1/skill-sync) | Adopt, check and update carried skills |

This repository follows Skill Ownership: [AGENTS.md](AGENTS.md) and [CLAUDE.md](CLAUDE.md) only
route requests, and each rule lives in the skill that owns it. It carries a
[locked copy](policy/skill-sync/skill-ownership.json) of that
[skill](skills/skill-ownership/SKILL.md) and its checks.

## Contributing

With this repository open, ask the agent:

```text
Run the repository checks, the skill quality gate and the disclosure preflight, and fix what fails.
```

| Check | When |
| --- | --- |
| [scripts/check.sh](scripts/check.sh) | Every change |
| [scripts/run-skill-quality-gate.sh](scripts/run-skill-quality-gate.sh) | After changing a skill or eval case |
| [scripts/check-disclosure.sh](scripts/check-disclosure.sh) | Before pushing |

- Keep AGENTS.md and CLAUDE.md byte-identical.
- Every skill needs three positive triggers, two negatives and a behavioral eval in
  `skill_evals/cases/` ([Skill Quality Gate](AGENTS.md#skill-quality-gate)). Model execution is
  opt-in.
- To run one skill's live evals in CI, start `Live Skill Evals` on `main` and approve the run:
  `gh workflow run live-skill-evals.yml -f skill=aws-mcp`. It spends model usage. Logs and grades are
  public, so a relay holds the key and the evaluated agent never receives it.
- [SECURITY.md](SECURITY.md) covers supported versions and vulnerability reporting.
- To release, ask the agent to `run release-it`. [VERSION](VERSION) holds the version and
  [VERSIONING.md](VERSIONING.md) the contract.

Doc Storage draws on
[Agent Tasks' External Docs workflow](https://github.com/orenlion1/agent-tasks/tree/7260948/skills/external-docs).

## License

[MIT License](LICENSE). External tools retain their own licenses.

## Downstream release updates

Publishing a stable release starts [Dispatch Workflow Skills](.github/workflows/dispatch-skills.yml).
The tag job queues the same workflow on protected main. To retry or backfill, run it on
main with the latest published version. It verifies the annotated tag and successful
Verify Release and Security runs before sending the version and full commit to each
receiver. Follow the main dispatch run for results. It waits for the returned run IDs
and reports receiver numbers in configuration order to keep private names out of logs.

Configure a branch-only environment named `workflow-skills-automation` restricted to
main in each repository. Store `SKILLS_APP_CLIENT_ID` and `SKILLS_APP_PRIVATE_KEY`
there. The publisher uses an Actions-write GitHub App installed only on receivers and
a comma-separated `SKILLS_RECEIVERS` secret of repository names in this account.
Keep separate public and private updater Apps. They need contents and pull requests
write plus read access to Actions, administration, checks and commit statuses.
Do not grant bypass rights. The Agent Tasks preflight additionally requires its
approved `DISCLOSURE_PRIVATE_FINGERPRINTS` environment secret.

The receiving workflow `update-workflow-skills.yml` pins this controller and Skill
Sync by commit. Review and advance those pins separately from catalog updates.
It checks the selected packages, stops on drift or renames, and skips unchanged
content even when the lock predates the release. A changed selection goes through a
protected squash PR. Release-enabled hosts then use a second protected patch PR,
an annotated tag, tag CI and a verified GitHub release. Merge-only hosts stop after
main CI. The jobs use hosted runner time and write branches, PRs and releases.

If a run stops after a write, inspect the linked PR, main, tag and draft before
retrying. Existing branches and tags are never force-updated. If a bot sync merged and release
preparation stopped before pushing the version branch, replay the dispatch. The
receiver verifies the merged PR and permits only receiver wiring changes since
that merge. It skips published updates and unchanged packages. For other partial
writes follow the host's VERSIONING guide. Fix failed immutable tags forward.
Code-owner approvals still apply on repositories that require them. Review and
approve the exact bot PR during the run for the protected merge to proceed.
