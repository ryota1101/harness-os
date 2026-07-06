#!/usr/bin/env python3
"""PreToolUse gate: deterministic protection that CLAUDE.md prose cannot provide.

Fires on Edit|Write|MultiEdit|NotebookEdit and on Bash (see .claude/settings.json).

File writes:
  - DENY edits to secrets (.env*, keys), lockfiles, .git internals.
  - DENY edits to finalized ADRs (status: accepted/superseded/deprecated/rejected),
    except the status-line edit needed to mark one superseded.
Bash commands:
  - DENY a tight list of catastrophic commands (rm -rf /, curl|sh, fork bomb...).
  - DENY the common shell spellings of a protected-file write (>, >>, tee,
    sed -i, dd of=) and of a secret read (cat/head/... on .env, keys, secrets/),
    so the file-write guard can't be sidestepped by switching tools. This is an
    "oops" net for a cooperative agent, not a sandbox: exotic spellings
    (python -c, xargs...) still get through by design.
  - ASK (escalate to the human) for risky-but-sometimes-legit commands
    (force push, hard reset, git clean, DROP TABLE...).
  - Audit-log every command to .claude/logs/bash-audit.jsonl.

Exit semantics: exit 2 + stderr = block (reason fed back to Claude).
JSON on stdout with permissionDecision "ask" = escalate to human. Exit 0 = allow.
Keep the deny/ask lists surgical: false positives erode trust in every gate.
"""

import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _lib import append_jsonl, log, project_dir, read_stdin_json, run_failopen

# --- file-write protection ---------------------------------------------------

ALLOWED_ENV_FILES = re.compile(r"(^|/)\.env\.(example|sample|template)$")

PROTECTED_WRITE = [
    (
        re.compile(r"(^|/)\.env(\.[^/]+)?$"),
        "env files hold secrets. A human must edit them; describe the variable you need instead.",
    ),
    (
        re.compile(
            r"(^|/)(package-lock\.json|pnpm-lock\.yaml|yarn\.lock|bun\.lockb|bun\.lock|Cargo\.lock|poetry\.lock|uv\.lock|Gemfile\.lock|composer\.lock|go\.sum)$"
        ),
        "lockfiles are generated artifacts. Run the package manager (npm/pnpm/cargo/uv...) instead of editing them.",
    ),
    (
        re.compile(r"(^|/)\.git/"),
        "never edit .git internals directly. Use git commands.",
    ),
    (re.compile(r"\.(pem|key|p12|pfx)$"), "private key material is off limits."),
    (
        re.compile(r"(^|/)id_(rsa|ed25519|ecdsa|dsa)(\.pub)?$"),
        "SSH key material is off limits.",
    ),
    (
        re.compile(r"(^|/)secrets?/"),
        "the secrets/ directory is off limits to the agent.",
    ),
]

ADR_PATH = re.compile(r"(^|/)docs/adr/\d{4}-[^/]+\.md$")
ADR_FINAL_STATUS = re.compile(
    r"^status:\s*\"?(accepted|superseded|deprecated|rejected)",
    re.IGNORECASE | re.MULTILINE,
)


def adr_status_is_final(path: str) -> bool:
    try:
        with open(path, encoding="utf-8") as f:
            head = f.read(2000)
        return bool(ADR_FINAL_STATUS.search(head))
    except OSError:
        return False  # file doesn't exist yet -> creating a new ADR is fine


def deny(tool: str, target: str, reason: str) -> None:
    log("pretool_deny", tool=tool, target=target, reason=reason)
    print(f"BLOCKED by harness ({tool} -> {target}): {reason}", file=sys.stderr)
    sys.exit(2)


def ask_human(tool: str, target: str, reason: str) -> None:
    log("pretool_ask", tool=tool, target=target, reason=reason)
    print(
        json.dumps(
            {
                "hookSpecificOutput": {
                    "hookEventName": "PreToolUse",
                    "permissionDecision": "ask",
                    "permissionDecisionReason": f"Harness escalation: {reason}",
                }
            }
        )
    )
    sys.exit(0)


