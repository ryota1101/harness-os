#!/usr/bin/env python3
"""Stop gate: the agent may not end its turn on unverified code edits.

CLAUDE.md rule 4 ("run scripts/checks.py before declaring anything done") was
prose until now; this hook makes it deterministic. On Stop it compares this
session's last code edit (.claude/logs/edits.jsonl, written by post_edit.py)
with the last full checks run (.claude/logs/last-checks.json, written by
scripts/checks.py):

  - no code edits this session               -> allow
  - full checks passed after the last edit   -> allow
  - otherwise                                -> block with a request to run checks

Edits that need no checks are exempt: *.md, docs/ (issues, status, specs),
.claude/logs|handoff, and anything outside the repo (e.g. scratchpad files).
Partial runs (--only GROUP) are not evidence; the gate wants the full command.

Loop guard: when stop_hook_active is true the gate always allows — it nudges at
most once per stop and can never ping-pong the agent. Fails open like every hook.
"""

import datetime
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _lib import log, project_dir, read_stdin_json, run_failopen

EXEMPT = [
    re.compile(r"\.md$"),
    re.compile(r"^docs/"),
    re.compile(r"^\.claude/(logs|handoff)/"),
    re.compile(r"(^|/)\.gitignore$"),
]


def is_exempt(rel_path: str) -> bool:
    if not rel_path or rel_path.startswith("..") or os.path.isabs(rel_path):
        return True  # outside the repo (scratchpad etc.) — not ours to gate
    return any(p.search(rel_path) for p in EXEMPT)


def parse_ts(value) -> "datetime.datetime | None":
    """Parse an evidence timestamp; naive values (legacy records) count as
    local time. Ordering by parsed datetime instead of raw string keeps old
    naive-local and new aware-UTC records comparable."""
    try:
        dt = datetime.datetime.fromisoformat(str(value))
    except (TypeError, ValueError):
        return None
    if dt.tzinfo is None:
        dt = dt.astimezone()
    return dt


def last_code_edit(session_id: str) -> dict | None:
    logs = os.path.join(project_dir(), ".claude", "logs")
    last = None
    # The rotated generation is included so an edit logged just before rotation
    # still demands evidence. Rotation (see _lib.append_jsonl) caps both files,
    # so this scan is bounded regardless of project age.
    for name in ("edits.jsonl.1", "edits.jsonl"):
        try:
            with open(os.path.join(logs, name), encoding="utf-8") as f:
                for line in f:
                    try:
                        rec = json.loads(line)
                    except ValueError:
                        continue
                    if rec.get("session") != session_id or is_exempt(
                        rec.get("file", "")
                    ):
                        continue
                    rec_dt = parse_ts(rec.get("ts"))
                    if rec_dt is None:
                        continue
                    if last is None or rec_dt > parse_ts(last.get("ts")):
                        last = rec
        except OSError:
            continue
    return last


def checks_state() -> dict | None:
    # Deliberately global, not session-scoped: checks.py verifies the WORKING
    # TREE, which contains every session's edits — a passing full run after this
    # session's last edit is valid evidence no matter which session ran it. The
    # session filter above only decides whether this session owes evidence at
    # all. (Rationale recorded in issue 0005.)
    path = os.path.join(project_dir(), ".claude", "logs", "last-checks.json")
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def main() -> None:
    payload = read_stdin_json()
    if payload.get("stop_hook_active"):
        sys.exit(0)

    edit = last_code_edit(payload.get("session_id", ""))
    if edit is None:
        sys.exit(0)

    state = checks_state()
    checks_dt = parse_ts((state or {}).get("ts"))
    edit_dt = parse_ts(edit.get("ts"))
    if (
        state
        and state.get("ok")
        and not state.get("only")
        and checks_dt is not None
        and edit_dt is not None
        and checks_dt >= edit_dt
    ):
        sys.exit(0)

    log(
        "stop_gate_block",
        last_edit=edit.get("file"),
        edit_ts=edit.get("ts"),
        checks_ts=(state or {}).get("ts"),
        checks_ok=(state or {}).get("ok"),
        checks_only=(state or {}).get("only"),
    )
    print(
        json.dumps(
            {
                "decision": "block",
                "reason": (
                    "Harness stop gate (CLAUDE.md rule 4): code was edited this session "
                    f"(last: {edit.get('file')}) but a full `python3 scripts/checks.py` "
                    "run has not passed since that edit. Run it, fix any failures, and "
                    "show the output. If the work is genuinely unfinished, say so and "
                    "write a handoff (/handoff write) instead of stopping silently."
                ),
            }
        )
    )
    sys.exit(0)


if __name__ == "__main__":
    run_failopen(main)
