"""Local CLI. Exports context to stdout, never edits inspected repositories."""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
from pathlib import Path

from . import __version__
from .attribution import LABELS, inspect_commit
from .collector import GitError, author_id, collect, repository
from .learning import benchmark, profile
from .store import Store


def dump(obj):
    print(json.dumps(obj, indent=2, ensure_ascii=True))


def render_profile(data):
    print(f"Developer DNA | {data['unique_commits']} unique attributed commits | {len(data['repositories'])} repositories")
    print(data["attribution"])
    for pattern in data["patterns"]:
        total = pattern["eligible"]
        rate = f"{pattern['support_ratio']:.0%}" if total else "n/a"
        print(f"{pattern['id']}  {pattern['support']}/{total} ({rate})  "
              f"{'candidate' if pattern['candidate'] else 'observation'}  {pattern['review_status']}")
        print("  " + pattern["definition"])


def export_context(data, repo_id, include_candidates=False):
    if repo_id and repo_id not in data["repositories"]:
        raise ValueError("Unknown repository ID. Run dna profile --json to list repositories.")
    lines = [
        "# Developer DNA context", "",
        "Generated from local Git observations; not an authorization policy.",
        "Follow current project instructions, tests, and security constraints first.",
        "Git author attribution does not establish whether a human or AI wrote the code.", "",
        data["attribution"], "",
        "## Reviewed observations",
    ]
    allowed = [p for p in data["patterns"]
               if p["repository_id"] is None or p["repository_id"] == repo_id]
    approved = [p for p in allowed if p["review_status"] == "approved"]
    for p in approved:
        scope = "aggregate (not a universal rule)" if p["repository_id"] is None else "selected repository"
        lines.append(f"- {p['label']} ({p['support']}/{p['eligible']} eligible commits; {scope}; explicitly reviewed).")
    if not approved:
        lines.append("- None. Review observations before treating them as personal context.")
    if include_candidates:
        lines.extend(["", "## Unverified candidates (hypotheses only)"])
        candidates = [p for p in allowed if p["candidate"] and p["review_status"] in ("unreviewed", "stale")]
        for p in candidates:
            lines.append(f"- {p['label']} ({p['support']}/{p['eligible']} eligible commits; {p['review_status']}).")
        if not candidates:
            lines.append("- None.")
    return "\n".join(lines)


