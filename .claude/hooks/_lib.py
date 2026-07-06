"""Shared helpers for harness hooks.

Design rules for every hook in this directory:
- Fail open: an unexpected exception must never block the agent. Wrap main() and
  exit 0 on internal errors (after logging them).
- Log every decision to .claude/logs/hooks.jsonl so gates are observable and
  tunable with evidence (see README "Measuring the harness").
- Stdlib only. No jq, no third-party packages.
"""

import datetime
import json
import os
import sys


def project_dir() -> str:
    return os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()


def log_cap_bytes() -> int:
    """Rotation threshold for JSONL logs; env override exists for tests/tuning."""
    try:
        return max(1, int(os.environ.get("CLAUDE_LOG_MAX_BYTES", "")))
    except ValueError:
        return 5_000_000


def append_jsonl(filename: str, **fields) -> None:
    """Append a timestamped record to .claude/logs/<filename>. Never raises.

    Logs rotate at log_cap_bytes() to <filename>.1 (one generation kept), so no
    log grows without bound and consumers like stop_gate scan bounded files.
    """
    try:
        d = os.path.join(project_dir(), ".claude", "logs")
        os.makedirs(d, exist_ok=True)
        path = os.path.join(d, filename)
        try:
            if os.path.getsize(path) >= log_cap_bytes():
                os.replace(path, path + ".1")
        except OSError:
            pass  # no file yet, or rotation lost a race — appending still works
        rec = {
            # UTC + microseconds: the stop gate orders edits vs. checks runs by
            # parsed timestamp; naive local time reversed order across DST/tz
            # changes, second precision made same-second events ambiguous.
            "ts": datetime.datetime.now(datetime.timezone.utc).isoformat(
                timespec="microseconds"
            ),
            **fields,
        }
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    except Exception:
        pass


def log(event: str, **fields) -> None:
    """Append a JSONL record to .claude/logs/hooks.jsonl. Never raises."""
    append_jsonl("hooks.jsonl", event=event, **fields)


def read_stdin_json() -> dict:
    try:
        return json.load(sys.stdin)
    except Exception:
        return {}


def run_failopen(main) -> None:
    """Run a hook main(); on internal error, log and exit 0 (never block)."""
    try:
        main()
    except SystemExit:
        raise
    except Exception as exc:  # noqa: BLE001 - deliberate catch-all, fail open
        log("hook_internal_error", error=repr(exc), script=sys.argv[0])
        sys.exit(0)
