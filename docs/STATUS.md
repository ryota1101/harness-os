<!-- Keep under 60 lines. Rewritten via /status. Head is auto-injected at session start. -->

# Status

updated: 2026-07-06

## Now

- Harness hardening is DONE for this round (external review 78/100 — all 7 actionable
  points closed as issues 0009-0014 + docs; 0015 deferred with rationale).
  **Next milestone: prove the harness on a real application** — run one feature
  through the full L tier (/spec -> /design -> /work -> /review -> /ship).
- checks.py now runs 4 real gates: ruff check, ruff format --check, codemap
  freshness (content digest), harness tests (68 tests). CI = same command,
  CHECKS_STRICT=1.

## Next

- Build the first real app feature with the harness (proves S/M/L tiers, TDD flow,
  review stack). Issue 0001 (app toolchain entries) folds into this.
- Issue 0003 — router Phase 0: verify updatedInput/PostToolUse/variant-frontmatter behavior.
- Issue 0004 — least-privilege cloud credentials doc. Issue 0002 — ARCHITECTURE.md
  once real code exists. Issue 0015 — issue.py locking (only if parallel agents become real).

## Recently done

- 2026-07-06 — External review (78/100) fully triaged; 7 fixes shipped, one commit each:
  real gates: ruff + format + codemap digest in toolchain, CI strict on skipped tools (0010);
  Stop gate sees Bash-written files (`cat > app.py` now logged), CLAUDE.md states the
  block-once nudge semantics honestly (0011); parity test pins settings.json Read denies
  to PROTECTED_READ (0012); guard no longer trips on prose in commit messages/heredocs,
  and rm-in-$(...) is now denied (0009); evidence timestamps are aware UTC, parsed not
  string-compared (0013); SessionStart warns when a fail-open hook has crashed (0014);
  README concurrency claims toned down, tier table canonicalized to CLAUDE.md.
  Test suite 44 -> 68.
- 2026-07-05 — Audit follow-ups 0005-0008: log rotation + bounded stop-gate scans;
  issue.py lint (dangling/circular/duplicate deps); codemap content-digest freshness;
  MCP pre-approval in checked-in settings.json.
- 2026-07-05 — Guard-bypass audit: bash write/read spellings denied; force-push and
  rm -rf variants caught; Stop gate shipped; /go dispatcher; repo under git.
- 2026-07-04 — Cloud-CLI escalations; router design v0.2.
- 2026-06-12 — Harness scaffolded.

## Risks / Blockers

- The harness is still unproven on real application code — every gate has only ever
  gated the harness itself. First L-tier feature is the test.
- Router design depends on one unverified hook behavior (updatedInput rewriting Task
  subagent_type) — resolve via issue 0003 before building Hooks 1/2.
