import contextlib
import io
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from developer_dna.cli import main, export_context
from developer_dna.collector import author_id, classify, collect, parse_numstat, repository
from developer_dna.learning import benchmark, profile
from developer_dna.model import CommitObservation, Repository
from developer_dna.store import Store

ALICE = "alice@example.test"
BOB = "bob@example.test"


def git(repo, *args, email=ALICE, date=None):
    env = dict(os.environ, GIT_AUTHOR_NAME="Fixture", GIT_AUTHOR_EMAIL=email,
               GIT_COMMITTER_NAME="Fixture", GIT_COMMITTER_EMAIL=email)
    if date:
        env.update(GIT_AUTHOR_DATE=date, GIT_COMMITTER_DATE=date)
    return subprocess.check_output(["git", "-C", str(repo), *args], env=env,
                                   stderr=subprocess.PIPE).decode().strip()


def make_repo(path):
    path.mkdir()
    git(path, "init", "-b", "main")
    return path


def commit(repo, i, email=ALICE, test=True, title=None):
    (repo / "src").mkdir(exist_ok=True)
    (repo / "src" / "app.py").write_text(f"value = {i}\n")
    if test:
        (repo / "tests").mkdir(exist_ok=True)
        (repo / "tests" / "test_app.py").write_text(f"assert {i} >= 0\n")
    git(repo, "add", ".")
    git(repo, "commit", "-m", title or f"fix: update value {i}", email=email,
        date=f"2025-01-{i+1:02d}T12:00:00+00:00")


class ParserTests(unittest.TestCase):
    def test_paths(self):
        self.assertEqual(classify("src/api.ts"), ("source", "TypeScript"))
        self.assertEqual(classify("pkg/api_test.go"), ("test", "Go"))
        self.assertEqual(classify("src/api.spec.js"), ("test", "JavaScript"))
        self.assertEqual(classify("docs/api.py"), ("doc", None))
        self.assertEqual(classify("vendor/thirdparty.py"), ("other", None))
        self.assertEqual(parse_numstat(b"2\t1\ta\tb.py\0-\t-\timg.png\0"), (2,1,0,0,1,2,1,("Python",)))

    def test_author_case_and_validation(self):
        self.assertEqual(author_id(" ALICE@example.test "), author_id(ALICE))
        with self.assertRaises(ValueError):
            author_id("alice")


class IntegrationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.db = self.root / "memory.sqlite3"
        self.repo = make_repo(self.root / "project")
        for i in range(1, 9):
            commit(self.repo, i)
        commit(self.repo, 9, email=BOB, test=False)
        commit(self.repo, 10, title="Revert something", test=False)

    def tearDown(self):
        self.tmp.cleanup()

    def ingest(self, store, path):
        repo_path, repo = repository(path)
        count = store.add(repo, collect(repo_path, repo, store.authors(), "HEAD", store.known(repo.id)))
        return repo, count

    def test_root_incremental_attribution_and_reverts(self):
        with Store(self.db) as store:
            store.init({author_id(ALICE)})
            repo, count = self.ingest(store, self.repo)
            self.assertEqual(count, 9)
            self.assertEqual(self.ingest(store, self.repo)[1], 0)
            data = profile(store)
            self.assertEqual(data["unique_commits"], 9)
            self.assertEqual(data["apparent_reverts"], 1)
            p = next(p for p in data["patterns"] if p["id"] == "developer:test-cochange")
            self.assertEqual((p["support"], p["eligible"]), (8, 8))
            self.assertEqual(len(p["evidence"]), 8)
            first = store.observations()[0]
            self.assertEqual(first.files, 2)
            serialized = json.dumps(data)
            self.assertNotIn(ALICE, serialized)
            self.assertNotIn("app.py", serialized)
            self.assertNotIn("fix: update", serialized)

    def test_reviews_stale_and_exports(self):
        with Store(self.db) as store:
            store.init({author_id(ALICE)})
            self.ingest(store, self.repo)
            p = profile(store)["patterns"][0]
            self.assertIn("None.", export_context(profile(store), None))
            store.review(p["id"], p["fingerprint"], "approve")
            self.assertIn("explicitly reviewed", export_context(profile(store), None))
            commit(self.repo, 11, test=False)
            self.ingest(store, self.repo)
            new = profile(store)["patterns"][0]
            self.assertEqual(new["review_status"], "stale")
            self.assertEqual(new["counterexamples"], 1)
            self.assertNotIn("explicitly reviewed", export_context(profile(store), None))
            self.assertIn("stale", export_context(profile(store), None, True))

    def test_fork_duplicate_commits(self):
        fork = self.root / "fork"
        git(self.root, "clone", str(self.repo), str(fork))
        with Store(self.db) as store:
            store.init({author_id(ALICE)})
            self.ingest(store, self.repo)
            self.ingest(store, fork)
            data = profile(store)
            self.assertEqual(data["unique_commits"], 9)
            self.assertEqual(data["repository_commit_records"], 18)
            self.assertEqual(len(data["repositories"]), 2)

    def test_separate_repositories_and_rejected_context(self):
        second = make_repo(self.root / "other")
        for i in range(1, 7):
            commit(second, i, test=False)
        with Store(self.db) as store:
            store.init({author_id(ALICE)})
            first, _ = self.ingest(store, self.repo)
            other, _ = self.ingest(store, second)
            data = profile(store)
            all_patterns = {p["id"]: p for p in data["patterns"]}
            a = all_patterns[first.id + ":test-cochange"]
            b = all_patterns[other.id + ":test-cochange"]
            self.assertEqual(a["support_ratio"], 1.0)
            self.assertEqual(b["support_ratio"], 0.0)
            self.assertFalse(all_patterns["developer:test-cochange"]["candidate"])
            store.review(a["id"], a["fingerprint"], "approve")
            self.assertNotIn("explicitly reviewed", export_context(profile(store), other.id))
            self.assertIn("explicitly reviewed", export_context(profile(store), first.id))
            store.review(a["id"], a["fingerprint"], "reject")
            self.assertNotIn("Source changes often accompany test changes",
                             export_context(profile(store), first.id, True))

    def test_author_aliases_and_timestamp_ties(self):
        with Store(self.db) as store:
            store.init({author_id(ALICE), author_id(BOB)})
            _, count = self.ingest(store, self.repo)
            self.assertEqual(count, 10)
        from dataclasses import replace
        with Store(self.db) as store:
            observations = store.observations()
            identical_dates = [replace(c, authored_at=1) for c in observations]
            result = benchmark(identical_dates)
            self.assertEqual(result["status"], "insufficient_data")
            self.assertEqual(result["train_commits"], 0)

    def test_alias_lock_and_bad_ref(self):
        with Store(self.db) as store:
            store.init({author_id(ALICE)})
            with self.assertRaises(ValueError):
                store.init({author_id(BOB)})
            path, repo = repository(self.repo)
            with self.assertRaises(RuntimeError):
                store.add(repo, collect(path, repo, store.authors(), "--bad", set()))
            self.assertEqual(store.repositories(), {})

    def test_benchmark_chronological(self):
        with Store(self.db) as store:
            store.init({author_id(ALICE)})
            self.ingest(store, self.repo)
            result = benchmark(store.observations())
            self.assertEqual(result["train_commits"], 6)
            self.assertEqual(result["test_commits"], 3)
            self.assertEqual(result["signals"][0]["accuracy"], 1.0)

    def test_cli_flow(self):
        def run(*args):
            out = io.StringIO()
            err = io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                result = main(["--db", str(self.db), *args])
            return result, out.getvalue(), err.getvalue()
        self.assertEqual(run("init", "--author", ALICE)[0], 0)
        self.assertEqual(run("learn", "--repo", str(self.repo))[0], 0)
        result, output, _ = run("profile", "--json")
        self.assertEqual(result, 0)
        self.assertEqual(json.loads(output)["unique_commits"], 9)
        self.assertEqual(run("review", "developer:test-cochange", "approve")[0], 0)
        self.assertIn("explicitly reviewed", run("export")[1])
        self.assertEqual(run("review", "developer:doc-cochange", "approve")[0], 1)
        self.assertEqual(run("inspect", "not-real")[0], 1)

    def test_transaction_rollback_and_merges(self):
        with Store(self.db) as store:
            store.init({author_id(ALICE)})
            path, repo = repository(self.repo)
            def fail():
                yield next(collect(path, repo, store.authors(), "HEAD", set()))
                raise RuntimeError("simulated failure")
            with self.assertRaises(RuntimeError):
                store.add(repo, fail())
            self.assertEqual(store.known(repo.id), set())
            # A merge commit does not become a direct attribution observation.
            git(self.repo, "checkout", "-b", "feature")
            commit(self.repo, 11)
            git(self.repo, "checkout", "main")
            git(self.repo, "merge", "--no-ff", "feature", "-m", "merge: feature")
            self.assertEqual(self.ingest(store, self.repo)[1], 10)


if __name__ == "__main__":
    unittest.main()
