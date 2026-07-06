"""Parity test: settings.json Read denies vs pre_tool_guard PROTECTED_READ.

Secret-read protection is defined twice — permissions.deny Read(...) rules in
.claude/settings.json (blocks the Read tool) and PROTECTED_READ regexes in
pre_tool_guard.py (blocks bash readers like `cat`). A comment promising parity
is not a mechanism; this test is. Every Read deny rule must have sample paths
here, and every sample must be denied by the bash guard. Adding a deny rule
without a sample fails the test, which is the point: extend both layers.
"""

import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SETTINGS = os.path.join(ROOT, ".claude", "settings.json")
GUARD = os.path.join(ROOT, ".claude", "hooks", "pre_tool_guard.py")

# Representative concrete paths per Read(...) deny glob. Keys must exactly
# match the rules in settings.json; samples should cover root and nested forms.
SAMPLES = {
    "Read(.env)": [".env"],
    "Read(.env.*)": [".env.local", ".env.production"],
    "Read(secrets/**)": ["secrets/api-token.txt", "secrets/nested/key.json"],
    "Read(**/*.pem)": ["deploy.pem", "certs/server.pem"],
    "Read(**/*.key)": ["private.key", "tls/server.key"],
    "Read(**/id_rsa*)": ["id_rsa", ".ssh/id_rsa.pub"],
    "Read(**/id_ed25519*)": ["id_ed25519", ".ssh/id_ed25519.pub"],
}


def read_deny_rules() -> list:
    with open(SETTINGS, encoding="utf-8") as f:
        settings = json.load(f)
    return [
        rule
        for rule in settings.get("permissions", {}).get("deny", [])
        if rule.startswith("Read(")
    ]


class GuardParityTest(unittest.TestCase):
    def bash_denies(self, command: str, project_dir: str) -> bool:
        payload = {
            "tool_name": "Bash",
            "tool_input": {"command": command},
            "session_id": "parity-test",
            "cwd": project_dir,
        }
        env = {**os.environ, "CLAUDE_PROJECT_DIR": project_dir}
        res = subprocess.run(
            [sys.executable, GUARD],
            input=json.dumps(payload),
            capture_output=True,
            text=True,
            env=env,
            timeout=30,
        )
        return res.returncode == 2

    def test_every_read_deny_rule_has_samples(self):
        rules = read_deny_rules()
        self.assertTrue(rules, "no Read deny rules found — did settings.json move?")
        missing = [r for r in rules if r not in SAMPLES]
        self.assertEqual(
            missing,
            [],
            f"Read deny rule(s) {missing} have no samples in this test. Add "
            "samples AND make sure pre_tool_guard PROTECTED_READ covers them.",
        )

    def test_bash_guard_denies_every_sampled_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            for rule in read_deny_rules():
                for sample in SAMPLES.get(rule, []):
                    self.assertTrue(
                        self.bash_denies(f"cat {sample}", tmp),
                        f"`cat {sample}` (from {rule}) is NOT denied by "
                        "pre_tool_guard — PROTECTED_READ drifted from settings.json",
                    )

    def test_stale_samples_are_flagged(self):
        rules = set(read_deny_rules())
        stale = [r for r in SAMPLES if r not in rules]
        self.assertEqual(
            stale,
            [],
            f"samples exist for removed deny rule(s) {stale} — prune them here "
            "and decide whether PROTECTED_READ should shrink too",
        )


if __name__ == "__main__":
    unittest.main()
