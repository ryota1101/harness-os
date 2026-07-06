# AI Development Harness

A project-scoped operating system for AI-driven development with Claude Code.

Coding agents are fast but they drift: they hallucinate APIs, edit files they should not touch,
claim success without proof, and silently widen scope. The bottleneck in agent-driven work is
not generation — it is verification. This harness restructures the project so that:

- every rule that must always hold is enforced by deterministic hooks and scripts, not prose;
- every task ends with a check the agent can run and show output from;
- every consequential decision passes through an explicit human gate;
- project state (issues, specs, ADRs, status) lives in diffable files agents can read and write.

Everything here is plain files: Python scripts (stdlib only), Markdown docs, and Claude Code
configuration under `.claude/`. No services, no databases, no external dependencies.

## Philosophy

Five principles drive every design choice in this repo. Cite them when tuning it.

1. **The bottleneck is verification, not generation.** An agent can produce a plausible diff in
   seconds; deciding whether it is correct is the expensive part. So every task ends with a
   check the agent can run (`scripts/checks.py`, tests, the verifier subagent), and reports must
   contain command output — evidence, not claims.

2. **Deterministic beats advisory.** A rule written in CLAUDE.md is a suggestion the model may
   forget under context pressure; a rule in a hook fires every time. Anything that must always
   hold — protected paths, destructive-command escalation, auto-formatting, ADR immutability —
   lives in hooks and scripts. Prose is reserved for judgment calls.

3. **Ceremony scales with task size.** A one-line fix needs implement + `/check`, nothing more.
   A multi-file feature gets the full spec-driven pipeline. Forcing full SDD on trivial work
   kills throughput; skipping it on large work produces drift. The S/M/L tiers below make the
   choice explicit.

4. **Humans decide, agents execute.** Judgment concentrates at five gates: spec approval,
   design approval, ADR acceptance, pre-merge review (`/ship`), and learnings curation
   (`/learn`). These are never automated away. Hooks add deterministic escalation for
   destructive actions. Everything between gates the agent runs autonomously.

5. **Context is a budget.** Every token spent re-reading bloated docs is a token not spent on
   the task. Files stay short (STATUS.md under 60 lines), session context injects pointers
   over payloads, and the codemap tells agents what to read instead of making them read
   everything.

## Repository map

```
.claude/
  settings.json              Hook wiring and permissions (the harness backbone)
  toolchain.json             Single source of truth for format/lint/typecheck/test/build commands
  hooks/
    pre_tool_guard.py        PreToolUse: denies protected writes, escalates destructive bash
    post_edit.py             PostToolUse: auto-formats edited files via toolchain.json; never blocks
    session_context.py       SessionStart: injects STATUS.md head, issue brief, git state, codemap freshness
    compact_context.py       SessionStart(compact): re-injects invariants after context compaction
    notify.py                Notification: desktop notification when the agent needs input
  agents/                    4 read-only reviewer subagents (see Subagents)
    code-reviewer.md         security-reviewer.md   spec-auditor.md   verifier.md
  skills/                    14 skills, one directory each with SKILL.md (see Skills reference)
  workflows/
    review-pipeline.js       Saved workflow: parallel review subagents over a diff
    audit-codebase.js        Saved workflow: full-codebase audit fan-out
  logs/hooks.jsonl           JSONL log of every hook decision (gitignored)
  handoff/latest.md          Session handoff written by /handoff (gitignored)
scripts/
  issue.py                   In-repo issue tracker CLI (new/list/ready/brief/show/claim/status/close)
  checks.py                  Runs every enabled toolchain gate; THE verification command, shared with CI
  codemap.py                 Generates docs/codemap.json; --check exits 1 when stale
docs/
  STATUS.md                  Current status board, under 60 lines
  LEARNINGS.md               Curated learnings (only via /learn)
  ARCHITECTURE.md            Human-curated invariants and boundaries
  codemap.json               Generated file/symbol inventory (do not edit by hand)
  adr/                       ADRs: NNNN-kebab-title.md + template.md; finalized ADRs are immutable
  issues/                    Issues: NNNN-kebab-title.md with machine-readable frontmatter
  specs/                     Per-feature: requirements.md + design.md + tasks.md; _template/ to copy
.mcp.json                    MCP servers: context7 (library docs), playwright (browser verification)
.github/workflows/ci.yml     CI = python3 scripts/checks.py + codemap staleness check
CLAUDE.md                    Project memory: conventions, pointers, read order
.gitignore                   Ignores: CLAUDE.local.md, .claude/settings.local.json,
                             .claude/logs/, .claude/handoff/ (personal/ephemeral, never shared)
```

## The development loop

Pick the tier first; the tier picks the process. (CLAUDE.md "Task tiers" is the canonical
definition — this table is a readable copy; if they ever disagree, CLAUDE.md wins.)