def check_file_write(tool_name: str, tool_input: dict) -> None:
    path = tool_input.get("file_path") or tool_input.get("notebook_path") or ""
    if not path:
        return
    norm = path.replace("\\", "/")

    if ALLOWED_ENV_FILES.search(norm):
        return
    for pattern, reason in PROTECTED_WRITE:
        if pattern.search(norm):
            deny(tool_name, path, reason)

    if ADR_PATH.search(norm) and adr_status_is_final(path):
        # Permit only the status-line transition (accepted -> superseded by ADR-XXXX).
        if tool_name == "Edit":
            old = tool_input.get("old_string", "")
            new = tool_input.get("new_string", "")
            if "status:" in old and "status:" in new:
                return
        deny(
            tool_name,
            path,
            "finalized ADRs are immutable history. To change the decision, create a "
            "superseding ADR with /adr; only the status line of the old one may change.",
        )


# --- bash protection ----------------------------------------------------------

# A force flag is either --force (but not --force-with-lease) or a combined
# short-flag token containing f (-f, -uf...), which must follow whitespace so
# the -with-lease / -follow-tags tails of long flags can't match.
FORCE_FLAG = r"(?:--force(?!-with-lease)\b|\s-[a-zA-Z]*f[a-zA-Z]*\b)"
# Root/home target for rm: /, /*, ~, $HOME, ${HOME} — bare or quoted, with an
# optional trailing / or /*, also at the end of a $(...) substitution or
# subshell. Deliberately does NOT match subpaths ($HOME/data).
RM_ROOT_TARGET = r"[\"']?(?:/|~|\$\{?HOME\}?)/?\*?[\"']?(?=\s|$|[;|&)])"

BASH_DENY = [
    (
        re.compile(
            r"\brm\s+(-[a-zA-Z]*[rR][a-zA-Z]*f[a-zA-Z]*|-[a-zA-Z]*f[a-zA-Z]*[rR][a-zA-Z]*)\s+(-[^\s;|&]+\s+)*"
            + RM_ROOT_TARGET
        ),
        "recursive delete of root or home directory.",
    ),
    (re.compile(r"\bmkfs(\.| )"), "filesystem formatting."),
    (re.compile(r">\s*/dev/sd[a-z]"), "writing directly to a block device."),
    (
        re.compile(r"\b(curl|wget)\b[^|;&]*\|\s*(ba|z|da|fi)?sh\b"),
        "piping a remote script into a shell. Download it, let the human inspect it, then run.",
    ),
    (re.compile(r":\s*\(\s*\)\s*\{\s*:\s*\|\s*:\s*&\s*\}\s*;\s*:"), "fork bomb."),
    (re.compile(r"\bchmod\s+(-[a-zA-Z]+\s+)*777\s+/(\s|$)"), "chmod 777 on root."),
    (
        re.compile(
            r"\bgit\s+push\b(?=[^|;&]*" + FORCE_FLAG + r")[^|;&]*\s(main|master)\b"
        ),
        "force-pushing to main/master. Use --force-with-lease on a feature branch, or have the human do it.",
    ),
]

