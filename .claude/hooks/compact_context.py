#!/usr/bin/env python3
"""SessionStart(compact): re-inject the invariants that compaction loses.

Compaction summarizes the conversation; subtle-but-critical operating rules are
exactly what summaries drop. This is a short, byte-stable string (cache-friendly).
"""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _lib import log, run_failopen

INVARIANTS = """\
=== Harness invariants (re-injected after compaction) ===
- Task tracking lives in docs/issues/ via `python3 scripts/issue.py` (new/ready/claim/close). No ad-hoc markdown TODO lists.
- One task at a time. Update the issue's Notes section as you work; close it only when acceptance criteria are checked.
- Verification gate: run `python3 scripts/checks.py` before claiming anything works. Report evidence (test output), not assertions.
- Human gates: spec approval (/spec), design approval (/design), ADR acceptance (/adr), pre-merge review (/ship). Never skip them.
- Finalized ADRs in docs/adr/ are immutable; architectural changes need a superseding ADR.
- Current focus and next steps: docs/STATUS.md. Update it via /status when focus shifts."""


def main() -> None:
    log("compact_context_injected", chars=len(INVARIANTS))
    print(
        json.dumps(
            {
                "hookSpecificOutput": {
                    "hookEventName": "SessionStart",
                    "additionalContext": INVARIANTS,
                }
            }
        )
    )
    sys.exit(0)


if __name__ == "__main__":
    run_failopen(main)
