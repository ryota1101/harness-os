"""Fixture tests for the harness hooks (stdlib unittest; run via scripts/checks.py).

Each test runs a hook script as a subprocess — exactly how Claude Code runs it —
with CLAUDE_PROJECT_DIR pointed at a throwaway directory, stdin fed the same
JSON payload shape the real event delivers, and assertions on exit code and
stdout/stderr. The contract is tested, not the internals.
"""

import datetime
import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOOKS = os.path.join(ROOT, ".claude", "hooks")


def run_hook(
    script: str, payload: dict, project_dir: str, extra_env: dict | None = None
) -> subprocess.CompletedProcess:
    env = {**os.environ, "CLAUDE_PROJECT_DIR": project_dir, **(extra_env or {})}
    return subprocess.run(
        [sys.executable, os.path.join(HOOKS, script)],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        env=env,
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
    def add_edit(
        self,
        file: str,
        ts: str = "2026-07-05T10:00:00",
        session: str | None = None,
        log: str = "edits.jsonl",
    ):
        rec = {"ts": ts, "session": session or self.SESSION, "file": file}
        with open(os.path.join(self.logs, log), "a", encoding="utf-8") as f:
            f.write(json.dumps(rec) + "\n")

    def set_checks(
        self, ok: bool = True, ts: str = "2026-07-05T11:00:00", only: str | None = None
    ):
        state = {"ts": ts, "ok": ok, "ran": 1, "only": only}
        with open(
            os.path.join(self.logs, "last-checks.json"), "w", encoding="utf-8"
        ) as f:
            json.dump(state, f)

    def stop(self, active: bool = False) -> subprocess.CompletedProcess:
        payload = {
            "session_id": self.SESSION,
            "hook_event_name": "Stop",
            "stop_hook_active": active,
        }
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
        for f in (
            "README.md",
            "docs/STATUS.md",
            "docs/issues/0001-x.md",
            ".claude/handoff/latest.md",
            ".gitignore",
        ):
            self.add_edit(f)
        self.assert_allowed(self.stop())

    def test_allows_edits_outside_repo(self):
        self.add_edit("../scratchpad/tmp_script.py")
        self.assert_allowed(self.stop())

    def test_allows_when_stop_hook_active(self):
        self.add_edit("scripts/foo.py")
        self.assert_allowed(self.stop(active=True))

    def test_blocks_on_edit_that_was_rotated_away(self):
        # An edit record in the rotated generation still counts as evidence-owing.
        self.add_edit("scripts/foo.py", log="edits.jsonl.1")
        self.assert_blocked(self.stop())

    def test_orders_events_within_the_same_second(self):
        # Timestamps carry microseconds so an edit right after a checks run in
        # the same wall-clock second still blocks (and vice versa).
        self.set_checks(ok=True, ts="2026-07-05T10:00:00.100000")
        self.add_edit("scripts/foo.py", ts="2026-07-05T10:00:00.500000")
        self.assert_blocked(self.stop())
        self.set_checks(ok=True, ts="2026-07-05T10:00:00.900000")
        self.assert_allowed(self.stop())

    def test_ignores_other_sessions(self):
        self.add_edit("scripts/foo.py", session="someone-else")
        self.assert_allowed(self.stop())

    def test_orders_mixed_naive_and_utc_timestamps(self):
        # Legacy records were naive local time; new ones are aware UTC. The
        # gate must order them by actual instant, not by raw string.
        local_edit = datetime.datetime(2026, 7, 5, 10, 0, 0).astimezone()
        self.add_edit("scripts/foo.py", ts="2026-07-05T10:00:00")
        stale = (local_edit - datetime.timedelta(minutes=5)).astimezone(
            datetime.timezone.utc
        )
        self.set_checks(ok=True, ts=stale.isoformat(timespec="microseconds"))
        self.assert_blocked(self.stop())
        fresh = (local_edit + datetime.timedelta(minutes=5)).astimezone(
            datetime.timezone.utc
        )
        self.set_checks(ok=True, ts=fresh.isoformat(timespec="microseconds"))
        self.assert_allowed(self.stop())

    def test_blocks_on_unparseable_checks_timestamp(self):
        self.add_edit("scripts/foo.py")
        self.set_checks(ok=True, ts="not-a-timestamp")
        self.assert_blocked(self.stop())


class BashGuardTest(TmpProjectTest):
    """Helpers shared by the bash-guard test classes; defines no tests itself."""

    def bash(self, command: str) -> subprocess.CompletedProcess:
        payload = {
            "tool_name": "Bash",
            "tool_input": {"command": command},
            "session_id": self.SESSION,
            "cwd": self.dir,
        }
        return run_hook("pre_tool_guard.py", payload, self.dir)

    def assert_denied(self, command: str):
        res = self.bash(command)
        self.assertEqual(res.returncode, 2, f"{command!r}: {res.stdout}{res.stderr}")
        self.assertIn("BLOCKED", res.stderr)

    def assert_asked(self, command: str):
        res = self.bash(command)
        self.assertEqual(res.returncode, 0, f"{command!r}: {res.stderr}")
        out = json.loads(res.stdout)
        self.assertEqual(
            out["hookSpecificOutput"]["permissionDecision"],
            "ask",
            f"{command!r} should escalate",
        )

    def assert_allowed(self, command: str):
        res = self.bash(command)
        self.assertEqual(res.returncode, 0, f"{command!r}: {res.stderr}")
        self.assertEqual(res.stdout.strip(), "", f"{command!r} should be silent")


class PreToolGuardBashTest(BashGuardTest):
    def test_denies_recursive_root_delete(self):
        res = self.bash("rm -rf /")
        self.assertEqual(res.returncode, 2)
        self.assertIn("BLOCKED", res.stderr)

    def test_denies_root_and_home_delete_variants(self):
        for cmd in (
            "rm -rf /*",
            "rm -rf ${HOME}",
            'rm -rf "$HOME"',
            "rm -rf ~",
            "rm -fr $HOME/",
            "rm -rf --no-preserve-root /",
        ):
            self.assert_denied(cmd)

    def test_allows_ordinary_recursive_delete(self):
        for cmd in (
            "rm -rf node_modules",
            "rm -rf ./build",
            "rm -rf $HOME/tmp/scratch",
        ):
            self.assert_allowed(cmd)

    def test_denies_force_push_to_main_variants(self):
        for cmd in (
            "git push --force origin main",
            "git push -f origin main",
            "git push origin main --force",
        ):
            self.assert_denied(cmd)

    def test_force_push_handling_off_main(self):
        self.assert_asked("git push -f origin feature")
        self.assert_allowed("git push --force-with-lease origin main")

    def test_asks_checkout_dot_variants(self):
        for cmd in ("git checkout .", "git checkout -- .", "git restore ."):
            self.assert_asked(cmd)
        self.assert_allowed("git checkout main")
        self.assert_allowed("git checkout -b feature")

    def test_escalates_terraform_destroy(self):
        res = self.bash("terraform destroy")
        self.assertEqual(res.returncode, 0)
        out = json.loads(res.stdout)
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "ask")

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


