---
name: greenhouse-api
description: "Authenticate and use Greenhouse Harvest v3 for scoped reads and approved scorecard submission with verified read-back. Use when pushing saved interview feedback, checking API permissions, or supporting applicant-report API access."
---

# Greenhouse API

## Overview

Own the API mechanics shared by applicant workflows. Prefer authorized Harvest v3
OAuth access over browser automation. Read the receiving host's explicit credential
and transport binding; never copy secrets into commands, reports, profiles or chat.
The host supplies its own runnable access helper; this instruction package stores no credentials.

## When to Use

- Publish an approved interview scorecard from a saved private response file.
- Diagnose Greenhouse authentication or endpoint permissions for a scoped operation.
- Supply API access for a host's applicant-report workflow, which still owns
  settings, report generation, filters, baselines and diff behavior.

## Select the operation

Read [host integration](references/host-integration.md) before using a host binding,
and [API access](references/api-access.md) for transport and access failures. For
feedback writes, also follow [scorecards](references/scorecards.md).
Check the linked official API documentation before using an unfamiliar endpoint.
Never infer a write route from the corresponding read route.

The caller owns collection, editor closure, finalization, export and its required
publication approval. Its approved file and single saved destination enter here unchanged. A direct publish request still needs
an exact saved file and candidate/application destination. Reuse explicit approval
for that content and destination; changes to either require a revised preview.

Hydration authorizes its scoped reads only. Rejections and stage changes stay with
their routed owners. Creating this skill or checking access authorizes no live write.

## Common Rationalizations

- "Hydrate can authenticate, so every scorecard endpoint works." Access is checked
  per endpoint; report a denied read before attempting dependent writes.
- "POST succeeded, so publication is complete." Only the saved feedback proves
  the requested content reached the intended scorecard.

## Red Flags

- Reusing another interview's IDs or choosing the first panel member.
- Resubmitting after a timeout without reconciling live state.

## Verification

Report the actual saved state and any gaps. For scorecards, require a fresh API
read of submitted status, identity, notes, each attribute and recommendation;
an HTTP success response or draft alone is insufficient. Preserve private source
files, existing feedback and completed writes when a later check fails.

Return to the calling workflow for its completion/accounting step. Keep usage
metadata out of Greenhouse feedback.
