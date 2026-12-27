"""Stable, provider-independent observational contract."""
from dataclasses import dataclass


@dataclass(frozen=True)
class CommitObservation:
    repository_id: str
    commit: str
    author_id: str
    authored_at: int
    files: int
    source_files: int
    test_files: int
    doc_files: int
    binary_files: int
    insertions: int
    deletions: int
    languages: tuple[str, ...]
    conventional_title: bool
    apparent_revert: bool


@dataclass(frozen=True)
class Repository:
    id: str
    label: str
