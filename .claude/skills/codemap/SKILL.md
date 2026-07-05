---
name: codemap
description: Regenerate docs/codemap.json and reconcile docs/ARCHITECTURE.md with reality. Use after adding, moving, or deleting modules/files, when SessionStart reports the codemap stale, or when 'scripts/codemap.py --check' fails.
allowed-tools: Bash(python3 scripts/codemap.py *)
---

Two artifacts, two owners: `docs/codemap.json` is generated (this skill
regenerates it); `docs/ARCHITECTURE.md` is human-curated invariants and
boundaries (this skill only reconciles it against reality, carefully).

## Procedure

1. If `docs/codemap.json` exists, note its current stats (file count,
   language breakdown) before regenerating.
2. Run `python3 scripts/codemap.py`.
3. Report the stats delta: files added/removed/moved, symbol count changes,
   language stat shifts. "No delta" is a valid, useful result.
4. Read `docs/ARCHITECTURE.md` and diff its claims against the fresh codemap:
   - Do the modules it names still exist at the stated paths?
   - Do described boundaries ("X never imports Y", "all Z goes through W")
     still match the file inventory and symbols?
   - Is anything significant in the codemap entirely absent from
     ARCHITECTURE.md?
5. Classify each drift and act accordingly:
   - **Small factual fix** (renamed file, moved directory, new module that
     fits an existing boundary): apply the edit to ARCHITECTURE.md directly
     and list each change made.
   - **Boundary or invariant change** (a stated rule no longer holds, a new
     dependency direction, a module that bypasses a described seam): STOP.
     Present the evidence (codemap entries, file paths) and ask the human —
     these are architecture decisions. If the human confirms the change is
     intentional, point them at /adr to record it; do not silently rewrite
     the invariant.
6. Verify: `python3 scripts/codemap.py --check` must exit 0 before reporting
   success.

## Failure behavior

- `codemap.py` errors: show stderr verbatim and stop — do not hand-write
  codemap.json.
- ARCHITECTURE.md missing: report it; propose a skeleton but let the human
  approve its contents (it is the human-curated half).
- Uncertain whether a drift is factual or architectural: treat it as
  architectural and ask.

## Report

Evidence, not claims: the `--check` exit status, the stats delta, the list of
ARCHITECTURE.md edits applied, and any open questions raised to the human.
