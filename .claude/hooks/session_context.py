#!/usr/bin/env python3
"""SessionStart(startup|resume|clear): orient the agent in one injection.

Implements the fresh-session read order so the agent never starts blind:
current status, issue queue, git state, and freshness warnings — pointers and
summaries only (the agent reads full files on demand). Output is capped well
under the 10k-char additionalContext limit to respect the context budget.
"""

import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _lib import log, project_dir, read_stdin_json, run_failopen

MAX_CHARS = 7000


def run(argv, cwd):
    try:
        out = subprocess.run(argv, cwd=cwd, capture_output=True, text=True, timeout=10)
        return out.stdout.strip() if out.returncode == 0 else ""
    except Exception:
        return ""


def head_of_file(path, max_lines=40):
    try:
        with open(path, encoding="utf-8") as f:
            lines = f.read().splitlines()[:max_lines]
        return "\n".join(lines)
    except OSError:
        return ""


def hook_health_warning(root):
    """Surface recent hook_internal_error records at session start.

    Every hook fails open by design, so a crashing guard silently stops
    guarding — one JSONL line is the only trace. Counting those lines here
    turns a silent failure into something the next session must look at.
    """
    findings = []
    for name in ("hooks.jsonl", "hooks.jsonl.1"):
        path = os.path.join(root, ".claude", "logs", name)
        try:
            with open(path, encoding="utf-8") as f:
                lines = f.readlines()[-400:]
        except OSError:
            continue
        for line in lines:
            if '"hook_internal_error"' in line:
                findings.append(line.strip())
    if not findings:
        return ""
    latest = findings[-1][:300]
    return (
        f"WARNING: {len(findings)} hook_internal_error record(s) in recent hook "
        "logs — a fail-open hook may have stopped guarding. Inspect "
        f".claude/logs/hooks.jsonl before trusting the gates. Latest: {latest}"
    )


def codemap_freshness(root):
    codemap = os.path.join(root, "docs", "codemap.json")
    if not os.path.isfile(codemap):
        return "docs/codemap.json: not generated yet (run /codemap once source code exists)."
    # Delegate to the same check CI runs (content digest, not mtime) so this
    # hook can never disagree with the gate.
    script = os.path.join(root, "scripts", "codemap.py")
    if not os.path.isfile(script):
        return ""
    try:
        res = subprocess.run(
            [sys.executable, script, "--check"],
            cwd=root,
            capture_output=True,
            text=True,
            timeout=10,
        )
        if res.returncode != 0:
            return (
                "docs/codemap.json: STALE (source files changed since last "
                "generation — run /codemap)."
            )
    except Exception:
        pass
    return ""


def main() -> None:
    payload = read_stdin_json()
    root = project_dir()
    sections = []

    health = hook_health_warning(root)
    if health:
        sections.append("## Hook health\n" + health)

    status = head_of_file(os.path.join(root, "docs", "STATUS.md"))
    if status:
        sections.append("## Project status (docs/STATUS.md)\n" + status)

    issue_script = os.path.join(root, "scripts", "issue.py")
    if os.path.isfile(issue_script):
        brief = run([sys.executable, issue_script, "brief"], root)
        if brief:
            sections.append(
                "## Issue queue (docs/issues/ — manage via scripts/issue.py)\n" + brief
            )

    git_bits = []
    branch = run(["git", "branch", "--show-current"], root)
    if branch:
        git_bits.append(f"branch: {branch}")
    dirty = run(["git", "status", "--short"], root)
    if dirty:
        git_bits.append("uncommitted:\n" + "\n".join(dirty.splitlines()[:10]))
    recent = run(["git", "log", "--oneline", "-5"], root)
    if recent:
        git_bits.append("recent commits:\n" + recent)
    if git_bits:
        sections.append("## Git\n" + "\n".join(git_bits))

    fresh = codemap_freshness(root)
    if fresh:
        sections.append("## Freshness\n" + fresh)

    sections.append(
        "## Fresh-task read order\n"
        "1. docs/STATUS.md (current focus)  2. `python3 scripts/issue.py ready` (unblocked work)\n"
        "3. the issue's linked spec in docs/specs/  4. docs/ARCHITECTURE.md + docs/codemap.json (orientation)\n"
        "Decision history lives in docs/adr/. Workflow rules live in CLAUDE.md."
    )

    context = (
        "=== Harness session context (.claude/hooks/session_context.py) ===\n\n"
        + "\n\n".join(sections)
    )
    context = context[:MAX_CHARS]
    log(
        "session_context_injected", source=payload.get("source", ""), chars=len(context)
    )
    print(
        json.dumps(
            {
                "hookSpecificOutput": {
                    "hookEventName": "SessionStart",
                    "additionalContext": context,
                }
            }
        )
    )
    sys.exit(0)


if __name__ == "__main__":
    run_failopen(main)
