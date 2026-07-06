#!/usr/bin/env python3
"""Run every enabled quality gate from .claude/toolchain.json: lint, typecheck, test, build.

This is THE verification command — the same script the agent runs (/check), the
Stop-gate could enforce, and CI runs, so local and CI gates can never drift.
Exit code is non-zero if any enabled gate fails.

Usage:
  python3 scripts/checks.py                 # run all enabled gates
  python3 scripts/checks.py --only test     # run one group

CHECKS_STRICT=1 turns SKIPPED (enabled gate, tool not installed) into FAIL.
CI sets it: an enabled gate that silently never runs is a green lie there,
while locally a missing optional tool should not wall off the work.
"""

import argparse
import datetime
import json
import os
import shutil
import subprocess
import sys

# Env override exists for the test suite (point at a fixture dir), not for use.
ROOT = os.environ.get("CLAUDE_CHECKS_ROOT") or os.path.dirname(
    os.path.dirname(os.path.abspath(__file__))
)
TOOLCHAIN = os.path.join(ROOT, ".claude", "toolchain.json")
GROUPS = ["lint", "typecheck", "test", "build"]
STRICT = os.environ.get("CHECKS_STRICT") == "1"


def load_toolchain() -> dict:
    try:
        with open(TOOLCHAIN, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        sys.exit(f"error: {TOOLCHAIN} not found")
    except json.JSONDecodeError as exc:
        sys.exit(f"error: {TOOLCHAIN} is not valid JSON: {exc}")


def run_entry(group: str, entry: dict) -> str:
    """Run one gate; returns 'pass', 'fail', or 'skip' (tool not installed)."""
    name = entry.get("name") or " ".join(entry.get("command", [])[:1])
    argv = entry.get("command", [])
    if not argv:
        return "pass"
    if shutil.which(argv[0]) is None:
        verdict = "FAIL (CHECKS_STRICT=1)" if STRICT else "SKIPPED"
        print(f"  ~ {group}:{name}: {verdict} (command '{argv[0]}' not installed)")
        return "fail" if STRICT else "skip"
    print(f"  > {group}:{name}: {' '.join(argv)}")
    result = subprocess.run(argv, cwd=ROOT)
    status = "PASS" if result.returncode == 0 else f"FAIL (exit {result.returncode})"
    print(f"  = {group}:{name}: {status}")
    return "pass" if result.returncode == 0 else "fail"


def write_state(ok: bool, ran: int, skipped: int, only: str | None) -> None:
    """Record the outcome for the Stop gate (.claude/hooks/stop_gate.py).

    The gate treats only a passing FULL run (only=None) as evidence. skipped is
    recorded for observability; locally a skip still passes (a missing optional
    tool must not wall off work) — CI runs strict, so env gaps fail there.
    Best-effort: a state-write failure must never mask the gate results.
    """
    try:
        d = os.path.join(ROOT, ".claude", "logs")
        os.makedirs(d, exist_ok=True)
        # UTC + microseconds to match .claude/hooks/_lib.py: the stop gate
        # parses and orders these against edit records.
        state = {
            "ts": datetime.datetime.now(datetime.timezone.utc).isoformat(
                timespec="microseconds"
            ),
            "ok": ok,
            "ran": ran,
            "skipped": skipped,
            "only": only,
        }
        with open(os.path.join(d, "last-checks.json"), "w", encoding="utf-8") as f:
            json.dump(state, f)
    except OSError:
        pass


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--only", choices=GROUPS, help="run a single group")
    args = parser.parse_args()

    toolchain = load_toolchain()
    groups = [args.only] if args.only else GROUPS

    ran, skipped, failed = 0, 0, []
    for group in groups:
        entries = [e for e in toolchain.get(group, []) if e.get("enabled")]
        if not entries:
            continue
        print(f"[{group}]")
        for entry in entries:
            ran += 1
            outcome = run_entry(group, entry)
            if outcome == "skip":
                skipped += 1
            elif outcome == "fail":
                failed.append(f"{group}:{entry.get('name', '?')}")

    print()
    if ran == 0:
        print(
            "checks: nothing enabled yet in .claude/toolchain.json — flip 'enabled' "
            "to true for your stack (see issue 0001). Passing vacuously."
        )
        write_state(True, 0, 0, args.only)
        return
    if failed:
        print(f"checks: {len(failed)}/{ran} gate(s) FAILED: {', '.join(failed)}")
        write_state(False, ran, skipped, args.only)
        sys.exit(1)
    note = f" ({skipped} skipped — tool not installed)" if skipped else ""
    print(f"checks: all {ran} enabled gate(s) passed{note}")
    write_state(True, ran, skipped, args.only)


if __name__ == "__main__":
    main()
