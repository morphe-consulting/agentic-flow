# Story 0a: a worktree gets the project's skills at session start

Repository: `morphe-consulting/agentic-flow`. Base: `main` at `16e1d14`. Depends on nothing.
Origin: owner, 2026-12-21: worktrees must keep BMAD for both Claude and Codex, and the linking happens
at session start (chosen over a git hook). See `docs/stories/README.md` for the findings behind it.

## Why

`init` links skills into a project's `.claude/skills` and `.agents/skills` as untracked links. A linked
git worktree of that project has none of them. Today the machine-wide links in `~/.claude/skills` and
`~/.agents/skills` cover the gap; Story 0c removes those. Claude Code 2.1.277 and later falls back to the
main checkout's project skills in a worktree with no `.claude/skills` folder, but Codex documents no
such fallback and bmad-loop reads `.agents/skills`. Nothing in this workflow creates the worktrees work
is done in (bmad-loop, Claude Code's `--worktree` and the agents do), so the one place that sees every
session is the workflow's session hook, `workflow/session_hook.py`, which the machine set-up registers
for both Claude and Codex.

This story is additive: it removes nothing and is safe while the machine-wide links still exist.

## Scope

In: `workflow/session_hook.py`, a new `workflow/tests/test_session_hook.py`, `workflow/README.md` (the
hook's description), one decision-log line. Four files.

Out: removing the machine-wide links (0c). The wording of policy and instructions (0b). Cloud sessions:
`workflow/cloud/hook.sh` calls the same script, and W1 makes it do nothing there. Clones (a fresh clone
is a main checkout; it gets its skills from `init`).

## Acceptance criteria

W1. **When it acts.** On `SessionStart` only, and only when all hold: the session's working directory
is inside a linked git worktree (its git directory differs from the repository's common directory); the
repository is not bare; the main checkout holds `.agentic-flow.json` or `.executable-workflow.json`;
the session is not an independent review session (`EXECUTABLE_QA_SESSION` or
`AGENTIC_FLOW_REVIEW_SESSION` is `1`); it is not a cloud session (`CLAUDE_CODE_REMOTE` is `true`);
`AGENTIC_FLOW_WORKTREE_SKILLS` is not `0`. In every other case it creates, changes and removes nothing.

W2. **What it links.** For each of `.claude/skills` and `.agents/skills`: for every entry of that folder
in the main checkout that contains a readable `SKILL.md` (following links), if the worktree has nothing
at that name, a symlink is created at the worktree's root pointing to the main checkout's entry by
absolute path. The folder is created if needed. An entry the worktree already has, of any kind
(tracked, untracked, a dangling link), is never replaced, changed or removed.

W3. **Never committed by accident.** Each name it links is listed in the repository's local exclude
file (`info/exclude` in the common git directory) as `/.claude/skills/<name>` or `/.agents/skills/<name>`,
once, with the file's existing lines kept as they are. After the hook runs, `git status --porcelain` in
the worktree lists none of the links it made. Tracked files are unaffected.

W4. **It cannot break or slow a session.** Whatever goes wrong (git missing, not a repository, no
permission, a read-only file system, an unexpected layout), the hook exits 0 and prints exactly the
context it prints on the base revision. The linking makes no network call and gives up after 2 seconds.

W5. **The hook's output is unchanged.** For the same inputs and environment, the JSON the hook prints is
byte for byte what the base revision prints, whether or not it linked anything.

W6. **Idempotent.** A second session start in the same worktree changes nothing: no link, no line in
the exclude file.

W7. **Stated contract.** The script's docstring and `workflow/README.md` say what it now writes, where,
and how to switch it off.

W8. **Checked on a real machine.** Evidence, not a unit test, on the runner machine with the
machine-wide links temporarily moved aside for the test: in a new worktree of a set-up project, a Claude
session and a Codex session are started; for each, record whether the BMAD skills are available in that
first session or only from the next one, and that `git status` is clean. The result decides whether a
follow-up is needed before 0c.

## Open points for grooming

- Whether a skill linked during `SessionStart` is seen by that same session, in Claude Code and in
  Codex. W8 measures it; the answer may change what 0c must check.
- Whether the Codex session hook runs with permission to write in the worktree under the sandbox modes
  the workflow uses.

## Planned tests

`workflow/tests/test_session_hook.py`, running the script as a subprocess against temporary git
repositories: a linked worktree of a set-up project (links made in both trees, exclude lines added, status
clean, output equal to the base text); a main checkout, a non-git folder, a bare repository, a project
not set up, a review session, a cloud session and the off switch (nothing created in each); an existing
tracked, untracked and dangling entry (left alone); a main-checkout entry without `SKILL.md` (not
linked); a read-only worktree (exit 0, same output); a second run (no change).

## Verification commands

`cd workflow && python3 -m unittest discover -s tests -p 'test_*.py'`
(In a container whose home folder is `/root`, `test_no_machine_specific_home_paths_are_tracked` fails
on the base revision too; that one failure is the expected baseline there.)
