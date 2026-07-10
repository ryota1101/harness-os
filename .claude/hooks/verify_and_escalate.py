#!/usr/bin/env python3
"""Hook 2 — PostToolUse(Task): verify the subagent's work, then escalate
deterministically (design §5) with failure triage (design §6).

Only fires meaningfully on synchronous, completed Task responses (Hook 1
forces sync for escalatable domains). Flow:

  verify (domain-specific) ── pass ──> reset task state, exit 0
        │ fail
        ├─ verifier_error       -> fail open (log only), exit 0
        ├─ total-attempts cap   -> hand to human (systemMessage), exit 0
        ├─ environment_error    -> keep rung; retry via exit 2, or human at cap
        └─ capability_failure   -> rung++ and exit 2, or human at ladder end

exit 2 feeds stderr back to the main agent; the message tells it to
re-dispatch the identical prompt so the next Hook 1 pass picks the higher
rung (verified end-to-end in issue 0003).
"""

import datetime
import json
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _lib import log, project_dir, read_stdin_json, run_failopen

import _router

REDISPATCH_CAPABILITY = (
    "検証失敗: {reason}。同一タスクを同一の prompt で再ディスパッチせよ。"
    "prompt は一字一句変えるな(補足があれば description に書くこと)。"
    "次回はルーターが自動的に上位構成を選択する。"
)
REDISPATCH_ENV = (
    "環境エラー ({reason})。モデル能力の問題ではないためエスカレーションはしない。"
    "環境を修復してから、同一タスクを同一の prompt で再ディスパッチせよ。"
    "prompt は一字一句変えるな。"
)
HUMAN_LADDER_END = (
    "Router: 最上位構成 ({variant}) でも検証に失敗しました ({reason})。"
    "自動エスカレーションを停止します。人間のレビューが必要です。"
)
HUMAN_ENV_CAP = (
    "Router: 環境エラーが解消しません ({reason})。再試行を停止します。"
    "人間の介入が必要です。"
)
HUMAN_TOTAL_CAP = (
    "Router: このタスクの試行回数が上限 ({cap} 回) に達しました。人間の介入が必要です。"
)


def content_text(tool_response: dict) -> str:
    blocks = tool_response.get("content") or []
    if isinstance(blocks, str):
        return blocks
    return "\n".join(
        b.get("text", "") for b in blocks if isinstance(b, dict) and "text" in b
    )


def run_verifier(verify: dict, content: str) -> tuple[str, str]:
    """Returns (status, detail) with status in {"pass", "fail", "error"}."""
    kind = (verify or {}).get("type", "none")
    if kind == "none":
        return "pass", ""
    if kind == "content_min_chars":
        min_chars = int(verify.get("min_chars", 1))
        if len(content.strip()) >= min_chars:
            return "pass", ""
        return "fail", f"出力が短すぎる ({len(content.strip())} < {min_chars} 文字)"
    if kind == "content_regex":
        for pattern in verify.get("required") or []:
            if not re.search(pattern, content, re.IGNORECASE | re.DOTALL):
                return "fail", f"必須パターン不在: {pattern}"
        for pattern in verify.get("forbidden") or []:
            if re.search(pattern, content, re.IGNORECASE | re.DOTALL):
                return "fail", f"禁止パターン検出: {pattern}"
        return "pass", ""
    if kind == "command":
        argv = verify.get("argv") or []
        if not argv:
            return "error", "verify.argv is empty"
        try:
            proc = subprocess.run(
                argv,
                cwd=project_dir(),
                capture_output=True,
                text=True,
                timeout=float(verify.get("timeout_s", 100)),
            )
        except (subprocess.TimeoutExpired, OSError) as exc:
            return "error", repr(exc)
        if proc.returncode == 0:
            return "pass", ""
        return "fail", (proc.stdout + "\n" + proc.stderr).strip()[-2000:]
    return "error", f"unknown verify type: {kind}"


def hand_to_human(message: str, **fields) -> None:
    log("router_escalate", action="human-gate", message=message, **fields)
    print(json.dumps({"systemMessage": message}, ensure_ascii=False))
    sys.exit(0)


def redispatch(message: str, **fields) -> None:
    log("router_escalate", action="redispatch", **fields)
    print(message, file=sys.stderr)
    sys.exit(2)