def parser():
    p = argparse.ArgumentParser(prog="dna", description="Local-first, evidence-driven developer memory")
    p.add_argument("--version", action="version", version=__version__)
    p.add_argument("--db", type=Path, default=Path(os.environ.get("DNA_DB", str(Path.home()/".dna"/"memory.sqlite3"))),
                   help="SQLite memory path (place before subcommand)")
    sub = p.add_subparsers(dest="command", required=True)
    diff = sub.add_parser("diff", help="Inspect one commit without opening a memory database")
    diff.add_argument("--repo", required=True)
    diff.add_argument("--ref", default="HEAD")
    diff.add_argument("--paths", action="store_true", help="Include local filenames in JSON")
    structure = sub.add_parser("ast", help="Compare code structure across a commit")
    structure.add_argument("--repo", required=True)
    structure.add_argument("--ref", default="HEAD")
    structure.add_argument("--paths", action="store_true", help="Include filenames")
    structure.add_argument("--names", action="store_true", help="Include symbol names")
    intent = sub.add_parser("intent", help="Suggest possible reasons for a commit")
    intent.add_argument("--repo", required=True)
    intent.add_argument("--ref", default="HEAD")
    from .start import register as register_start
    register_start(sub)
    from .decisions import register
    register(sub)
    model = sub.add_parser("semantic", help="Preview evidence or explicitly request a hypothesis")
    model.add_argument("--repo", required=True, type=Path)
    model.add_argument("--ref", default="HEAD")
    model.add_argument("--provider", choices=("ollama", "openai-compatible"))
    model.add_argument("--endpoint")
    model.add_argument("--model")
    for name in ("overview", "recall", "serve", "replay", "support"):

        tool = sub.add_parser(name)
        tool.add_argument("--repo", required=True)
        if name == "replay":
            tool.add_argument("--confirmed-only", action="store_true")
        if name == "support":
            tool.add_argument("--issue", required=True, help="Issue text or - for stdin")
            tool.add_argument("--severity", default="unknown", choices=("unknown", "low", "high", "critical"))
            tool.add_argument("--constraint", action="append", default=[])
        if name == "recall":
            tool.add_argument("--query", required=True)
            tool.add_argument("--constraint", action="append", default=[])
            tool.add_argument("--limit", type=int, default=5)
    patterns = sub.add_parser("patterns", help="Compare recurring Python changes across learned repositories")
    patterns.add_argument("--repo", action="append", required=True)
    patterns.add_argument("--confirmed-only", action="store_true")
    attr = sub.add_parser("attribution", help="Inspect Git credits or annotate a learned commit")
    attr.add_argument("--repo", required=True, type=Path)
    attr.add_argument("--ref", default="HEAD")
    decision = attr.add_mutually_exclusive_group()
    decision.add_argument("--confirm", choices=LABELS)
    decision.add_argument("--clear", action="store_true")
    init = sub.add_parser("init", help="Create a memory for one opted-in developer")
    init.add_argument("--author", action="append", required=True, help="Git author email; repeat for aliases")
    learn = sub.add_parser("learn", help="Read Git metadata at a local ref")
    learn.add_argument("--repo", required=True)
    learn.add_argument("--ref", default="HEAD")
    prof = sub.add_parser("profile", help="Show evidence-backed behavioral observations")
    prof.add_argument("--json", action="store_true")
    ins = sub.add_parser("inspect", help="Inspect one pattern and its complete evidence")
    ins.add_argument("pattern")
    rev = sub.add_parser("review", help="Approve or reject current evidence snapshot")
    rev.add_argument("pattern")
    rev.add_argument("decision", choices=["approve", "reject"])
    exp = sub.add_parser("export", help="Print portable, opt-in agent context")
    exp.add_argument("--format", choices=["agents-md"], default="agents-md")
    exp.add_argument("--repo-id")
    exp.add_argument("--include-candidates", action="store_true")
    bench = sub.add_parser("benchmark", help="Measure held-out behavioral proxy prediction")
    bench.add_argument("--train-fraction", type=float, default=0.7)
    for command in (prof, ins, rev, exp, bench):
        command.add_argument("--confirmed-only", action="store_true",
                             help="Include locally confirmed human authorship and corrections only")
    return p


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        if args.command == "start" and args.demo:
            from .start import demo
            demo(args.db, args)
            return 0
        if args.command == "semantic":
            from .semantic import propose
            dump(propose(args.repo.expanduser(), args.ref, args.provider, args.endpoint, args.model))
            return 0
        if args.command in ("overview", "recall", "serve", "replay", "support"):
            from .context import readonly, retrieve, server, summary
            _, repo = repository(args.repo)
            with readonly(args.db) as store:
                if repo.id not in store.repositories():
                    raise ValueError("Learn this repository first")
                if args.command == "replay":
                    from .replay import replay
                    dump(replay(store, repo.id, args.confirmed_only))
                elif args.command == "support":
                    from .support import advise
                    issue = sys.stdin.read(16001) if args.issue == "-" else args.issue
                    dump(advise(store, repo.id, issue, args.constraint, args.severity))
                elif args.command == "overview":
                    dump(summary(store, repo.id)[0])
                elif args.command == "recall":
                    dump(retrieve(store, repo.id, args.query, args.constraint, args.limit))
            if args.command == "serve":
                server(args.db, repo.id).run(transport="stdio")
            return 0
        if args.command == "intent":
            from .intent import infer
            dump(infer(Path(args.repo).expanduser().resolve(strict=True), args.ref))
            return 0
        if args.command == "ast":
            from .structure import analyze
            dump(analyze(Path(args.repo).expanduser().resolve(strict=True),
                         args.ref, args.paths, args.names))
            return 0
        if args.command == "diff":
            from .diff import report
            dump(report(Path(args.repo).expanduser().resolve(strict=True), args.ref, args.paths))
            return 0
        if args.command == "attribution" and not args.db.expanduser().exists():
            dump(inspect_commit(args.repo.expanduser(), args.ref, confirm=args.confirm, clear=args.clear))
            return 0
        with Store(args.db) as store:
            if args.command == "start":
                from .start import start
                start(store, args)
            elif args.command == "init":
                store.init({author_id(e) for e in args.author})
                print("Developer memory initialized. Author aliases are fixed for this database.")
            elif args.command == "learn":
                authors = store.authors()
                path, repo = repository(args.repo)
                count = store.add(repo, collect(path, repo, authors, args.ref, store.known(repo.id)))
                print(f"Added {count} new attributed commits. Repository ID: {repo.id}")
            elif args.command == "decision":
                from .decisions import run
                dump(run(store, args))
            elif args.command == "patterns":
                from .patterns import compare
                dump(compare(store, args.repo, args.confirmed_only))
            elif args.command == "attribution":
                dump(inspect_commit(args.repo.expanduser(), args.ref, store, args.confirm, args.clear))
            elif args.command == "benchmark":
                result = benchmark(store.observations(args.confirmed_only), args.train_fraction)
                result["confirmed_only"] = args.confirmed_only
                dump(result)
            else:
                data = profile(store, args.confirmed_only)
                if args.command == "profile":
                    dump(data) if args.json else render_profile(data)
                elif args.command == "export":
                    print(export_context(data, args.repo_id, args.include_candidates))
                elif args.command in ("inspect", "review"):
                    pattern = next((p for p in data["patterns"] if p["id"] == args.pattern), None)
                    if pattern is None:
                        raise ValueError("Unknown pattern ID. Run dna profile to list IDs.")
                    if args.command == "inspect":
                        dump(pattern)
                    else:
                        if args.decision == "approve" and not pattern["candidate"]:
                            raise ValueError("Only current candidates meeting the evidence threshold can be approved.")
                        store.review(pattern["id"], pattern["fingerprint"], args.decision)
                        print(f"Saved {args.decision} for {pattern['id']} evidence snapshot.")
        return 0
    except (GitError, ValueError, OSError, sqlite3.Error) as exc:
        print(f"dna: {exc}", file=sys.stderr)
        return 1
