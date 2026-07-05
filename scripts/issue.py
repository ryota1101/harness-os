#!/usr/bin/env python3
"""In-repo issue tracker: markdown files with YAML-ish frontmatter in docs/issues/.

Why a CLI instead of "just edit markdown": agents need deterministic affordances —
`ready` answers "what can I work on now?" (open issues whose dependencies are all
done), `claim`/`close` are atomic status transitions, and every change is a plain
file diff reviewable in a PR. Stdlib only; usable by humans and agents alike.

Usage:
  python3 scripts/issue.py new "Title" [-p P0..P3] [--labels a,b] [--depends 0001,0002] [--spec docs/specs/foo]
  python3 scripts/issue.py list [--status open|in-progress|blocked|review|done]
  python3 scripts/issue.py ready          # open issues with no open blockers
  python3 scripts/issue.py brief          # one-screen summary (used by SessionStart hook)
  python3 scripts/issue.py show 0001
  python3 scripts/issue.py claim 0001     # -> in-progress
  python3 scripts/issue.py status 0001 blocked|review|open
  python3 scripts/issue.py close 0001     # -> done (+ closed date)
  python3 scripts/issue.py lint           # dangling deps, cycles, duplicate ids
"""

import argparse
import datetime
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# Env override exists for the test suite (point at a fixture dir), not for use.
ISSUES_DIR = os.environ.get("CLAUDE_ISSUES_DIR") or os.path.join(ROOT, "docs", "issues")
STATUSES = ["open", "in-progress", "blocked", "review", "done"]
PRIORITIES = ["P0", "P1", "P2", "P3"]


def today() -> str:
    return datetime.date.today().isoformat()


def parse_frontmatter(text: str) -> dict:
    m = re.match(r"^---\n(.*?)\n---\n?", text, re.DOTALL)
    if not m:
        return {}
    fm = {}
    for line in m.group(1).splitlines():
        if ":" not in line:
            continue
        key, _, value = line.partition(":")
        key, value = key.strip(), value.strip()
        if value.startswith("[") and value.endswith("]"):
            inner = value[1:-1].strip()
            fm[key] = (
                [v.strip() for v in inner.split(",") if v.strip()] if inner else []
            )
        else:
            fm[key] = value
    return fm


def issue_files():
    if not os.path.isdir(ISSUES_DIR):
        return []
    return sorted(f for f in os.listdir(ISSUES_DIR) if re.match(r"^\d{4}-.+\.md$", f))


def load_issues() -> list:
    issues = []
    for fname in issue_files():
        path = os.path.join(ISSUES_DIR, fname)
        with open(path, encoding="utf-8") as f:
            fm = parse_frontmatter(f.read())
        if fm.get("id"):
            fm["_file"] = fname
            fm["_path"] = path
            issues.append(fm)
    return issues


def find(issue_id: str) -> dict:
    issue_id = issue_id.zfill(4)
    for issue in load_issues():
        if issue.get("id") == issue_id:
            return issue
    sys.exit(f"error: no issue with id {issue_id} in docs/issues/")


def set_frontmatter_field(path: str, key: str, value: str) -> None:
    with open(path, encoding="utf-8") as f:
        text = f.read()
    pattern = re.compile(rf"^({re.escape(key)}:)[^\n]*$", re.MULTILINE)
    if not pattern.search(text.split("\n---", 1)[0] + "\n"):
        sys.exit(f"error: frontmatter key '{key}' not found in {path}")
    new_text = pattern.sub(rf"\1 {value}", text, count=1)
    with open(path, "w", encoding="utf-8") as f:
        f.write(new_text)


def next_id() -> str:
    ids = [int(i["id"]) for i in load_issues() if str(i.get("id", "")).isdigit()]
    return f"{(max(ids) + 1) if ids else 1:04d}"


