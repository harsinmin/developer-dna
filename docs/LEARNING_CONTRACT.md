# Learning contract v1

A signal has a stable ID, versioned definition, applicability predicate and positive/negative measurement.
An observation may be ineligible. Ineligible evidence must not count as negative.

Profile JSON includes:
- schema_version and engine_version
- attribution limitations
- candidate_threshold (minimum eligible samples and minimum support ratio)
- repositories (local opaque IDs and local repository labels)
- unique_commits, repository_commit_records, apparent_reverts, language_commit_counts
- patterns: id, scope, repository_id, category, label, definition, eligible, support,
  counterexamples, support_ratio, candidate, review_status, fingerprint, evidence

Each evidence item points to its repository ID, commit SHA, author timestamp, and binary signal result. A consumer can check the recorded Git object in the opted-in repository. A fingerprint binds the signal engine version, pattern identity and ordered evidence list. When eligible evidence changes, any old decision is no longer valid; an explicit review of the new snapshot is necessary.

The current review gate allows approval only for candidate patterns. Rejecting an exact snapshot excludes it from all exports. A changed snapshot becomes stale; current inference is not silently promoted. No raw Git messages, absolute repository paths, filenames, source code or plaintext author email are persisted. Hashes and metadata may still be sensitive and are not anonymization.

## Roadmap for semantic DNA

The future learned item should support:

```json
{
  "id": "stable-identifier",
  "version": 1,
  "category": "decision",
  "kind": "inferred_preference",
  "scope": {"level": "repository", "id": "repository-id"},
  "statement": "A proposed specific behavior",
  "applicability": ["conditions under which it applies"],
  "evidence_ids": ["source-specific-reference"],
  "counterevidence_ids": [],
  "origin": "semantic_proposal",
  "attribution": "uncertain",
  "review_state": "unreviewed"
}
```

This proposed schema is a roadmap contract, not the currently implemented persisted schema. Prefer interpretable evidence and explicit exceptions over opaque personality percentages. Human verification, project policy and permissions are distinct concepts.