class PreToolGuardBashWriteTest(BashGuardTest):
    """The Edit/Write guard must not be bypassable via shell spellings."""

    def make_final_adr(self) -> str:
        adr_dir = os.path.join(self.dir, "docs", "adr")
        os.makedirs(adr_dir, exist_ok=True)
        path = os.path.join(adr_dir, "0001-test-decision.md")
        with open(path, "w", encoding="utf-8") as f:
            f.write("---\nstatus: accepted\n---\n# decision\n")
        return path

    def test_denies_redirect_to_protected_files(self):
        for cmd in (
            "echo FOO=1 >> .env",
            "cat > .env",
            "echo x > deploy.pem",
            "echo hook > .git/hooks/pre-commit",
        ):
            self.assert_denied(cmd)

    def test_denies_tee_and_dd_to_protected_files(self):
        self.assert_denied("echo SECRET=1 | tee .env")
        self.assert_denied("dd if=blob of=secrets/dump.bin")

    def test_denies_shell_writes_to_finalized_adr(self):
        adr = self.make_final_adr()
        self.assert_denied(f"echo pwned >> {adr}")  # absolute
        self.assert_denied(
            "echo pwned >> docs/adr/0001-test-decision.md"
        )  # cwd-relative
        self.assert_denied(f"sed -i '' 's/accepted/rejected/' {adr}")

    def test_denies_reading_secrets(self):
        for cmd in (
            "cat .env",
            "head -n 3 secrets/token.txt",
            "source .env",
            "base64 deploy.pem",
        ):
            self.assert_denied(cmd)

    def test_allows_ordinary_writes_and_reads(self):
        for cmd in (
            "echo hi > /tmp/out.txt",
            "cat .env.example",
            "echo note >> docs/STATUS.md",
            "sed -i '' 's/a/b/' README.md",
            "tail -f app.log",
            "python3 scripts/checks.py > /tmp/checks.log",
        ):
            self.assert_allowed(cmd)


