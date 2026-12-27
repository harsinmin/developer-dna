"""Repository-local decision notes, append-only revisions and prequential replay."""
import json
from collections import Counter

from .collector import repository
from .diff import revisions_for
from .intent import infer


def register(sub):
    group = sub.add_parser("decision", help="Review, recall and replay local engineering choices")
    actions = group.add_subparsers(dest="action", required=True)
    for action in ("draft", "save", "history", "retire", "recall", "evaluate"):
        cmd = actions.add_parser(action)
        cmd.add_argument("--repo", required=True)
        if action in ("recall", "evaluate"):
            cmd.add_argument("--confirmed-only", action="store_true",
                             help="Use origin snapshots recorded at decision review time")
        if action not in ("recall", "evaluate"):
            cmd.add_argument("--ref", default="HEAD")
        if action in ("save", "retire"):
            cmd.add_argument("--revision", required=True, type=int, help="Expected current revision")
        if action in ("save", "recall"):
            cmd.add_argument("--context", required=True)
            cmd.add_argument("--constraint", action="append", default=[])
        if action == "save":
            cmd.add_argument("--choice", required=True)
            cmd.add_argument("--review-proposal", help="JSON proposal reviewed for this commit")
            cmd.add_argument("--alternative", action="append", default=[])
            cmd.add_argument("--reason")
            cmd.add_argument("--lesson")
            cmd.add_argument("--outcome", choices=("unknown", "success", "failure", "mixed"),
                             default="unknown")


def events(store, rid, sha=None):
    query = """SELECT seq, recorded_at, commit_sha, revision, payload
               FROM decision_events WHERE repository_id=?"""
    params = [rid]
    if sha:
        query += " AND commit_sha=?"
        params.append(sha)
    for seq, stamp, commit, rev, raw in store.conn.execute(query + " ORDER BY seq", params):
        yield dict(json.loads(raw), seq=seq, recorded_at=stamp, commit=commit, revision=rev)


def append(store, rid, sha, expected, payload):
    with store.conn:
        store.conn.execute("BEGIN IMMEDIATE")
        current = store.conn.execute(
            "SELECT COALESCE(MAX(revision),0) FROM decision_events WHERE repository_id=? AND commit_sha=?",
            (rid, sha)).fetchone()[0]
        if current != expected:
            raise ValueError("Revision changed. Read decision history before saving.")
        store.conn.execute("INSERT INTO decision_events(repository_id,commit_sha,revision,payload) "
                           "VALUES (?,?,?,?)", (rid, sha, current+1, json.dumps(payload)))
    return {"commit": sha, "revision": current+1, "active": payload["active"]}


def clean(value):
    if not value.strip():
        raise ValueError("Decision fields cannot be blank.")
    return value.strip()


def key(row):
    return row["context"], tuple(row["constraints"])


def predict(matches):
    votes = Counter(r["choice"] for r in matches if r["outcome"] == "success")
    failed = {r["choice"] for r in matches if r["outcome"] in ("failure", "mixed")}
    if not votes:
        return None
    best = votes.most_common(1)[0][0]
    if best in failed or list(votes.values()).count(votes[best]) > 1:
        return None
    return best


def eligible(row, strict):
    return not strict or row.get("origin_at_review") in ("human_authored", "human_corrected")


def evaluate(stream, strict=False):
    # Only first saves are targets. Revisions affect subsequent predictions only.
    active = {}
    total = attempted = correct = 0
    for row in stream:
        if row["revision"] == 1 and eligible(row, strict):
            total += 1
            prior = [r for r in active.values() if key(r) == key(row)
                     and r["authored_at"] < row["authored_at"]]
            guess = predict(prior)
            if guess is not None:
                attempted += 1
                correct += guess == row["choice"]
        if row["active"] and eligible(row, strict):
            active[row["commit"]] = row
        else:
            active.pop(row["commit"], None)
    return dict(confirmed_only=strict, targets=total, predicted=attempted, abstained=total-attempted, correct=correct,
                coverage=attempted/total if total else None,
                accuracy=correct/attempted if attempted else None,
                method="first-save replay, earlier author time and earlier event sequence")


def run(store, args):
    store.authors()
    path, repo = repository(args.repo)
    rid = repo.id
    if rid not in store.repositories():
        raise ValueError("Learn this repository first.")
    if args.action == "evaluate":
        return evaluate(events(store, rid), args.confirmed_only)
    if args.action in ("save", "recall"):
        context = clean(args.context).casefold()
        constraints = sorted({clean(c).casefold() for c in args.constraint})
    if args.action == "recall":
        latest = {r["commit"]: r for r in events(store, rid)}
        matches = [r for r in latest.values() if r["active"] and eligible(r, args.confirmed_only)
                   and key(r) == (context, tuple(constraints))]
        return dict(confirmed_only=args.confirmed_only, matches=matches, predicted_choice=predict(matches))
    _, sha = revisions_for(path, args.ref)
    record = store.conn.execute(
        "SELECT authored_at FROM observations WHERE repository_id=? AND commit_sha=?",
        (rid, sha)).fetchone()
    if not record:
        raise ValueError("Learn this commit with a matching author first.")
    history = list(events(store, rid, sha))
    if args.action == "history":
        return history
    if args.action == "retire":
        if not history or not history[-1]["active"]:
            raise ValueError("No active decision to retire.")
        return append(store, rid, sha, args.revision, {"active": False})
    evidence = infer(path, sha)
    base = dict(active=True, authored_at=record[0], evidence=evidence,
                origin_at_review=store.annotations().get(sha, "unreviewed"))
    if args.action == "draft":
        return dict(base, revision=len(history), context=None, constraints=None, choice=None,
                    alternatives=None, reason=None, outcome="unknown", lesson=None, active=False)
    if args.review_proposal:
        from .semantic import validate, evidence_for
        with open(args.review_proposal, encoding="utf8") as source:
            draft = json.loads(source.read(131073))
        if not isinstance(draft, dict) or draft.get("commit") != sha or draft.get("status") != "review_needed":
            raise ValueError("Expected a reviewed proposal for this exact commit")
        current = evidence_for(evidence)
        if draft.get("evidence") != current:
            raise ValueError("Evidence changed. Generate a fresh proposal.")
        validate(draft.get("proposal"), current)
        base["reviewed_proposal"] = draft["proposal"]
    base.update(context=context, constraints=constraints, choice=clean(args.choice),
                alternatives=[clean(a) for a in args.alternative] or None,
                reason=clean(args.reason) if args.reason is not None else None,
                outcome=args.outcome, lesson=clean(args.lesson) if args.lesson is not None else None)
    return append(store, rid, sha, args.revision, base)
