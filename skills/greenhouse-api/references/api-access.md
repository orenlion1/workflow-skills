# Harvest v3 access

## Authentication and transport

Resolve the receiving host's explicitly configured credential loader, runtime and
HTTP helper through its integration binding. Missing or ambiguous bindings block
dependent calls; never import a source repository's paths or credentials as defaults.
Use the host's secure local store without displaying or sourcing credential text.

For a configured Harvest v3 custom integration, exchange its client ID and secret
at `https://auth.greenhouse.io/token` using Basic authorization and the form body
`grant_type=client_credentials`. Require a Bearer token and keep it in memory.
Use Bearer authorization only against `https://harvest.greenhouse.io/v3/`.
The host helper must reject redirects, verify TLS, set finite timeouts and validate
pagination links against the expected HTTPS origin and endpoint before sending
another request. Respect rate limits with bounded retries. Never interpolate
applicant data or file contents into shell commands.

Do not print request headers, token responses, raw API bodies, signed attachment
URLs or applicant dumps. Return only identities, counts and sanitized errors
needed for the authorized operation. This package grants no permission to alter
credential scopes or grant access to another account.

## Permissions and recovery

- Authentication success proves neither read access to every resource nor write
  permission. Test the specific, scoped reads needed by the requested operation.
- On 401, obtain a fresh token and retry a read once. Reconcile an uncertain write
  against live state before attempting another write.
- On 403, report the exact endpoint and missing access. Do not change credential
  scopes, authorizing users, or impersonation settings to evade the failure. After
  the user fixes access and requests a retry, get a fresh token and repeat the
  blocked read and current-state preflight. Earlier 403s are not permanent results.
- For a write timeout, connection failure or ambiguous server response, read the
  exact candidate/application/kit/interviewer state before any retry. A completed
  matching scorecard is verified success, not a reason to POST again.
- Sanitize transport exceptions and error responses. Report HTTP status and safe
  field-validation messages without echoing credentials or candidate feedback.

The official [authentication guide](https://harvestdocs.greenhouse.io/docs/authentication)
describes scopes and authorizing-user permissions. Request only the permissions
needed for the named endpoints; never claim a 403 identifies a specific missing
scope unless the API or documentation establishes it.

## Hydrate integration

Invoke the host's existing report runner with its caller-selected settings and
requested mode. Do not replace it with manual applicant enumeration. Keep API
discovery bounded to the selected requisition, job, candidate or application.

An access failure leaves reports and baselines under the host workflow's failure
handling; it never permits full hydration in place of a diff. Keep resumes, caches,
reports and credentials private, and retain the host's attachment-origin, allowed
Region and private-storage checks. Hydration authorizes no feedback or stage writes.
