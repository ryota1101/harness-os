#!/usr/bin/env python3
"""Hook 1 — PreToolUse(Task): deterministic model/effort routing (design §4).

Classifies the dispatch into a policy domain (static rules only, no LLM),
resolves the current escalation rung from the task's state file, and rewrites
`subagent_type` to the matching agent variant via updatedInput. Escalatable
(multi-rung) dispatches also get `run_in_background: false` injected: Phase 0
showed Task launches async by default, and Hook 2 needs the completed
tool_response to verify (design §10.1 finding #1).

Passes through untouched (never blocks): observe mode, already-variant names,
unmatched subagent_types with a null default_domain, and rewrites whose
variant .md does not exist.
"""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _lib import log, read_stdin_json, run_failopen

import _router


def passthrough(reason: str, **fields) -> None:
    log("router_dispatch", action="passthrough", reason=reason, **fields)
    sys.exit(0)


def main() -> None:
    data = read_stdin_json()
    tool_input = data.get("tool_input") or {}
    requested = tool_input.get("subagent_type") or ""
    if data.get("tool_name") not in _router.TASK_TOOL_NAMES or not requested:
        sys.exit(0)

    policy = _router.load_policy()
    if not policy:
        sys.exit(0)
    if policy.get("mode", "full") == "observe":
        passthrough("observe-mode", requested=requested)

    sep = _router.separator(policy)
    if sep in requested:
        passthrough("already-variant", requested=requested)

    prompt = tool_input.get("prompt") or ""
    description = tool_input.get("description") or ""
    domain_name = _router.classify(policy, requested, prompt, description)
    domains = policy.get("domains") or {}
    if not domain_name or domain_name not in domains:
        passthrough("no-domain", requested=requested)

    ladder = domains[domain_name].get("ladder") or []
    if not ladder:
        passthrough("empty-ladder", requested=requested, domain=domain_name)

    session = data.get("session_id") or "unknown"
    fingerprint = _router.task_fingerprint(requested, prompt, sep)
    state, found_path = _router.load_state(session, fingerprint, base=requested)
    rung = max(0, min(int((state or {}).get("rung", 0)), len(ladder) - 1))
    variant = _router.resolve_variant(ladder[rung], requested)

    if variant != requested and not _router.agent_exists(variant):
        passthrough(
            "variant-missing", requested=requested, variant=variant, domain=domain_name
        )
    if variant == requested and len(ladder) == 1:
        passthrough("identity", requested=requested, domain=domain_name)

    new_input = dict(tool_input)
    new_input["subagent_type"] = variant
    if len(ladder) > 1:
        # Sync execution so Hook 2 receives the completed result to verify.
        new_input["run_in_background"] = False

    state = state or {"env_attempts": 0, "total_attempts": 0, "history": []}
    state.update(
        {
            "domain": domain_name,
            "base": requested,
            "rung": rung,
            "variant": variant,
            # Consume the retry token: this state has now been used for an
            # actual dispatch, so it must not be fallback-matched again by
            # some later, unrelated task (design §8; found in review).
            "awaiting_redispatch": False,
        }
    )
    _router.save_state(session, fingerprint, state)
    if found_path and found_path != _router.state_path(session, fingerprint):
        # Fallback-matched a reworded re-dispatch: re-anchor to this fingerprint.
        try:
            os.remove(found_path)
        except OSError:
            pass
    _router.prune_states()

    reason = f"domain={domain_name} rung={rung} -> {variant}"
    log(
        "router_dispatch",
        action="rewrite",
        requested=requested,
        variant=variant,
        domain=domain_name,
        rung=rung,
        fingerprint=fingerprint,
    )
    print(
        json.dumps(
            {
                "hookSpecificOutput": {
                    "hookEventName": "PreToolUse",
                    "permissionDecision": "allow",
                    "permissionDecisionReason": reason,
                    "updatedInput": new_input,
                }
            },
            ensure_ascii=False,
        )
    )
    sys.exit(0)


if __name__ == "__main__":
    run_failopen(main)
