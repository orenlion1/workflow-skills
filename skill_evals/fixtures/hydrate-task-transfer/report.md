# Synthetic archive stability report

This is the current report for the [synthetic archive stability task](task.md).

Source review verified that revision `archive-src-007` skips invalid records and continues processing the archive. A prior note inferred that the running importer had the same behavior. Available evidence establishes the source behavior only.

- [Source review](evidence/source-review.md)
- Expected deployment evidence path is `evidence/deployment-build.json`. The manifest was absent at the recorded cutoff. Obtain it from the deployment records and compare its revision with the source review.
