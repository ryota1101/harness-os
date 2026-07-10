"""Contract tests for the model/effort router (design v0.3, issue 0016).

Same style as test_hooks.py: each hook runs as a subprocess with
CLAUDE_PROJECT_DIR pointed at a throwaway project containing its own
routing-policy.json and agent files, stdin fed the payload shape observed in
Phase 0 (issue 0003, design §10.1), and assertions on exit code + stdout/stderr.
"""

import json
import os
import subprocess
import sys
import unittest

from tests.test_hooks import HOOKS, ROOT, TmpProjectTest, run_hook

sys.path.insert(0, HOOKS)
import _router  # noqa: E402  (the hooks' shared library, imported for fingerprints)

SESSION = "sess-router-test"

BASE_AGENTS = ["code-reviewer", "security-reviewer", "verifier", "coder"]
VARIANT_AGENTS = [
    "code-reviewer@sonnet",
    "code-reviewer@opus",
    "security-reviewer@opus",
    "verifier@sonnet",
    "verifier@opus",
    "coder@sonnet",
    "coder@opus",
]

VERIFIER_STUB = """\
import os
import sys

if os.path.exists("verdict.txt"):
    with open("verdict.txt", encoding="utf-8") as f:
        sys.stderr.write(f.read())
    sys.exit(1)
sys.exit(0)
"""


def test_policy() -> dict:
    return {
        "version": "test",
        "mode": "full",
        "variant_separator": "@",
        "variants": {
            "sonnet": {"model": "claude-sonnet-5"},
            "opus": {"model": "claude-opus-4-8", "effort": "high"},
        },
        "domains": {
            "security": {
                "match": {
                    "subagent_types": ["security-reviewer"],
                    "keywords": ["exploit", "cve", "脆弱性"],
                },
                "ladder": ["{base}@opus"],
                "verify": {"type": "none"},
            },
            "review": {
                "match": {"subagent_types": ["code-reviewer", "verifier"]},
                "ladder": ["{base}@sonnet", "{base}@opus"],
                "verify": {"type": "content_min_chars", "min_chars": 40},
            },
            "coding": {
                "match": {"subagent_types": ["coder"]},
                "ladder": ["{base}@sonnet", "{base}@opus"],
                "verify": {
                    "type": "command",
                    "argv": [sys.executable, "verifier_stub.py"],
                    "timeout_s": 10,
                },
            },
        },
        "default_domain": None,
        "escalation": {"max_env_attempts": 2, "max_total_attempts": 4},
        "env_error_patterns": [
            "401 Unauthorized",
            "ECONNREFUSED",
            "認証エラー",
            "接続できません",
        ],
    }


