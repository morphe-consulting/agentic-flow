# Story 0: BMAD's skills belong to the project, not the machine

Repository: `morphe-consulting/agentic-flow`. Base: `main` at `16e1d14`.
Origin: owner, 2026-12-21. Both blind grooming passes on Story A found that a BMAD 7 project would
still run the BMAD 6 skills; the owner asked for that to be fixed and approved this story's direction,
including its one side effect (a folder never set up with the workflow loses the `/bmad-*` skills).

## Why

The machine set-up (`manage.py globals`) links every skill in `workflow/skills`, 77 of them BMAD 6
skills, into `~/.claude/skills` and `~/.agents/skills` (`workflow/manage.py:455-458` at the base). In
Claude Code a personal skill takes precedence over a project skill of the same name. So on any machine
that has run the set-up, `/bmad-build-auto` in a project loads the machine's BMAD 6 copy whatever the
project itself carries. Two versions of BMAD cannot sit side by side on one machine, and a project
that installs BMAD 7 does not get BMAD 7's skills.

Three texts reinforce this: the block `init` writes into each project's `AGENTS.md` and `CLAUDE.md`
("For shared BMAD skills prefer `<shared>/skills`", `manage.py:190-191`), `workflow/POLICY.md:43-44`
("Use the shared skill baseline ... when a same-named local skill differs"), and
`workflow/skills/agentic-flow/SKILL.md:8-11`.

`init` already links every skill into each project (`manage.py:399-408`), so a project that was set up
has its own links and does not need the machine's.

## Scope

In: `workflow/manage.py` (`globals_setup`, `instructions`), `workflow/POLICY.md`,
`workflow/skills/agentic-flow/SKILL.md`, `workflow/AGENTS.md` and `workflow/CLAUDE.md` (the block this
repository carries for itself), `workflow/tests/test_manage.py`. Six files, plus one decision-log line.

Out, each needing its own story if wanted:
- Anything about BMAD 7 (Stories A and B).
- `workflow/terminal/bmad-context.py`, which loads BMAD 6 skills from the shared folder for the `agent`
  terminal's discovery and party modes whatever the project carries.
- The cloud plugin: its skills are namespaced (`agentic-flow:bmad-...`) and do not collide.
- Rewriting the block in client repositories: each gets the new wording the next time it is set up.

## Acceptance criteria

S1. **The machine set-up no longer makes BMAD skills personal.** After `globals_setup`, `~/.claude/skills`
and `~/.agents/skills` hold links to this workflow's own skills (those in `workflow/skills` whose name
does not start with `bmad`) and to none whose name starts with `bmad`.

S2. **Links it made before are removed; nothing else is.** A link under `~/.claude/skills` or
`~/.agents/skills` whose name starts with `bmad` is removed only if it is a symlink whose target lies
in a checkout folder this installer recorded, or goes through one of its install links (the same
ownership rule `own_link` uses today). A real folder, a file, a link to anywhere else, and any entry
whose name does not start with `bmad` are left exactly as they are. Each removal is recorded by the
writer so the backup manifest lists it.

S3. **A project that was set up keeps working.** After S1 and S2 on a machine, a project previously
initialised by `init` still has its `.claude/skills/bmad-*` and `.agents/skills/bmad-*` links, and they
resolve. `init` on a project is unchanged except for the wording in S4.

S4. **The texts say "the project's own".** The block `init` writes, `POLICY.md` and the workflow's skill
tell an agent to use the BMAD skills installed in the project and no longer to prefer a shared copy
when a same-named local skill differs. The wording does not name a BMAD version. `workflow/AGENTS.md`
and `workflow/CLAUDE.md` match what `instructions()` generates.

S5. **Imported skills are unchanged.** `workflow/imported-skills` are still linked into `~/.agents/skills`
as before.

S6. **Idempotent and reversible.** A second `globals_setup` makes no changes. The removed links are
restorable from what the writer recorded.

S7. **Checked on a real machine before it is applied.** Evidence, not a unit test, on the runner machine:
for each recorded project, the count of `bmad-*` links under its `.claude/skills` and whether they
resolve, before the set-up is run there. A project without them is set up (`afp project setup`) first.

## Open point for grooming

Whether Codex resolves `~/.agents/skills` ahead of a project's `.agents/skills` the way Claude Code does
for `~/.claude/skills`. The story removes the machine's BMAD links from both either way; the answer
only affects how the risk is described.

## Planned tests

`workflow/tests/test_manage.py`: after `globals_setup` no `bmad*` link exists in either personal folder
and the workflow's own skills are linked; a pre-existing owned `bmad*` link is removed and recorded;
a real folder, a foreign link and a non-`bmad` entry survive; imported skills are linked; second run
changes nothing; `instructions()` output contains the new sentence and not the old one; the repository's
own `AGENTS.md` and `CLAUDE.md` equal the generated block.

## Verification commands

`cd workflow && python3 -m unittest discover -s tests -p 'test_*.py'`
(In a container whose home folder is `/root`, `test_no_machine_specific_home_paths_are_tracked` fails
on the base revision too; that one failure is the expected baseline there.)