class InertTextTest(BashGuardTest):
    """Dangerous-LOOKING strings in inert positions must not trip the guards,
    while genuinely executable spellings must keep tripping them (issue 0009)."""

    def test_allows_commit_messages_describing_dangerous_commands(self):
        for cmd in (
            "git commit -m 'docs: never run rm -rf $HOME'",
            'git commit -m "guard rm -rf ${HOME} and git push -f origin main"',
            'git commit -am "fix: deny rm -rf /"',
            "git tag -a v1 -m 'pre rm -rf ~ cleanup era'",
            'git commit -m "a" -m "b: rm -rf /"',
        ):
            self.assert_allowed(cmd)

    def test_allows_heredoc_commit_message_with_dangerous_text(self):
        self.assert_allowed(
            "git commit -m \"$(cat <<'EOF'\n"
            "fix: catch rm -rf ${HOME} variants\n"
            "- also git push -f origin main\n"
            'EOF\n)"'
        )

    def test_allows_dangerous_text_in_plain_heredoc_to_file(self):
        self.assert_allowed("cat > notes.txt <<'EOF'\nnever run rm -rf $HOME\nEOF")

    def test_still_denies_heredoc_fed_to_shell(self):
        self.assert_denied("bash <<EOF\nrm -rf $HOME\nEOF")
        self.assert_denied("cat <<EOF | sh\nrm -rf ~\nEOF")

    def test_still_denies_sh_dash_c(self):
        self.assert_denied("sh -c 'rm -rf $HOME'")

    def test_still_denies_command_substitution_in_message(self):
        self.assert_denied('git commit -m "$(rm -rf $HOME)"')

    def test_still_denies_real_command_next_to_inert_message(self):
        self.assert_denied("git commit -m 'cleanup' && rm -rf ~")

    def test_heredoc_write_target_still_guarded(self):
        # Stripping the body must not hide the redirect target in front of it.
        self.assert_denied("cat > .env <<'EOF'\nAPI_KEY=x\nEOF")


class PostEditBashTest(TmpProjectTest):
    """Bash-written files must land in the Stop gate's evidence trail —
    otherwise `cat > app.py` leaves the session looking edit-free (issue 0011)."""

    def bash_post(self, command: str) -> subprocess.CompletedProcess:
        payload = {
            "tool_name": "Bash",
            "tool_input": {"command": command},
            "session_id": self.SESSION,
            "cwd": self.dir,
        }
        return run_hook("post_edit.py", payload, self.dir)

    def edit_records(self) -> list:
        path = os.path.join(self.logs, "edits.jsonl")
        try:
            with open(path, encoding="utf-8") as f:
                return [json.loads(line) for line in f]
        except OSError:
            return []

    def stop(self) -> subprocess.CompletedProcess:
        payload = {
            "session_id": self.SESSION,
            "hook_event_name": "Stop",
            "stop_hook_active": False,
        }
        return run_hook("stop_gate.py", payload, self.dir)

    def test_heredoc_write_is_logged_relative(self):
        res = self.bash_post("cat > src/app.py <<'EOF'\nprint(1)\nEOF")
        self.assertEqual(res.returncode, 0, res.stderr)
        recs = self.edit_records()
        self.assertEqual(len(recs), 1)
        self.assertEqual(recs[0]["file"], "src/app.py")
        self.assertEqual(recs[0]["via"], "bash")

    def test_bash_written_code_file_triggers_stop_gate(self):
        self.bash_post("echo 'x = 1' >> scripts/config.py")
        res = self.stop()
        out = json.loads(res.stdout)
        self.assertEqual(out.get("decision"), "block")

    def test_write_outside_repo_does_not_trigger_gate(self):
        self.bash_post("echo hi > /tmp/scratch-note.txt")
        res = self.stop()
        self.assertEqual(res.stdout.strip(), "")

    def test_unresolvable_targets_are_skipped(self):
        self.bash_post("echo $DATA > $OUTFILE && cat report >> logs/*.txt")
        self.assertEqual(self.edit_records(), [])

    def test_non_writing_command_logs_nothing(self):
        self.bash_post("python3 -m unittest discover")
        self.assertEqual(self.edit_records(), [])


