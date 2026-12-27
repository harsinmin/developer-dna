"""Compare committed blobs without importing project code or reading the worktree."""
import ast
import os
from collections import Counter
from pathlib import PurePosixPath

from .c_adapter import c_snapshot
from .collector import _git
from .diff import revisions_for

MAX_BYTES = 1_048_576


class Definitions(ast.NodeVisitor):
    def __init__(self):
        self.scope = []
        self.items = {}

    def definition(self, node, kind):
        name = ".".join([*self.scope, node.name])
        key = (kind, name)
        if key in self.items:
            raise ValueError("duplicate")
        self.items[key] = (node.lineno, ast.dump(node, include_attributes=False))
        self.scope.append(node.name)
        self.generic_visit(node)
        self.scope.pop()

    def visit_ClassDef(self, node):
        self.definition(node, "class")

    def visit_FunctionDef(self, node):
        self.definition(node, "function")

    visit_AsyncFunctionDef = visit_FunctionDef


def python_snapshot(source):
    tree = ast.parse(source)
    visitor = Definitions()
    visitor.visit(tree)
    metrics = Counter()
    for node in ast.walk(tree):
        if isinstance(node, ast.If) and node.body and isinstance(node.body[0], ast.Raise):
            metrics["raise_guards"] += 1
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if node.name.startswith("test_"):
                metrics["test_functions"] += 1
            for decorator in node.decorator_list:
                expr = decorator.func if isinstance(decorator, ast.Call) else decorator
                if isinstance(expr, ast.Attribute) and isinstance(expr.value, ast.Name):
                    if expr.value.id == "functools" and expr.attr in ("cache", "lru_cache"):
                        metrics["cache_decorators"] += 1
        if isinstance(node, ast.ExceptHandler):
            metrics["handlers"] += 1
            metrics["bare_except"] += int(node.type is None)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            metrics["imports"] += 1
        elif isinstance(node, ast.Raise):
            metrics["raises"] += 1
        elif isinstance(node, ast.AsyncFunctionDef):
            metrics["async_functions"] += 1
    return visitor.items, metrics


# Adapter contract: bytes -> ({(kind, qualified name): (line, structure)}, counts)
PARSERS = {".c": c_snapshot, ".h": c_snapshot, ".py": python_snapshot, ".pyi": python_snapshot}


def snapshot(repo, mode, oid, name):
    if mode == b"000000":
        return {}, Counter()
    if not mode.startswith(b"100"):
        raise ValueError("non_regular")
    parser = PARSERS.get(PurePosixPath(name).suffix)
    if parser is None:
        raise ValueError("unsupported")
    if int(_git(repo, "cat-file", "-s", oid)) > MAX_BYTES:
        raise ValueError("too_large")
    data = _git(repo, "cat-file", "blob", oid)
    if b"\0" in data:
        raise ValueError("binary")
    try:
        return parser(data)
    except (SyntaxError, UnicodeError, LookupError, RecursionError, OverflowError):
        raise ValueError("parse_error") from None


def analyze(repo, ref="HEAD", paths=False, names=False):
    parents, sha = revisions_for(repo, ref)
    raw = _git(repo, "diff-tree", "--root", "--no-commit-id", "--raw", "-r",
               "-z", "--no-abbrev", "--find-renames=50%", "--ignore-submodules=none",
               *parents, sha, "--")
    entries = iter(raw.rstrip(b"\0").split(b"\0") if raw else [])
    files = []
    counts = Counter()
    for header in entries:
        a, b, left, right, status = header[1:].split()
        old = os.fsdecode(next(entries))
        new = os.fsdecode(next(entries)) if status.startswith(b"R") else old
        item = {"git_status": status.decode()}
        files.append(item)
        if paths:
            item["path"] = new
            if new != old:
                item["old_path"] = old
        try:
            before, x = snapshot(repo, a, left.decode(), old)
            after, y = snapshot(repo, b, right.decode(), new)
        except ValueError as exc:
            reason = str(exc)
            item["status"] = reason if reason in {
                "missing_parser", "duplicate", "unsupported", "non_regular", "too_large", "binary"
            } else "parse_error"
            continue
        changes = []
        for key in sorted(before.keys() | after.keys()):
            start, previous = before.get(key, (None, None))
            end, current = after.get(key, (None, None))
            if previous == current:
                continue
            action = "added" if start is None else "removed" if end is None else "modified"
            counts[action] += 1
            change = dict(kind=key[0], action=action, old_line=start, new_line=end)
            if names:
                change["name"] = key[1]
            changes.append(change)
        item.update(status="analyzed", changes=changes,
                    delta={k: y[k]-x[k] for k in sorted(x.keys() | y.keys()) if x[k] != y[k]})
    return dict(schema_version=1, commit=sha, parent=parents[0] if parents else None,
                coverage=dict(Counter(f["status"] for f in files)),
                symbol_changes=dict(counts), files=files)