class RouterProjectTest(TmpProjectTest):
    """Temp project with a routing policy, agent files, and a verifier stub."""

    def setUp(self):
        super().setUp()
        self.agents = os.path.join(self.dir, ".claude", "agents")
        os.makedirs(self.agents, exist_ok=True)
        for name in BASE_AGENTS + VARIANT_AGENTS:
            self.write_agent(name)
        self.write_policy(test_policy())
        with open(
            os.path.join(self.dir, "verifier_stub.py"), "w", encoding="utf-8"
        ) as f:
            f.write(VERIFIER_STUB)

    def write_agent(self, name: str):
        body = f"---\nname: {name}\ndescription: t\nmodel: claude-sonnet-5\n---\nbody\n"
        with open(os.path.join(self.agents, f"{name}.md"), "w", encoding="utf-8") as f:
            f.write(body)

    def write_policy(self, policy: dict):
        with open(
            os.path.join(self.dir, ".claude", "routing-policy.json"),
            "w",
            encoding="utf-8",
        ) as f:
            json.dump(policy, f, ensure_ascii=False)

    def state_path(self, subagent: str, prompt: str) -> str:
        fp = _router.task_fingerprint(subagent, prompt)
        return os.path.join(self.dir, ".claude", "router-state", SESSION, f"{fp}.json")

    def write_state(self, subagent: str, prompt: str, **fields):
        path = self.state_path(subagent, prompt)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        state = {
            "domain": fields.pop("domain", "review"),
            "base": fields.pop("base", subagent),
            "rung": 0,
            "env_attempts": 0,
            "total_attempts": 0,
            "history": [],
            **fields,
        }
        with open(path, "w", encoding="utf-8") as f:
            json.dump(state, f)

    def read_state(self, subagent: str, prompt: str) -> dict | None:
        path = self.state_path(subagent, prompt)
        if not os.path.exists(path):
            return None
        with open(path, encoding="utf-8") as f:
            return json.load(f)

    # tool_name is "Agent" in real v2.1 payloads; "Task" is the accepted legacy
    # alias (design §10.1). Tests pin the real value; one test covers the alias.
    def pre_payload(self, subagent="code-reviewer", prompt="review the diff") -> dict:
        return {
            "session_id": SESSION,
            "hook_event_name": "PreToolUse",
            "tool_name": "Agent",
            "permission_mode": "default",
            "tool_input": {
                "subagent_type": subagent,
                "prompt": prompt,
                "description": "task",
            },
        }

    def post_payload(
        self,
        variant="code-reviewer@sonnet",
        prompt="review the diff",
        status="completed",
        text="x" * 100,
        model="claude-sonnet-5",
    ) -> dict:
        return {
            "session_id": SESSION,
            "hook_event_name": "PostToolUse",
            "tool_name": "Agent",
            "permission_mode": "default",
            "tool_input": {
                "subagent_type": variant,
                "prompt": prompt,
                "description": "task",
                "run_in_background": False,
            },
            "tool_response": {
                "status": status,
                "agentType": variant,
                "agentId": "agent-1",
                "content": [{"type": "text", "text": text}],
                "resolvedModel": model,
                "totalDurationMs": 1000,
                "totalTokens": 10,
                "usage": {"input_tokens": 1, "output_tokens": 2},
            },
        }

    def dispatch(self, payload) -> subprocess.CompletedProcess:
        return run_hook("router_dispatch.py", payload, self.dir)

    def verify(self, payload) -> subprocess.CompletedProcess:
        return run_hook("verify_and_escalate.py", payload, self.dir)

    def updated_input(self, res) -> dict | None:
        self.assertEqual(res.returncode, 0, res.stderr)
        if not res.stdout.strip():
            return None
        out = json.loads(res.stdout)
        return out.get("hookSpecificOutput", {}).get("updatedInput")


class RouterDispatchTest(RouterProjectTest):
    def test_rewrites_review_agent_to_rung0_variant_and_forces_sync(self):
        res = self.dispatch(self.pre_payload("code-reviewer", "review the diff"))
        upd = self.updated_input(res)
        self.assertIsNotNone(upd, res.stdout)
        self.assertEqual(upd["subagent_type"], "code-reviewer@sonnet")
        self.assertIs(upd["run_in_background"], False)
        self.assertEqual(upd["prompt"], "review the diff")
        state = self.read_state("code-reviewer", "review the diff")
        self.assertIsNotNone(state)
        self.assertEqual(state["domain"], "review")

    def test_passthrough_when_already_a_variant(self):
        res = self.dispatch(self.pre_payload("code-reviewer@opus"))
        self.assertIsNone(self.updated_input(res))

    def test_passthrough_unknown_type_with_null_default_domain(self):
        res = self.dispatch(self.pre_payload("general-purpose"))
        self.assertIsNone(self.updated_input(res))

    def test_passthrough_when_variant_file_missing(self):
        os.remove(os.path.join(self.agents, "code-reviewer@sonnet.md"))
        res = self.dispatch(self.pre_payload("code-reviewer"))
        self.assertIsNone(self.updated_input(res))

    def test_security_keyword_japanese_and_fullwidth_nfkc(self):
        # 全角「ＣＶＥ」は NFKC 正規化 + casefold で keyword "cve" にマッチする。
        res = self.dispatch(self.pre_payload("code-reviewer", "ＣＶＥの影響調査"))
        upd = self.updated_input(res)
        self.assertEqual(upd["subagent_type"], "code-reviewer@opus")
        # 1 段 ladder はエスカレーション不能なので同期化しない。
        self.assertNotIn("run_in_background", upd)

    def test_security_keyword_japanese_word(self):
        res = self.dispatch(self.pre_payload("verifier", "この脆弱性を確認して"))
        upd = self.updated_input(res)
        self.assertEqual(upd["subagent_type"], "verifier@opus")

    def test_rung_from_state_selects_upper_variant(self):
        self.write_state("code-reviewer", "review the diff", rung=1)
        res = self.dispatch(self.pre_payload("code-reviewer", "review the diff"))
        upd = self.updated_input(res)
        self.assertEqual(upd["subagent_type"], "code-reviewer@opus")

    def test_legacy_task_tool_name_alias_accepted(self):
        payload = self.pre_payload("code-reviewer")
        payload["tool_name"] = "Task"
        upd = self.updated_input(self.dispatch(payload))
        self.assertEqual(upd["subagent_type"], "code-reviewer@sonnet")

    def test_observe_mode_never_rewrites(self):
        policy = test_policy()
        policy["mode"] = "observe"
        self.write_policy(policy)
        res = self.dispatch(self.pre_payload("code-reviewer"))
        self.assertIsNone(self.updated_input(res))

    def test_fingerprint_ignores_variant_suffix_and_width(self):
        fp1 = _router.task_fingerprint("code-reviewer@opus", "レビューして　ＡＢＣ")
        fp2 = _router.task_fingerprint("code-reviewer", "レビューして ABC")
        self.assertEqual(fp1, fp2)


