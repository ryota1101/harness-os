"""Fixture tests for the harness hooks (stdlib unittest; run via scripts/checks.py).

Each test runs a hook script as a subprocess — exactly how Claude Code runs it —
with CLAUDE_PROJECT_DIR pointed at a throwaway directory, stdin fed the same
JSON payload shape the real event delivers, and assertions on exit code and
stdout/stderr. The contract is tested, not the internals.
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOOKS = os.path.join(ROOT, ".claude", "hooks")


def run_hook(script: str, payload: dict, project_dir: str) -> subprocess.CompletedProcess:
    env = {**os.environ, "CLAUDE_PROJECT_DIR": project_dir}
    return subprocess.run(
        [sys.executable, os.path.join(HOOKS, script)],
        input=json.dumps(payload), capture_output=True, text=True, env=env,
        timeout=30,
    )


class TmpProjectTest(unittest.TestCase):
    SESSION = "sess-under-test"

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        self.logs = os.path.join(self.dir, ".claude", "logs")
        os.makedirs(self.logs, exist_ok=True)


class StopGateTest(TmpProjectTest):
    def add_edit(self, file: str, ts: str = "2026-07-05T10:00:00", session: str | None = None):
        rec = {"ts": ts, "session": session or self.SESSION, "file": file}
        with open(os.path.join(self.logs, "edits.jsonl"), "a", encoding="utf-8") as f:
            f.write(json.dumps(rec) + "\n")

    def set_checks(self, ok: bool = True, ts: str = "2026-07-05T11:00:00", only: str | None = None):
        state = {"ts": ts, "ok": ok, "ran": 1, "only": only}
        with open(os.path.join(self.logs, "last-checks.json"), "w", encoding="utf-8") as f:
            json.dump(state, f)

    def stop(self, active: bool = False) -> subprocess.CompletedProcess:
        payload = {"session_id": self.SESSION, "hook_event_name": "Stop",
                   "stop_hook_active": active}
        return run_hook("stop_gate.py", payload, self.dir)

    def assert_blocked(self, res):
        self.assertEqual(res.returncode, 0, res.stderr)
        out = json.loads(res.stdout)
        self.assertEqual(out.get("decision"), "block")
        self.assertIn("checks.py", out.get("reason", ""))

    def assert_allowed(self, res):
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(res.stdout.strip(), "")

    def test_allows_when_no_edits(self):
        self.assert_allowed(self.stop())

    def test_blocks_code_edit_without_checks(self):
        self.add_edit("scripts/foo.py")
        self.assert_blocked(self.stop())

    def test_allows_when_full_checks_passed_after_edit(self):
        self.add_edit("scripts/foo.py", ts="2026-07-05T10:00:00")
        self.set_checks(ok=True, ts="2026-07-05T10:05:00")
        self.assert_allowed(self.stop())

    def test_blocks_when_checks_predate_edit(self):
        self.set_checks(ok=True, ts="2026-07-05T09:00:00")
        self.add_edit("scripts/foo.py", ts="2026-07-05T10:00:00")
        self.assert_blocked(self.stop())

    def test_blocks_when_checks_failed(self):
        self.add_edit("scripts/foo.py", ts="2026-07-05T10:00:00")
        self.set_checks(ok=False, ts="2026-07-05T10:05:00")
        self.assert_blocked(self.stop())

    def test_blocks_when_checks_were_partial(self):
        self.add_edit("scripts/foo.py", ts="2026-07-05T10:00:00")
        self.set_checks(ok=True, ts="2026-07-05T10:05:00", only="test")
        self.assert_blocked(self.stop())

    def test_allows_doc_and_meta_edits(self):
        for f in ("README.md", "docs/STATUS.md", "docs/issues/0001-x.md",
                  ".claude/handoff/latest.md", ".gitignore"):
            self.add_edit(f)
        self.assert_allowed(self.stop())

    def test_allows_edits_outside_repo(self):
        self.add_edit("../scratchpad/tmp_script.py")
        self.assert_allowed(self.stop())

    def test_allows_when_stop_hook_active(self):
        self.add_edit("scripts/foo.py")
        self.assert_allowed(self.stop(active=True))

    def test_ignores_other_sessions(self):
        self.add_edit("scripts/foo.py", session="someone-else")
        self.assert_allowed(self.stop())


class PreToolGuardBashTest(TmpProjectTest):
    def bash(self, command: str) -> subprocess.CompletedProcess:
        payload = {"tool_name": "Bash", "tool_input": {"command": command},
                   "session_id": self.SESSION, "cwd": self.dir}
        return run_hook("pre_tool_guard.py", payload, self.dir)

    def test_denies_recursive_root_delete(self):
        res = self.bash("rm -rf /")
        self.assertEqual(res.returncode, 2)
        self.assertIn("BLOCKED", res.stderr)

    def test_escalates_terraform_destroy(self):
        res = self.bash("terraform destroy")
        self.assertEqual(res.returncode, 0)
        out = json.loads(res.stdout)
        self.assertEqual(
            out["hookSpecificOutput"]["permissionDecision"], "ask")

    def test_allows_ordinary_command(self):
        res = self.bash("ls -la")
        self.assertEqual(res.returncode, 0)
        self.assertEqual(res.stdout.strip(), "")

    def test_audit_record_carries_session(self):
        self.bash("echo hello")
        with open(os.path.join(self.logs, "bash-audit.jsonl"), encoding="utf-8") as f:
            rec = json.loads(f.readlines()[-1])
        self.assertEqual(rec["session"], self.SESSION)
        self.assertEqual(rec["command"], "echo hello")
        self.assertEqual(rec["cwd"], self.dir)


class PreToolGuardWriteTest(TmpProjectTest):
    def test_denies_env_write(self):
        payload = {"tool_name": "Write",
                   "tool_input": {"file_path": os.path.join(self.dir, ".env")},
                   "session_id": self.SESSION}
        res = run_hook("pre_tool_guard.py", payload, self.dir)
        self.assertEqual(res.returncode, 2)
        self.assertIn("BLOCKED", res.stderr)


if __name__ == "__main__":
    unittest.main()
