# Plan: one repository, on BMAD 7, public

Status: approved by the owner 2026-12-21. Stage 1 is in `workflow/`; nothing uses it yet.

## Goal

One public repository (`morphe-consulting/agentic-flow`, named `agentic-flow-process` until 2026-12-21) that `npx @morphe-consulting/agentic-flow`
installs from, with the development workflow inside it and the BMAD Method installed by BMAD's own
installer instead of copied in. `executable-workflow` is then archived with a pointer here.

## What moves, what is dropped

| From executable-workflow | Becomes | Note |
| --- | --- | --- |
| `manage.py`, `paths.cjs`, `requirements.txt` | `workflow/` | commands renamed in stage 3 |
| `terminal/`, the review runner, `relay.py`, `session_hook.py`, `worktree-cleanup.cjs` | `workflow/` | unchanged |
| `POLICY.md`, `QA-RECOVERY.md`, `TERMINAL.md` | `workflow/` | client names removed from `TERMINAL.md` |
| `tests/` | `workflow/tests/` | client paths in two tests replaced by made-up ones |
| The `executable-workflow` skill and the other skills of our own | `workflow/skills/` | a handful of files |
| `skills/bmad-*` (1,125 files), `baseline/_bmad/`, `imported-agents/bmm-*` | dropped | installed per repository by `npx bmad-method install` or `update` (BMAD 7) |
| `imported-skills/frontend-design`, `imported-agents/code-simplifier.toml` | `workflow/third-party/` | Apache 2.0, with their notices |
| `projects.json`, `legacy-migration.json`, `rollout-summary.json`, `backups/` | dropped | the owner's own estate records: kept privately, never published |

`THIRD_PARTY_NOTICES.md` comes across, shortened to what is still copied.

## Stages (each its own pull request, each leaving the bots working)

1. **Bring the workflow in (done).** A copy of executable-workflow in `workflow/`, without the owner's
   estate records, with its tests giving the same results as in the old repository. Nothing uses it
   yet: the installer and the bots still use the old clone.
   - **1b. The cleanup tool (done).** `worktree-cleanup.cjs` and its tests are in the copy. Its list of
     repositories is no longer in the code: it is read from the owner's own file,
     `worktree-cleanup-allowlist.json`, which only the owner may write (decision 129). At stage 3 the
     owner's current list is written to that file on the runner machine before the switch.
2. **One name, then switch the machine over** (owner, 2026-12-21: this comes before BMAD 7). In steps,
   each its own pull request:
   - **3a (done).** `afp workflow <sub>` runs the workflow in `workflow/` of this clone
     (`review`, `review-file` and `cleanup` are the new names of three of its commands). Nothing calls
     it yet.
   - **3b (done).** The workflow accepts the agentic-flow names for its environment settings
     (`AGENTIC_FLOW_HOME`, `_STATE_DIR`, `_CODE_ROOT`, `_CODEX_BIN`, `_CLAUDE_BIN`,
     `_REVIEW_SESSION`, `_TERMINAL_ACTIVE` and the model tiers); the old `EXECUTABLE_*` name wins when
     both are set, so a machine set up earlier behaves as before. A repository newly set up gets
     `.agentic-flow.json`; one that has `.executable-workflow.json` keeps it, and either counts.
     Not renamed yet, on purpose: the folders `~/.local/state/executable-workflow` and
     `~/.local/share/executable-workflow`. They are written into about fifty places, the cleanup tool
     refuses any linked path (so a link cannot bridge the two names), and the tests that cover them
     do not all run outside the owner's machine. They move in 3e, on that machine, with its tests.
     The Claude Agent SDK lookup (`EXEC_TEAM_DIR`) moves to 3d.
   - **3c (done).** The Claude plugin for cloud sessions is in this repository as `agentic-flow`
     (`.claude-plugin/marketplace.json` at the root, the plugin itself in `workflow/`). Its cloud
     start-up, session hook, question guard, Codex sign-in guard and BMM subagents were found only in
     the installed copy of the old plugin (their source repository had been deleted) and were
     recovered from it. The skill is `agentic-flow`; `executable-workflow` forwards to it. In a cloud
     session `afp workflow <command>` works, and `executable-workflow <command>` stays as a forwarder.
     The owner adds this repository as a plugin marketplace in claude.ai and removes the old one.
   - **3d (done).** The installer uses `workflow/` in this clone and clones nothing else
     (`dev_tooling.repo` is gone; `dev_tooling.path` is only for a machine that keeps the workflow
     elsewhere). A machine whose install link still points at the earlier, separate checkout keeps
     using that checkout, for `afp install`, `afp project setup` and `afp workflow`, until the switch:
     setting the workflow up from another folder is what re-points the machine's hooks. The Claude
     Agent SDK is a declared dependency of `workflow/` (`npm install` there, offered by the
     installer) and is still found in an exec-team checkout when there is one. Not renamed yet: the
     tool's id in the settings and the adapter file (`executable-workflow`), which the bots read live;
     they change with the switch.
   - **3e. The switch, on the runner machine, outside working hours** (command built; run by the
     owner). `afp workflow switch --check` reports what it would do and changes nothing; `afp workflow
     switch` then writes the owner's cleanup list from the earlier checkout's own code (only if the
     file is not there yet), runs the machine set-up from `workflow/`, which re-points the install
     link, the session hooks, the skill links and the commands and backs up what it replaces, and
     checks the result. `afp workflow switch --undo` points the machine back and runs the earlier
     checkout's set-up. The uncommitted policy edits found on the runner machine were brought into
     `workflow/` first (decision 134). Still under their old names afterwards, as a separate step:
     the two folders in `~/.local`, the tool's id in the settings and the adapter file.
