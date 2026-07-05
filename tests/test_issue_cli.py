"""Fixture tests for scripts/issue.py lint and dependency warnings.

Same style as test_hooks.py: the CLI runs as a subprocess against a throwaway
issues directory (via the CLAUDE_ISSUES_DIR test override), and the contract —
exit codes, stdout, stderr — is asserted, not the internals.
"""

import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ISSUE_PY = os.path.join(ROOT, "scripts", "issue.py")


class IssueCliTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name

    def add_issue(
        self,
        issue_id: str,
        status: str = "open",
        depends: str = "",
        fname: str | None = None,
    ):
        fname = fname or f"{issue_id}-test-issue.md"
        body = (
            f"---\nid: {issue_id}\ntitle: Test {issue_id}\nstatus: {status}\n"
            f"priority: P2\nlabels: []\ndepends: [{depends}]\nspec: \n"
            f"assignee:\ncreated: 2026-07-05\nclosed:\n---\n\n## Goal\n"
        )
        with open(os.path.join(self.dir, fname), "w", encoding="utf-8") as f:
            f.write(body)

    def run_cli(self, *args) -> subprocess.CompletedProcess:
        env = {**os.environ, "CLAUDE_ISSUES_DIR": self.dir}
        return subprocess.run(
            [sys.executable, ISSUE_PY, *args],
            capture_output=True,
            text=True,
            env=env,
            timeout=30,
        )

    def test_lint_ok_on_clean_tracker(self):
        self.add_issue("0001", status="done")
        self.add_issue("0002", depends="0001")
        res = self.run_cli("lint")
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertIn("OK", res.stdout)

    def test_lint_flags_dangling_dep(self):
        self.add_issue("0001", depends="9999")
        res = self.run_cli("lint")
        self.assertEqual(res.returncode, 1)
        self.assertIn("unknown issue 9999", res.stdout)

    def test_lint_flags_cycle(self):
        self.add_issue("0001", depends="0002")
        self.add_issue("0002", depends="0001")
        res = self.run_cli("lint")
        self.assertEqual(res.returncode, 1)
        self.assertIn("dependency cycle", res.stdout)

    def test_lint_flags_self_dependency(self):
        self.add_issue("0001", depends="0001")
        res = self.run_cli("lint")
        self.assertEqual(res.returncode, 1)
        self.assertIn("depends on itself", res.stdout)

    def test_lint_flags_duplicate_id(self):
        self.add_issue("0001", fname="0001-first.md")
        self.add_issue("0001", fname="0001-second.md")
        res = self.run_cli("lint")
        self.assertEqual(res.returncode, 1)
        self.assertIn("duplicate id 0001", res.stdout)

    def test_ready_warns_on_unknown_dep_but_still_lists_ready(self):
        self.add_issue("0001")
        self.add_issue("0002", depends="9999")
        res = self.run_cli("ready")
        self.assertEqual(res.returncode, 0)
        self.assertIn("0001", res.stdout)
        self.assertNotIn("0002", res.stdout)
        self.assertIn("unknown issue(s) 9999", res.stderr)
        self.assertIn("0002", res.stderr)

    def test_ready_is_silent_on_stderr_when_deps_are_valid(self):
        self.add_issue("0001", status="done")
        self.add_issue("0002", depends="0001")
        res = self.run_cli("ready")
        self.assertEqual(res.returncode, 0)
        self.assertIn("0002", res.stdout)
        self.assertEqual(res.stderr.strip(), "")

    def test_brief_warns_on_unknown_dep(self):
        self.add_issue("0001", depends="9999")
        res = self.run_cli("brief")
        self.assertEqual(res.returncode, 0)
        self.assertIn("unknown issue(s) 9999", res.stderr)


if __name__ == "__main__":
    unittest.main()
