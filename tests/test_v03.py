import asyncio
import contextlib
import importlib.util
import io
import json
import os
import sqlite3
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest.mock import patch

from developer_dna.cli import main
from developer_dna.context import readonly
from developer_dna.structure import analyze
from test_dna import ALICE, commit, git, make_repo


class Workflow(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.repo = make_repo(Path(temp.name)/"private")
        self.db = self.repo.parent/"memory.db"
        commit(self.repo, 1)
        (self.repo/"src/app.py").write_text("if secret: raise ValueError()\n")
        git(self.repo, "commit", "-am", "fix: confidential")
        self.cli("init", "--author", ALICE)
        self.cli("learn", "--repo", str(self.repo))

    def cli(self, *args, fail=False):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = main(["--db", str(self.db), *args])
        self.assertEqual(code, int(fail), out.getvalue())
        return out.getvalue()

    def call(self, *args, fail=False):
        raw = self.cli(*args, "--repo", str(self.repo), fail=fail)
        return raw if fail else json.loads(raw)

    def save(self, *extra):
        self.call("decision", "save", "--revision", "0", "--context", "输入校验",
                  "--choice", "reject", "--outcome", "failure", *extra)

    def test_privacy(self):
        data = self.call("semantic")
        self.assertEqual(data["status"], "preview")
        for word in ("app.py", "secret", "confidential", ALICE):
            self.assertNotIn(word, str(data))
        self.call("semantic", "--provider", "ollama", "--model", "demo",
                  "--endpoint", "http://example.invalid/api/chat", fail=True)

    def test_readonly(self):
        with readonly(self.db) as store:
            with self.assertRaises(sqlite3.OperationalError):
                store.conn.execute("DELETE FROM observations")

    def test_origin_and_retirement(self):
        self.call("attribution", "--confirm", "human_corrected")
        self.save()
        self.assertEqual(self.call("overview")["active_decisions"], 1)
        self.assertEqual(self.call("overview")["outcomes"], {"failure": 1})
        self.assertEqual(self.call("recall", "--query", "校验")["matches"][0]["outcome"], "failure")
        self.assertFalse(self.call("recall", "--query", "校验", "--constraint", "remote")["matches"])
        self.call("attribution", "--clear")
        self.assertFalse(self.call("recall", "--query", "校验")["matches"])
        self.call("attribution", "--confirm", "human_corrected")
        self.call("decision", "retire", "--revision", "1")
        self.assertEqual(self.call("overview")["active_decisions"], 0)

    def test_adapters_and_review(self):
        requests = []
        answer = dict(intent="validation", context="input", choice="reject", reason="guard")
        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                requests.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
                msg = dict(message=dict(content=json.dumps(answer)))
                self.send_response(200)
                self.end_headers()
                self.wfile.write(json.dumps(msg if self.path == "/api/chat" else
                                            dict(choices=[msg])).encode())

        with HTTPServer(("127.0.0.1", 0), Handler) as http, patch.dict(os.environ, DNA_MODEL_TOKEN="", DNA_OLLAMA_TOKEN=""):
            worker = threading.Thread(target=http.serve_forever, daemon=True)
            worker.start()
            try:
                for provider, path in [("ollama", "/api/chat"), ("openai-compatible", "/v1/chat/completions")]:
                    args = ("semantic", "--provider", provider, "--model", "mock",
                            "--endpoint", f"http://127.0.0.1:{http.server_port}{path}")
                    data = self.call(*args)
                    self.assertEqual(data["status"], "review_needed")
                answer["intent"] = "invented"
                self.call(*args, fail=True)
            finally:
                http.shutdown()
                worker.join()
        self.assertNotIn(data["commit"], str(requests))
        self.assertFalse(self.call("decision", "history"))
        draft = self.repo.parent/"proposal.json"
        draft.write_text(json.dumps(data))
        self.call("decision", "save", "--ref", "HEAD~1", "--revision", "0", "--context",
                  "x", "--choice", "y", "--review-proposal", str(draft), fail=True)
        self.call("attribution", "--confirm", "human_corrected")
        self.save("--review-proposal", str(draft))
        self.assertEqual(self.call("overview")["reviewed_proposals"], 1)
        self.assertEqual(self.call("recall", "--query", "校验")["matches"][0]["choice"], "reject")
        self.assertEqual(self.call("decision", "history")[0]["reviewed_proposal"]["intent"], "validation")

    @unittest.skipUnless(importlib.util.find_spec("pycparser"), "optional C adapter")
    def test_c(self):
        (self.repo/"a.c").write_text("int f(void) { /* comment */ return 1; }")
        git(self.repo, "add", ".")
        git(self.repo, "commit", "-m", "C")
        self.assertEqual(analyze(self.repo)["symbol_changes"], {"added": 1})
        (self.repo/"a.c").write_text("int f(void) { return 2; }")
        git(self.repo, "commit", "-am", "modify")
        self.assertEqual(analyze(self.repo)["symbol_changes"], {"modified": 1})

    @unittest.skipUnless(importlib.util.find_spec("mcp"), "optional MCP SDK")
    def test_stdio(self):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client
        self.call("attribution", "--confirm", "human_authored")
        self.save()

        async def exercise():
            params = StdioServerParameters(command=sys.executable, args=["-m", "developer_dna",
                "--db", str(self.db), "serve", "--repo", str(self.repo)],
                env={"PYTHONPATH": str(Path(__file__).resolve().parents[1]/"src")})
            async with stdio_client(params) as (reader, writer):
                async with ClientSession(reader, writer) as client:
                    await client.initialize()
                    tools = await client.list_tools()
                    self.assertEqual({t.name for t in tools.tools}, {"dna_profile", "dna_recall", "dna_support"})
                    triage = await client.call_tool("dna_support", {"issue": "503", "constraints": []})
                    self.assertFalse(triage.isError)
                    self.assertIn("escalate", str(triage.content))
                    summary = await client.call_tool("dna_profile", {})
                    self.assertFalse(summary.isError)
                    result = await client.call_tool("dna_recall", {"query": "校验", "constraints": []})
                    self.assertFalse(result.isError)
                    self.assertIn("reject", str(result.content))
        asyncio.run(asyncio.wait_for(exercise(), timeout=30))
