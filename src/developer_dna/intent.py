"""Local, single-commit hypotheses based on directional structural evidence."""
import re
from collections import defaultdict

from .collector import _git, classify
from .structure import analyze

# A conventional title may corroborate an observation but cannot create one.
RULES = (
    ("test_coverage", "test", "test_functions", "test",
     "Test discovery and actual coverage are unknown."),
    ("error_handling", "source", "handlers", "fix",
     "New handlers can also hide errors."),
    ("validation", "source", "raise_guards", "fix",
     "A conditional raise may enforce an internal invariant."),
    ("memoization", "source", "cache_decorators", "perf",
     "Decorator names do not establish runtime behavior or speedup."),
)


def infer(repo, ref="HEAD"):
    data = analyze(repo, ref, paths=True)
    return infer_from_analysis(repo, data)


def infer_from_analysis(repo, data):
    sha = data["commit"]
    title = _git(repo, "show", "-s", "--format=%s", "--no-notes", "--no-show-signature",
                 sha, "--").decode("utf8", "replace").strip().lower()
    match = re.match(r"^(test|fix|perf|refactor|revert)(?:\([^()]+\))?!?:\s+", title)
    prefix = match[1] if match else None
    report = dict(schema_version=1, rules_version=1, commit=sha, parent=data["parent"],
                  coverage=data["coverage"], title_type=prefix, hypotheses=[],
                  status="abstained", reasons=[])
    if not data["parent"] or prefix == "revert" or title.startswith("revert "):
        report["reasons"].append("initial_snapshot" if not data["parent"] else "possible_revert")
        return report

    signals = defaultdict(list)
    for index, item in enumerate(data["files"]):
        if item["status"] != "analyzed":
            continue
        role = classify(item["path"])[0]
        for key, delta in item["delta"].items():
            signals[role, key].append(dict(file_index=index, metric=key, delta=delta))
        if role == "source" and item["git_status"] == "M":
            functions = [c for c in item["changes"] if c["kind"] == "function"]
            actions = {c["action"] for c in functions}
            if {"added", "modified"} <= actions:
                signals[role, "function_split"].append(dict(
                    file_index=index, metric="function_split",
                    lines=[c["new_line"] for c in functions if c["new_line"]]))

    def propose(label, evidence, contrary, hint, limitation):
        report["hypotheses"].append(dict(
            intent=label, evidence=evidence, counterevidence=contrary,
            title_support=prefix == hint, limitation=limitation,
            status="mixed" if contrary else "candidate"))

    for label, role, key, hint, limitation in RULES:
        rows = signals[role, key]
        positive = [r for r in rows if r["delta"] > 0]
        if positive:
            contrary = [r for r in rows if r["delta"] < 0]
            if key == "handlers":
                contrary.extend(r for r in signals[role, "bare_except"] if r["delta"] > 0)
            propose(label, positive, contrary, hint, limitation)
    if prefix == "refactor" and signals["source", "function_split"]:
        propose("possible_extraction", signals["source", "function_split"], [], "refactor",
                "Added and modified functions may be unrelated. No call graph was checked.")
    if report["hypotheses"]:
        report["status"] = "review_needed"
    else:
        report["reasons"].append("no_matching_evidence")
    return report
