import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from developer_dna.cli import main
from developer_dna.structure import analyze, MAX_BYTES
from test_dna import git, make_repo


class StructureTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.repo = make_repo(Path(temp.name) / "fixture")
        self.file = self.repo / "private.py"
        self.save("def secret(): return 1\n")

    def save(self, source=None):
        if source is not None:
            self.file.write_text(source, encoding="utf8")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-m", "fixture")

    def test_formatting_and_dirty_tree(self):
        self.save("# moved\ndef secret():\n    return 1\n")
        self.file.write_text("broken(")
        self.assertEqual(analyze(self.repo)["files"][0]["changes"], [])

    def test_rename_symbol_and_metrics(self):
        self.save("import sys\nasync def updated():\n try: pass\n except: raise\n")
        data = analyze(self.repo, names=True)
        self.assertEqual(data["symbol_changes"], {"added": 1, "removed": 1})
        self.assertEqual(data["files"][0]["delta"],
                         dict(imports=1, handlers=1, bare_except=1, raises=1, async_functions=1))

    def test_class_and_method(self):
        self.save("class C:\n def run(self): return 1\n")
        self.save("class C:\n def run(self): return 2\n")
        changes = analyze(self.repo, names=True)["files"][0]["changes"]
        self.assertEqual([c["name"] for c in changes], ["C", "C.run"])
        self.assertEqual([c["action"] for c in changes], ["modified"] * 2)

    def test_skips(self):
        for filename, data in [("a.py", b"def ("), ("b.js", b"x"), ("c.py", b"\0"),
                               ("d.py", b"#" * (MAX_BYTES + 1)),
                               ("e.py", b"def f(): pass\ndef f(): pass\n")]:
            (self.repo / filename).write_bytes(data)
        self.save()
        self.assertEqual(analyze(self.repo)["coverage"], dict(
            parse_error=1, unsupported=1, binary=1, too_large=1, duplicate=1))

    def test_file_move_and_delete(self):
        new = self.file.rename(self.repo / "new.py")
        self.save()
        data = analyze(self.repo, paths=True)
        self.assertEqual(data["files"][0]["old_path"], self.file.name)
        self.assertEqual(data["symbol_changes"], {})
        new.unlink()
        self.save()
        self.assertEqual(analyze(self.repo)["symbol_changes"], {"removed": 1})

    def test_cli_root(self):
        out = io.StringIO()
        db = self.repo / "unused.db"
        with contextlib.redirect_stdout(out):
            self.assertEqual(main(["--db", str(db), "ast", "--repo", str(self.repo)]), 0)
        self.assertFalse(db.exists())
        self.assertNotIn("secret", out.getvalue())
        self.assertNotIn("private", out.getvalue())
        self.assertEqual(json.loads(out.getvalue())["symbol_changes"], {"added": 1})