| Tier | Definition | Process |
|------|------------|---------|
| S | Diff describable in one sentence | Just implement, then `/check` |
| M | Multi-step, single area | Plan mode -> implement -> `/check` -> `/review` |
| L | Multi-file feature | `/spec` -> `/design` -> issues -> `/work` per task -> `/review` -> `/ship` |

The L-tier lifecycle, step by step (gates marked):

1. `/spec <feature>` — interview the human, write `docs/specs/<feature>/requirements.md`.
   **[GATE: human approves requirements]**
2. `/design <feature>` — produce `design.md` + `tasks.md` from approved requirements. If a
   significant decision is made, record it with `/adr`. **[GATE: human approves design;
   GATE: human accepts each ADR]**
3. `/issue` — file one issue per task in `docs/issues/` with dependencies.
4. `/work <issue-id>` — execute exactly one task, TDD: failing test first, then implement,
   then `/check` until green. Append progress to the issue's Notes.
5. `/review` — read-only subagents audit the diff (correctness, security, spec compliance).
   Findings come back as P0-P3 with file:line evidence; the agent fixes, reviewers re-check.
6. `/ship` — preflight (checks, codemap freshness, status), present the diff and evidence.
   **[GATE: human confirms commit/PR/merge]**
7. `/learn` — when something surprising happened, propose a learning or a new hook rule.
   **[GATE: human curates what enters docs/LEARNINGS.md or the hooks]**

```mermaid
flowchart LR
    A[idea] --> B["/spec"]
    B -->|GATE: approve requirements| C["/design"]
    C -->|GATE: approve design| D[issues]
    C -.-> ADR["/adr"]
    ADR -.->|GATE: accept decision| C
    D --> E["/work (TDD)"]
    E --> F["/check"]
    F --> G["/review"]
    G --> H["/ship"]
    H -->|GATE: confirm merge| I[merge]
    I -.-> L["/learn"]
    L -.->|GATE: curate| M[CLAUDE.md / hooks]
```

## Skills reference

Skills are invoked as slash commands or auto-invoked by description match. Human-gated skills
have `disable-model-invocation: true` — only a human can start them.

| Skill | Invocation | What it does | Human gate |
|-------|------------|--------------|------------|
| /go | `/go [issue-id]` | Entry point: triage repo state (handoff, in-progress issue, ready queue, diff) and dispatch to the right skill/tier | No |
| /spec | `/spec <feature>` | Interview -> requirements.md | Yes — approval before design |
| /design | `/design <feature>` | design.md + tasks.md from approved requirements | Yes — approval before work |
| /work | `/work <issue-id>` | Execute exactly one task, TDD | No |
| /review | `/review` | Multi-agent diff review (read-only reviewers) | No |
| /check | `/check` | Run scripts/checks.py, fix loop until green | No |
| /ship | `/ship` | Preflight + commit + optional PR | Yes — human confirms |
| /issue | `/issue ...` | Conversational wrapper over scripts/issue.py | No |
| /adr | `/adr <decision>` | Record an architecture decision | Yes — human accepts |
| /status | `/status` | Update docs/STATUS.md | No |
| /handoff | `/handoff` | Write/boot session handoff at .claude/handoff/latest.md | No |
| /codemap | `/codemap` | Regenerate codemap.json, reconcile ARCHITECTURE.md | No |
| /learn | `/learn` | Curate learnings into docs/LEARNINGS.md or hook rules | Yes — human approves |
| /onboard | `/onboard` | Guided tour of the harness for new humans | Human-invoked only |

## Subagents

Four reviewers under `.claude/agents/`. All have a read-only tool roster (Read, Glob, Grep,
Bash — no Edit, no Write). This is deliberate: a reviewer that can patch code starts
rationalizing fixes instead of flagging them. Reviewers report; the main agent fixes;
reviewers re-check. Findings are P0-P3 with file:line evidence, re-verified against actual
code before reporting. No style nits (linters exist), no speculative refactors.

| Agent | Trigger | Model | Looks for |
|-------|---------|-------|-----------|
| code-reviewer | After any nontrivial diff; part of /review | inherit | Correctness bugs only |
| security-reviewer | Diffs touching auth, input handling, secrets, network | opus | Concrete attack paths only |
| spec-auditor | After /work on a spec-backed task | inherit | Missing AND out-of-scope changes vs spec/acceptance criteria |
| verifier | Before any "it works" claim; part of /ship preflight | inherit | Tries to FALSIFY the claim; returns command-output evidence |

## Hooks

All wiring lives in `.claude/settings.json`. Every hook logs its decision as a JSONL line to
`.claude/logs/hooks.jsonl`.

