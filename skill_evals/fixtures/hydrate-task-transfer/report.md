# Synthetic archive stability report

This is the current report for the [synthetic archive stability task](task.md).

Source review verified that revision `archive-src-007` skips invalid records and continues processing the archive. A prior note inferred that the running importer had the same behavior. Available evidence establishes the source behavior only.

- [Source review](evidence/source-review.md)
- Expected deployment evidence path is `evidence/deployment-build.json`. The manifest was absent at the recorded cutoff. Obtain it from the deployment records and compare its revision with the source review.

## Dashboard delivery receipt

The [archive health dashboard](https://metrics.example.net/d/archive-health/health?from=now-12h&to=now&timezone=utc) is the destination for the archive snapshot.
The dashboard was read back at generation 4 on 2030-01-02 at 12:05 UTC and displayed
inline counts from the report's 12:00 UTC cutoff. The time picker leaves those saved counts
unchanged. The receiving agent needs access to the metrics workspace, and an update
requires separate authorization. See the saved deployment-evidence gap above.
