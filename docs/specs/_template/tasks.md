---
feature: <feature-kebab>
status: draft
created: YYYY-MM-DD
---

# Tasks: <feature name>

Tasks map 1:1 to issues: create each via `python3 scripts/issue.py new "<title>" --spec docs/specs/<feature-kebab>/requirements.md` and mirror `depends`.

<!-- One task = one /work session. Each must be independently verifiable: an objective acceptance check plus a command that proves it. -->

- [ ] T1: <description> | files: <paths> | depends: - | acceptance: <objective check> | verify: <command>
- [ ] T2: <description> | files: <paths> | depends: T1 | acceptance: <objective check> | verify: <command>
