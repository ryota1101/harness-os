---
id: 0016
title: Router: implement dispatch/verify/cost hooks, routing policy, and variant generator (design v0.3)
status: review
priority: P1
labels: [harness, router]
depends: [0003]
spec: docs/specs/model-effort-router/design.md
assignee:
created: 2026-07-08
closed:
---

## Goal

Router: implement dispatch/verify/cost hooks, routing policy, and variant generator (design v0.3)

## Context

Phase 0 (issue 0003) verified all hook mechanics on Claude Code v2.1.202; design doc is
now v0.3 (docs/specs/model-effort-router/design.md §10.1). Human requested full
implementation with Japanese support: default rung is Sonnet 5, escalate to higher
models only when verification fails (user directive, 2026-07-08).

Scope: the three hooks, declarative routing policy, agent-variant generator +
generated variants for this repo's agents, settings.json wiring, unit tests.

## Acceptance Criteria

- [x] Hook 1 `.claude/hooks/router_dispatch.py` (PreToolUse Task): classifies domain
      from routing-policy.json (subagent_type match + keyword match, English AND
      Japanese with NFKC/casefold normalization), resolves ladder rung from the state
      store, rewrites `subagent_type` via `hookSpecificOutput.updatedInput`, and
      injects `run_in_background: false` for escalatable (multi-rung) domains.
      Passes through untouched: already-variant names, unmatched types when
      `default_domain` is null, and rewrites whose variant .md does not exist.
- [x] Hook 2 `.claude/hooks/verify_and_escalate.py` (PostToolUse Task): skips
      non-completed (async) responses; runs the domain verifier (command / content
      checks); on success resets state and exits 0; on capability failure bumps rung
      and exits 2 with the Japanese re-dispatch instruction; on environment-error
      patterns (English AND Japanese) keeps rung, bumps env_attempts, hands to human
      at max_env_attempts; exits 0 at ladder end and at max_total_attempts;
      verifier errors fail open. All transitions covered by unit tests.
- [x] Hook 3 `.claude/hooks/router_cost_logger.py` (PostToolUse Task, async): appends
      one JSONL record per dispatch to .claude/logs/router-cost.jsonl with the design
      §7 fields (domain, rung, variant, resolved model, usage, verification outcome).
- [x] `.claude/routing-policy.json`: mode switch (observe|dispatch|full), domains for
      this repo's real agents with Sonnet 5 as rung 0 and Opus as the escalation rung,
      security keyword domain (EN+JA keywords), env_error_patterns (EN+JA),
      escalation caps per design §3.2.
- [x] `scripts/gen_agent_variants.py`: generates variant agent .md files (frontmatter
      model/effort overrides, body copied from base) from routing-policy.json;
      `--check` exits 1 on drift; generated variants are committed and in sync.
- [x] `.claude/settings.json` wires all three hooks (PreToolUse Task; PostToolUse Task
      sync + async cost logger).
- [x] `python3 scripts/checks.py` exits 0 (includes the new unit tests).

## Notes

(Append progress notes, decisions, and dead ends here while working. Newest last.)

### 2026-07-08 — Implemented, unit-tested, and verified end-to-end on live Claude Code

TDD: tests/test_router.py written first (26 tests), shown failing
(ModuleNotFoundError: _router), then implemented:

- .claude/hooks/_router.py — shared lib: NFKC/casefold normalization (Japanese
  full-width forms match keywords and fingerprints), policy load, domain classify,
  task fingerprint (variant-suffix stripped, §8), state store with 5-min
  fallback match + 7-day TTL prune, agent frontmatter reader.
- .claude/hooks/router_dispatch.py (Hook 1), verify_and_escalate.py (Hook 2),
  router_cost_logger.py (Hook 3); wired in settings.json (PreToolUse Task|Agent,
  PostToolUse sync verify + async cost logger).
- .claude/routing-policy.json — mode=full; security domain (EN+JA keywords) Opus-first;
  review domain (code-reviewer/spec-auditor/verifier) rung0=@sonnet (Sonnet 5),
  rung1=@opus; env_error_patterns EN+JA; caps per design §3.2.
- scripts/gen_agent_variants.py + 7 generated variants; freshness gate added to
  toolchain lint (router-variants-fresh), so checks.py/CI fail on drift.

Two implementation traps found and fixed (memoized in design §10.1 #6 and here):
1. The dispatch tool's stdin tool_name is "Agent" in v2.1 (matcher "Task" fires as
   an alias). Guarding on tool_name == "Task" silently disabled all three hooks.
   Fixed: matcher "Task|Agent" + hooks accept both; regression test added.
2. Hook scripts written by the agent's Write tool are mode 644; Claude Code runs
   them as commands, so they need chmod +x. Symptom is identical to trap 1:
   silent no-op.

Evidence:
- Unit: 26/26 router tests pass; full gates: "checks: all 5 enabled gate(s) passed"
  (94 tests incl. new suite; new lint gate router-variants-fresh PASS).
