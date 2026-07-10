<!-- Keep under 60 lines. Rewritten via /status. Head is auto-injected at session start. -->

# Status

updated: 2026-07-09

## Now

- **Model/effort router is LIVE (mode=full), reviewed, findings fixed, and
  ready for /ship** — issue 0016 in `review`, awaiting the human /ship gate
  (CLAUDE.md rule 10; not auto-mergeable). Multi-agent review (code-reviewer/
  security-reviewer/spec-auditor) found and fixed 2 P1s (cross-task state
  hijack in the fallback matcher; Hook 3 verification/failure_class fields
  broken) + 1 P2 (two escalation caps declared but unread) + 2 P3s (path
  traversal in name-derived paths, fixed; keyword-forced Opus cost exposure,
  by design, not fixed). 37/37 router tests pass, full checks.py green,
  re-verified live end-to-end after the fixes (router-cost.jsonl now shows
  correct verification="pass").
- checks.py runs 5 real gates: ruff check/format, codemap freshness,
  router-variants freshness, harness tests (105 tests). CI = same command.

## Next

- **Human /ship approval for issue 0016** (settings.json/hooks diff —
  harness-critical, needs explicit sign-off per CLAUDE.md's pre-merge gate).
- Build the first real app feature with the harness (proves S/M/L tiers, TDD
  flow, review stack). Issue 0001 folds into this; router-cost.jsonl baseline
  accumulates as a side effect.
- Issue 0004 — least-privilege cloud credentials doc. Issue 0002 —
  ARCHITECTURE.md once real code exists. Issue 0015 — issue.py locking.

## Recently done

- 2026-07-09 — Router diff reviewed (3 agents, direct parallel dispatch after
  the review-pipeline workflow stalled/failed on scoping). Fixed: state-store
  fallback now gated by an `awaiting_redispatch` token (was hijacking/
  deleting unrelated tasks' escalation state); Hook 3 telemetry now sourced
  from a one-shot verdict file instead of the (often already-cleared) state
  history; `max_attempts_per_rung`/`verification_failures_to_escalate` now
  load-bearing; path-traversal guards on all name-derived agent file paths.
  11 new regression tests (26 -> 37 router tests).
- 2026-07-08 — Router implemented and live (0016): Hooks 1-3, routing-
  policy.json (EN+JA), gen_agent_variants.py + 7 variants, toolchain
  freshness gate. Two traps found: stdin tool_name is "Agent" not "Task";
  hook scripts need chmod +x — both fail silently.
- 2026-07-08 — Router Phase 0 verified on real Claude Code v2.1.202 (0003,
  done): updatedInput rewrite, exit-2 re-dispatch, variant frontmatter all
  confirmed working. Design doc -> v0.3.
- 2026-07-06 — External review (78/100) triaged; 7 fixes shipped (0009-0014).
- 2026-07-05 — Audit follow-ups 0005-0008; guard-bypass audit; Stop gate.

## Risks / Blockers

- The harness is still unproven on real application code — every gate has
  only ever gated the harness itself. First L-tier feature is the test.
- Router's fallback state matcher is narrowed but not fully exclusive: two
  concurrently-escalating tasks on the same base agent, both awaiting
  redispatch, could theoretically cross-match (design §11 item 5) — no known
  trigger path yet, documented as an accepted residual risk.
- Router review-domain verifier is shallow (content length only) until real
  app domains (coding w/ checks.py) come online with the first app feature.
