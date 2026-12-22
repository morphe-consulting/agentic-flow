---
name: agentic-flow
description: Apply the agentic-flow development workflow to current or new projects, configure Claude and Codex parity, and hand independent code review to Codex/Astra. Use for project setup, implementation workflow, or QA handoff; ordinary read-only questions do not require setup.
---

Read `~/.local/share/executable-workflow/POLICY.md`.

For a new project, run `afp workflow init <absolute-project-root>` before
implementation. Existing project context and customizations are preserved. Use
the BMAD skills installed in the target project (`.claude/skills`, `.agents/skills`)
and treat that set as complete; only where the project has no BMAD skills at all, use
the copy beside this skill. Resolve project-root to the actual target, never to the
shared skill directory.

Either tool can implement. After implementation and relevant checks, run
`afp workflow review <absolute-output.json> <review-prompt>` from the project.
Supply exact review scope, acceptance criteria, test evidence, and rework count.
Inspect both exit status and the JSON verdict; only a successful APPROVE passes.
When AGENTIC_FLOW_REVIEW_SESSION=1 (or EXECUTABLE_QA_SESSION=1), review directly; never call this runner recursively.

For a native automated loop, select the developer with
`afp workflow loop <project> --dev claude` or `--dev codex`. This only
configures the loop. Validate and explicitly start it with bmad-loop separately.
Review uses a separate Codex-first stage, with fresh Claude/Opus fallback only
on provider unavailability. Rejections never trigger provider switching. A missing sprint plan is a readiness
gap to resolve through planning, not a reason to fabricate sprint state.

Do not import ExecutableOS's project IDs, stack commands, or historical status data.

For enforced terminal task gates, use `agent`: /build starts double-blind grooming,
/next advances TDD/build/checks/QA, and /loop runs the assisted sequence. RW-3
returns work to split/discovery; /regroom records the resolution before restart.
