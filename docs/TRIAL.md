# First local trial · 0.6.0a1

Run in a Python 3.10+ virtual environment with Git available. Install the checkout with python -m pip install . or run from the source directory with PYTHONPATH=src on macOS/Linux. The base package needs no API key or model. Start with synthetic data.

```sh
dna start --demo
dna start --repo "/path/to/project"
dna start --repo "/path/to/project" --repo "/path/to/another" --half-life 45
```

The demo uses 48 synthetic observations in a temporary database. Real scans read the first selected repositories' configured Git emails on initialization. If they differ or an email is missing, specify --author for each permitted alias. Existing databases keep their initialized author set. For a clean trial or different aliases, select another private database. Use that path consistently for later commands.

```sh
dna --db ~/.dna/trial.sqlite3 start --repo . --author you@example.org --author alias@example.org
dna --db ~/.dna/trial.sqlite3 attribution --repo . --ref HEAD
dna --db ~/.dna/trial.sqlite3 start --repo . --confirmed-only
```

Use --no-open in terminals without a browser. Open the printed HTML path locally. Each run replaces its previous snapshot for that database and mode. Refresh the browser if it still shows the earlier snapshot. Previously imported commits stay in scope after history rewrites. Reports include only the selected repositories. Multiple repositories may share commit IDs. The combined view counts each commit once, while reviewed decisions remain repository-specific.

## What to check

1. Confirm the repository, commit count and origin distribution. An email match cannot distinguish human and machine work. Strict mode needs manually confirmed human authorship or correction.
2. Expand a signal and compare a matching and nonmatching SHA with git show. A missing rate indicates no eligible evidence. Reverts are excluded by the existing title heuristic.
3. Run the same command twice. Expect zero new records the second time. After a real commit, run it again. Metadata is rescanned, with change statistics calculated only for unseen commits.
4. Review the weighted rates. Each observation's weight halves every 90 days by default, measured from author date to scan time. Future timestamps are capped at weight 1. A weighted rate is the sum of positive weights divided by all eligible weights. If all evidence is old, a high rate can still have very little weight. The signal details show total weight. Raw counts and approvals stay intact.
5. Reviewed choice agreement compares the latest active attached model choices with final human text after trimming and case folding. It excludes unattached drafts and does not measure accuracy. For historical prediction use dna replay separately.

Retrieval uses a fixed 90-day half-life, scaling keyword scores by 0.5 + 0.5 times the weight. The report option changes only the dashboard. The system never schedules background work or auto-approves inferred preferences.

Reports stay beside the database in a directory ending in .reports. They contain repository labels, IDs, commit hashes, timestamps and behavioral metadata. Keep them private and remove them separately when resetting the database. No source, notes, email or model request is needed to view a report.
