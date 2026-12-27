"""Private SQLite memory, versioned observations and explicit review records."""
from __future__ import annotations

import json
import os
import sqlite3
from dataclasses import asdict
from pathlib import Path

from .model import CommitObservation, Repository

SCHEMA = """
CREATE TABLE IF NOT EXISTS metadata (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS repositories (id TEXT PRIMARY KEY, label TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS observations (
    repository_id TEXT NOT NULL REFERENCES repositories(id),
    commit_sha TEXT NOT NULL,
    authored_at INTEGER NOT NULL,
    payload TEXT NOT NULL,
    PRIMARY KEY (repository_id, commit_sha)
);
CREATE TABLE IF NOT EXISTS attribution (
    commit_sha TEXT PRIMARY KEY,
    origin TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS decision_events (
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    repository_id TEXT NOT NULL,
    commit_sha TEXT NOT NULL,
    revision INTEGER NOT NULL,
    recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    payload TEXT NOT NULL,
    UNIQUE(repository_id, commit_sha, revision),
    FOREIGN KEY(repository_id, commit_sha) REFERENCES observations(repository_id, commit_sha)
);
CREATE TABLE IF NOT EXISTS reviews (
    pattern_id TEXT NOT NULL,
    fingerprint TEXT NOT NULL,
    decision TEXT NOT NULL CHECK(decision IN ('approve', 'reject')),
    PRIMARY KEY(pattern_id, fingerprint)
);
"""


class Store:
    def __init__(self, path: Path):
        self.path = path.expanduser().resolve()
        self.conn: sqlite3.Connection | None = None

    def __enter__(self):
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        if not self.path.exists():
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
                os.close(fd)
            except FileExistsError:
                pass
        self.conn = sqlite3.connect(self.path)
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.conn.executescript(SCHEMA)
        old = self.conn.execute("SELECT value FROM metadata WHERE key='schema_version'").fetchone()
        if old and old[0] != "1":
            self.conn.close()
            raise ValueError("Unsupported database schema version")
        self.conn.execute("INSERT OR IGNORE INTO metadata VALUES ('schema_version', '1')")
        self.conn.commit()
        return self

    def __exit__(self, exc_type, exc, tb):
        if exc_type:
            self.conn.rollback()
        self.conn.close()

    def init(self, authors: set[str]):
        row = self.conn.execute("SELECT value FROM metadata WHERE key='authors'").fetchone()
        if row and set(json.loads(row[0])) != authors:
            raise ValueError("This memory belongs to a different author set. Use a separate --db.")
        self.conn.execute("INSERT OR IGNORE INTO metadata VALUES ('authors', ?)",
                          (json.dumps(sorted(authors)),))
        self.conn.commit()

    def authors(self) -> set[str]:
        row = self.conn.execute("SELECT value FROM metadata WHERE key='authors'").fetchone()
        if not row:
            raise ValueError("Run dna init --author EMAIL first.")
        return set(json.loads(row[0]))

    def known(self, repo_id: str) -> set[str]:
        return {r[0] for r in self.conn.execute(
            "SELECT commit_sha FROM observations WHERE repository_id=?", (repo_id,))}

    def add(self, repo: Repository, observations) -> int:
        # One transaction: no half-ingested snapshot if collection fails.
        count = 0
        with self.conn:
            self.conn.execute("INSERT OR IGNORE INTO repositories VALUES (?,?)",
                              (repo.id, repo.label))
            for obs in observations:
                cursor = self.conn.execute("INSERT OR IGNORE INTO observations VALUES (?,?,?,?)",
                    (obs.repository_id, obs.commit, obs.authored_at,
                     json.dumps(asdict(obs), sort_keys=True)))
                count += cursor.rowcount
        return count

    def has_commit(self, sha):
        return bool(self.conn.execute(
            "SELECT 1 FROM observations WHERE commit_sha=? LIMIT 1", (sha,)).fetchone())

    def annotate(self, sha, origin):
        with self.conn:
            if origin is None:
                self.conn.execute("DELETE FROM attribution WHERE commit_sha=?", (sha,))
            else:
                self.conn.execute("INSERT OR REPLACE INTO attribution VALUES (?,?)", (sha, origin))

    def annotations(self):
        return dict(self.conn.execute("SELECT commit_sha,origin FROM attribution"))

    def observations(self, confirmed_only=False) -> list[CommitObservation]:
        self.authors()
        labels = self.annotations() if confirmed_only else {}
        result = []
        for (payload,) in self.conn.execute(
                "SELECT payload FROM observations ORDER BY authored_at, commit_sha, repository_id"):
            data = json.loads(payload)
            if confirmed_only and labels.get(data["commit"]) not in ("human_authored", "human_corrected"):
                continue
            data["languages"] = tuple(data["languages"])
            result.append(CommitObservation(**data))
        return result

    def repositories(self) -> dict[str, str]:
        return dict(self.conn.execute("SELECT id,label FROM repositories"))

    def review(self, pattern_id: str, fingerprint: str, decision: str):
        with self.conn:
            self.conn.execute("INSERT OR REPLACE INTO reviews VALUES (?,?,?)",
                              (pattern_id, fingerprint, decision))

    def review_state(self, pattern_id: str, fingerprint: str) -> str:
        row = self.conn.execute("SELECT decision FROM reviews WHERE pattern_id=? AND fingerprint=?",
                                (pattern_id, fingerprint)).fetchone()
        if row:
            return {"approve": "approved", "reject": "rejected"}[row[0]]
        if self.conn.execute("SELECT 1 FROM reviews WHERE pattern_id=? LIMIT 1",
                             (pattern_id,)).fetchone():
            return "stale"
        return "unreviewed"
