# Publish saved scorecard feedback

Use the approved private REPORT and its single exact `Publish:` endpoint. Keep
candidate data out of maintained skills, templates, fixtures and tracked logs.
Do not reuse historical candidate, interviewer, application or attribute IDs.

## Preflight without writes

1. Reread the source, verify its identity and record its bytes/hash. Refuse symlinks,
   unresolved markers, conflicting responses or ambiguous fields. In-repository
   applicant outputs must be Git-ignored and untracked. A generic TASK draft must
   first pass the caller's finalization and export barrier.
2. Parse the saved HTTPS guide/person/application URL through the host's validated
   URL parser. Require an allowlisted Greenhouse application host, no embedded
   credentials, numeric guide/person IDs, `#scorecard`, and exactly one positive
   application ID. Never guess a missing ID or treat the supplied URL as an arbitrary
   HTTP destination; resolve IDs against the fixed Harvest API origin.
3. Read the exact application via `GET /v3/applications?ids=...` and candidate via
   `GET /v3/candidates?ids=...`. Match candidate ID, name and application. Read
   `GET /v3/interview_kits?ids=...` using the guide ID; its job must equal the
   application's job. Follow `job_interview_id` through `GET /v3/job_interviews`
   to verify the intended interview name against the saved kit/template.
4. Query `GET /v3/interviews` filtered by `application_ids` and `job_interview_ids`.
   Read that interview's panel with `GET /v3/interviewers?interview_ids=...`, then
   verify the assigned user through `GET /v3/users?ids=...`. Use the verified
   interview start timestamp as `interviewed_at`. Resolve multiple assignments,
   missing dates or a submitter different from the interviewer before writing;
   never use the organizer or an arbitrary API account as the interviewer.
5. Read `GET /v3/scorecards` filtered by `application_ids` and `interview_kit_ids`,
   selecting the verified interviewer/submitter. Inspect drafts as well as complete
   feedback. Read associated `/v3/scorecard_candidate_attributes` and
   `/v3/scorecard_question_answers` by `scorecard_ids` where present. A matching
   complete scorecard is a read-back candidate, not a new POST. Conflicting existing
   feedback requires an explicit overwrite decision. Preserve omitted local fields.
6. Read `GET /v3/job_candidate_attributes?job_ids=...` for the exact live attribute
   IDs and names, and `/v3/scorecard_questions?interview_kit_ids=...` for questions.
   Match full names, allowing surrounding whitespace differences only; require
   unique matches and active fields. Never match by ordering. For question answers,
   resolve `answer_type`, option IDs and required fields from the live schema.
   A 403 or missing/ambiguous match blocks the write, not just that field.

Preview the exact field changes against the approved source. Skipped answers and
ratings stay omitted. Do not infer a rating from interview notes or convert an
evaluation rubric's numeric score into a Greenhouse recommendation. Recheck source
bytes and live identity/existing feedback immediately before the write.

## Atomic submission

Use documented [POST /v3/scorecards](https://harvestdocs.greenhouse.io/reference/post_v3-scorecards)
for a new scorecard. It can update an existing draft for the same submitter, kit
and application, so the preceding conflict check is required. Use documented
[PATCH /v3/scorecards/{id}](https://harvestdocs.greenhouse.io/reference/patch_v3-scorecards-id)
only for an explicitly approved existing scorecard. Submit all selected fields in
one request, including `status: "complete"`; do not publish a partial subset as
success. Do not create/reconfigure interviews or job attributes separately.

| Saved field | Request field |
| --- | --- |
| Key Take-Aways / conclusions | `notes`, plain text from the response |
| Note for other interviewers | `public_notes`, only when supplied |
| Overall recommendation | `candidate_rating` |
| Attribute rating and optional note | `candidate_attributes` entries with `job_candidate_attribute_id`, `value`, optional `note` |
| Custom question answer | `question_answers` entries with `scorecard_question_id`, `value` shaped by the live `answer_type` |

The create body also needs `application_id`, `interview_kit_id`, `interviewer_id`,
`submitter_id` and `interviewed_at`, all resolved above. Do not send the Markdown
file, Resources, accounting sections or other local artifacts as feedback.

| Explicit rating | Attribute `value` | Overall `candidate_rating` |
| --- | --- | --- |
| Definitely Not | `definitely_not` | `strong_no` |
| No | `no` | `no` |
| Mixed | `mixed` | Not an overall option |
| Yes | `yes` | `yes` |
| Strong Yes | `strong_yes` | `strong_yes` |

See the [attribute response schema](https://harvestdocs.greenhouse.io/reference/get_v3-scorecard-candidate-attributes)
for the `value` alias and `candidate_attribute_rating`; do not confuse either with
`candidate_rating`. Blank fields are omitted, never filled with `no_decision`
unless the user explicitly chooses it. Keep the optional private-notes field
untouched. Submission's normal Greenhouse progress notifications are part of
publishing; no separate emails, rejections or applicant-stage changes are authorized.

## Verify and reconcile

After any write attempt, use fresh GETs from the same application/kit/interviewer.
Check `status == "complete"`, a non-null `submitted_at`, exact identities and every
sent field. Read attribute rows by `scorecard_ids`, matching IDs and checking both
ratings and notes. Read custom answers and their option mappings when submitted.
Check skipped fields retained their prior values if updating an existing scorecard.

Greenhouse may HTML-escape plain-text feedback in reads (`&` becomes `&amp;`).
Decode HTML entities with `html.unescape` for comparison to the source; preserve
line breaks and meaningful whitespace. Do not resubmit because escaped text
differs byte-for-byte, strip arbitrary markup to conceal a mismatch, or rewrite
the approved source to match the server.

On a timeout or failed read-back, retain the scorecard ID and report the actual
state: submitted but unverified, draft, failed, or unresolved. Inspect live state
before retrying; never blindly repeat POST or treat a missing read permission as
a failed submission. When verified, return the private source path, exact saved
destination, scorecard ID and submitted status without repeating response bodies.
