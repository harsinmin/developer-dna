import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from developer_dna.attribution import inspect_commit
from developer_dna.cli import main
from test_dna import ALICE, BOB, commit, make_repo


class AttributionTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.repo = make_repo(Path(temp.name) / "project")
        self.db = self.repo.parent / "memory.db"

    def cli(self, *args, result=0):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = main(["--db", str(self.db), *args])
        self.assertEqual(code, result, out.getvalue())
        return out.getvalue()

    def learn(self):
        self.cli("init", "--author", ALICE)
        self.cli("learn", "--repo", str(self.repo))

    def attr(self, *args):
        return json.loads(self.cli("attribution", "--repo", str(self.repo), *args))

    def test_conflicting_trailers_are_private(self):
        commit(self.repo, 1, title="fix: sensitive\n\nDNA-Origin: human_authored\n"
               "AI-Assisted-By: secret\nCo-authored-by: Someone <bot[bot]@example.test>")
        data = self.attr()
        self.assertIn("conflicting_declarations", data["signals"])
        self.assertIn("bot_coauthor_marker", data["signals"])
        self.assertEqual(data["origin"], "unknown")
        for word in ("secret", "sensitive", "example.test", "Someone"):
            self.assertNotIn(word, str(data))
        self.assertFalse(self.db.exists())

    def test_bot_does_not_imply_ai(self):
        commit(self.repo, 1, email="build[bot]@example.test")
        data = inspect_commit(self.repo)
        self.assertIn("bot_author_marker", data["signals"])
        self.assertFalse(data["confirmed"])

    def test_unmatched(self):
        commit(self.repo, 1, email=BOB)
        self.learn()
        self.assertFalse(self.attr()["author_match"])
        self.cli("attribution", "--repo", str(self.repo), "--confirm", "human_authored", result=1)

    def test_declaration_and_local_override(self):
        commit(self.repo, 1, title="fix: x\n\nDNA-Origin: human_authored")
        self.learn()
        self.assertTrue(self.attr()["author_match"])
        self.assertFalse(self.attr()["confirmed"])
        self.assertEqual(self.attr("--confirm", "ai_generated")["origin"], "ai_generated")
        self.assertEqual(self.attr()["origin"], "ai_generated")
        self.assertEqual(json.loads(self.cli("profile", "--json"))["origin_counts"], {"ai_generated": 1})
        self.assertEqual(json.loads(self.cli("profile", "--json", "--confirmed-only"))["unique_commits"], 0)
        self.assertFalse(self.attr("--clear")["confirmed"])

    def test_strict_review_is_isolated(self):
        for i in range(1, 7):
            commit(self.repo, i)
        self.learn()
        for i in range(6):
            self.attr("--ref", f"HEAD~{i}", "--confirm", "human_authored")
        key = "developer:test-cochange"
        self.cli("review", key, "approve")
        self.assertNotIn("explicitly reviewed", self.cli("export", "--confirmed-only"))
        self.cli("review", key, "approve", "--confirmed-only")
        self.assertIn("explicitly reviewed", self.cli("export", "--confirmed-only"))
        self.attr("--confirm", "human_corrected")
        self.assertEqual(json.loads(self.cli("inspect", key, "--confirmed-only"))["review_status"], "stale")
        self.attr("--confirm", "team_convention")
        self.assertEqual(json.loads(self.cli("inspect", key, "--confirmed-only"))["eligible"], 5)
        self.assertTrue(json.loads(self.cli("benchmark", "--confirmed-only"))["confirmed_only"])