class LogRotationTest(TmpProjectTest):
    def test_oversized_log_rotates_before_append(self):
        audit = os.path.join(self.logs, "bash-audit.jsonl")
        old_content = '{"ts": "old"}\n' * 200  # ~2.8 KB, over the 1 KB test cap
        with open(audit, "w", encoding="utf-8") as f:
            f.write(old_content)
        payload = {
            "tool_name": "Bash",
            "tool_input": {"command": "ls"},
            "session_id": self.SESSION,
            "cwd": self.dir,
        }
        res = run_hook(
            "pre_tool_guard.py",
            payload,
            self.dir,
            extra_env={"CLAUDE_LOG_MAX_BYTES": "1000"},
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        with open(audit + ".1", encoding="utf-8") as f:
            self.assertEqual(f.read(), old_content)
        with open(audit, encoding="utf-8") as f:
            lines = f.readlines()
        self.assertEqual(len(lines), 1)
        self.assertEqual(json.loads(lines[0])["command"], "ls")

    def test_small_log_does_not_rotate(self):
        payload = {
            "tool_name": "Bash",
            "tool_input": {"command": "ls"},
            "session_id": self.SESSION,
            "cwd": self.dir,
        }
        run_hook("pre_tool_guard.py", payload, self.dir)
        audit = os.path.join(self.logs, "bash-audit.jsonl")
        self.assertTrue(os.path.exists(audit))
        self.assertFalse(os.path.exists(audit + ".1"))


class SessionContextHealthTest(TmpProjectTest):
    """Fail-open means a crashing guard silently stops guarding; the session
    context must surface hook_internal_error records so the failure is seen."""

    def start_session(self) -> str:
        payload = {"hook_event_name": "SessionStart", "source": "startup"}
        res = run_hook("session_context.py", payload, self.dir)
        self.assertEqual(res.returncode, 0, res.stderr)
        out = json.loads(res.stdout)
        return out["hookSpecificOutput"]["additionalContext"]

    def test_warns_on_recent_hook_internal_error(self):
        rec = {
            "ts": "2026-07-06T00:00:00+00:00",
            "event": "hook_internal_error",
            "error": "SyntaxError('boom')",
            "script": "pre_tool_guard.py",
        }
        with open(os.path.join(self.logs, "hooks.jsonl"), "w", encoding="utf-8") as f:
            f.write(json.dumps(rec) + "\n")
        context = self.start_session()
        self.assertIn("hook_internal_error", context)
        self.assertIn("fail-open", context)

    def test_silent_when_hooks_are_healthy(self):
        with open(os.path.join(self.logs, "hooks.jsonl"), "w", encoding="utf-8") as f:
            f.write(json.dumps({"event": "pretool_deny"}) + "\n")
        self.assertNotIn("hook_internal_error", self.start_session())


class PreToolGuardWriteTest(TmpProjectTest):
    def test_denies_env_write(self):
        payload = {
            "tool_name": "Write",
            "tool_input": {"file_path": os.path.join(self.dir, ".env")},
            "session_id": self.SESSION,
        }
        res = run_hook("pre_tool_guard.py", payload, self.dir)
        self.assertEqual(res.returncode, 2)
        self.assertIn("BLOCKED", res.stderr)


if __name__ == "__main__":
    unittest.main()
