"""Replay learned commits with explicit denominators and scope checks."""
from collections import Counter
from math import sqrt

from .collector import classify, repository, GitError
from .intent import infer_from_analysis, RULES
from .learning import MIN_SAMPLES, SUPPORT_THRESHOLD
from .structure import analyze

INTENTS = [rule[0] for rule in RULES] + ["possible_extraction"]


def summarize(rows):
    ordered = sorted(rows, key=lambda r: (r["time"], r["commit"]))
    valid = [r for r in ordered if r["result"] != "mixed"]
    n = len(valid)
    hits = sum(r["result"] == "support" for r in valid)
    result = dict(eligible=n, support=hits, nonmatches=n-hits, mixed=len(rows)-n,
                  rate=None, wilson95=None, trend=None, evidence=ordered,
                  status="insufficient")
    if not n:
        return result
    p, z = hits/n, 1.96
    center = p + z*z/(2*n)
    width = z * sqrt((p*(1-p) + z*z/(4*n))/n)
    result.update(rate=p, wilson95=[max(0, (center-width)/(1+z*z/n)),
                                    min(1, (center+width)/(1+z*z/n))])
    if n >= MIN_SAMPLES:
        result["status"] = "recurring" if p >= SUPPORT_THRESHOLD else "below_threshold"
    if n >= 2 * MIN_SAMPLES:
        cutoff = valid[n//2]["time"]
        early = [r for r in valid if r["time"] < cutoff]
        late = valid[len(early):]
        if min(len(early), len(late)) >= MIN_SAMPLES:
            a, b = [sum(r["result"] == "support" for r in group)/len(group)
                    for group in (early, late)]
            result["trend"] = dict(cutoff=cutoff, earlier=a, later=b, change=b-a)
    return result


def compare_scopes(groups, strict):
    by_repo = {key: summarize(rows) for key, rows in groups.items()}
    frequency = Counter(r["commit"] for rows in groups.values() for r in rows)
    independent = {key: summarize([r for r in rows if frequency[r["commit"]] == 1])
                   for key, rows in groups.items()}
    states = Counter(s["status"] for s in independent.values())
    unique = {r["commit"]: r for key in sorted(groups) for r in groups[key]}
    scope = "insufficient"
    if states["recurring"] and states["below_threshold"]:
        scope = "varies_by_repo"
    elif states["recurring"] >= 2:
        scope = "personal_candidate" if strict else "cross_repo_observation"
    elif states["recurring"]:
        scope = "single_repo"
    elif states["below_threshold"]:
        scope = "below_threshold"
    return dict(scope=scope, aggregate=summarize(list(unique.values())),
                repositories=by_repo, exclusive={k: {field: value for field, value in s.items()
                if field != "evidence"} for k, s in independent.items()})


def compare(store, paths, strict=False):
    known = store.repositories()
    repos = {}
    for path in paths:
        local, repo = repository(path)
        if repo.id not in known:
            raise ValueError("Run dna learn for each repository first.")
        repos[repo.id] = local
    groups = {key: {rid: [] for rid in repos} for key in INTENTS}
    coverage = {rid: Counter() for rid in repos}
    labels = store.annotations()
    for obs in store.observations():
        rid = obs.repository_id
        if rid not in repos:
            continue
        stats = coverage[rid]
        origin = labels.get(obs.commit, "unreviewed")
        if strict and origin not in ("human_authored", "human_corrected"):
            stats["excluded_origin"] += 1
            continue
        try:
            data = analyze(repos[rid], obs.commit, paths=True)
            intent = infer_from_analysis(repos[rid], data)
        except GitError:
            stats["git_error"] += 1
            continue
        if not data["parent"] or "possible_revert" in intent["reasons"]:
            stats["root_or_revert"] += 1
            continue
        python = [f for f in data["files"] if f["path"].endswith((".py", ".pyi"))]
        if any(f["status"] != "analyzed" for f in python):
            stats["incomplete_python"] += 1
            continue
        source = [f for f in python if classify(f["path"])[0] == "source"
                  and (f["changes"] or f["delta"])]
        if not source:
            stats["no_structural_source_change"] += 1
            continue
        stats["evaluated"] += 1
        candidates = {h["intent"]: h for h in intent["hypotheses"]}
        for key, by_repo in groups.items():
            if key == "possible_extraction" and intent["title_type"] != "refactor":
                continue
            h = candidates.get(key)
            outcome = "nonmatch" if not h else "mixed" if h["counterevidence"] else "support"
            by_repo[rid].append(dict(commit=obs.commit, repository_id=rid, time=obs.authored_at,
                                    origin=origin, result=outcome))
    return dict(schema_version=1, confirmed_only=strict, coverage=coverage,
                minimum=MIN_SAMPLES, threshold=SUPPORT_THRESHOLD,
                patterns={k: compare_scopes(g, strict) for k, g in groups.items()})
