"""Generate two entirely synthetic Git histories in a temporary directory."""
from pathlib import Path
import os
import subprocess
import tempfile

from developer_dna.cli import main

EMAIL = "demo@example.test"


def git(repo, *args, day=1, email=EMAIL):
    stamp = f"2025-01-{day:02d}T12:00:00+00:00"
    env = dict(os.environ, GIT_AUTHOR_NAME="Demo Developer", GIT_AUTHOR_EMAIL=email,
               GIT_COMMITTER_NAME="Demo Developer", GIT_COMMITTER_EMAIL=email,
               GIT_AUTHOR_DATE=stamp, GIT_COMMITTER_DATE=stamp)
    subprocess.run(["git", "-C", str(repo), *args], env=env, check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def make_repo(root, name, ext, count):
    repo = root / name
    repo.mkdir()
    git(repo, "init", "-b", "main")
    (repo / "src").mkdir()
    (repo / "tests").mkdir()
    for i in range(count):
        text = f"value = {i}\n" if ext == "py" else f"export const value = {i};\n"
        (repo / "src" / f"app.{ext}").write_text(text, encoding="utf-8")
        if i != count - 1:
            test = f"assert {i} >= 0\n" if ext == "py" else f"// fixture {i}\n"
            (repo / "tests" / f"test_app.{ext}").write_text(test, encoding="utf-8")
        git(repo, "add", ".")
        git(repo, "commit", "-m", f"fix: synthetic change {i}", day=i+1)
    return repo


def run():
    with tempfile.TemporaryDirectory(prefix="dna-demo-") as temp:
        root = Path(temp)
        repos = [make_repo(root, "python-demo", "py", 8),
                 make_repo(root, "typescript-demo", "ts", 6)]
        db = root / "memory.sqlite3"
        def dna(*args):
            print("\n$ dna", *args)
            if main(["--db", str(db), *map(str, args)]) != 0:
                raise RuntimeError("Demo failed")
        dna("init", "--author", EMAIL)
        for repo in repos:
            dna("learn", "--repo", repo)
        dna("profile")
        dna("review", "developer:test-cochange", "approve")
        dna("export")
        dna("benchmark")
        print("\nDemo complete. All temporary data will be deleted.")


if __name__ == "__main__":
    run()
