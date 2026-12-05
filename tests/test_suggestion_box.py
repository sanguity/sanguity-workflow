"""Tests for skills/post-mortem/scripts/suggestion-box, run as a command against a temporary database, as the skill
runs it. `python -m unittest tests/test_suggestion_box.py`."""
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "skills" / "post-mortem" / "scripts" / "suggestion-box"


class SuggestionBox(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="suggestion-box-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.db = os.path.join(self.dir, "box.db")

    def run_box(self, *args, ok=True):
        env = {**os.environ, "SANGUITY_SUGGESTIONS_DB": self.db}
        r = subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True, env=env, cwd=self.dir)
        if ok:
            self.assertEqual(r.returncode, 0, r.stderr)
        return r

    def add(self, summary, **kw):
        args = ["add", "--kind", kw.get("kind", "friction"), "--area", kw.get("area", "script:x"), "--summary", summary,
                "--project", "p", "--task", kw.get("task", "t1"), "--severity", str(kw.get("severity", 2))]
        for k in ("proposal", "fixer", "evidence"):
            if k in kw:
                args += [f"--{k}", kw[k]]
        out = self.run_box(*args).stdout
        return int(out.split("#")[1].split()[0])

    def entries(self, *args):
        return json.loads(self.run_box("list", "--json", *args).stdout)

    def test_add_list_show(self):
        i = self.add("tests are slow", area="Tests", proposal="cache the fixture", fixer="plugin")
        rows = self.entries()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["id"], i)
        self.assertEqual(rows[0]["area"], "tests")  # areas are kept lower-case so they group
        self.assertEqual(rows[0]["status"], "open")
        show = self.run_box("show", str(i)).stdout
        self.assertIn("cache the fixture", show)
        self.assertIn("costly", show)

    def test_ranking_is_severity_times_sightings(self):
        a = self.add("minor but frequent", severity=1)
        b = self.add("blocking once", severity=3)
        for n in range(3):
            self.run_box("seen", str(a), "--task", f"t{n + 2}", "--project", "p")
        rows = self.entries()
        self.assertEqual([r["id"] for r in rows], [a, b])  # 1 x 4 = 4 beats 3 x 1 = 3
        self.assertEqual(rows[0]["sightings"], 4)

    def test_search_finds_open_only_by_default(self):
        i = self.add("permission prompt for git status every time", area="permissions")
        self.assertIn(f"#{i}", self.run_box("search", "git status prompt").stdout)
        self.run_box("resolve", str(i), "--status", "fixed", "--note", "allow rule added")
        self.assertIn("no match", self.run_box("search", "git status prompt").stdout)
        self.assertIn(f"#{i}", self.run_box("search", "git status prompt", "--all").stdout)

    def test_seen_after_fixed_reopens(self):
        i = self.add("flaky browser check")
        self.run_box("resolve", str(i), "--status", "fixed", "--note", "pinned the clock")
        self.assertEqual(self.entries(), [])
        out = self.run_box("seen", str(i), "--task", "t9", "--project", "p").stdout
        self.assertIn("open again", out)
        rows = self.entries()
        self.assertEqual(rows[0]["status"], "open")
        self.assertIn("reopened", rows[0]["resolution"])

    def test_duplicate_moves_sightings(self):
        a = self.add("brief too long")
        b = self.add("lean brief is long")
        self.run_box("seen", str(b), "--task", "t2", "--project", "p")
        self.run_box("resolve", str(b), "--status", "duplicate", "--dup-of", str(a))
        rows = self.entries()
        self.assertEqual([r["id"] for r in rows], [a])
        self.assertEqual(rows[0]["sightings"], 3)  # itself, b's sighting, and b
        self.run_box("seen", str(b), "--task", "t3", "--project", "p")  # a sighting of a duplicate lands on the original
        self.assertEqual(self.entries()[0]["sightings"], 4)
        r = self.run_box("resolve", str(a), "--status", "duplicate", ok=False)
        self.assertEqual(r.returncode, 2)

    def test_summary_counts_clean_tasks(self):
        self.add("x", task="t1")
        self.run_box("none", "--task", "t2", "--project", "p")
        self.run_box("none", "--task", "t3", "--project", "p")
        s = json.loads(self.run_box("summary", "--json").stdout)
        self.assertEqual((s["tasks_recorded"], s["clean_tasks"], s["open"]), (3, 2, 1))
        text = self.run_box("summary").stdout
        self.assertIn("3 tasks recorded, 2 with nothing to report", text)

    def test_accepted_stays_open_in_the_review(self):
        i = self.add("x")
        self.run_box("resolve", str(i), "--status", "accepted", "--note", "next milestone")
        self.assertEqual(self.entries()[0]["status"], "accepted")
        self.assertEqual(self.entries("--status", "resolved"), [])

    def test_bad_input_is_refused(self):
        self.assertEqual(self.run_box("add", "--kind", "rant", "--area", "x", "--summary", "y", ok=False).returncode, 2)
        self.assertEqual(self.run_box("add", "--kind", "pain", "--area", "x", "--summary", " ", ok=False).returncode, 2)
        self.assertEqual(self.run_box("show", "99", ok=False).returncode, 2)
        self.assertEqual(self.run_box("seen", "0", ok=False).returncode, 2)

    def test_export_markdown_escapes_pipes(self):
        self.add("a | b in output", proposal="use x || y")
        md = self.run_box("export").stdout
        self.assertIn("a \\| b in output", md)
        rows = [ln for ln in md.splitlines() if ln.startswith("|")]
        self.assertEqual(len(rows), 3)  # header, rule, one row
        self.assertEqual(rows[2].count(" | "), 8)  # nine cells: the escaped pipes didn't add any

    def test_database_is_sqlite_with_a_schema_version(self):
        self.add("x")
        con = sqlite3.connect(self.db)
        try:
            self.assertEqual(con.execute("PRAGMA user_version").fetchone()[0], 1)
            self.assertEqual(con.execute("SELECT COUNT(*) FROM entries").fetchone()[0], 1)
        finally:
            con.close()


if __name__ == "__main__":
    unittest.main()