def kebab(title: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
    return slug[:60] or "untitled"


TEMPLATE = """---
id: {id}
title: {title}
status: open
priority: {priority}
labels: [{labels}]
depends: [{depends}]
spec: {spec}
assignee:
created: {created}
closed:
---

## Goal

{title}

## Context

(Why this matters; links to spec / ADR / prior issues.)

## Acceptance Criteria

- [ ] (Each criterion must be objectively checkable — a command to run, a behavior to observe.)

## Notes

(Append progress notes, decisions, and dead ends here while working. Newest last.)
"""


def cmd_new(args) -> None:
    issue_id = next_id()
    fname = f"{issue_id}-{kebab(args.title)}.md"
    path = os.path.join(ISSUES_DIR, fname)
    os.makedirs(ISSUES_DIR, exist_ok=True)
    content = TEMPLATE.format(
        id=issue_id,
        title=args.title,
        priority=args.priority,
        labels=", ".join(filter(None, (args.labels or "").split(","))),
        depends=", ".join(filter(None, (args.depends or "").split(","))),
        spec=args.spec or "",
        created=today(),
    )
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)
    print(f"created docs/issues/{fname}")


def fmt(issue: dict) -> str:
    dep = f" deps:{','.join(issue['depends'])}" if issue.get("depends") else ""
    return f"{issue['id']} [{issue.get('priority', '?')}] {issue.get('status', '?'):<11} {issue.get('title', '')}{dep}"


def cmd_list(args) -> None:
    issues = load_issues()
    if args.status:
        issues = [i for i in issues if i.get("status") == args.status]
    if not issues:
        print("no issues" + (f" with status {args.status}" if args.status else ""))
        return
    for issue in issues:
        print(fmt(issue))


def ready_issues(issues=None) -> list:
    issues = issues if issues is not None else load_issues()
    done = {i["id"] for i in issues if i.get("status") == "done"}
    out = []
    for issue in issues:
        if issue.get("status") != "open":
            continue
        deps = [d.zfill(4) for d in issue.get("depends", [])]
        if all(d in done for d in deps):
            out.append(issue)
    out.sort(key=lambda i: (i.get("priority", "P3"), i.get("id", "")))
    return out


def unknown_dep_warnings(issues) -> list:
    """Unfinished issues depending on ids that match no issue — they can never
    become ready, so ready/brief must not let them rot silently."""
    ids = {i["id"] for i in issues}
    warnings = []
    for issue in issues:
        if issue.get("status") == "done":
            continue
        unknown = [
            d for d in (x.zfill(4) for x in issue.get("depends", [])) if d not in ids
        ]
        if unknown:
            warnings.append(
                f"warning: issue {issue['id']} depends on unknown issue(s) "
                f"{','.join(unknown)} and will never be ready — fix with issue.py lint"
            )
    return warnings


def cmd_ready(_args) -> None:
    issues = load_issues()
    for w in unknown_dep_warnings(issues):
        print(w, file=sys.stderr)
    ready = ready_issues(issues)
    if not ready:
        print("no ready issues (everything is done, blocked, or in progress)")
        return
    for issue in ready:
        print(fmt(issue))


def cmd_brief(_args) -> None:
    issues = load_issues()
    if not issues:
        print(
            'No issues yet. Create the first with: python3 scripts/issue.py new "<title>"'
        )
        return
    for w in unknown_dep_warnings(issues):
        print(w, file=sys.stderr)
    in_progress = [i for i in issues if i.get("status") == "in-progress"]
    if in_progress:
        print("In progress: " + "; ".join(fmt(i) for i in in_progress))
    ready = ready_issues(issues)
    if ready:
        print("Ready (unblocked): " + "; ".join(fmt(i) for i in ready[:5]))
    counts = {s: sum(1 for i in issues if i.get("status") == s) for s in STATUSES}
    print("Counts: " + " | ".join(f"{s}:{n}" for s, n in counts.items() if n))


