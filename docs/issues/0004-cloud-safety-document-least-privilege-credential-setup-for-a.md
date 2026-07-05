---
id: 0004
title: Cloud safety: document least-privilege credential setup for agent sessions
status: open
priority: P3
labels: [harness, security]
depends: []
spec: 
assignee:
created: 2026-07-04
closed:
---

## Goal

Cloud safety: document least-privilege credential setup for agent sessions

## Context

pre_tool_guard.py now escalates destructive cloud-CLI commands (terraform destroy, aws/gcloud/az
deletes, kubectl delete on stateful resources), but regex gates on bash are inherently
bypassable (scripts, aliases, SDK calls from code). The robust layer is credentials: an agent
session should hold credentials that *cannot* destroy production even if a command slips
through. That guidance belongs in the harness docs, not in each engineer's head.

## Acceptance Criteria

- [ ] README gains a "Cloud safety" section covering: read-only / sandbox-account credentials
      for agent sessions (AWS profile with ReadOnlyAccess + scoped write role assumed only by
      humans; gcloud/az equivalents), and why hook regexes are a second line of defense, not
      the first.
- [ ] Guidance states the pattern for env separation (agent works against dev/sandbox project
      or account by default; prod credentials never exported into an agent session's shell).
- [ ] docs/README.ja.md digest updated with the same section.

## Notes

(Append progress notes, decisions, and dead ends here while working. Newest last.)