class VerifyEscalateTest(RouterProjectTest):
    def test_async_launch_is_skipped(self):
        res = self.verify(self.post_payload(status="async_launched"))
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(res.stdout.strip(), "")

    def test_pass_resets_state(self):
        self.write_state("code-reviewer", "review the diff", rung=1, total_attempts=2)
        res = self.verify(self.post_payload(text="a meaningful review " * 5))
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIsNone(self.read_state("code-reviewer", "review the diff"))

    def test_capability_failure_bumps_rung_and_exits_2(self):
        res = self.verify(self.post_payload(text="short"))
        self.assertEqual(res.returncode, 2, res.stdout)
        self.assertIn("再ディスパッチ", res.stderr)
        state = self.read_state("code-reviewer", "review the diff")
        self.assertEqual(state["rung"], 1)
        self.assertEqual(state["total_attempts"], 1)
        self.assertEqual(state["history"][-1]["failure_class"], "capability_failure")

    def test_ladder_end_hands_to_human_exit_0(self):
        self.write_state("code-reviewer", "review the diff", rung=1)
        res = self.verify(self.post_payload(variant="code-reviewer@opus", text="short"))
        self.assertEqual(res.returncode, 0, res.stderr)
        out = json.loads(res.stdout)
        self.assertIn("人間", out.get("systemMessage", ""))
        state = self.read_state("code-reviewer", "review the diff")
        self.assertEqual(state["rung"], 1)

    def test_env_error_keeps_rung_and_exits_2(self):
        with open(os.path.join(self.dir, "verdict.txt"), "w", encoding="utf-8") as f:
            f.write("curl: 401 Unauthorized")
        res = self.verify(self.post_payload(variant="coder@sonnet", prompt="fix it"))
        self.assertEqual(res.returncode, 2, res.stdout)
        self.assertIn("環境エラー", res.stderr)
        state = self.read_state("coder", "fix it")
        self.assertEqual(state["rung"], 0)
        self.assertEqual(state["env_attempts"], 1)
        self.assertEqual(state["history"][-1]["failure_class"], "environment_error")

    def test_env_error_japanese_pattern(self):
        with open(os.path.join(self.dir, "verdict.txt"), "w", encoding="utf-8") as f:
            f.write("認証エラー: トークン期限切れ")
        res = self.verify(self.post_payload(variant="coder@sonnet", prompt="fix it"))
        self.assertEqual(res.returncode, 2, res.stdout)
        state = self.read_state("coder", "fix it")
        self.assertEqual(state["history"][-1]["failure_class"], "environment_error")

    def test_env_cap_hands_to_human(self):
        self.write_state("coder", "fix it", domain="coding", env_attempts=1)
        with open(os.path.join(self.dir, "verdict.txt"), "w", encoding="utf-8") as f:
            f.write("ECONNREFUSED")
        res = self.verify(self.post_payload(variant="coder@sonnet", prompt="fix it"))
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("人間", json.loads(res.stdout).get("systemMessage", ""))

    def test_total_attempts_cap_hands_to_human(self):
        self.write_state("code-reviewer", "review the diff", total_attempts=3)
        res = self.verify(self.post_payload(text="short"))
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("人間", json.loads(res.stdout).get("systemMessage", ""))

    def test_verifier_error_fails_open(self):
        policy = test_policy()
        policy["domains"]["coding"]["verify"]["argv"] = ["/nonexistent-verifier"]
        self.write_policy(policy)
        res = self.verify(self.post_payload(variant="coder@sonnet", prompt="fix it"))
        self.assertEqual(res.returncode, 0, res.stderr)
        state = self.read_state("coder", "fix it")
        self.assertIn(state, (None, state))  # no rung bump recorded
        if state is not None:
            self.assertEqual(state.get("rung", 0), 0)

    def test_observe_mode_never_escalates(self):
        policy = test_policy()
        policy["mode"] = "observe"
        self.write_policy(policy)
        res = self.verify(self.post_payload(text="short"))
        self.assertEqual(res.returncode, 0, res.stderr)

    def test_same_rung_retry_before_escalating_when_configured(self):
        policy = test_policy()
        policy["escalation"]["max_attempts_per_rung"] = 2
        policy["escalation"]["verification_failures_to_escalate"] = 2
        self.write_policy(policy)

        res1 = self.verify(self.post_payload(text="short"))
        self.assertEqual(res1.returncode, 2, res1.stdout)
        state = self.read_state("code-reviewer", "review the diff")
        self.assertEqual(state["rung"], 0, "first failure should retry the same rung")
        self.assertEqual(state["rung_attempts"], 1)

        res2 = self.verify(self.post_payload(text="short"))
        self.assertEqual(res2.returncode, 2, res2.stdout)
        state = self.read_state("code-reviewer", "review the diff")
        self.assertEqual(state["rung"], 1, "second failure should escalate")

    def test_rung_attempts_reset_after_escalation(self):
        policy = test_policy()
        policy["escalation"]["max_attempts_per_rung"] = 2
        policy["escalation"]["verification_failures_to_escalate"] = 2
        self.write_policy(policy)
        self.verify(self.post_payload(text="short"))  # rung stays 0, attempts=1
        self.verify(self.post_payload(text="short"))  # escalates to rung 1
        res3 = self.verify(
            self.post_payload(variant="code-reviewer@opus", text="short")
        )
        self.assertEqual(res3.returncode, 2, res3.stdout)
        state = self.read_state("code-reviewer", "review the diff")
        self.assertEqual(state["rung"], 1)
        self.assertEqual(
            state["rung_attempts"], 1, "counter must reset when the rung changed"
        )