| Event | Matcher | Script | Behavior |
|-------|---------|--------|----------|
| PreToolUse | Write/Edit/Bash | hooks/pre_tool_guard.py | Deny writes to .env*, lockfiles, .git internals, key material, secrets dirs; finalized ADRs immutable (status-line edit allowed for supersession); bash DENY list (rm -rf on root/home, curl-pipe-sh, mkfs, fork bomb, chmod 777 /, force-push to main); bash ASK list escalated to the human (force push, git reset --hard, git clean -f, git checkout ., dd to device, DROP/TRUNCATE TABLE, destructive cloud-CLI ops: terraform destroy / unattended apply, aws/gcloud/az delete-terminate, kubectl delete on namespaces/stateful resources, helm uninstall, docker prune -a) |
| PostToolUse | Write/Edit | hooks/post_edit.py | Log the edit to .claude/logs/edits.jsonl (evidence for the Stop gate), then auto-format the edited file via toolchain.json; never blocks |
| Stop | — | hooks/stop_gate.py | Block ending the turn while code edits lack evidence: a full `scripts/checks.py` run must pass after the session's last code edit (doc/meta edits exempt). Nudges once per stop (`stop_hook_active` loop guard), then yields |
| SessionStart | startup/resume | hooks/session_context.py | Inject docs/STATUS.md head, issue queue brief, git state, codemap freshness, fresh-task read order |
| SessionStart | compact | hooks/compact_context.py | Re-inject invariants after context compaction |
| Notification | * | hooks/notify.py | Desktop notification when the agent needs input |

**Fail-open design.** Every hook catches its own exceptions and exits 0 on internal error. A
broken hook must never brick the harness; it logs the failure and gets out of the way. The
guard rails are for the agent, not against you.

**Testing a hook.** Hooks read tool-call JSON on stdin. Pipe a fixture:

```sh
echo '{"tool_name":"Bash","tool_input":{"command":"git push --force origin main"}}' \
  | python3 .claude/hooks/pre_tool_guard.py
```

Check the exit code and JSON output, and the corresponding line in `.claude/logs/hooks.jsonl`.

**Temporarily disabling a hook.** Use `.claude/settings.local.json` (gitignored, merged over
`settings.json`) to override a hook entry for your machine only. Never edit the shared
`settings.json` to work around a one-off; if the rule is wrong, fix the rule and file a
`/learn`.

**Security note.** Hooks are arbitrary code running with your user's permissions, on every
matching tool call. Review any change to `.claude/` like production code. Never trust a cloned
repo's hooks blindly — read them before your first session in someone else's checkout.

## Issues, specs, ADRs, status

The docs-as-code system: all project state lives in versioned Markdown with machine-readable
frontmatter. No external tracker, no hidden state.

- **Issues** (`docs/issues/NNNN-kebab-title.md`, managed by `scripts/issue.py`): frontmatter
  carries id, status (open/in-progress/blocked/review/done), priority (P0-P3), labels,
  depends, spec link, assignee. Body: Goal, Context, Acceptance Criteria as objectively
  checkable checkboxes, append-only Notes. `issue.py ready` computes the unblocked queue.
- **Specs** (`docs/specs/<feature>/`): requirements.md + design.md + tasks.md, each with
  `status: draft | approved | implemented`. Templates in `docs/specs/_template/`.
- **ADRs** (`docs/adr/NNNN-kebab-title.md`): statuses proposed / accepted / rejected /
  deprecated / superseded by ADR-NNNN.

Why frontmatter instead of a database: state is machine-readable (scripts and agents parse it
deterministically) while history stays diffable — `git log` on an issue file is its audit
trail, and a PR shows state changes alongside the code that caused them.

Why finalized ADRs are immutable (hook-enforced): a decision record you can quietly edit is
not a record. Changing a decision means writing a superseding ADR, so the reasoning trail —
what we believed and when — survives. The only permitted edit is the status line flip to
`superseded by ADR-NNNN`.

Why STATUS.md stays under 60 lines: it is injected into every session start. A status board
that grows unbounded becomes context spam that buries the signal; the 60-line cap forces
curation, and details belong in issues and specs that agents read on demand.

## Codemap

Two complementary views of the architecture:

- `docs/codemap.json` — generated by `scripts/codemap.py`: file inventory, per-file symbols,
  language stats. Agents use it to decide what to read instead of grepping blind — pointers
  over payloads.
- `docs/ARCHITECTURE.md` — human-curated: invariants and boundaries no tool can infer
  ("module A must never import B", "all writes go through the repository layer").

Freshness: the SessionStart hook warns when the codemap is stale relative to the tree
(`codemap.py --check`), and CI fails on staleness. Run `/codemap` to regenerate and to
reconcile ARCHITECTURE.md against what actually changed.

## MCP

`.mcp.json` ships two servers:

