# Security and privacy

Developer DNA v0.1 is a local read-only historical analysis tool, not a security boundary or production automation tool. Use it only on repositories and identities you have consent and authorization to analyze. Treat local Git repositories and their configuration as trusted inputs; do not import untrusted repositories into a privileged environment. The program does not run a checked-out project, but Git itself and data parsers have a security surface.

## Current boundaries

- No network is needed, no fetch is requested, no LLM provider is contacted. Git commands disable external diffs, text conversion, replacement objects and lazy fetching.
- No hooks, checkout, test execution, pushing, deployment or production actions.
- No source or raw patch storage; file paths and commit subjects are processed transiently for classifications.
- Database contains sensitive metadata: author hashes (not anonymous), commit SHA, timestamps, counts, repo identifiers and labels. Access is owner-only on newly created POSIX files; existing directory permissions, ACLs, backups and OS behavior remain the operator's responsibility. No database encryption at rest.
- Default Markdown export omits commit hashes and repo labels, but inferred tendencies can themselves be sensitive.
- Never upload the SQLite file or private JSON profile to a public project. Use synthetic fixtures in bug reports.
- One local memory is intended for one consenting developer, not employee surveillance or unconsented personality inference.

## Reporting

When a public repository is created, use its private vulnerability reporting channel if enabled. Until then, contact the maintainer privately. Do not disclose secrets, private commit history or exploitation instructions in public issues.

Decision notes contain user-entered free text and historical revisions, including retired records. Keep secrets out of notes, shell history, reports and database backups.
