"""Fixture tests for scripts/checks.py skip/strict semantics.

An enabled gate whose tool is not installed SKIPs locally (missing optional
tools must not wall off work) but FAILs under CHECKS_STRICT=1 (CI: a skip
there means the setup step is broken). Runs as a subprocess against a fixture
project via the CLAUDE_CHECKS_ROOT test override.
"""

import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CHECKS_PY = os.path.join(ROOT, "scripts", "checks.py")

MISSING_TOOL = "definitely-not-an-installed-tool-xyz"


class ChecksTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        os.makedirs(os.path.join(self.dir, ".claude"))

    def write_toolchain(self, lint_entries):
        toolchain = {"lint": lint_entries, "typecheck": [], "test": [], "build": []}
        path = os.path.join(self.dir, ".claude", "toolchain.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(toolchain, f)

    def run_checks(self, strict: bool = False) -> subprocess.CompletedProcess:
        env = {**os.environ, "CLAUDE_CHECKS_ROOT": self.dir}
        env.pop("CHECKS_STRICT", None)
        if strict:
            env["CHECKS_STRICT"] = "1"
        return subprocess.run(
            [sys.executable, CHECKS_PY],
            capture_output=True,
            text=True,
            env=env,
            timeout=60,
        )

    def read_state(self) -> dict:
        with open(
            os.path.join(self.dir, ".claude", "logs", "last-checks.json"),
            encoding="utf-8",
        ) as f:
            return json.load(f)

    def test_missing_tool_skips_but_passes_locally(self):
        self.write_toolchain(
            [
                {"name": "ghost", "command": [MISSING_TOOL, "check"], "enabled": True},
            ]
        )
        res = self.run_checks()
        self.assertEqual(res.returncode, 0, res.stdout)
        self.assertIn("SKIPPED", res.stdout)
        state = self.read_state()
        self.assertTrue(state["ok"])
        self.assertEqual(state["skipped"], 1)

    def test_missing_tool_fails_under_strict(self):
        self.write_toolchain(
            [
                {"name": "ghost", "command": [MISSING_TOOL, "check"], "enabled": True},
            ]
        )
        res = self.run_checks(strict=True)
        self.assertEqual(res.returncode, 1, res.stdout)
        self.assertIn("CHECKS_STRICT", res.stdout)
        self.assertFalse(self.read_state()["ok"])

    def test_failing_gate_fails(self):
        self.write_toolchain(
            [
                {
                    "name": "boom",
                    "command": [sys.executable, "-c", "raise SystemExit(3)"],
                    "enabled": True,
                },
            ]
        )
        res = self.run_checks()
        self.assertEqual(res.returncode, 1)
        self.assertFalse(self.read_state()["ok"])

    def test_passing_gate_records_clean_state(self):
        self.write_toolchain(
            [
                {
                    "name": "ok",
                    "command": [sys.executable, "-c", "pass"],
                    "enabled": True,
                },
            ]
        )
        res = self.run_checks()
        self.assertEqual(res.returncode, 0, res.stdout)
        state = self.read_state()
        self.assertTrue(state["ok"])
        self.assertEqual(state["ran"], 1)
        self.assertEqual(state["skipped"], 0)


if __name__ == "__main__":
    unittest.main()
