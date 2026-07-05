# Learnings

Curated log of durable lessons from this codebase. Entries are added ONLY via
/learn with human approval — agents propose, the human curates.

Format per entry:

```
### YYYY-MM-DD — <title>
**Learning**: <the lesson, one sentence>
**Why**: <what happened that taught it>
**Apply**: <concrete rule or action going forward>
```

Recurring learnings get promoted out of this file: into CLAUDE.md if guidance,
or into a hook/script if it must always hold (deterministic beats advisory).

---

<!--
### 2026-06-12 — Lockfiles must never be hand-edited
**Learning**: Editing a lockfile by hand always desyncs it from the manifest.
**Why**: An agent "fixed" a version conflict by editing the lockfile directly; install broke on CI.
**Apply**: Regenerate lockfiles via the package manager only. Promoted to a deterministic deny in pre_tool_guard.py.
-->
