# Developer DNA

English | [简体中文](README.zh-CN.md)

**Your experience should not go offline when you do.**

Developer DNA is an open-source, local-first engineering memory system. Its long-term goal is a developer digital twin: a model-independent layer that learns from a developer's work history, uses that experience in future engineering tasks, and eventually supports authorized, auditable on-call and maintenance workflows.

**v0.6.1a1** supports opt-in model proposals, repository-scoped recall, a read-only MCP server and optional C function analysis. [Follow the agent integration walkthrough](docs/AGENTS_V03.md). The core runs offline. Human review controls what enters decision memory. Production execution remains outside this release.

## Try the local dashboard

After installation, run `dna start --demo` for 48 synthetic observations, then `dna start --repo .` inside a trusted Git project. Repeat to refresh. No API key required. See [trial instructions](docs/TRIAL.md) for multiple repositories, private storage, time weighting and evaluation limits.

## Quick start

Requirements: Python 3.10+, Git 2.31+.

```bash
python -m venv .venv
# macOS / Linux
source .venv/bin/activate
# Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install -e .

# Choose the Git author email(s) you have permission to analyze.
dna init --author you@example.com --author alias@example.com
dna learn --repo /path/to/your/project
dna learn --repo /path/to/another/project

dna profile
dna profile --json
dna inspect developer:test-cochange
dna review developer:test-cochange approve
dna export --format agents-md
dna benchmark
```

Approval requires at least five eligible commits and at least 70% support. These are conservative starting heuristics, not calibrated confidence scores. To export unreviewed candidates as **hypotheses**, explicitly pass `--include-candidates`. An approved observation is still a tendency, not an instruction to override a project's standards.

For a disposable synthetic demo (no private repository required):

```bash
python examples/demo.py
```

To isolate memories, put `--db PATH` before the command (or set `DNA_DB`). The default is `~/.dna/memory.sqlite3`. One database represents one consented developer, whose email aliases are fixed on initialization. Delete the database and any backups to start from scratch and remove this local memory. Do not commit the database, raw history, or personal exports to public repositories.

## Historical replay and support

Run `dna replay --repo .` in a learned checkout to compare fixed, repository and cross-project forecasts. Run `dna support --repo . --issue "Gateway timeout 504"` for suggested checks and matching confirmed notes. The read-only MCP tool dna_support exposes the same triage. See [methods, examples and limitations](docs/REPLAY_SUPPORT.md).

## Decision memory

Use [the decision workflow](docs/DECISIONS.md) to inspect evidence, record constraints and outcomes, revise or retire local notes, recall matching examples and evaluate historical choice predictions. Requires a learned repository. Free-text notes and all prior versions remain in the private SQLite database.

## Compare recurring changes

After learning each trusted local repository, run

```bash
dna patterns --repo ./a --repo ./b --confirmed-only
```

Omit --confirmed-only for exploratory analysis including AI and unverified work. Each run replays learned commit IDs in the selected local repositories, including previously learned branches. Large histories may take time. No automatic profile changes. Output includes commit IDs and origin labels.

The five intent rules share a denominator of commits with Python source definition or metric changes. Possible extraction also requires a refactor prefix. Root snapshots, recognized reverts, incomplete Python analysis and Git failures are reported separately. Mixed signals are excluded from rates. Nonmatches mean the rule did not fire. Overall counts deduplicate commit IDs. Scope uses only IDs exclusive to one selected repository.

A recurring signal needs at least five eligible samples and 70% support per repository. Two recurring repositories with no qualifying disagreement yield a cross-repository observation, or a personal candidate in confirmed mode. Project requirements and copied changes with different IDs can still confound the result. Wilson 95% intervals describe sampling uncertainty under independence, which related commits may violate. Trends compare chronological halves by author time, keeping ties together and requiring five samples each.

## Review contribution origin

```bash
dna attribution --repo . --ref HEAD
# After init and learn, label only a commit you have checked
dna attribution --repo . --ref HEAD --confirm human_corrected
dna profile --confirmed-only --json
dna attribution --repo . --ref HEAD --clear
```

Inspection works without a database. Git author matching, differing committer emails, bot markers, coauthor and assistant credits are separate signals. Recognized trailers include DNA-Origin, AI-Assisted-By and AI-Generated-By. Declarations never confirm an origin. Conflicts are flagged. Raw messages and email addresses stay out of reports.

Choose one local label per learned commit SHA across forks. Options include human_authored, human_corrected, ai_assisted, ai_generated, team_convention and unknown. The latest choice replaces the previous one. Team convention is an exclusion label for project-driven changes. A correction label covers the entire commit and cannot isolate human edits inside it.

By default all matched commits remain eligible, including AI work. Use --confirmed-only consistently on profile, inspect, review, export and benchmark to include only locally labeled human_authored and human_corrected commits. This view has separate approval fingerprints. Existing memories gain an empty attribution table on open. Re-run learn before labeling new history.

## Inspect possible intent

```bash
dna intent --repo . --ref HEAD
dna ast --repo . --ref HEAD --paths --names
```