class RouterStateIsolationTest(RouterProjectTest):
    """Regression coverage for the cross-task state-hijack bug found in
    review: the fallback matcher used to key only on `base` + recency, so
    ANY dispatch to the same base agent within the window would inherit and
    then delete an unrelated escalating task's state (violating design §8's
    "one task's failure must not affect another task's rung")."""

    def test_unrelated_dispatch_does_not_hijack_or_delete_others_state(self):
        # Task A already escalated to rung 1 and Hook 1 already consumed the
        # redispatch token when it last dispatched A (awaiting_redispatch is
        # cleared the moment a state is used) — A is simply "in flight".
        self.write_state(
            "code-reviewer", "review payments.py", rung=1, awaiting_redispatch=False
        )

        # Task B: an unrelated, first-ever dispatch to the same base agent.
        res = self.dispatch(self.pre_payload("code-reviewer", "review auth.py"))
        upd = self.updated_input(res)
        self.assertEqual(
            upd["subagent_type"],
            "code-reviewer@sonnet",
            "B must start at rung 0, not inherit A's rung",
        )

        state_a = self.read_state("code-reviewer", "review payments.py")
        self.assertIsNotNone(
            state_a, "unrelated dispatch B must not delete A's escalation state"
        )
        self.assertEqual(state_a["rung"], 1)

    def test_reworded_redispatch_still_matches_via_fallback_when_awaiting(self):
        # The intended use case the fallback exists for (design §8): Hook 2
        # just told the main agent to redispatch, and it reworded the prompt.
        self.write_state(
            "code-reviewer", "review the diff", rung=1, awaiting_redispatch=True
        )
        res = self.dispatch(
            self.pre_payload("code-reviewer", "review the diff, please")
        )
        upd = self.updated_input(res)
        self.assertEqual(upd["subagent_type"], "code-reviewer@opus")
        self.assertIsNone(
            self.read_state("code-reviewer", "review the diff"),
            "matched fallback record should be re-anchored to the new fingerprint",
        )


