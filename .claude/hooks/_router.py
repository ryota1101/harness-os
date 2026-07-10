"""Shared library for the model/effort router hooks (design v0.3).

Implements the pieces Hooks 1-3 share: policy loading, Unicode-safe
classification (Japanese prompts included), task fingerprinting, and the
per-task escalation state store. Hook mechanics were verified on the real
Claude Code in issue 0003; the observed stdin/response schemas this code
relies on are memoized in docs/specs/model-effort-router/design.md §10.1.

Stdlib only, and every helper degrades to "do not route" on bad input —
routing is an optimization, never a gate.
"""

import hashlib
import json
import os
import re
import time
import unicodedata

from _lib import project_dir

# The subagent-dispatch tool is named "Agent" in v2.1 stdin payloads, while
# settings matchers still accept the legacy "Task" alias (verified, issue 0003).
TASK_TOOL_NAMES = ("Task", "Agent")

STATE_TTL_S = 7 * 24 * 3600
# Design §8: a re-dispatch that reworded the prompt still maps to the same
# task if the same base agent failed within this window.
FALLBACK_WINDOW_S = 300
PROMPT_FP_CHARS = 500


def normalize(text: str) -> str:
    """NFKC + casefold + collapsed whitespace.

    Makes full-width/half-width spellings (ＣＶＥ vs CVE), case variants, and
    whitespace differences irrelevant for keyword matching and fingerprints —
    the Japanese-support requirement of issue 0016.
    """
    folded = unicodedata.normalize("NFKC", text or "").casefold()
    return " ".join(folded.split())


def policy_path(root: str | None = None) -> str:
    return os.path.join(root or project_dir(), ".claude", "routing-policy.json")


def load_policy(root: str | None = None) -> dict | None:
    try:
        with open(policy_path(root), encoding="utf-8") as f:
            policy = json.load(f)
        return policy if isinstance(policy, dict) else None
    except Exception:
        return None


def separator(policy: dict) -> str:
    return policy.get("variant_separator", "@")


def strip_variant(name: str, sep: str = "@") -> str:
    return (name or "").split(sep, 1)[0]


def task_fingerprint(subagent_type: str, prompt: str, sep: str = "@") -> str:
    """Stable id for "the same task": variant suffix stripped (rung changes
    must not change identity, §8) and both parts NFKC-normalized."""
    base = normalize(strip_variant(subagent_type, sep))
    head = normalize(prompt)[:PROMPT_FP_CHARS]
    return hashlib.sha256(f"{base}\x00{head}".encode()).hexdigest()[:16]


def classify(policy: dict, base: str, prompt: str, description: str = "") -> str | None:
    """First matching domain wins, in policy order (put keyword-forced domains
    like security first). Within a domain: subagent_type OR keyword match."""
    haystack = normalize(f"{prompt} {description}")
    for name, domain in (policy.get("domains") or {}).items():
        match = domain.get("match") or {}
        if base in (match.get("subagent_types") or []):
            return name
        for keyword in match.get("keywords") or []:
            if normalize(keyword) and normalize(keyword) in haystack:
                return name
    return policy.get("default_domain")


def resolve_variant(step: str, base: str) -> str:
    return step.replace("{base}", base)


def ladder_rung(ladder: list, base: str, variant: str) -> int:
    """Index of `variant` within the resolved ladder, or 0 if not found.
    Derived straight from policy rather than the (possibly already-cleared
    on success) state file, so Hook 3 reports the rung this dispatch
    actually ran at even after Hook 2 has reset state — found in review."""
    for i, step in enumerate(ladder or []):
        if resolve_variant(step, base) == variant:
            return i
    return 0


def classify_env_error(policy: dict, text: str) -> bool:
    """Design §6: regex triage. Checked against the raw and the normalized
    text so Japanese width variants still hit. Unknown failures lean
    capability_failure (the safer wrong answer), so this returns False on
    any pattern trouble."""
    raw = text or ""
    norm = normalize(raw)
    for pattern in policy.get("env_error_patterns") or []:
        try:
            if re.search(pattern, raw, re.IGNORECASE) or re.search(
                pattern, norm, re.IGNORECASE
            ):
                return True
        except re.error:
            continue
    return False


# --- state store (design §8) -------------------------------------------------


def state_dir(session_id: str, root: str | None = None) -> str:
    return os.path.join(
        root or project_dir(), ".claude", "router-state", session_id or "unknown"
    )


def state_path(session_id: str, fingerprint: str, root: str | None = None) -> str:
    return os.path.join(state_dir(session_id, root), f"{fingerprint}.json")


