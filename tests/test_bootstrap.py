"""Tests for bootstrap.py: the client configs it writes, that writing twice changes nothing, that it keeps what was
already in a config, and that a stdio config it writes actually starts the server. Run with the project's .venv python:
`python -m unittest tests/test_bootstrap.py`."""
import asyncio
import json
import shutil
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import bootstrap  # noqa: E402


class Connect(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="bootstrap-test-"))
        self.addCleanup(shutil.rmtree, self.root, True)

    def test_cursor_and_gemini_get_stdio_entries(self):
        bootstrap.connect("cursor", False, "/work/sanguity", self.root)
        cfg = json.loads((self.root / ".cursor" / "mcp.json").read_text(encoding="utf-8"))
        e = cfg["mcpServers"]["sanguity-workflow"]
        self.assertEqual(e["args"], ["-m", "sanguity_mcp", "--stdio", "main"])
        self.assertEqual(e["env"], {"SANGUITY_REPO": "/work/sanguity"})
        self.assertNotIn("sanguity-workflow-dev", cfg["mcpServers"])
        bootstrap.connect("gemini", True, None, self.root)
        g = json.loads((self.root / ".gemini" / "settings.json").read_text(encoding="utf-8"))
        self.assertEqual(g["mcpServers"]["sanguity-workflow-dev"]["args"][-1], "dev")
        self.assertNotIn("env", g["mcpServers"]["sanguity-workflow"])
        self.assertIn("AGENTS.md", g["context"]["fileName"])

    def test_existing_config_is_kept(self):
        p = self.root / ".cursor" / "mcp.json"
        p.parent.mkdir()
        p.write_text(json.dumps({"mcpServers": {"other": {"command": "x"}}, "keep": 1}), encoding="utf-8")
        bootstrap.connect("cursor", False, None, self.root)
        cfg = json.loads(p.read_text(encoding="utf-8"))
        self.assertEqual(cfg["mcpServers"]["other"], {"command": "x"})
        self.assertEqual(cfg["keep"], 1)
        self.assertIn("sanguity-workflow", cfg["mcpServers"])

    def test_codex_block_is_valid_toml_and_replaced_not_repeated(self):
        p = self.root / ".codex" / "config.toml"
        p.parent.mkdir()
        p.write_text('model = "x"\n', encoding="utf-8")
        bootstrap.connect("codex", True, r"C:\work\sanguity", self.root)
        first = p.read_text(encoding="utf-8")
        bootstrap.connect("codex", True, r"C:\work\sanguity", self.root)
        self.assertEqual(p.read_text(encoding="utf-8"), first)
        cfg = tomllib.loads(first)
        self.assertEqual(cfg["model"], "x")
        self.assertEqual(cfg["mcp_servers"]["sanguity-workflow"]["args"][-1], "main")
        self.assertEqual(cfg["mcp_servers"]["sanguity-workflow-dev"]["env"]["SANGUITY_REPO"], r"C:\work\sanguity")
        bootstrap.connect("codex", False, None, self.root)
        cfg = tomllib.loads(p.read_text(encoding="utf-8"))
        self.assertNotIn("sanguity-workflow-dev", cfg["mcp_servers"])
        self.assertEqual(p.read_text(encoding="utf-8").count(">>> sanguity-workflow"), 1)

    def test_claude_and_copilot_point_at_the_project_mcp_json(self):
        lines = bootstrap.connect("claude", False, None, self.root)
        self.assertIn(".mcp.json", lines[0])
        self.assertFalse(any(self.root.iterdir()))  # nothing written without --dev
        bootstrap.connect("copilot", True, None, self.root)
        v = json.loads((self.root / ".vscode" / "mcp.json").read_text(encoding="utf-8"))
        self.assertTrue(v["servers"]["sanguity-workflow-dev"]["url"].endswith("/mcp/dev"))

    def test_bad_json_is_refused_not_overwritten(self):
        p = self.root / ".cursor" / "mcp.json"
        p.parent.mkdir()
        p.write_text("{not json", encoding="utf-8")
        with self.assertRaises(SystemExit):
            bootstrap.connect("cursor", False, None, self.root)
        self.assertEqual(p.read_text(encoding="utf-8"), "{not json")

    def test_project_mcp_json_is_the_http_endpoint(self):
        cfg = json.loads((ROOT / ".mcp.json").read_text(encoding="utf-8"))
        self.assertEqual(cfg["mcpServers"]["sanguity-workflow"]["type"], "http")
        self.assertTrue(cfg["mcpServers"]["sanguity-workflow"]["url"].endswith("/mcp"))


class StdioFromConfig(unittest.TestCase):
    """Start the server exactly as a written config says, and list its tools."""

    def test_written_entry_starts_the_server(self):
        if not bootstrap.venv_python().exists():
            self.skipTest("no .venv; run `python bootstrap.py install` first")
        from mcp import Client, StdioServerParameters
        e = bootstrap.stdio_entry(True, None)

        async def go():
            async with Client(StdioServerParameters(command=e["command"], args=e["args"], cwd=e["cwd"])) as c:
                return {t.name for t in (await c.list_tools()).tools}
        names = asyncio.run(go())
        self.assertIn("fixture_repo", names)
        self.assertIn("revert_proof", names)


if __name__ == "__main__":
    unittest.main()
