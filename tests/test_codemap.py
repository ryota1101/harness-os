"""Fixture tests for scripts/codemap.py freshness checking.

The --check verdict must depend on file CONTENT, never on mtimes: git checkout
rewrites mtimes, which made the old comparison lie in CI and on fresh clones.
Run as a subprocess against a throwaway project via the CLAUDE_CODEMAP_ROOT
test override (the fixture dir is not a git repo, exercising the os.walk
fallback of tracked_files).
"""

import os
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CODEMAP_PY = os.path.join(ROOT, "scripts", "codemap.py")


class CodemapCheckTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        self.src = os.path.join(self.dir, "src")
        os.makedirs(self.src)
        self.app = os.path.join(self.src, "app.py")
        with open(self.app, "w", encoding="utf-8") as f:
            f.write("def hello():\n    return 1\n")

    def run_codemap(self, *args) -> subprocess.CompletedProcess:
        env = {**os.environ, "CLAUDE_CODEMAP_ROOT": self.dir}
        return subprocess.run(
            [sys.executable, CODEMAP_PY, *args],
            capture_output=True,
            text=True,
            env=env,
            timeout=30,
        )

    def generate(self):
        res = self.run_codemap()
        self.assertEqual(res.returncode, 0, res.stderr)

    def test_check_fails_when_map_missing(self):
        res = self.run_codemap("--check")
        self.assertEqual(res.returncode, 1)
        self.assertIn("missing", res.stdout)

    def test_fresh_after_generate(self):
        self.generate()
        res = self.run_codemap("--check")
        self.assertEqual(res.returncode, 0, res.stdout)
        self.assertIn("fresh", res.stdout)

    def test_touch_alone_does_not_stale(self):
        self.generate()
        future = time.time() + 3600
        os.utime(self.app, (future, future))
        res = self.run_codemap("--check")
        self.assertEqual(
            res.returncode, 0, "mtime change without content change must stay fresh"
        )

    def test_content_change_stales_even_with_old_mtime(self):
        self.generate()
        with open(self.app, "a", encoding="utf-8") as f:
            f.write("def world():\n    return 2\n")
        past = time.time() - 3600
        os.utime(self.app, (past, past))  # older than the map — mtime would lie
        res = self.run_codemap("--check")
        self.assertEqual(res.returncode, 1)
        self.assertIn("STALE", res.stdout)

    def test_new_code_file_stales(self):
        self.generate()
        with open(os.path.join(self.src, "extra.py"), "w", encoding="utf-8") as f:
            f.write("def extra():\n    return 3\n")
        res = self.run_codemap("--check")
        self.assertEqual(res.returncode, 1)

    def test_doc_only_change_stays_fresh(self):
        self.generate()
        with open(os.path.join(self.dir, "NOTES.md"), "w", encoding="utf-8") as f:
            f.write("# notes\n")
        res = self.run_codemap("--check")
        self.assertEqual(
            res.returncode, 0, "non-code files are outside the digest scope"
        )

    def test_regenerate_restores_fresh(self):
        self.generate()
        with open(self.app, "a", encoding="utf-8") as f:
            f.write("def more():\n    return 4\n")
        self.assertEqual(self.run_codemap("--check").returncode, 1)
        self.generate()
        self.assertEqual(self.run_codemap("--check").returncode, 0)


if __name__ == "__main__":
    unittest.main()
