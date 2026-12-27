import contextlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path

from developer_dna.cli import main
from developer_dna.diff import GitError, report
from test_dna import git, make_repo


class DiffTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = make_repo(Path(tmp.name) / "demo")
        self.file = self.repo / "private name.py"
        self.file.write_bytes(b"secret\nb\nc\nd\ne\n")
        self.save()

    def save(self):
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "--allow-empty", "-m", "fixture")

    def test_cli_private_root(self):
        db = self.repo / "unused.db"
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            self.assertEqual(main(["--db", str(db), "diff", "--repo", str(self.repo)]), 0)
        self.assertFalse(db.exists())
        self.assertNotIn("private", output.getvalue())
        self.assertNotIn("secret", output.getvalue())
        data = json.loads(output.getvalue())
        self.assertIsNone(data["parent"])
        self.assertEqual(data["totals"]["added"], 5)

    def test_separated_edits(self):
        self.file.write_bytes(b"first\nb\nc\nd\nlast\n")
        self.save()
        data = report(self.repo)
        self.assertEqual(data["totals"], dict(files=1, hunks=2, added=2, deleted=2, binary_files=0))
        self.assertEqual(data["files"][0]["hunks"][1]["new_start"], 5)
        self.assertEqual(data["parent"], report(self.repo, "HEAD~1")["commit"])

    def test_rename_and_binary(self):
        self.file.rename(self.repo / "新 file.py")
        (self.repo / "blob.bin").write_bytes(b"abc\x00def")
        self.save()
        files = {f["action"]: f for f in report(self.repo, paths=True)["files"]}
        self.assertEqual(files["rename"]["old_path"], self.file.name)
        self.assertEqual(files["rename"]["path"], "新 file.py")
        self.assertEqual(files["rename"]["hunks"], [])
        self.assertTrue(files["add"]["binary"])
        self.assertIsNone(files["add"]["added"])

    def test_empty_and_delete(self):
        self.save()
        self.assertEqual(report(self.repo)["files"], [])
        self.file.unlink()
        self.save()
        self.assertEqual(report(self.repo)["files"][0]["deleted"], 5)

    @unittest.skipIf(os.name == "nt", "symlink privileges vary")
    def test_type_change(self):
        self.file.unlink()
        self.file.symlink_to("target")
        self.save()
        self.assertEqual(report(self.repo)["files"][0]["action"], "type_change")

    def test_merge_and_invalid_ref(self):
        git(self.repo, "checkout", "-b", "topic")
        self.save()
        git(self.repo, "checkout", "main")
        git(self.repo, "merge", "--no-ff", "topic", "-m", "merge")
        for ref in ("HEAD", "--help"):
            with self.assertRaises(GitError):
                report(self.repo, ref)