def main() -> None:
    data = read_stdin_json()
    if data.get("tool_name") not in _router.TASK_TOOL_NAMES:
        sys.exit(0)
    tool_response = data.get("tool_response") or {}
    if tool_response.get("status") != "completed":
        sys.exit(0)  # async launch or foreign response shape: nothing to verify

    policy = _router.load_policy()
    if not policy or policy.get("mode", "full") != "full":
        sys.exit(0)  # escalation only in full mode (rollout phases 1-2)

    tool_input = data.get("tool_input") or {}
    sep = _router.separator(policy)
    variant = tool_input.get("subagent_type") or tool_response.get("agentType") or ""
    base = _router.strip_variant(variant, sep)
    prompt = tool_input.get("prompt") or ""
    session = data.get("session_id") or "unknown"
    fingerprint = _router.task_fingerprint(base, prompt, sep)

    state, _ = _router.load_state(session, fingerprint, base=base)
    domain_name = (state or {}).get("domain") or _router.classify(
        policy, base, prompt, tool_input.get("description") or ""
    )
    domains = policy.get("domains") or {}
    if not domain_name or domain_name not in domains:
        sys.exit(0)  # not a router-governed dispatch
    domain = domains[domain_name]

    status, reason = run_verifier(domain.get("verify"), content_text(tool_response))
    common = {"domain": domain_name, "variant": variant, "fingerprint": fingerprint}

    agent_id = tool_response.get("agentId")

    if status == "pass":
        _router.clear_state(session, fingerprint)
        _router.save_verdict(session, agent_id, "pass", None)
        log("router_escalate", action="pass", **common)
        sys.exit(0)
    if status == "error":
        # Verifier's own failure must not burn attempts or rungs (fail open).
        log("router_escalate", action="verifier-error", detail=reason, **common)
        sys.exit(0)

    escalation = policy.get("escalation") or {}
    max_env = int(escalation.get("max_env_attempts", 2))
    max_total = int(escalation.get("max_total_attempts", 4))
    # §3.2 declares these as tunable caps on same-rung retries; previously
    # unread (rung always advanced on the first failure) — found in review.
    max_rung_attempts = max(1, int(escalation.get("max_attempts_per_rung", 1)))
    failures_to_escalate = max(
        1, int(escalation.get("verification_failures_to_escalate", 1))
    )
    ladder = domain.get("ladder") or []

    state = state or {
        "domain": domain_name,
        "base": base,
        "rung": 0,
        "env_attempts": 0,
        "total_attempts": 0,
        "history": [],
    }
    is_env = _router.classify_env_error(policy, reason)
    failure_class = "environment_error" if is_env else "capability_failure"
    state["total_attempts"] = int(state.get("total_attempts", 0)) + 1
    if is_env:
        state["env_attempts"] = int(state.get("env_attempts", 0)) + 1
    state.setdefault("history", []).append(
        {
            "ts": datetime.datetime.now(datetime.timezone.utc).isoformat(
                timespec="seconds"
            ),
            "agent_id": agent_id,
            "variant": variant,
            "model": tool_response.get("resolvedModel"),
            "verification": "fail",
            "failure_class": failure_class,
            "reason": reason[:500],
        }
    )
    common["failure_class"] = failure_class
    _router.save_verdict(session, agent_id, "fail", failure_class)

    if state["total_attempts"] >= max_total:
        state["awaiting_redispatch"] = False
        _router.save_state(session, fingerprint, state)
        hand_to_human(HUMAN_TOTAL_CAP.format(cap=max_total), **common)
    if is_env:
        if state["env_attempts"] >= max_env:
            state["awaiting_redispatch"] = False
            _router.save_state(session, fingerprint, state)
            hand_to_human(HUMAN_ENV_CAP.format(reason=reason[:200]), **common)
        state["awaiting_redispatch"] = True
        _router.save_state(session, fingerprint, state)
        redispatch(REDISPATCH_ENV.format(reason=reason[:200]), **common)

    rung = int(state.get("rung", 0))
    if state.get("rung_at_attempt") != rung:
        state["rung_attempts"] = 0
    state["rung_attempts"] = int(state.get("rung_attempts", 0)) + 1
    state["rung_at_attempt"] = rung
    should_escalate = (
        state["rung_attempts"] >= failures_to_escalate
        or state["rung_attempts"] >= max_rung_attempts
    )

    if not should_escalate:
        state["awaiting_redispatch"] = True
        _router.save_state(session, fingerprint, state)
        redispatch(
            REDISPATCH_CAPABILITY.format(reason=reason[:200]), rung=rung, **common
        )
    if rung + 1 <= len(ladder) - 1:
        state["rung"] = rung + 1
        state["rung_attempts"] = 0
        state["rung_at_attempt"] = rung + 1
        state["awaiting_redispatch"] = True
        _router.save_state(session, fingerprint, state)
        redispatch(
            REDISPATCH_CAPABILITY.format(reason=reason[:200]), rung=rung + 1, **common
        )
    state["awaiting_redispatch"] = False
    _router.save_state(session, fingerprint, state)
    hand_to_human(
        HUMAN_LADDER_END.format(variant=variant, reason=reason[:200]), **common
    )


if __name__ == "__main__":
    run_failopen(main)
