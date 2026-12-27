import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from developer_dna.cli import main
from developer_dna.decisions import predict
from test_dna import ALICE, commit, make_repo


class Decisions(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = make_repo(Path(tmp.name)/"project")
        self.db = Path(tmp.name)/"memory.db"
        for i in range(1, 5):
            commit(self.repo, i)
        self.call("init", "--author", ALICE)
        self.call("learn", "--repo", str(self.repo))

    def call(self, *args, fail=False):
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            rc = main(["--db", str(self.db), *args])
        self.assertEqual(rc, int(fail), output.getvalue())
        return output.getvalue()

    def decision(self, action, *args, fail=False):
        raw = self.call("decision", action, "--repo", str(self.repo), *args, fail=fail)
        return raw if fail else json.loads(raw)

    def save(self, ref, outcome="success", rev=0, fail=False):
        return self.decision("save", "--ref", ref, "--revision", str(rev),
                             "--context", "Latency", "--choice", "cache",
                             "--outcome", outcome, fail=fail)

    def test_draft_and_unknown(self):
        draft = self.decision("draft")
        self.assertIsNone(draft["reason"])
        self.assertIn("hypotheses", draft["evidence"])
        self.assertEqual(self.decision("history"), [])
        self.save("HEAD", "unknown")
        self.assertIsNone(self.decision("recall", "--context", "latency")["predicted_choice"])

    def test_revisions(self):
        self.save("HEAD")
        self.save("HEAD", fail=True)
        self.save("HEAD", "failure", 1)
        self.assertEqual(self.decision("history")[0]["outcome"], "success")
        self.assertIsNone(self.decision("recall", "--context", "latency")["predicted_choice"])
        self.decision("retire", "--revision", "2")
        self.assertFalse(self.decision("recall", "--context", "latency")["matches"])
        self.assertEqual(self.decision("evaluate")["targets"], 1)

    def test_replay(self):
        self.save("HEAD~3", "unknown")
        self.save("HEAD~2", "unknown")
        self.save("HEAD~3", rev=1)
        self.save("HEAD~1")
        self.decision("retire", "--ref", "HEAD~3", "--revision", "2")
        self.decision("retire", "--ref", "HEAD~1", "--revision", "1")
        self.save("HEAD")
        data = self.decision("evaluate")
        self.assertEqual((data["targets"], data["correct"], data["abstained"]), (4, 1, 3))

    def test_reverse_order_and_empty(self):
        self.assertIsNone(self.decision("evaluate")["accuracy"])
        self.save("HEAD")
        self.save("HEAD~2")
        self.assertEqual(self.decision("evaluate")["predicted"], 0)

    def test_constraints(self):
        self.decision("save", "--revision", "0", "--context", "X", "--choice", "retry",
                      "--constraint", "local", "--lesson", "check", "--alternative", "wait",
                      "--reason", "transient", "--outcome", "success")
        self.assertFalse(self.decision("recall", "--context", "X")["matches"])
        data = self.decision("recall", "--context", "x", "--constraint", "LOCAL")
        self.assertEqual(data["predicted_choice"], "retry")
        self.assertEqual(data["matches"][0]["alternatives"], ["wait"])

    def test_origin_snapshot(self):
        self.save("HEAD~1")
        self.call("attribution", "--repo", str(self.repo), "--confirm", "human_authored")
        self.save("HEAD")
        self.assertEqual(self.decision("evaluate", "--confirmed-only")["targets"], 1)
        rows = self.decision("recall", "--context", "latency", "--confirmed-only")["matches"]
        self.assertEqual(len(rows), 1)

    def test_unlearned(self):
        commit(self.repo, 5)
        self.save("HEAD", fail=True)

    def test_conflicts(self):
        first = dict(choice="a", outcome="success")
        self.assertIsNone(predict([first, dict(first, choice="b")]))
        self.assertIsNone(predict([first, dict(first, outcome="mixed")]))
