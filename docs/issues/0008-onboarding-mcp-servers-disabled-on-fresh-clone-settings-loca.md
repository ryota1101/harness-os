---
id: 0008
title: Onboarding: MCP servers disabled on fresh clone (settings.local.json is gitignored)
status: done
priority: P3
labels: [harness, docs]
depends: []
spec: 
assignee:
created: 2026-07-05
closed: 2026-07-05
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

- 2026-07-05 — Decision: checked-in. Added `enabledMcpjsonServers: [context7,
  playwright]` to .claude/settings.json, emptied the duplicate in
  settings.local.json, documented enablement in README "MCP" section.
  Why checked-in over documented-local: solo repo, both servers are part of the
  harness design (README explains why each earns its place), and a declarative
  reviewable line beats a per-machine interactive step.
  Spec caveat verified against https://code.claude.com/docs/en/settings (via
  claude-code-guide + WebFetch): since v2.1.196 the key is honored from
  checked-in settings only after the folder is trusted; in an untrusted folder
  only user/local settings count (anti-supply-chain boundary). Fallback in the
  worst case is the interactive .mcp.json approval prompt, so the checked-in
  entry is at worst harmless — README documents that path too.
  Rejected: a bootstrap script writing settings.local.json — it would mechanize
  clicking through a consent gate and add machinery where one declarative line
  suffices.
