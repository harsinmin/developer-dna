"""On-demand structural diff reports. Never persist patch text."""
import os
import re

from .collector import GitError, SHA, _git, classify

HUNK = re.compile(rb"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@", re.M)
ACTIONS = {"A": "add", "D": "delete", "M": "modify", "R": "rename", "T": "type_change"}


def parse_patch(data, paths=False):
    if not data:
        return []
    raw, sep, patch = data.partition(b"\0\0")
    if not sep or not patch.startswith(b"diff --git "):
        raise GitError("Missing patch boundary")
    parts = iter(raw.split(b"\0"))
    blocks = iter(re.split(rb"^diff --git ", patch, flags=re.M)[1:])
    files = []
    for header in parts:
        old, new, _, _, status = header[1:].decode("ascii").split()
        code = status[0]
        before = next(parts, None)
        after = next(parts, None) if code == "R" else before
        if not after or code not in ACTIONS:
            raise GitError("Unsupported Git file record")
        category, language = classify(os.fsdecode(after))
        item = dict(action=ACTIONS[code], category=category, language=language,
                    old_mode=old, new_mode=new, binary=False, hunks=[])
        if paths:
            item["path"] = os.fsdecode(after)
            if code == "R":
                item["old_path"] = os.fsdecode(before)
        # Git renders a type change as a deletion followed by an addition.
        for _ in range(2 if code == "T" else 1):
            block = next(blocks, None)
            if block is None:
                raise GitError("Missing file patch")
            if re.search(rb"^Binary files .* differ$", block, re.M):
                item["binary"] = True
            for a, n, b, m in HUNK.findall(block):
                item["hunks"].append(dict(old_start=int(a), deleted=int(n or 1),
                                          new_start=int(b), added=int(m or 1)))
        for field in ("added", "deleted"):
            item[field] = sum(h[field] for h in item["hunks"]) if not item["binary"] else None
        files.append(item)
    if next(blocks, None) is not None:
        raise GitError("Unexpected extra file patch")
    return files


def revisions_for(path, ref):
    sha = _git(path, "rev-parse", "--verify", "--end-of-options", ref + "^{commit}").decode().strip()
    if not SHA.fullmatch(sha):
        raise GitError("Expected a commit")
    parents = []
    for line in _git(path, "cat-file", "commit", sha).split(b"\n"):
        if not line:
            break
        if line.startswith(b"parent "):
            parents.append(line[7:].decode("ascii"))
    if len(parents) > 1:
        raise GitError("Select a non-merge commit to avoid ambiguous attribution.")
    return parents, sha


def report(path, ref="HEAD", paths=False):
    parents, sha = revisions_for(path, ref)
    revisions = [*parents, sha]
    data = _git(path, "diff-tree", "--root", "--no-commit-id", "-r", "--raw",
                "-z", "--find-renames=50%", "--unified=0", "--no-color",
                "--no-ext-diff", "--no-textconv", "--submodule=short",
                "--ignore-submodules=none", "--inter-hunk-context=0", *revisions, "--")
    files = parse_patch(data, paths)
    totals = {field: sum(f[field] or 0 for f in files) for field in ("added", "deleted")}
    totals.update(files=len(files), binary_files=sum(f["binary"] for f in files),
                  hunks=sum(len(f["hunks"]) for f in files))
    return dict(schema_version=1, commit=sha, parent=parents[0] if parents else None,
                totals=totals, files=files)