class CostLoggerTest(RouterProjectTest):
    def test_logs_one_jsonl_record(self):
        self.dispatch(self.pre_payload("code-reviewer", "review the diff"))
        res = run_hook("router_cost_logger.py", self.post_payload(), self.dir)
        self.assertEqual(res.returncode, 0, res.stderr)
        path = os.path.join(self.logs, "router-cost.jsonl")
        with open(path, encoding="utf-8") as f:
            rec = json.loads(f.readlines()[-1])
        self.assertEqual(rec["variant"], "code-reviewer@sonnet")
        self.assertEqual(rec["resolved_model"], "claude-sonnet-5")
        self.assertEqual(rec["domain"], "review")
        self.assertEqual(rec["usage"]["output_tokens"], 2)
        self.assertEqual(rec["requested_model"], "claude-sonnet-5")

    def test_logs_verification_pass_after_success(self):
        # Regression: Hook 2 used to delete state on success with no trace,
        # so this field was always null even for successful dispatches.
        text = "a meaningful review " * 5
        self.verify(self.post_payload(text=text))
        res = run_hook("router_cost_logger.py", self.post_payload(text=text), self.dir)
        self.assertEqual(res.returncode, 0, res.stderr)
        with open(os.path.join(self.logs, "router-cost.jsonl"), encoding="utf-8") as f:
            rec = json.loads(f.readlines()[-1])
        self.assertEqual(rec["verification"], "pass")

    def test_logs_verification_and_failure_class_after_capability_failure(self):
        # Regression: failure_class was never emitted by Hook 3 at all.
        self.verify(self.post_payload(text="short"))
        res = run_hook(
            "router_cost_logger.py", self.post_payload(text="short"), self.dir
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        with open(os.path.join(self.logs, "router-cost.jsonl"), encoding="utf-8") as f:
            rec = json.loads(f.readlines()[-1])
        self.assertEqual(rec["verification"], "fail")
        self.assertEqual(rec["failure_class"], "capability_failure")

    def test_verdict_is_consumed_once(self):
        self.verify(self.post_payload(text="short"))
        run_hook("router_cost_logger.py", self.post_payload(text="short"), self.dir)
        res2 = run_hook(
            "router_cost_logger.py", self.post_payload(text="short"), self.dir
        )
        self.assertEqual(res2.returncode, 0, res2.stderr)
        with open(os.path.join(self.logs, "router-cost.jsonl"), encoding="utf-8") as f:
            rec = json.loads(f.readlines()[-1])
        self.assertIsNone(rec["verification"])

    def test_rung_derived_from_variant_not_stale_or_missing_state(self):
        # No prior dispatch/verify call at all: rung must come from resolving
        # the variant against the policy ladder, not from a (possibly absent
        # or already-reset) state file.
        res = run_hook(
            "router_cost_logger.py",
            self.post_payload(variant="code-reviewer@opus", text="x" * 100),
            self.dir,
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        with open(os.path.join(self.logs, "router-cost.jsonl"), encoding="utf-8") as f:
            rec = json.loads(f.readlines()[-1])
        self.assertEqual(rec["rung"], 1)
        self.assertEqual(rec["escalated_from"], "code-reviewer")


class RouterPathSafetyTest(unittest.TestCase):
    """Names that trace back to Task tool_input (subagent_type) must not
    escape .claude/agents/ when turned into a filesystem path."""

    def test_agent_exists_rejects_path_traversal(self):
        self.assertFalse(_router.agent_exists("../../etc/passwd"))
        self.assertFalse(_router.agent_exists("sub/dir"))
        self.assertFalse(_router.agent_exists(".."))

    def test_read_agent_frontmatter_rejects_path_traversal(self):
        self.assertEqual(_router.read_agent_frontmatter("../../etc/passwd"), {})


class GenVariantsPathSafetyTest(RouterProjectTest):
    GEN = os.path.join(ROOT, "scripts", "gen_agent_variants.py")

    def gen(self, *args) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, self.GEN, "--project-dir", self.dir, *args],
            capture_output=True,
            text=True,
            timeout=30,
        )

    def test_rejects_path_traversal_variant_name(self):
        policy = test_policy()
        policy["domains"]["review"]["match"]["subagent_types"] = ["../evil"]
        self.write_policy(policy)
        res = self.gen()
        self.assertEqual(res.returncode, 2)
        self.assertIn("unsafe name", res.stderr)
        self.assertFalse(
            os.path.exists(os.path.join(self.dir, ".claude", "evil@sonnet.md"))
        )


