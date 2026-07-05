# Architecture Decision Records (ADRs)

An ADR captures one architecturally significant decision: the context, the
options considered, the choice, and its consequences. ADRs are the project's
decision memory — they explain *why* the code looks the way it does, so
neither humans nor agents re-litigate or silently reverse settled decisions.

## When an ADR is REQUIRED

Write an ADR before implementing any of:

- A new dependency (library, framework, external service).
- A data schema or storage format (database tables, file formats, wire formats).
- A public API contract (endpoints, CLI surface, exported library interface).
- A security model change (authn/authz, secret handling, trust boundaries).
- A cross-module pattern (error handling, logging, concurrency, configuration).

Small, local, reversible choices do not need an ADR. When in doubt, ask:
"would a future agent need this context to avoid breaking something?" If yes,
write one.

## Statuses

`proposed | accepted | rejected | deprecated | superseded by ADR-NNNN`

- **proposed** — drafted, awaiting human decision. The only editable state.
- **accepted** — decided; binding on all future work.
- **rejected** — considered and declined; kept as a record so the option is
  not re-proposed without new evidence.
- **deprecated** — no longer applies (e.g. the module it governed is gone).
- **superseded by ADR-NNNN** — replaced by a newer decision; the new ADR
  links back here.

## Numbering

Files are `docs/adr/NNNN-kebab-title.md`, numbered sequentially from 0001.
Take the next free number. Parallel branches can mint the same number —
on merge conflict, the later-merged ADR renumbers (rename file, update `id`
references). Numbers identify, they do not rank.

## Immutability

Finalized ADRs (anything past `proposed`) are history, not documentation —
they are never edited. This is hook-enforced (`pre_tool_guard.py` denies the
write); the single exception is updating the status line to
`superseded by ADR-NNNN`. To change a decision, write a new ADR that
supersedes the old one. The trail of supersessions *is* the architectural
history.

## How to create one

Use the `/adr` skill: it interviews for context, drafts from
`docs/adr/template.md` with status `proposed`, and STOPS for human
acceptance. Acceptance is one of the five human gates and is never automated.

## Rule for agents

Before any architectural change (anything on the REQUIRED list above),
consult existing ADRs: `ls docs/adr/` and read any whose title touches the
area. An accepted ADR is binding. If the work conflicts with one, stop and
propose a superseding ADR instead of working around it.
