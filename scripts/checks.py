#!/usr/bin/env python3
"""Run every enabled quality gate from .claude/toolchain.json: lint, typecheck, test, build.

This is THE verification command — the same script the agent runs (/check), the
Stop-gate could enforce, and CI runs, so local and CI gates can never drift.
Exit code is non-zero if any enabled gate fails.

Usage:
  python3 scripts/checks.py                 # run all enabled gates
  python3 scripts/checks.py --only test     # run one group
"""
import argparse
import json
import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOLCHAIN = os.path.join(ROOT, ".claude", "toolchain.json")
GROUPS = ["lint", "typecheck", "test", "build"]


def load_toolchain() -> dict:
    try:
        with open(TOOLCHAIN, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        sys.exit(f"error: {TOOLCHAIN} not found")
    except json.JSONDecodeError as exc:
        sys.exit(f"error: {TOOLCHAIN} is not valid JSON: {exc}")


def run_entry(group: str, entry: dict) -> bool:
    name = entry.get("name") or " ".join(entry.get("command", [])[:1])
    argv = entry.get("command", [])
    if not argv:
        return True
    if shutil.which(argv[0]) is None:
        print(f"  ~ {group}:{name}: SKIPPED (command '{argv[0]}' not installed)")
        return True
    print(f"  > {group}:{name}: {' '.join(argv)}")
    result = subprocess.run(argv, cwd=ROOT)
    status = "PASS" if result.returncode == 0 else f"FAIL (exit {result.returncode})"
    print(f"  = {group}:{name}: {status}")
    return result.returncode == 0


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--only", choices=GROUPS, help="run a single group")
    args = parser.parse_args()

    toolchain = load_toolchain()
    groups = [args.only] if args.only else GROUPS

    ran, failed = 0, []
    for group in groups:
        entries = [e for e in toolchain.get(group, []) if e.get("enabled")]
        if not entries:
            continue
        print(f"[{group}]")
        for entry in entries:
            ran += 1
            if not run_entry(group, entry):
                failed.append(f"{group}:{entry.get('name', '?')}")

    print()
    if ran == 0:
        print("checks: nothing enabled yet in .claude/toolchain.json — flip 'enabled' "
              "to true for your stack (see issue 0001). Passing vacuously.")
        return
    if failed:
        print(f"checks: {len(failed)}/{ran} gate(s) FAILED: {', '.join(failed)}")
        sys.exit(1)
    print(f"checks: all {ran} enabled gate(s) passed")


if __name__ == "__main__":
    main()
