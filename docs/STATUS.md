<!-- Keep under 60 lines. Rewritten via /status. Head is auto-injected at session start. -->

# Status

updated: 2026-07-05

## Now

- Hardening the harness itself. Model/effort router design is at v0.2
  (docs/specs/model-effort-router/design.md) — next concrete step is the Phase 0
  hook-mechanics PoC (issue 0003).
- Toolchain still unconfigured for the app stack (issue 0001), but checks.py now has
  one real gate: harness hook tests (tests/, stdlib unittest).

## Next

- Issue 0003 — router Phase 0: verify updatedInput/PostToolUse/variant-frontmatter behavior.
- Issue 0004 — document least-privilege cloud credentials for agent sessions.
- Write docs/ARCHITECTURE.md once real code exists (issue 0002).

## Recently done

- 2026-07-05 — Audit follow-ups 0005-0008 all closed, one commit each: JSONL logs
  rotate at 5 MB and stop_gate scans bounded files, with last-checks.json documented
  global-by-design (0005); issue.py lint catches dangling/circular/duplicate deps and
  ready/brief warn on stderr (0006); codemap freshness is a content digest — mtime
  lies on checkout — and CI now hard-gates it (0007); MCP servers pre-approved in
  checked-in settings.json, v2.1.196 trust caveat in README (0008). Filed 0009:
  guard false-positives on dangerous strings in inert text (hit it live while
  committing). Test suite 26 -> 44.
- 2026-07-05 — Guard-bypass audit verified by probe, then fixed: bash spellings of
  protected writes/reads (>>, tee, sed -i, dd of=, cat/source on secrets) now denied;
  force-push (-f / flag-after-branch), rm -rf home/root variants, checkout -- .
  caught; notify.py AppleScript escaping; µs timestamps close the stop-gate same-second
  gap.
- 2026-07-05 — Stop gate shipped (hooks/stop_gate.py): ending a turn after code edits
  requires a passing full checks.py run (rule 4, now deterministic). post_edit logs edits,
  checks.py records outcomes, bash audit enriched with session/cwd. /go dispatcher skill
  added as single entry point. 15 hook tests enabled as checks.py's first real gate.
  Repo now under git (baseline + feature commits).
- 2026-07-04 — pre_tool_guard.py now escalates destructive cloud-CLI commands (terraform
  destroy/auto-approve apply, aws/gcloud/az deletes, kubectl delete on stateful resources,
  helm uninstall, docker prune -a); fixture-tested.
- 2026-07-04 — Router design reworked to v0.2: failure triage (environment vs capability vs
  verifier error) to prevent false escalations; effort ladder via agent-variant frontmatter;
  correction layer moved SubagentStop -> PostToolUse(Task). Moved into docs/specs/.
- 2026-06-12 — Harness scaffolded: hooks, toolchain manifest, issue CLI, checks runner,
  codemap, skills, subagents, workflows.

## Risks / Blockers

- Router design depends on one unverified hook behavior (updatedInput rewriting Task
  subagent_type) — resolve via issue 0003 before building Hooks 1/2.
