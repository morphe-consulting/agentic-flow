<!-- executable-workflow:start -->
## Executable workflow adoption — 2026-09-11

Read `POLICY.md` for the shared development defaults.
This owner-approved adoption supersedes older workflow routing in this file: either
Claude or Codex implements; a fresh Codex/Astra session performs independent QA, with
fresh Claude fallback only on provider unavailability; the work tracker is the status
authority (revised 2026-12-17), and local sprint artifacts hold the plan and the evidence.
Preserve existing in-flight status data, project-specific schemas and writers until
a tested migration; a local status file is a generated mirror of the tracker, never a
second authority.
Keep this project's architecture, commands, account IDs, deployment restrictions,
and documentation source of truth. Humans retain merge and acceptance authority.
Read both AGENTS.md and CLAUDE.md when present. For BMAD skills use the ones installed
in this project (`.claude/skills`, `.agents/skills`) and apply this project's
`_bmad/custom` overrides. Only where the project has no BMAD skills at all, use the
workflow's copy at `skills`.
Use `agentic-flow qa <output.json> <prompt>` for independent code review.
When EXECUTABLE_QA_SESSION=1, review directly and never recursively launch QA.
<!-- executable-workflow:end -->
