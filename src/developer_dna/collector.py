"""Read-only Git collector. No working tree checkout, hooks, fetch, or code execution."""
from __future__ import annotations

import hashlib
import os
import re
import subprocess
from pathlib import Path, PurePosixPath
from typing import Iterator

from .model import CommitObservation, Repository


LANGUAGES = {
    ".py": "Python", ".pyi": "Python", ".js": "JavaScript", ".mjs": "JavaScript",
    ".cjs": "JavaScript", ".jsx": "JavaScript", ".ts": "TypeScript", ".tsx": "TypeScript",
    ".go": "Go", ".rs": "Rust", ".java": "Java", ".kt": "Kotlin", ".kts": "Kotlin",
    ".cs": "C#", ".fs": "F#", ".c": "C", ".h": "C/C++", ".cc": "C++",
    ".cpp": "C++", ".hpp": "C++", ".rb": "Ruby", ".php": "PHP",
    ".swift": "Swift", ".scala": "Scala", ".sql": "SQL", ".sh": "Shell",
    ".bash": "Shell", ".ps1": "PowerShell", ".lua": "Lua", ".r": "R",
    ".dart": "Dart", ".ex": "Elixir", ".exs": "Elixir", ".clj": "Clojure",
    ".vue": "Vue", ".svelte": "Svelte", ".html": "HTML", ".css": "CSS",
}
CONVENTIONAL = re.compile(r"^[a-zA-Z][a-zA-Z0-9-]*(?:\([^\r\n()]+\))?!?:\s+")
SHA = re.compile(r"^[0-9a-f]{40}$|^[0-9a-f]{64}$")
IGNORED_PARTS = {"node_modules", "vendor", "dist", "build", "generated", ".venv"}
TEST_PARTS = {"test", "tests", "__tests__", "spec", "specs"}
DOC_EXT = {".md", ".rst", ".adoc"}


class GitError(RuntimeError):
    pass


def author_id(email: str) -> str:
    value = email.strip().casefold()
    if not value or "@" not in value or any(c.isspace() for c in value):
        raise ValueError("Author must be a non-empty email address (Git author, not committer).")
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _git(repo: Path, *args: str) -> bytes:
    # Avoid inherited Git redirection variables and interactive prompts.
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update({"GIT_TERMINAL_PROMPT": "0", "GIT_OPTIONAL_LOCKS": "0",
                "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull,
                "GIT_NO_REPLACE_OBJECTS": "1", "GIT_NO_LAZY_FETCH": "1"})
    try:
        p = subprocess.run(["git", "-C", str(repo), "-c", "core.quotePath=false", *args],
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                           env=env, check=False, timeout=120)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise GitError(f"Git unavailable or timed out: {exc}") from exc
    if p.returncode:
        raise GitError(p.stderr.decode("utf-8", "replace").strip() or "Git command failed")
    return p.stdout


def repository(path: str | Path) -> tuple[Path, Repository]:
    path = Path(path).expanduser().resolve(strict=True)
    common = _git(path, "rev-parse", "--path-format=absolute", "--git-common-dir")
    key = Path(os.fsdecode(common).rstrip("\r\n")).resolve()
    # Shared worktrees share one identity; moved/copied repositories get a new identity.
    rid = hashlib.sha256(os.fsencode(key)).hexdigest()[:24]
    # Use a stable label, no absolute path. Bare repositories work, too.
    label = key.parent.name if key.name == ".git" else key.name
    return path, Repository(rid, label or "repository")


def classify(path: str) -> tuple[str, str | None]:
    p = PurePosixPath(path.casefold())
    parts = set(p.parts)
    name = p.name
    ext = p.suffix
    lang = LANGUAGES.get(ext)
    if parts & IGNORED_PARTS:
        return "other", None
    if parts & TEST_PARTS or name.startswith("test_") or name.endswith(("_test.go", "_test.py")) or re.search(r"\.(?:test|spec)\.[^.]+$", name):
        return "test", lang
    if "docs" in parts or ext in DOC_EXT or name.startswith(("readme", "changelog")):
        return "doc", None
    return ("source", lang) if lang else ("other", None)


def parse_numstat(data: bytes) -> tuple[int, int, int, int, int, int, int, tuple[str, ...]]:
    files = source = tests = docs = binaries = added = deleted = 0
    langs: set[str] = set()
    for record in data.split(b"\0"):
        if not record:
            continue
        fields = record.split(b"\t", 2)
        if len(fields) != 3:
            raise GitError("Unexpected Git numstat output")
        a, d, raw_path = fields
        files += 1
        if a == b"-" or d == b"-":
            binaries += 1
        else:
            added += int(a)
            deleted += int(d)
        category, lang = classify(os.fsdecode(raw_path))
        source += category == "source"
        tests += category == "test"
        docs += category == "doc"
        if lang:
            langs.add(lang)
    return files, source, tests, docs, binaries, added, deleted, tuple(sorted(langs))


def collect(path: Path, repo: Repository, authors: set[str], ref: str,
            known: set[str]) -> Iterator[CommitObservation]:
    # Resolve user-supplied ref to an immutable SHA, refusing option ambiguity.
    tip = _git(path, "rev-parse", "--verify", "--end-of-options", ref + "^{commit}").decode().strip()
    if not SHA.fullmatch(tip):
        raise GitError("Ref did not resolve to a commit")
    raw = _git(path, "log", "-z", "--no-merges", "--no-show-signature", "--no-decorate",
               "--no-notes", "--no-color", "--topo-order", "--reverse",
               "--format=%H%x00%ae%x00%at%x00%s", tip, "--")
    fields = raw.split(b"\0")
    if fields and fields[-1] == b"":
        fields.pop()
    if len(fields) % 4:
        raise GitError("Unexpected Git log format")
    for i in range(0, len(fields), 4):
        sha, email, stamp, subject = (f.decode("utf-8", "replace") for f in fields[i:i+4])
        if not SHA.fullmatch(sha):
            raise GitError("Invalid commit SHA")
        if sha in known:
            continue
        try:
            aid = author_id(email)
        except ValueError:
            continue
        if aid not in authors:
            continue
        counts = parse_numstat(_git(path, "diff-tree", "--root", "--no-commit-id",
                                     "--numstat", "-z", "-r", "--no-renames",
                                     "--no-ext-diff", "--no-textconv", sha, "--"))
        yield CommitObservation(repo.id, sha, aid, int(stamp), *counts,
                                bool(CONVENTIONAL.match(subject)),
                                subject.casefold().startswith(("revert ", "revert:")))