BASH_ASK = [
    (
        re.compile(r"\bgit\s+push\b(?=[^|;&]*" + FORCE_FLAG + r")"),
        "force push (consider --force-with-lease)",
    ),
    (re.compile(r"\bgit\s+reset\s+--hard\b"), "hard reset discards uncommitted work"),
    (
        re.compile(r"\bgit\s+clean\b[^|;&]*-[a-zA-Z]*f"),
        "git clean permanently deletes untracked files",
    ),
    (
        re.compile(r"\bgit\s+(checkout|restore)\s+(--\s+)?\.(?=\s*($|[;|&]))"),
        "this discards every uncommitted change",
    ),
    (re.compile(r"\bdd\b[^|;&]*\bof=/dev/"), "dd onto a device"),
    (
        re.compile(
            r"\b(DROP\s+(TABLE|DATABASE|SCHEMA)|TRUNCATE\s+TABLE)\b", re.IGNORECASE
        ),
        "destructive SQL",
    ),
    # Cloud CLIs: destructive or irreversible operations escalate to the human.
    # Read/list/describe stay silent; the goal is a gate on teardown, not on inspection.
    (
        re.compile(r"\bterraform\s+(destroy\b|apply\b[^|;&]*-auto-approve)"),
        "terraform destroy / unattended apply changes real infrastructure",
    ),
    (
        re.compile(
            r"\baws\b[^|;&]*\b(delete-[a-z-]+|terminate-instances|rb\b|deregister-[a-z-]+)"
        ),
        "destructive AWS operation",
    ),
    (re.compile(r"\baws\s+s3\s+rm\b[^|;&]*--recursive"), "recursive S3 delete"),
    (re.compile(r"\bgcloud\b[^|;&]*\bdelete\b"), "destructive gcloud operation"),
    (re.compile(r"\baz\b[^|;&]*\bdelete\b"), "destructive Azure CLI operation"),
    (
        re.compile(
            r"\bkubectl\s+delete\s+(ns|namespace|pv|pvc|deployment|statefulset|node)\b|\bkubectl\s+delete\b[^|;&]*--all\b"
        ),
        "kubectl delete on cluster-level or stateful resources",
    ),
    (re.compile(r"\bkubectl\s+drain\b"), "kubectl drain evicts workloads from a node"),
    (re.compile(r"\bhelm\s+(uninstall|delete)\b"), "helm uninstall removes a release"),
    (
        re.compile(
            r"\b(docker|podman)\s+(system|volume|image|container)\s+prune\b[^|;&]*(-a\b|--all\b|--volumes\b)"
        ),
        "docker prune with -a/--volumes deletes shared local state",
    ),
]


# The file-write guard above only sees Edit/Write tools; these catch the same
# writes spelled as shell commands. Targets are extracted per pipeline segment
# ([^|;&] keeps a match inside one segment) and checked against PROTECTED_WRITE
# and ADR immutability.
BASH_WRITE_TARGETS = [
    re.compile(r"(?:^|[^><])>{1,2}\s*([^\s;|&<>]+)"),  # > f, >> f, 2> f
    re.compile(r"\btee\s+(?:-[a-zA-Z]+\s+)*([^\s;|&]+)"),  # tee [-a] f
    re.compile(r"\bdd\b[^|;&]*?\bof=([^\s;|&]+)"),  # dd of=f
]
# sed with an in-place flag: the file operand is the last token of the segment
# (multi-file edits with a protected file in the middle are accepted misses).
SED_IN_PLACE = re.compile(
    r"\bsed\b(?=[^|;&]*\s(?:-[a-zA-Z]*i[a-zA-Z]*|--in-place)\b)[^|;&]*"
)

# Read-parity with permissions.deny Read rules in settings.json: the paths the
# Read tool may not touch, a bash reader may not either.
PROTECTED_READ = [
    (
        re.compile(r"(^|/)\.env(\.[^/]+)?$"),
        "env files hold secrets; never read them into context. Ask the human for the variable you need.",
    ),
    (re.compile(r"\.(pem|key|p12|pfx)$"), "private key material is off limits."),
    (
        re.compile(r"(^|/)id_(rsa|ed25519|ecdsa|dsa)(\.pub)?$"),
        "SSH key material is off limits.",
    ),
    (
        re.compile(r"(^|/)secrets?/"),
        "the secrets/ directory is off limits to the agent.",
    ),
]
BASH_READER = re.compile(
    r"\b(?:cat|head|tail|less|more|bat|strings|xxd|od|base64|source)\s+([^|;&]*)"
)


def bash_write_targets(command: str) -> list:
    targets = []
    for pat in BASH_WRITE_TARGETS:
        targets += pat.findall(command)
    for segment in SED_IN_PLACE.findall(command):
        operands = [t for t in segment.split()[1:] if not t.startswith("-")]
        if operands:
            targets.append(operands[-1])
    return [t.strip("'\"") for t in targets]


def check_bash_writes(command: str, cwd: str) -> None:
    for target in bash_write_targets(command):
        norm = target.replace("\\", "/")
        if ALLOWED_ENV_FILES.search(norm):
            continue
        for pattern, reason in PROTECTED_WRITE:
            if pattern.search(norm):
                deny("Bash", f"write to {target}", reason)
        if ADR_PATH.search(norm):
            path = target if os.path.isabs(target) else os.path.join(cwd, target)
            if adr_status_is_final(path):
                deny(
                    "Bash",
                    f"write to {target}",
                    "finalized ADRs are immutable history. To change the decision, "
                    "create a superseding ADR with /adr; the status-line update "
                    "goes through the Edit tool, not shell redirection.",
                )