3. **Publish.** Fresh history (one clean commit), repository made public, branch protection on `main`,
   `executable-workflow` archived with a pointer. npm 2.0.0. BMAD 6.11's copies ship as they are (MIT,
   with their notices).
4. **BMAD 7, afterwards.** `afp project setup` runs `npx bmad-method install`, pinned to a version
   recorded in the settings, then applies our overrides. **Stage 1 is built (2026-12-21, decision 144):**
   opt-in through `bmad.version`, for a repository with no BMAD yet; the workflow's `init` recognises a
   BMAD 7 install by its `skills-lock.json`, leaves BMAD's skills alone and writes the mandatory
   independent review into both of BMAD 7's review sets (`quick_lenses`, `thorough_lenses`). Still to
   do: bmad-loop 0.13 checked with `bmad-loop validate`, the BMAD 7 skills in the cloud plugin, the
   references to retired skills in the policy and the terminal, moving a BMAD 6 repository over, and
   the pilot. Measured on a scratch copy of ExecutableOS
   (2026-12-21, bmad-method 7.2.1): the installer puts 29 skills in `.agents/skills/`, links them into
   `.claude/skills/`, writes `skills-lock.json`, replaces the 18 BMAD 6 skills that share a name, and
   leaves the other BMAD 6 skills and `_bmad/` in place; removing those is a separate "bmad setup"
   conversation in an agent. The skills with no BMAD 7 successor (spec, sprint planning and status,
   correct-course) can therefore stay as our own copies; the owner decides from the pilot. The pilot
   is ExecutableOS, after its move to ClickUp as the record of story status (its status generator runs
   a script inside the BMAD 6 sprint-planning skill; ExecutableOS card `1k5dyh5xf65`).

## Names after stage 2 (owner, 2026-12-21: one name, no second one to maintain)

| Today | Becomes | Old name kept for one release as |
| --- | --- | --- |
| Claude plugin `executable-workflow` | `agentic-flow` | an alias plugin that forwards |
| Skill `executable-workflow:executable-workflow` | `agentic-flow:workflow` | forwards |
| Skills `executable-workflow:bmad-*` | BMAD 7's own names, as its installer installs them | the skill map in the migration notes |
| Command `executable-workflow <sub>` | `afp workflow <sub>` (`afp review` for the independent review) | a forwarding command |
| `.executable-workflow.json` in a repository | `.agentic-flow.json` | read if the new file is absent |
| `EXECUTABLE_*` environment variables | `AGENTIC_FLOW_*` | read if the new one is unset |
| `~/.local/state/executable-workflow/` | `~/.local/state/agentic-flow/` | moved once by `afp update` |
| "Executable workflow" in policy and prompts | "agentic-flow workflow" | - |

Executable and Executable OS remain the product's names; they are no longer the name of this tooling.

## Still open

- Done 2026-12-21: `workflow/cloud/legacy-homes` is gone. A cloud session reads the home folders that
  older repositories name from those repositories' own instruction files (decision 141).
- Five of the workflow's test files have failures in a clean cloud workspace, the same ones in the old
  repository (they expect tools and state of the owner's machine). They are to be made self-contained
  before stage 4.

## Risks

- **The bots read the old clone live.** Stage 3 is the only step that changes what they run; it is
  one command and can be undone by re-running `globals` from the old clone.
- **BMAD 7 changes skill names.** A repository half-migrated would have prompts naming skills it no
  longer has; hence one project at a time, with the config check reporting each repository's version.
- **Fresh history** needs a one-time `git fetch && git reset --hard origin/main` on every existing
  clone, including the runner machine's, done outside working hours.