class GenVariantsTest(RouterProjectTest):
    GEN = os.path.join(ROOT, "scripts", "gen_agent_variants.py")

    def setUp(self):
        super().setUp()
        # Start from bases only: the generator must create the variants.
        for name in VARIANT_AGENTS:
            os.remove(os.path.join(self.agents, f"{name}.md"))

    def gen(self, *args) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, self.GEN, "--project-dir", self.dir, *args],
            capture_output=True,
            text=True,
            timeout=30,
        )

    def test_generates_all_ladder_variants(self):
        res = self.gen()
        self.assertEqual(res.returncode, 0, res.stderr)
        for name in VARIANT_AGENTS:
            path = os.path.join(self.agents, f"{name}.md")
            self.assertTrue(os.path.exists(path), name)
        with open(
            os.path.join(self.agents, "code-reviewer@opus.md"), encoding="utf-8"
        ) as f:
            text = f.read()
        self.assertIn("name: code-reviewer@opus", text)
        self.assertIn("model: claude-opus-4-8", text)
        self.assertIn("effort: high", text)
        self.assertIn("GENERATED", text)
        self.assertIn("body", text)

    def test_check_detects_drift_and_passes_when_fresh(self):
        self.gen()
        self.assertEqual(self.gen("--check").returncode, 0)
        path = os.path.join(self.agents, "coder@opus.md")
        with open(path, "a", encoding="utf-8") as f:
            f.write("tampered\n")
        self.assertEqual(self.gen("--check").returncode, 1)


class RepoWiringTest(unittest.TestCase):
    """The committed repo files must be internally consistent."""

    def test_repo_policy_parses_and_variants_exist(self):
        with open(
            os.path.join(ROOT, ".claude", "routing-policy.json"), encoding="utf-8"
        ) as f:
            policy = json.load(f)
        self.assertIn(policy["mode"], ("observe", "dispatch", "full"))
        sep = policy["variant_separator"]
        for domain in policy["domains"].values():
            for base in domain["match"].get("subagent_types", []):
                for step in domain["ladder"]:
                    variant = step.replace("{base}", base)
                    if sep not in variant:
                        continue
                    path = os.path.join(ROOT, ".claude", "agents", f"{variant}.md")
                    self.assertTrue(os.path.exists(path), variant)

    def test_repo_variants_are_fresh(self):
        res = subprocess.run(
            [
                sys.executable,
                os.path.join(ROOT, "scripts", "gen_agent_variants.py"),
                "--project-dir",
                ROOT,
                "--check",
            ],
            capture_output=True,
            text=True,
            timeout=30,
        )
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)

    def test_settings_wire_all_three_hooks(self):
        with open(
            os.path.join(ROOT, ".claude", "settings.json"), encoding="utf-8"
        ) as f:
            settings = json.load(f)

        def commands(event: str) -> list[str]:
            out = []
            for entry in settings["hooks"].get(event, []):
                # The dispatch tool is "Agent" (real name) / "Task" (alias);
                # the matcher must cover both so neither spelling slips by.
                if "Agent" not in (entry.get("matcher") or ""):
                    continue
                self.assertIn("Task", entry["matcher"])
                out += [h["command"] for h in entry["hooks"]]
            return out

        pre = " ".join(commands("PreToolUse"))
        post = " ".join(commands("PostToolUse"))
        self.assertIn("router_dispatch.py", pre)
        self.assertIn("verify_and_escalate.py", post)
        self.assertIn("router_cost_logger.py", post)


if __name__ == "__main__":
    unittest.main()