def load_state(
    session_id: str,
    fingerprint: str,
    base: str | None = None,
    root: str | None = None,
) -> tuple[dict | None, str | None]:
    """Returns (state, path-it-was-found-at). Falls back to the newest
    recent escalation record for the same base agent when the fingerprint
    misses (main agent reworded the prompt on re-dispatch, §8).

    The fallback only matches states with `awaiting_redispatch: True` — a
    flag Hook 2 sets immediately before instructing a re-dispatch (exit 2)
    and Hook 1 clears the moment any state is actually used for a dispatch.
    Without this, ANY dispatch to the same base agent within the window
    (not just the intended retry) would hijack and delete an unrelated
    task's escalation state — found in review, see design §8.
    """
    path = state_path(session_id, fingerprint, root)
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f), path
    except Exception:
        pass
    if not base:
        return None, None
    best: tuple[float, dict, str] | None = None
    try:
        directory = state_dir(session_id, root)
        for name in os.listdir(directory):
            candidate = os.path.join(directory, name)
            try:
                mtime = os.path.getmtime(candidate)
                if time.time() - mtime > FALLBACK_WINDOW_S:
                    continue
                with open(candidate, encoding="utf-8") as f:
                    state = json.load(f)
            except Exception:
                continue
            if state.get("base") != base or not state.get("awaiting_redispatch"):
                continue
            if best is None or mtime > best[0]:
                best = (mtime, state, candidate)
    except OSError:
        pass
    if best is not None:
        return best[1], best[2]
    return None, None


def save_state(
    session_id: str, fingerprint: str, state: dict, root: str | None = None
) -> None:
    path = state_path(session_id, fingerprint, root)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False)


def clear_state(session_id: str, fingerprint: str, root: str | None = None) -> None:
    try:
        os.remove(state_path(session_id, fingerprint, root))
    except OSError:
        pass


def prune_states(root: str | None = None) -> None:
    """Drop task states older than STATE_TTL_S (design §8 SessionEnd cleanup,
    folded into dispatch so no extra hook is needed). Never raises."""
    base = os.path.join(root or project_dir(), ".claude", "router-state")
    cutoff = time.time() - STATE_TTL_S
    try:
        for session in os.listdir(base):
            directory = os.path.join(base, session)
            for name in os.listdir(directory):
                path = os.path.join(directory, name)
                try:
                    if os.path.getmtime(path) < cutoff:
                        os.remove(path)
                except OSError:
                    pass
            try:
                os.rmdir(directory)  # succeeds only when emptied
            except OSError:
                pass
    except OSError:
        pass


# --- verdicts (Hook 2 -> Hook 3 telemetry handoff) ---------------------------
#
# Escalation `state` is reset/deleted on success (design §8), so by the time
# the async Hook 3 runs it may have nothing to read. Hook 2 drops a small
# one-shot record here (pass or fail, keyed by agent_id) regardless of what
# happens to `state`; Hook 3 reads-and-deletes it. Sits in the same flat
# session directory as state files so the existing prune_states() TTL sweep
# covers stragglers if Hook 3 never runs.


def verdict_path(session_id: str, agent_id: str, root: str | None = None) -> str:
    return os.path.join(state_dir(session_id, root), f"verdict-{agent_id}.json")


def save_verdict(
    session_id: str,
    agent_id: str | None,
    verification: str,
    failure_class: str | None,
    root: str | None = None,
) -> None:
    if not agent_id:
        return
    path = verdict_path(session_id, agent_id, root)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"verification": verification, "failure_class": failure_class}, f)


def load_and_clear_verdict(
    session_id: str, agent_id: str | None, root: str | None = None
) -> dict:
    if not agent_id:
        return {}
    path = verdict_path(session_id, agent_id, root)
    try:
        with open(path, encoding="utf-8") as f:
            verdict = json.load(f)
    except Exception:
        return {}
    try:
        os.remove(path)
    except OSError:
        pass
    return verdict


# --- agent files --------------------------------------------------------------


def safe_name(name: str) -> bool:
    """True when `name` cannot escape the agents/ directory. subagent_type
    ultimately traces back to Task tool_input (design §9 threat model: a
    prompt-injected main agent could set it), so every name-derived path
    must be validated before use, not just the ones a human is expected to
    author (routing-policy.json variant names included — found in review)."""
    return bool(name) and os.path.basename(name) == name and name not in (".", "..")


def agent_path(name: str, root: str | None = None) -> str:
    return os.path.join(root or project_dir(), ".claude", "agents", f"{name}.md")


def agent_exists(name: str, root: str | None = None) -> bool:
    return safe_name(name) and os.path.isfile(agent_path(name, root))


def read_agent_frontmatter(name: str, root: str | None = None) -> dict:
    """Top-level `key: value` pairs of the agent's frontmatter (single-line
    values only — enough for name/model/effort). Empty dict on any problem."""
    if not safe_name(name):
        return {}
    try:
        with open(agent_path(name, root), encoding="utf-8") as f:
            text = f.read()
    except OSError:
        return {}
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}
    fields: dict[str, str] = {}
    for line in lines[1:]:
        if line.strip() == "---":
            return fields
        key, sep, value = line.partition(":")
        if sep and key.strip() and not key.startswith((" ", "\t")):
            fields[key.strip()] = value.strip()
    return {}
