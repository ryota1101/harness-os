#!/usr/bin/env python3
"""PostToolUse(Edit|Write|...|Bash): edit evidence trail + auto-format.

Edit/Write/NotebookEdit: log the edited file to .claude/logs/edits.jsonl (the
Stop gate's evidence trail), then auto-format it per .claude/toolchain.json
"format" entries (the single source of truth shared with scripts/checks.py and
CI). Never blocks: formatting failures are logged to .claude/logs/hooks.jsonl
and silently ignored — "never send an LLM to do a linter's job", but also never
let a broken formatter stall the agent.

Bash: extract file-write targets (same extraction pre_tool_guard.py uses for
its deny rules) and log them to edits.jsonl too — otherwise `cat > app.py`
would leave the session looking edit-free and the Stop gate would never fire.
"""

import fnmatch
import json
import os
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _lib import append_jsonl, log, project_dir, read_stdin_json, run_failopen
from pre_tool_guard import bash_write_targets, strip_inert_text


def load_toolchain() -> dict:
    path = os.path.join(project_dir(), ".claude", "toolchain.json")
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception as exc:
        log("post_edit_toolchain_unreadable", error=repr(exc))
        return {}


def glob_matches(globs: str, rel_path: str) -> bool:
    base = os.path.basename(rel_path)
    for g in globs.split("|"):
        g = g.strip()
        if g and (fnmatch.fnmatch(rel_path, g) or fnmatch.fnmatch(base, g)):
            return True
    return False


def log_bash_writes(payload: dict) -> None:
    """Append Bash-written files to the Stop gate's evidence trail."""
    command = (payload.get("tool_input") or {}).get("command", "") or ""
    cwd = payload.get("cwd") or project_dir()
    root = project_dir()
    for target in bash_write_targets(strip_inert_text(command)):
        if not target or any(ch in target for ch in "$`*?"):
            continue  # unexpanded variable or glob — no concrete file to attribute
        abs_path = os.path.normpath(os.path.join(cwd, os.path.expanduser(target)))
        rel = os.path.relpath(abs_path, root).replace("\\", "/")
        append_jsonl(
            "edits.jsonl", session=payload.get("session_id", ""), file=rel, via="bash"
        )


def main() -> None:
    payload = read_stdin_json()
    if payload.get("tool_name") == "Bash":
        log_bash_writes(payload)
        sys.exit(0)

    tool_input = payload.get("tool_input", {}) or {}
    path = tool_input.get("file_path") or tool_input.get("notebook_path") or ""
    if not path or not os.path.isfile(path):
        sys.exit(0)

    root = project_dir()
    rel = os.path.relpath(path, root).replace("\\", "/")

    # Evidence trail for the Stop gate (stop_gate.py): which files this session
    # edited, so "checks ran after the last code edit" is decidable.
    append_jsonl("edits.jsonl", session=payload.get("session_id", ""), file=rel)

    for entry in load_toolchain().get("format", []):
        if not entry.get("enabled"):
            continue
        if not glob_matches(entry.get("glob", ""), rel):
            continue
        argv = [a.replace("{file}", path) for a in entry.get("command", [])]
        if not argv or shutil.which(argv[0]) is None:
            log("post_edit_formatter_missing", formatter=argv[:1], file=rel)
            continue
        try:
            result = subprocess.run(
                argv,
                cwd=root,
                capture_output=True,
                text=True,
                timeout=60,
            )
            log(
                "post_edit_format",
                file=rel,
                formatter=argv[0],
                returncode=result.returncode,
                stderr=result.stderr[-500:] if result.returncode else "",
            )
        except subprocess.TimeoutExpired:
            log("post_edit_format_timeout", file=rel, formatter=argv[0])
        break  # first matching enabled formatter wins
    sys.exit(0)


if __name__ == "__main__":
    run_failopen(main)
