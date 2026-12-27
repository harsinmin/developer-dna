import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from developer_dna.cli import main
from developer_dna.evolution import snapshot, trend, weight
from developer_dna.learning import SIGNALS
from developer_dna.start import render
from developer_dna.store import Store
from test_dna import ALICE, BOB, commit, git, make_repo
from test_v05 import sample


class Trial(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.db = self.root / "test.db"
        self.repo = make_repo(self.root / "first")
        git(self.repo, "config", "user.email", ALICE)
        commit(self.repo, 1)
        commit(self.repo, 2, email=BOB)

    def start(self, *args, fail=False):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            rc = main(["--db", str(self.db), "start", "--repo", str(self.repo), *args])
        self.assertEqual(rc, int(fail), out.getvalue())
        return out.getvalue()

    def test_demo_does_not_open_real_memory(self):
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main(["--db", str(self.db), "start", "--demo", "--no-open"]), 0)
        self.assertFalse(self.db.exists())
        self.assertTrue((self.root/"test.db.reports"/"demo.html").is_file())

    def test_refresh(self):
        output = self.start("--no-open")
        self.assertIn("Added 1 records", output)
        page = Path(output.splitlines()[-1])
        self.assertTrue(page.is_file())
        self.assertNotIn(ALICE, page.read_text(encoding="utf8"))
        self.assertNotIn("__DATA__", page.read_text(encoding="utf8"))
        self.assertIn("Added 0 records", self.start("--no-open"))
        commit(self.repo, 3)
        self.assertIn("Showing 2 unique", self.start("--no-open"))
        self.assertIn("Showing 0 unique", self.start("--no-open", "--confirmed-only"))

    def test_aliases(self):
        other = make_repo(self.root / "other")
        git(other, "config", "user.email", BOB)
        commit(other, 4, email=BOB)
        self.start("--repo", str(other), fail=True)
        with patch("webbrowser.open") as browser:
            result = self.start("--repo", str(other), "--author", ALICE, "--author", BOB)
            browser.assert_called_once()
        self.assertIn("Showing 3 unique", result)

    def test_no_default_match(self):
        git(self.repo, "config", "user.email", "missing@example.test")
        self.start("--no-open", fail=True)
        self.assertIn("Added 1 records", self.start("--no-open", "--author", ALICE))

    def test_safe_labels(self):
        payload = "</script><script>alert(1)</script>"
        self.assertNotIn(payload, render({"name": payload}))

    def test_weight(self):
        self.assertEqual(weight(0, 90*86400, 90), .5)
        self.assertEqual(weight(1, 0, 90), 1)
        with self.assertRaises(ValueError):
            weight(1, 2, 0)
        stats = trend(SIGNALS[0], [sample(0), sample(86400, tests=False)], 86400, 1)
        self.assertEqual(stats["rate"], .5)
        self.assertAlmostEqual(stats["recent"], 1/3)

    def test_agreement(self):
        self.start("--no-open")
        with Store(self.db) as store:
            obs = store.observations()[0]
            from developer_dna.decisions import append
            payload = dict(active=True, choice="Retry", reviewed_proposal={"choice":"retry"},
                           origin_at_review="unreviewed")
            append(store, obs.repository_id, obs.commit, 0, payload)
            def report():
                return snapshot(store, store.repositories(), 1, 90, False)["groups"][0]
            self.assertEqual(report()["matches"], 1)
            append(store, obs.repository_id, obs.commit, 1, dict(active=False))
            self.assertEqual(report()["proposals"], 0)
