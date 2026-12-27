"""Time-weighted observations and retrospective model agreement."""
from collections import Counter

from .decisions import events
from .learning import SIGNALS, measured, unique_commits


def weight(timestamp, now, days):
    if not 1 <= days <= 3650:
        raise ValueError("Half-life must be 1–3650 days.")
    return 2**(-max(0, now-timestamp)/(86400*days))


def trend(signal, commits, now, days):
    rows = measured(signal, commits)
    weights = [weight(c.authored_at, now, days) for c, _ in rows]
    total = sum(weights)
    hits = sum(y for _, y in rows)
    recent = sum(w*y for w, (_, y) in zip(weights, rows))/total if total else None
    return dict(id=signal.id, hits=hits, n=len(rows), rate=hits/len(rows) if rows else None,
                recent=recent, mass=total,
                evidence=[[c.commit, c.authored_at, y] for c, y in reversed(rows)])


def snapshot(store, selected, now, days, strict):
    weight(now, now, days)
    labels = store.annotations()
    rows = [c for c in store.observations(strict) if c.repository_id in selected]
    groups = [("all", "All repositories", unique_commits(rows))]
    groups.extend((rid, label, [c for c in rows if c.repository_id == rid])
                  for rid, label in selected.items())
    versions = {}
    for rid in selected:
        for row in events(store, rid):
            versions[rid, row["commit"]] = row
    result = []
    for rid, label, commits in groups:
        ids = {c.commit for c in commits}
        choices = [r for (repo, sha), r in versions.items()
                   if r["active"] and (rid == "all" or rid == repo) and sha in ids
                   and (not strict or r["origin_at_review"] in ("human_authored", "human_corrected"))]
        proposals = [r for r in choices if r.get("reviewed_proposal")]
        matches = sum(r["choice"].strip().casefold() == r["reviewed_proposal"]["choice"].strip().casefold()
                      for r in proposals)
        result.append(dict(id=rid, label=label, count=len(commits),
                           origins=dict(Counter(labels.get(c.commit, "unreviewed") for c in commits)),
                           languages=dict(Counter(lang for c in commits for lang in c.languages)),
                           choices=len(choices), proposals=len(proposals), matches=matches,
                           signals=[trend(s, commits, now, days) for s in SIGNALS]))
    return dict(groups=result, now=now, days=days, strict=strict)
