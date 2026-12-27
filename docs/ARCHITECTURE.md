# Architecture v0.1

## Invariants

1. A developer owns their memory. Local-first, opt-in ingestion; no network by default.
2. A Git change is evidence of a recorded action, never proof of author's intent or identity.
3. Personal and repository-scoped evidence are different. Aggregate observations are descriptive, not universal prescriptions.
4. Approved, inferred, contradicted, and stale knowledge must be distinguishable.
5. Learning does not grant privileges. External execution, if later implemented, must use a separate policy gateway.
6. The memory layer is model-independent. Providers must be replaceable without migrating private knowledge into model weights.

## Component boundaries

| Component | Responsibility | Output |
| --- | --- | --- |
| Collector | Obtain metadata from an explicit local ref, filter opted-in aliases | CommitObservation |
| Store | Persist local observations, review snapshot decisions | SQLite schema v1 |
| Signals | Measure eligible observations and counterexamples | Pattern objects |
| Profile | Aggregate globally with SHA deduplication and separately per repository | Profile JSON v1 |
| Review | Record an explicit decision for an exact evidence fingerprint | approved/rejected/stale |
| Export | Print reviewed observations and optionally explicitly labeled candidates | Portable Markdown |
| Evaluation | Split strictly by authored timestamp; compare simple proxy prediction to fixed baselines | Benchmark JSON |

## Future contracts (not implemented)

- **Collector adapters**: PR reviews, GitLab, Bitbucket, editor and agent interactions, issue/incident timeline and explicit declarations. Each source must include provenance, consent, visibility, timestamp, and identity certainty.
- **Semantic learner**: receive a limited evidence bundle, produce proposed hypotheses with applicability, evidence IDs, contradictions and uncertainty. Return structured output; never silently promote it or modify reviewed memory. Model output is untrusted. A provider adapter must declare local/remote execution, redaction policy and cost limits.
- **DNA memory**: versioned distinction between observed fact, inferred preference, explicit user rule, project constraint and AI-acquired operational lesson. Keep personal and AI-origin evidence distinct.
- **Retrieval runtime**: retrieve current project rules and authorized memories for a task, with references and scope; resolve conflicts explicitly by authority, freshness and evidence.
- **Execution gateway**: policy-defined capabilities, narrow credentials, dry run, action idempotency, blast radius, rollback, audit, mandatory escalation and kill switch. Never use inferred DNA as authorization.
- **Autonomous on-call**: begin with read-only incident triage, compare with human-reviewed outcomes, graduate only after measured safety and quality.

## Evaluation roadmap

Proxy prediction is an early sanity check, not the project's north star. Later evaluation should compare identical models with no memory, project-only context, and personalized DNA context. Use held-out historical tasks, time-aware data splits and blind human review; track functional correctness, intervention rate, risk alignment, decision alignment, false escalations and authorized resolution rate. Evaluate cross-project transfer separately and avoid future-data leakage.
