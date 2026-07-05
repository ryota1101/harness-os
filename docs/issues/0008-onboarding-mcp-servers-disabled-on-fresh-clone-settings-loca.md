---
id: 0008
title: Onboarding: MCP servers disabled on fresh clone (settings.local.json is gitignored)
status: open
priority: P3
labels: [harness, docs]
depends: []
spec: 
assignee:
created: 2026-07-05
closed:
---

## Goal

Onboarding: MCP servers disabled on fresh clone (settings.local.json is gitignored)

## Context

Found in the 2026-07-05 harness audit. .mcp.json declares context7 and playwright,
but they are only enabled via `enabledMcpjsonServers` in .claude/settings.local.json,
which is gitignored — a fresh clone gets no MCP servers and no hint why. Decide:
either move `enabledMcpjsonServers` into the checked-in .claude/settings.json
(if the servers are safe/expected for every contributor), or document the
one-time enablement step in README's setup section.

## Acceptance Criteria

- [ ] A fresh clone either has the MCP servers enabled or README tells the user the exact step to enable them.
- [ ] The chosen path is deliberate (note in this issue why checked-in vs. documented-local was picked).

## Notes

(Append progress notes, decisions, and dead ends here while working. Newest last.)
