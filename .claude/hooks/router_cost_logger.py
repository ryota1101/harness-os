#!/usr/bin/env python3
"""Hook 3 — PostToolUse(Task), async: per-dispatch cost telemetry (design §7).

Appends one JSONL record per Task dispatch to .claude/logs/router-cost.jsonl.
`resolved_model` vs `requested_model` catches availableModels drift; the
monthly review loop (false-escalation rate, wasted-Opus rate, $/task per
domain) reads this file. Pure telemetry: never blocks, never exits nonzero.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _lib import append_jsonl, read_stdin_json, run_failopen

import _router


def main() -> None:
    data = read_stdin_json()
    if data.get("tool_name") not in _router.TASK_TOOL_NAMES:
        sys.exit(0)
    tool_input = data.get("tool_input") or {}
    tool_response = data.get("tool_response") or {}
    variant = tool_input.get("subagent_type") or tool_response.get("agentType") or ""
    if not variant:
        sys.exit(0)

    policy = _router.load_policy() or {}
    sep = _router.separator(policy) if policy else "@"
    base = _router.strip_variant(variant, sep)
    prompt = tool_input.get("prompt") or ""
    session = data.get("session_id") or "unknown"
    agent_id = tool_response.get("agentId")

    domain = None
    rung = 0
    if policy:
        domain = _router.classify(
            policy, base, prompt, tool_input.get("description") or ""
        )
        domains = policy.get("domains") or {}
        if domain in domains:
            ladder = domains[domain].get("ladder") or []
            rung = _router.ladder_rung(ladder, base, variant)

    verdict = _router.load_and_clear_verdict(session, agent_id)

    frontmatter = _router.read_agent_frontmatter(variant)
    append_jsonl(
        "router-cost.jsonl",
        session_id=session,
        agent_id=agent_id,
        variant=variant,
        base=base,
        escalated_from=base if rung > 0 else None,
        domain=domain,
        rung=rung,
        requested_model=frontmatter.get("model"),
        resolved_model=tool_response.get("resolvedModel"),
        effort_level=frontmatter.get("effort"),
        status=tool_response.get("status"),
        duration_ms=tool_response.get("totalDurationMs"),
        total_tokens=tool_response.get("totalTokens"),
        usage=tool_response.get("usage"),
        verification=verdict.get("verification"),
        failure_class=verdict.get("failure_class"),
    )
    sys.exit(0)


if __name__ == "__main__":
    run_failopen(main)