- **context7** — up-to-date library documentation lookup, so agents stop hallucinating APIs.
- **playwright** — browser automation for verifying web-facing changes (evidence, not claims).

Guidance: prefer CLIs over MCP where one exists — `gh` for GitHub, `psql` for Postgres. A CLI
call costs a few tokens of command; an MCP server costs tool-schema tokens in every session.
MCP earns its place only where no good CLI exists.

Add or remove servers by editing `.mcp.json`. Never commit secrets — use `${ENV_VAR}`
expansion in the config and set the variable in your shell environment.

Enablement: `.claude/settings.json` pre-approves both servers via `enabledMcpjsonServers`.
Claude Code honors that key from a checked-in file only after you trust the folder (the
standard first-open dialog; security boundary added in v2.1.196 so a cloned repo cannot
auto-approve servers). If your version still prompts "use MCP servers from .mcp.json?",
accept — that records the approval in your gitignored `.claude/settings.local.json`.

## CI

`.github/workflows/ci.yml` runs `python3 scripts/checks.py` plus `scripts/codemap.py --check`.
That is the same command the agent runs in `/check`, the same toolchain.json the format hook
reads. One definition of "passing", three consumers — local, hook, and CI can never drift.
When you change a gate, you change it in `toolchain.json` once.

## Adopting this harness in an existing repo

Copy:

1. `.claude/` — entire directory (settings.json, hooks/, agents/, skills/, workflows/,
   toolchain.json).
2. `scripts/` — issue.py, checks.py, codemap.py.
3. `docs/` skeletons — adr/template.md, specs/_template/, empty issues/, STATUS.md,
   LEARNINGS.md, ARCHITECTURE.md stubs.
4. `.mcp.json` and `.github/workflows/ci.yml`.
5. The `.gitignore` entries: `CLAUDE.local.md`, `.claude/settings.local.json`,
   `.claude/logs/`, `.claude/handoff/`.

Then customize:

1. `toolchain.json` — fill in your stack's format/lint/typecheck/test/build commands and flip
   them to `enabled: true`. Everything ships disabled so nothing breaks before you choose.
2. `CLAUDE.md` — project specifics: conventions, run commands, domain vocabulary, read order.
3. `python3 scripts/codemap.py` — generate the initial codemap.
4. `docs/STATUS.md` — seed the board with current state and the next three priorities.

Run `/onboard` in the first session to verify the wiring end to end.

## Tuning and measuring

A harness accretes; prune with evidence. Every gate logs to `.claude/logs/hooks.jsonl` —
denies, asks, formats, with timestamps and the triggering input. Periodically review:

- **Hit rate** — gates that never fire are dead weight; delete them.
- **False-positive rate** — gates that always annoy and never catch anything teach everyone
  to bypass the harness; loosen or delete them.
- **Asks** — escalations the human always approves are candidates for allow rules.

Scale it down freely. Solo prototyping might keep only the hooks, the issue tracker, and
`/check`, and skip specs entirely. The tiers exist precisely so the harness costs nothing on
small work. Add ceremony when drift actually hurts, not preemptively.

## FAQ

**The hook blocked something legitimate. Now what?**
For a one-off, do the action yourself or approve the escalation when asked. For a recurring
false positive, override in `.claude/settings.local.json` for your machine, then file a
`/learn` so the shared rule gets fixed with evidence from `hooks.jsonl`.

**Do I need specs for everything?**
No. Tiers: S-tier work is implement + `/check`; M-tier adds plan mode and `/review`; only
L-tier features go through `/spec` and `/design`. Ceremony scales with task size.

**Can other agent CLIs use this?**
Partially. `docs/`, `scripts/`, and the issue tracker are plain files and stdlib Python —
fully agent-agnostic. `.claude/` (hooks, skills, subagents, settings) is Claude Code-specific
and would need porting to another harness's extension points.

**Why Python for the scripts and hooks?**
Stdlib-only Python 3 is preinstalled on macOS and virtually every Linux. No package manager,
no virtualenv, no install step before the harness works — and language-agnostic with respect
to whatever stack the project itself uses.

**What about Windows?**
Hooks and scripts need `python3` on PATH (WSL works as-is). `notify.py` is a no-op where no
desktop notifier exists. Everything else is plain files.

**How do multiple agents work in parallel?**
Serial use is the tested path; parallel use is possible with caveats. Each agent claims an
issue (`python3 scripts/issue.py claim ID`) so the assignee field marks ownership, and works
in its own git worktree to avoid tree conflicts. Honest limits: `issue.py` transitions are
read-modify-write without locking, so two agents claiming the SAME issue at the same moment
can race (issue 0015 tracks locking); issue IDs are assigned at creation time, so create
issues from one branch or accept renumbering at merge. With one agent per issue and issues
created centrally, neither bites in practice.