The first command uses local Python AST rules. Match zero-based file_index values to the second report's files for the same commit. Only the second command prints paths and names. Neither writes memory. Candidate signals include increases in test_ functions in tests, handlers, conditional raises and explicit functools.cache or functools.lru_cache decorators in source. A refactor prefix plus new and edited functions in one modified source file suggests possible extraction. Titles alone never generate a candidate.

Review mixed findings for opposite file deltas or added bare handlers. Check coverage for skipped files. Per-file net counts can hide replacements. Root snapshots, recognized revert titles and missing evidence trigger abstention. Results do not establish motives, authorship, test coverage or performance.

## Compare Python definitions

```bash
dna ast --repo . --ref HEAD
dna ast --repo . --ref HEAD --paths --names
```

This standalone command reads committed blobs without importing the project. It uses the running Python parser for .py and .pyi. Names and paths are opt-in. Commit IDs remain visible. The report does not update memory or infer intent.

The comparison matches classes and functions by kind and qualified name within each Git file pair. Formatting and comments are ignored. Changing a method also changes its enclosing class. A renamed function appears as removal and addition. Module-level edits outside definitions may only appear in the file metrics. Nonzero deltas count import statements, exception handlers, bare except clauses, raises and async functions.

Coverage lists skipped files separately, including unsupported types, duplicate definitions, parser failures, binary data and blobs larger than 1 MiB. A missing count means zero. Use trusted local repositories. See the diff command for individual line edits.

## Inspect one commit

```bash
dna diff --repo . --ref HEAD
dna diff --repo . --ref HEAD~1 --paths
```

Works independently of init and author filters. Select a trusted local repository and a non-merge commit. JSON includes file operations, mode changes, path-based language/category, and zero-context hunk coordinates. Each hunk gives old_start, deleted, new_start and added using Git's unified diff conventions. Binary line counts are null and excluded from line totals. Git detects renames at 50% similarity. A pure rename counts once here, while legacy profile counts remain unchanged.

Patch content is processed in memory and never included in the report. Large patches can use significant memory. Paths are opt-in. Commit IDs can still identify projects. No database writes or automatic profile updates occur. The command reports changes without assigning intent.

## What works today

- Local read-only collection from Git refs; no checkout, fetch, model call, or working-tree modification.
- Author alias filtering using exact case-insensitive Git author email matching, not commit committer identity.
- Metadata-only observations: changed path categories, language proxies, line counts, conventional-title syntax, and apparent reverts. No raw diff, file path, subject, or plaintext email is stored.
- Incremental observation ingestion, with the same commit counted once globally across forks. Repository-level views remain separate.
- Four observational signals: test co-change, documentation co-change, small change scope, conventional title syntax.
- Explicit support, counterexamples, definitions, evidence commit hashes, and review statuses.
- Snapshot-bound review: changed evidence invalidates an older approval, so stale observations are not exported as approved.
- Portable Markdown context suitable for manual integration into an agent's context. No agent integration is installed automatically.
- Chronological holdout evaluation of simple binary behavior predictors. This is **not** a benchmark of coding quality, debugging, or on-call performance.

## Architecture

```text
Local Git history
       |
       v
Read-only collector -> Observation store (SQLite)
       |
       v
Versioned signal engine -> Evidence-backed profiles
       |
       v
Human review gate -> Portable agent context
       |
       +--> Model proposals / decision memory / retrieval
                    -> read-only MCP tools
                    -> Future advisory on-call
                    -> explicitly authorized execution gateway
```

Developer DNA separates an observed engineering behavior from a developer's intention, a project rule, and authorization. Git history alone cannot reliably identify human-written versus AI-generated code, prove a user's reasoning, or capture unrecorded incident decisions. The roadmap deliberately separates these problems.

## Testing

```bash
python -m pip install -e .
python -m unittest discover -s tests -v
```

The tests create repositories in temporary directories and do not access user repositories or the network.

## Scope and limitations

The metadata collector uses extension and path heuristics. Separate AST analysis covers Python and optional C. Conventional-title detection is syntactic. Git author email is self-reported. Apparent reverts are identified by common subject prefixes, not semantic inversion. Merge commits are excluded. Renames count as deletion/addition. Local repository identities derive from the Git common directory; moving or copying repositories can create another identity. History is additive across imports, so rewritten or abandoned branches remain in the database until reset. The collector scans ref metadata on every run but only computes diff statistics for new attributed objects.

The threshold and sample counts quantify historical evidence, not model confidence or developer fidelity. Aggregate observations must not be interpreted as universal cross-project preferences. Project-specific patterns can differ; the user must review the applicable scope. See [Architecture](docs/ARCHITECTURE.md), [Learning contract](docs/LEARNING_CONTRACT.md), [Roadmap](ROADMAP.md), and [Security](SECURITY.md).

## Contributing

Contributions across languages, developer tooling, learning/evaluation, privacy, and incident response are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

Apache License 2.0. See [LICENSE](LICENSE). The license applies to the project source, not to analyzed repositories, personal profiles, or incident information.

Copyright 2026 Developer DNA contributors · [NOTICE](NOTICE) · [Brand guidelines](TRADEMARK.md) · [Governance](docs/GOVERNANCE.md) · [Contributing](CONTRIBUTING.md)
