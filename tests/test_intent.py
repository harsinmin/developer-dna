import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from developer_dna.cli import main
from developer_dna.intent import infer
from test_dna import git, make_repo


class IntentTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.repo = make_repo(Path(temp.name) / "fixture")
        self.save("init", {"private.py": "def secret(x): return x"})

    def save(self, title, changes):
        for name, source in changes.items():
            (self.repo / name).write_text(source, encoding="utf8")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-m", title)
        return infer(self.repo)

    def test_title_alone(self):
        self.assertEqual(infer(self.repo)["reasons"], ["initial_snapshot"])
        data = self.save("perf: faster", {"private.py": "# cache\ndef secret(x): return x"})
        self.assertEqual(data["status"], "abstained")

    def test_multiple_and_privacy(self):
        self.save("fix: sensitive", {"private.py": "if bad: raise ValueError()",
                                     "test_a.py": "def test_secret(): pass"})
        out = io.StringIO()
        db = self.repo / "unused.db"
        with contextlib.redirect_stdout(out):
            self.assertEqual(main(["--db", str(db), "intent", "--repo", str(self.repo)]), 0)
        self.assertFalse(db.exists())
        for token in ("sensitive", "secret", "private.py", "ValueError"):
            self.assertNotIn(token, out.getvalue())
        rows = json.loads(out.getvalue())["hypotheses"]
        self.assertEqual({r["intent"]: r["title_support"] for r in rows},
                         {"validation": True, "test_coverage": False})

    def test_mixed(self):
        data = self.save("fix: handle", {"private.py": "try: f()\nexcept: pass"})
        row = data["hypotheses"][0]
        self.assertEqual(row["status"], "mixed")
        self.assertEqual(row["counterevidence"][0]["metric"], "bare_except")

    def test_revert_and_parse_error(self):
        data = self.save('Revert "remove"', {"private.py": "if x: raise Exception()"})
        self.assertEqual(data["reasons"], ["possible_revert"])
        data = self.save("fix: invalid", {"private.py": "def ("})
        self.assertEqual(data["coverage"], {"parse_error": 1})
        self.assertFalse(data["hypotheses"])

    def test_cache(self):
        data = self.save("perf(api): cache", {"private.py":
            "import functools\n@functools.lru_cache()\ndef secret(x): return x"})
        self.assertEqual(data["hypotheses"][0]["intent"], "memoization")

    def test_refactor(self):
        data = self.save("refactor: split", {"private.py":
            "def secret(x): return helper(x)\ndef helper(x): return x"})
        self.assertEqual(data["hypotheses"][0]["intent"], "possible_extraction")

    def test_moved_tests(self):
        self.save("test: add", {"test_a.py": "def test_one(): pass"})
        data = self.save("test: move", {"test_a.py": "# removed", "test_b.py": "def test_two(): pass"})
        self.assertEqual(data["hypotheses"][0]["status"], "mixed")
