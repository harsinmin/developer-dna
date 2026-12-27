"""Frozen chronological holdouts for observable Git signals."""
from .learning import SIGNALS, unique_commits, measured


def score(samples, prediction):
    if not samples:
        return dict(samples=0, accuracy=None, brier=None)
    return dict(samples=len(samples),
                accuracy=sum((prediction >= .5) == y for _, y in samples)/len(samples),
                brier=sum((prediction-int(y))**2 for _, y in samples)/len(samples))


def replay(store, rid, confirmed_only=False):
    rows = store.observations(confirmed_only)
    local = unique_commits([c for c in rows if c.repository_id == rid])
    times = sorted({c.authored_at for c in local})
    result = dict(repository_id=rid, confirmed_only=confirmed_only,
                  method="frozen_author_time", status="insufficient_data")
    if len(times) < 3:
        return result
    a = times[min(len(times)-2, int(len(times)*.7))]
    b = times[min(len(times)-1, max(times.index(a)+1, int(len(times)*.85)))]
    train = [c for c in local if c.authored_at < a]
    elsewhere = unique_commits([c for c in rows if c.repository_id != rid and c.authored_at < a])
    local_ids = {c.commit for c in local}
    transfer = [c for c in elsewhere if c.commit not in local_ids]
    result.update(status="ok", train_end_exclusive=a, test_start=b, train=len(train),
                  transfer=len(transfer), signals={})
    for rule in SIGNALS:
        history = measured(rule, train)
        extra = measured(rule, transfer)
        valid = measured(rule, [c for c in local if a <= c.authored_at < b])
        test = measured(rule, [c for c in local if c.authored_at >= b])
        base = (1+sum(y for _, y in history))/(2+len(history))
        pooled = (1+sum(y for _, y in history+extra))/(2+len(history)+len(extra))
        options = {"fixed": .5, "repository": base, "personal": pooled}
        result["signals"][rule.id] = dict(
            train=len(history), transfer=len(extra),
            models={k: dict(probability=p, validation=score(valid, p), test=score(test, p))
                    for k, p in options.items()})
    return result