def check_bash_reads(command: str) -> None:
    for args in BASH_READER.findall(command):
        for token in args.split():
            if token.startswith("-"):
                continue
            norm = token.strip("'\"").replace("\\", "/")
            if ALLOWED_ENV_FILES.search(norm):
                continue
            for pattern, reason in PROTECTED_READ:
                if pattern.search(norm):
                    deny("Bash", f"read of {token}", reason)


# --- inert-text stripping (issue 0009) -----------------------------------------
# The guard regexes scan the raw command string and cannot tell executable
# position from quoted prose, so a commit message DESCRIBING "rm -rf $HOME" was
# once denied. Two surgical exclusions, each with a hard safety condition:
#   1. git -m/--message quoted arguments — inert notes git never executes.
#      Kept visible when a double-quoted one contains $( or ` (those execute).
#   2. heredoc bodies — but only when nothing feeds a heredoc or pipe into a
#      shell (`bash <<EOF`, `... | sh` keep their bodies scannable).
# Everything else (sh -c '...', plain quoted args) is still matched as-is.
GIT_MESSAGE_ARG = re.compile(
    r"((?<=\s)-[a-zA-Z]*m[= ]\s*|--message[= ]\s*)('[^']*'|\"[^\"]*\")"
)
HEREDOC_TO_SHELL = re.compile(r"\b(?:ba|z|da|k)?sh\b[^|;&]*<<|\|\s*(?:ba|z|da|k)?sh\b")
HEREDOC_BODY = re.compile(
    r"(<<-?\s*(['\"]?)(\w+)\2[^\n]*\n)(?:.*?\n)?(\3)(?=\s|[;|&)]|$)", re.DOTALL
)


def _strip_message_arg(match: re.Match) -> str:
    quoted = match.group(2)
    if quoted.startswith('"') and ("$(" in quoted or "`" in quoted):
        return match.group(0)  # command substitution executes — keep it visible
    return match.group(1) + "''"


def strip_inert_text(command: str) -> str:
    """Remove text the shell treats as data, so prose can't trip the guards."""
    if re.search(r"\bgit\b", command):
        parts = re.split(r"([|;&]+)", command)
        command = "".join(
            GIT_MESSAGE_ARG.sub(_strip_message_arg, part)
            if re.search(r"\bgit\b", part)
            else part
            for part in parts
        )
    if not HEREDOC_TO_SHELL.search(command):
        command = HEREDOC_BODY.sub(r"\1\4", command)
    return command


def audit_bash(command: str, payload: dict) -> None:
    append_jsonl(
        "bash-audit.jsonl",
        session=payload.get("session_id", ""),
        cwd=payload.get("cwd", ""),
        command=command[:2000],
    )


def check_bash(tool_input: dict, payload: dict) -> None:
    command = tool_input.get("command", "") or ""
    audit_bash(command, payload)
    scannable = strip_inert_text(command)
    for pattern, reason in BASH_DENY:
        if pattern.search(scannable):
            deny("Bash", command[:120], reason)
    check_bash_writes(scannable, payload.get("cwd") or project_dir())
    check_bash_reads(scannable)
    for pattern, reason in BASH_ASK:
        if pattern.search(scannable):
            ask_human("Bash", command[:120], reason)


def main() -> None:
    payload = read_stdin_json()
    tool_name = payload.get("tool_name", "")
    tool_input = payload.get("tool_input", {}) or {}

    if tool_name == "Bash":
        check_bash(tool_input, payload)
    elif tool_name in ("Edit", "Write", "NotebookEdit"):
        check_file_write(tool_name, tool_input)
    elif tool_name == "MultiEdit":
        # MultiEdit carries one file_path plus an edits[] array; path checks suffice,
        # but the ADR status-line exception needs per-edit inspection.
        edits = tool_input.get("edits") or [{}]
        for edit in edits:
            merged = {"file_path": tool_input.get("file_path", ""), **edit}
            check_file_write("Edit", merged)
    sys.exit(0)


if __name__ == "__main__":
    run_failopen(main)
