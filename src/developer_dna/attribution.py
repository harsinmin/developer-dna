"""Separate untrusted Git declarations from explicit local annotations."""
from .collector import _git, author_id
from .diff import revisions_for

LABELS = ("human_authored", "ai_generated", "ai_assisted", "human_corrected",
          "team_convention", "unknown")


def inspect_commit(path, ref="HEAD", store=None, confirm=None, clear=False):
    _, sha = revisions_for(path, ref)
    raw = _git(path, "show", "-s", "--no-notes", "--no-show-signature",
               "--format=%ae%x00%ce%x00%(trailers:only,unfold)", sha, "--")
    author, committer, trailers = raw.decode("utf8", "replace").split("\0", 2)
    signals = set()
    claims = set()
    if author.casefold() != committer.casefold():
        signals.add("different_committer")
    if author.casefold().split("@")[0].endswith("[bot]"):
        signals.add("bot_author_marker")
    for line in trailers.splitlines():
        key, _, value = line.partition(":")
        key, value = key.strip().lower(), value.strip().lower()
        if not value:
            continue
        if key == "co-authored-by":
            signals.add("coauthor")
            if "[bot]@" in value:
                signals.add("bot_coauthor_marker")
        elif key == "dna-origin":
            if value in LABELS:
                claims.add(value)
            else:
                signals.add("unrecognized_declaration")
        elif key in ("ai-assisted-by", "ai-generated-by"):
            claims.add("ai_assisted" if key == "ai-assisted-by" else "ai_generated")
        elif key == "assisted-by":
            signals.add("assistant_credit")
    if len(claims) > 1:
        signals.add("conflicting_declarations")
    report = dict(schema_version=1, commit=sha, signals=sorted(signals),
                  declarations=sorted(claims), origin="unknown", confirmed=False,
                  learned=None, author_match=None)
    if store is None:
        if confirm is not None or clear:
            raise ValueError("A memory database is required for annotations.")
        return report
    try:
        aid = author_id(author)
    except ValueError:
        aid = None
    report["author_match"] = aid in store.authors()
    report["learned"] = store.has_commit(sha)
    if confirm is not None or clear:
        if not report["author_match"] or not report["learned"]:
            raise ValueError("Only annotate learned commits matching this memory's author aliases.")
        if confirm is not None and (clear or confirm not in LABELS):
            raise ValueError("Invalid attribution decision")
        store.annotate(sha, confirm)
    decision = store.annotations().get(sha)
    if decision is not None:
        report.update(origin=decision, confirmed=True)
    return report
