"""Explainable behavioral proxies, not inferred personal intentions."""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Callable

from .model import CommitObservation

MIN_SAMPLES = 5
SUPPORT_THRESHOLD = 0.70
ENGINE_VERSION = "1"


@dataclass(frozen=True)
class Signal:
    id: str
    label: str
    category: str
    definition: str
    measure: Callable[[CommitObservation], bool | None]


SIGNALS = (
    Signal("test-cochange", "Source changes often accompany test changes", "coding",
           "Eligible: non-revert commits with recognized source files. Positive: at least one recognized test file also changed.",
           lambda c: c.test_files > 0 if c.source_files > 0 else None),
    Signal("doc-cochange", "Source changes often accompany documentation changes", "communication",
           "Eligible: non-revert commits with recognized source files. Positive: at least one recognized documentation file also changed.",
           lambda c: c.doc_files > 0 if c.source_files > 0 else None),
    Signal("small-change", "Changes are often limited to three files or fewer", "decision",
           "Eligible: non-revert commits changing at least one file. Positive: one to three changed paths (renames count as two).",
           lambda c: c.files <= 3 if c.files else None),
    Signal("conventional-title", "Commit titles often use a conventional prefix", "communication",
           "Eligible: all non-revert, non-merge attributed commits. Positive: type(scope)!: description-style prefix; syntax only.",
           lambda c: c.conventional_title),
)


def unique_commits(observations):
    # Forks/worktrees can contain the same commit. Count an identical object once globally.
    selected = {}
    for c in observations:
        selected.setdefault(c.commit, c)
    return sorted(selected.values(), key=lambda c: (c.authored_at, c.commit))


def measured(signal, observations):
    return [(c, result) for c in observations if not c.apparent_revert
            if (result := signal.measure(c)) is not None]


def patterns(observations, repositories, review_state, confirmed_labels=None):
    result = []
    groups = [("developer", unique_commits(observations))]
    groups.extend((rid, [c for c in observations if c.repository_id == rid])
                  for rid in sorted(repositories))
    for scope, commits in groups:
        for signal in SIGNALS:
            evidence = measured(signal, commits)
            evidence.sort(key=lambda pair: (pair[0].commit, pair[0].repository_id))
            positives = sum(y for _, y in evidence)
            count = len(evidence)
            ratio = positives / count if count else None
            pattern_id = f"{scope}:{signal.id}"
            refs = [{"repository_id": c.repository_id, "commit": c.commit,
                     "authored_at": c.authored_at, "matches": y} for c, y in evidence]
            fingerprint = hashlib.sha256(json.dumps(
                [ENGINE_VERSION, pattern_id, refs], sort_keys=True).encode()).hexdigest()
            if confirmed_labels is not None:
                origins = [confirmed_labels[r["commit"]] for r in refs]
                fingerprint = hashlib.sha256(json.dumps([fingerprint, origins]).encode()).hexdigest()
            state = review_state(pattern_id, fingerprint)
            result.append({
                "id": pattern_id,
                "scope": "developer_aggregate" if scope == "developer" else "repository",
                "repository_id": None if scope == "developer" else scope,
                "category": signal.category,
                "label": signal.label,
                "definition": signal.definition,
                "eligible": count,
                "support": positives,
                "counterexamples": count - positives,
                "support_ratio": ratio,
                "candidate": count >= MIN_SAMPLES and ratio >= SUPPORT_THRESHOLD,
                "review_status": state,
                "fingerprint": fingerprint,
                "evidence": refs,
            })
    return result


def profile(store, confirmed_only=False):
    observations = store.observations(confirmed_only)
    labels = store.annotations()
    repositories = store.repositories()
    unique = unique_commits(observations)
    language_counts = {}
    for c in unique:
        for lang in c.languages:
            language_counts[lang] = language_counts.get(lang, 0) + 1
    return {
        "schema_version": 1,
        "engine_version": ENGINE_VERSION,
        "attribution": ("Locally confirmed human-authored or human-corrected commits only"
                        if confirmed_only else "Git author email match, including unverified and AI work"),
        "confirmed_only": confirmed_only,
        "origin_counts": {label: sum(labels.get(c.commit, "unreviewed") == label for c in unique)
                          for label in sorted({labels.get(c.commit, "unreviewed") for c in unique})},
        "candidate_threshold": {"min_samples": MIN_SAMPLES, "support_ratio": SUPPORT_THRESHOLD},
        "repositories": repositories,
        "unique_commits": len(unique),
        "repository_commit_records": len(observations),
        "apparent_reverts": sum(c.apparent_revert for c in unique),
        "language_commit_counts": language_counts,
        "patterns": patterns(observations, repositories, store.review_state, labels if confirmed_only else None),
    }


def benchmark(observations, fraction=0.7):
    """Chronological proxy prediction, not a coding or incident resolution benchmark."""
    if not 0 < fraction < 1:
        raise ValueError("Training fraction must be between 0 and 1.")
    commits = unique_commits(observations)
    if len(commits) < 2:
        return {"status": "insufficient_data", "unique_commits": len(commits)}
    index = max(1, min(len(commits)-1, int(len(commits)*fraction)))
    cutoff = commits[index].authored_at
    train = [c for c in commits if c.authored_at < cutoff]
    test = [c for c in commits if c.authored_at >= cutoff]
    report = {"status": "ok" if train and test else "insufficient_data",
              "method": "authored timestamp split, ties kept in test; developer-majority predictor",
              "train_commits": len(train), "test_commits": len(test), "cutoff": cutoff,
              "warning": "Proxy behavior prediction only; timestamps and Git attribution are not verified identity.",
              "signals": []}
    for signal in SIGNALS:
        a = measured(signal, train)
        b = measured(signal, test)
        if len(a) < MIN_SAMPLES or not b:
            report["signals"].append({"id": signal.id, "status": "insufficient_data",
                                      "train_eligible": len(a), "test_eligible": len(b)})
            continue
        prediction = sum(y for _, y in a) / len(a) >= 0.5
        report["signals"].append({"id": signal.id, "status": "ok",
                                  "train_eligible": len(a), "test_eligible": len(b),
                                  "prediction": prediction,
                                  "accuracy": sum(y == prediction for _, y in b) / len(b),
                                  "always_positive_accuracy": sum(y for _, y in b) / len(b),
                                  "always_negative_accuracy": sum(not y for _, y in b) / len(b)})
    return report
