# Adapter: development tooling = agentic-flow workflow

How the Development phase's rules are carried out on a developer's machine today. If the tooling
changes, this file is rewritten and `process/` is not. Checked against the tooling on 2026-12-21.

## Where it lives

- Source: `workflow/` in this repository (it was the separate `executable-workflow` repository until
  2026-12-21). The command is `agentic-flow` (`afp workflow` runs the same tool); `executable-workflow` still
  works, for repositories set up before the rename.
- `POLICY.md` there is the policy every agent session reads. Each project's `CLAUDE.md` and `AGENTS.md`
  carry a short adoption block that points at it. **This file summarizes; `POLICY.md` is the source.**
- `~/.local/share/agentic-flow` is a link to the source; installed hooks and skills use it. The same
  link exists under the earlier name. State is in `~/.local/state/agentic-flow`, or in
  `~/.local/state/executable-workflow` on a machine set up before the rename.

## Process rule → how it is done

| Rule in `process/development.md` | Tooling |
| --- | --- |
| Set a project up for the process | `agentic-flow init <project-root>`, once, when neither `.agentic-flow.json` nor `.executable-workflow.json` is there |
| Two blind grooming passes, reconciled on evidence | The `agent` terminal (`/build`), or the shared grooming skills; results kept outside the project until both finish |
| Tests sized to the change, before a push | `agentic-flow test-tier run` from a pre-push hook (lefthook); thresholds and commands in the project's `.test-tiers.json`; `test-tier pr --pr N` for a commit made on the code host |
| Independent review in a fresh read-only session | `agentic-flow qa <output.json> <prompt>`, run from the project directory |
| Rework count and the recovery round after R3 | Tracked by the terminal's task ledger in the state folder |
| Merge record and retiring working copies | Local merge evidence, then `agentic-flow worktree-cleanup --apply`; an hourly sweep retries |
| Automated build loop | `agentic-flow loop <project-root> --dev claude|codex`; run `bmad-loop validate` first. New loops start assisted |

## Rules specific to this tooling

- **Who grooms.** One blind grooming pass on Claude and one on Codex (decided 2026-12-17).
- **Who builds and who reviews.** Either Claude or Codex may build. Review prefers a new Codex session
  (the newest astra model, high effort) even when Codex built; a new Claude session is used only when Codex is
  unavailable. A rejection or a malformed review never switches reviewer.
- **Build and review models (decision 124).** The models and efforts chosen at set-up (`models` in the
  settings) are used: the builder's through `.bmad-loop/policy.toml`, the reviewer's read by the review
  from the settings file. Without a choice, review stays on the newest Codex astra at high effort.
- **Models follow the newest version (decision 137).** The settings name Claude's aliases (`opus`,
  `sonnet`, `haiku`, `fable`), which Claude Code resolves, and Codex tiers (`astra`, `sol`, `luna`),
  which the workflow resolves against Codex's own model list (`afp workflow models`). A full model
  name in the settings pins that version. Keep Claude Code and Codex themselves up to date: a new
  model is only reachable from a version of the tool that knows it.
- **Delegated work runs on Sonnet.** Every subagent, background task and helper is launched with the
  smaller model named explicitly; only the interactive session may run on a larger one.
- **Subagent briefs end with the pacing sentence** given in `POLICY.md`. It does not apply to the
  independent review or the blind grooming passes.
- **Working copies** go under `~/code/.worktrees/<repository-name>/` or the repository's
  `.claude/worktrees`, never beside client folders and never in `/tmp`.
- **Status.** The work tracker is the authority (decision 78). A project's `sprint-status.yaml` is a
  generated mirror; only its generator writes it.
- **Secrets.** Sessions do not read `.env` files or `secrets/` for routine work.

## Older tooling in the same code folder

- `bmad-loops`: a plugin with the earlier loop commands (last changed 2026-08-25). Superseded by
  this workflow.
- `bmad-align`: a tool to check a project's setup against the loops spec, with that spec in
  `spec/LOOPS-PROCESS.md` (last changed 2026-08-24). Its README calls it a draft that was never run on
  a real repository. The spec is where several rules above came from; where it and `POLICY.md` differ,
  `POLICY.md` wins.