- E2E on live repo (headless probe session, claude -p): dispatching
  subagent_type=code-reviewer produced hooks.jsonl
  `router_dispatch action=rewrite requested=code-reviewer ->
  variant=code-reviewer@sonnet domain=review rung=0`, subagent ran on
  claude-sonnet-5 (resolved_model in router-cost.jsonl record, modelUsage in
  probe result), verification passed (`router_escalate action=pass`), state reset.
  Escalation path (exit 2 -> same-prompt re-dispatch -> upper rung) was proven on
  the identical mechanism in issue 0003 experiment B and is unit-tested here.

Status -> review: settings.json/hook changes are harness-critical; requesting
/review before /ship per M/L-tier flow.

### 2026-07-09 — Multi-agent review (code-reviewer/security-reviewer/spec-auditor), findings fixed

Background workflow orchestration (review-pipeline) stalled and failed after 6
retries / ~2h (scoping agent made no progress); fell back to direct parallel
Agent-tool dispatch of the three reviewers per the /review skill's base
procedure. All three reviewed the full diff (tracked + untracked files) against
design.md v0.3 and this issue's AC.

Findings (post adversarial self-check against the actual code):

- [P1, code-reviewer, CONFIRMED] `_router.load_state`'s fallback matcher keyed
  only on base-agent + 5-minute recency + "is escalating" — any unrelated
  dispatch to the same base agent within the window would hijack another
  task's rung and DELETE its state file, violating design §8's per-task
  isolation invariant. Reproduced live against the real hook subprocesses.
- [P1, spec-auditor, CONFIRMED] Hook 3's `verification` field was always null
  on success (Hook 2 clears state with no history entry on pass) and
  `failure_class` was never emitted at all (computed in Hook 2's state history,
  never read by Hook 3). Design §7's monthly review loops (false-escalation
  rate, $/success) depend on both fields.
- [P2, spec-auditor + code-reviewer, CONFIRMED] `max_attempts_per_rung` /
  `verification_failures_to_escalate` declared in routing-policy.json (design
  §3.2) but never read by any hook — dead config, silently ignored if tuned.
- [P3, security-reviewer, CONFIRMED] `gen_agent_variants.py` and
  `_router.read_agent_frontmatter`/`agent_path` built filesystem paths from
  policy-derived / subagent_type-derived names with no traversal guard — a
  crafted routing-policy.json or subagent_type containing `../` could
  write/read outside `.claude/agents/`. Low severity (requires an already-
  malicious checked-in policy file, or Claude Code accepting an unregistered
  subagent_type) but cheap and unambiguous to close.
- [P3, security-reviewer, not fixed — by design] Security-domain keyword
  matching (`exploit`/`脆弱性`/...) forces any dispatch to Opus regardless of
  the requested base agent — this is design §9's intentional "Opus-fixed +
  audit log, never deny" policy, not a bug. Noted as a cost-amplification
  surface in design §9.
- No P0s. Command-execution/ReDoS concerns (the `verify.type=="command"`
  subprocess path, env_error_patterns regex scanning) were checked and are
  NOT exploitable — static argv, no shell, no attacker-controlled format
  strings, bounded input size.

Fixes applied (all in this same diff):

1. Added `awaiting_redispatch` state flag: Hook 2 sets it immediately before
   an exit-2 redispatch instruction; Hook 1 clears it the moment any state is
   used for an actual dispatch. Fallback matching now requires the flag,
   shrinking the hijack window from "5 minutes, any sibling task" to "only
   the gap between Hook 2's redispatch instruction and Hook 1 consuming it".
2. Added a one-shot verdict file (`.claude/router-state/<session>/verdict-
   <agent_id>.json`), written by Hook 2 on both pass and fail, read-and-
   deleted by Hook 3 — decouples per-dispatch telemetry from the escalation
   state's lifecycle (which resets/deletes on success). `rung` in the cost
   log is now derived by resolving `variant` against the policy ladder
   directly (`_router.ladder_rung`), not read from state, so it's correct
   even for a successful dispatch whose state was just cleared.
3. Implemented `max_attempts_per_rung` / `verification_failures_to_escalate`:
   a `rung_attempts` counter (reset when rung changes) gates whether a
   capability failure retries the same rung or escalates. Defaults (1/1)
   preserve prior behavior exactly — verified by the full pre-existing suite
   passing unchanged.
4. Added `_router.safe_name()` / `gen_agent_variants.safe_name()` guards
   (reject any name that isn't its own basename) at every point an
   externally-influenced name becomes part of a filesystem path.

Evidence: 37/37 router tests pass (11 new regression tests added, incl. a
same-base-agent hijack reproduction that fails without the fix and passes
with it, a same-rung-retry test, Hook 3 pass/fail/rung-derivation tests, and
path-traversal rejection tests). `python3 scripts/checks.py`: all 5 gates
pass. design.md updated (§8.1, §7, §9, §11) with the review findings and the
fix rationale.

