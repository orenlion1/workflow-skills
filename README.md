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

Use a released Skill Sync installation:

```text
Use skill-sync to adopt open-edit-close-execute, profile-manager, publish-it, release-it,
workflow-artifact-naming and token-usage from https://github.com/orenlion1/workflow-skills.
Preview the selected release and commit before applying. Preserve this repository's own
configuration, templates, authentication and required checks.
```

Related repositories:

- [Skill Sync](https://github.com/orenlion1/skill-sync) installs and updates these skills as
  verified releases.
- [Skill Ownership](https://github.com/orenlion1/skill-ownership) supplies the ownership checks
  this catalog carries.
- [Investigation Skills](https://github.com/orenlion1/investigation-skills) is a consumer of
  this catalog.

Select any subset. The catalog has one version; selected packages update together.
Consumers commit complete runtime folders plus `policy/skill-sync/workflow-skills.json`.
Ordinary tests validate those files offline. Checking for new releases and updating requires
authenticated read access to this repository; a public repository's default Actions token
does not have that access.

## Ownership and migration

This repository is the canonical source for all six skills. Investigation Skills is a consumer.
The initial runtime was extracted from `orenlion1/investigation-skills` commit
`99f0869224b495327ae482310d5e302715e94945` under its MIT license. Earlier editor and naming
contracts originated in Agent Tasks. Attribution is retained in the copied runtime.

Keep receiving-repository settings outside carried skill folders. Contribute common fixes here.
Declare any necessary local adaptation with its path and reason in the lock; updates preserve
those bytes, so review adaptations for compatibility whenever upstream changes.

Existing unlocked folders and old publisher locks require a reviewed provenance migration,
not forced adoption. Verify the old pin and local differences, retain any unrelated package
selections in mixed locks, replace the selected folders with the reviewed release and record
their new lock. Preserve private `.env` files and host configuration.

## Development

Use Python 3.10+, Node.js 22+, Git, Bash, GitHub CLI and Gitleaks. PDF validator tests require
the pinned dependencies in `skills/publish-it/scripts/requirements.txt`; PyMuPDF retains its
AGPL/commercial licensing. The other helpers use the Python standard library.

```sh
bash scripts/check.sh
bash scripts/run-skill-quality-gate.sh
bash scripts/check-disclosure.sh
```

Profile tests use an explicit synthetic template fixture; no host task template is shipped as
a package dependency. Model-backed behavioral evals are opt-in and are not run by these checks.

## Skill philosophy

Root policies route requests to the owning skill. Skills own reusable behavior; receiving
repositories own configuration and authorization. Installing a skill activates no investigation,
publication or release. [VERSIONING.md](VERSIONING.md) owns this repository's release contract.

## Consumer fleet

The [fleet inventory](fleet.json) registers eleven GitHub consumers and their
repository-owned checks. Keep this configuration here; the public Skill Sync updater remains
generic. Use its `fleet check`, `fleet plan` and `fleet apply` commands with this inventory
and an explicit workspace. Changes to shared behavior are made here once, released, then
updated through each receiving repository's review gates.