def lint_problems(issues) -> list:
    problems = []

    by_id = {}
    for issue in issues:
        by_id.setdefault(issue["id"], []).append(issue["_file"])
    for issue_id, files in sorted(by_id.items()):
        if len(files) > 1:
            problems.append(f"duplicate id {issue_id}: {', '.join(files)}")

    deps = {i["id"]: [d.zfill(4) for d in i.get("depends", [])] for i in issues}
    for issue_id, issue_deps in sorted(deps.items()):
        for dep in issue_deps:
            if dep not in by_id:
                problems.append(f"issue {issue_id} depends on unknown issue {dep}")
            if dep == issue_id:
                problems.append(f"issue {issue_id} depends on itself")

    # Cycle detection: iterative DFS with white/grey/black coloring.
    state = {}  # id -> "visiting" | "done"
    for start in sorted(deps):
        if state.get(start):
            continue
        stack = [(start, iter(deps[start]))]
        state[start] = "visiting"
        path = [start]
        while stack:
            node, it = stack[-1]
            for dep in it:
                if dep not in deps or state.get(dep) == "done":
                    continue
                if state.get(dep) == "visiting":
                    cycle = path[path.index(dep) :] + [dep]
                    problems.append("dependency cycle: " + " -> ".join(cycle))
                    continue
                state[dep] = "visiting"
                path.append(dep)
                stack.append((dep, iter(deps[dep])))
                break
            else:
                state[node] = "done"
                stack.pop()
                path.pop()
    return problems


def cmd_lint(_args) -> None:
    issues = load_issues()
    problems = lint_problems(issues)
    for p in problems:
        print(p)
    if problems:
        sys.exit(1)
    print(f"issue lint: OK ({len(issues)} issues)")


def cmd_show(args) -> None:
    issue = find(args.id)
    with open(issue["_path"], encoding="utf-8") as f:
        print(f.read())


def cmd_claim(args) -> None:
    issue = find(args.id)
    set_frontmatter_field(issue["_path"], "status", "in-progress")
    if args.assignee:
        set_frontmatter_field(issue["_path"], "assignee", args.assignee)
    print(f"claimed: {fmt(find(args.id))}")


def cmd_status(args) -> None:
    if args.value not in STATUSES:
        sys.exit(f"error: status must be one of {', '.join(STATUSES)}")
    issue = find(args.id)
    set_frontmatter_field(issue["_path"], "status", args.value)
    print(f"updated: {fmt(find(args.id))}")


def cmd_close(args) -> None:
    issue = find(args.id)
    set_frontmatter_field(issue["_path"], "status", "done")
    set_frontmatter_field(issue["_path"], "closed", today())
    print(f"closed: {fmt(find(args.id))}")


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_new = sub.add_parser("new", help="create an issue")
    p_new.add_argument("title")
    p_new.add_argument("-p", "--priority", default="P2", choices=PRIORITIES)
    p_new.add_argument("--labels", default="")
    p_new.add_argument("--depends", default="")
    p_new.add_argument("--spec", default="")
    p_new.set_defaults(func=cmd_new)

    p_list = sub.add_parser("list", help="list issues")
    p_list.add_argument("--status", choices=STATUSES)
    p_list.set_defaults(func=cmd_list)

    sub.add_parser("ready", help="open issues with no open blockers").set_defaults(
        func=cmd_ready
    )
    sub.add_parser("brief", help="one-screen summary").set_defaults(func=cmd_brief)
    sub.add_parser("lint", help="dangling deps, cycles, duplicate ids").set_defaults(
        func=cmd_lint
    )

    p_show = sub.add_parser("show", help="print an issue")
    p_show.add_argument("id")
    p_show.set_defaults(func=cmd_show)

    p_claim = sub.add_parser("claim", help="mark in-progress")
    p_claim.add_argument("id")
    p_claim.add_argument("--assignee", default="")
    p_claim.set_defaults(func=cmd_claim)

    p_status = sub.add_parser("status", help="set status")
    p_status.add_argument("id")
    p_status.add_argument("value")
    p_status.set_defaults(func=cmd_status)

    p_close = sub.add_parser("close", help="mark done")
    p_close.add_argument("id")
    p_close.set_defaults(func=cmd_close)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
