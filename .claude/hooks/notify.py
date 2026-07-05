#!/usr/bin/env python3
"""Notification(permission_prompt|idle_prompt): desktop notification.

Cross-platform best effort: osascript on macOS, notify-send on Linux, silent
no-op elsewhere. Side effect only — output is ignored for this event.
"""

import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _lib import read_stdin_json, run_failopen


def applescript_quote(text: str) -> str:
    """Escape for an AppleScript double-quoted string literal."""
    return text.replace("\\", "\\\\").replace('"', '\\"')


def main() -> None:
    payload = read_stdin_json()
    message = (payload.get("message") or "Claude Code needs your attention")[:200]
    title = payload.get("title") or "Claude Code"
    try:
        if sys.platform == "darwin":
            script = (
                f'display notification "{applescript_quote(message)}" '
                f'with title "{applescript_quote(title)}"'
            )
            subprocess.run(["osascript", "-e", script], capture_output=True, timeout=5)
        elif sys.platform.startswith("linux") and os.path.exists(
            "/usr/bin/notify-send"
        ):
            subprocess.run(
                ["notify-send", title, message], capture_output=True, timeout=5
            )
    except Exception:
        pass
    sys.exit(0)


if __name__ == "__main__":
    run_failopen(main)
