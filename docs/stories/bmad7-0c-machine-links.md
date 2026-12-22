# Story 0c: the machine-wide BMAD skill links are retired by an explicit command

Repository: `morphe-consulting/agentic-flow`. Base: `main` at `91b0a20` (0b, 0d1, 0d2a and 0d2b merged).
It builds on 0d1's `skills_report` and Terms, and on the record opened before the first change
(`Writer.reserve`, 0d2a). `workflow/manage.py` function names below are at the base revision.

## Why

`globals_setup` links every skill of the workflow into `~/.claude/skills` and `~/.agents/skills`
(`workflow/manage.py`, the loop over `ROOT/'skills'`). Claude Code gives a personal skill precedence over
a project skill of the same name, so a project that carries its own BMAD skills (0d2a, 0d2b), and later a
BMAD 7 project, still runs the machine's BMAD 6 copy. The links have to go, but only once every project
this machine works on carries its own.

## Owner decisions that apply

From 2026-12-21:
- BMAD's skills belong to the project, not the machine. A folder never set up with the workflow loses
  the `/bmad-*` skills.
- The machine-wide links are removed only by an explicit command that first checks every recorded
  project; `afp update` leaves them alone.
- Where a project's own copy of a skill differs from the shared one, the project's copy wins; the check
  lists every difference.

From 2026-12-22:
- E1. If a recorded project does not pass `skills check`, the command refuses and names the projects.
  Nothing is removed until every recorded project passes or the owner names the exceptions.

## Terms

- A **machine link** is an entry of `~/.claude/skills` or `~/.agents/skills` whose name starts with
  `bmad-` and which is a symlink whose target, resolved lexically, lies inside an install root
  (`install_roots()`), as `own_link` already decides what is the installer's.
- The **recorded projects** are the entries of `projects` in the afp configuration (`af.load()`) that
  have a `repo` path. `afp project setup` records them.
- A project is **ready** when `skills_report(repo)` has no reasons (what `skills check` exits 0 on).
- **Retired** is a machine state kept in `state_home()/'machine-skills.json'` as `{"bmad": "retired"}`.
  Absent, unreadable or anything else means not retired.

## Scope

In: `workflow/manage.py` (the command, the state, the change in `globals_setup`), `setup/afp.py` (passing
the recorded projects; usage text), `workflow/tests/test_manage.py`, `workflow/README.md`, the root
`README.md`, one entry in `DECISIONS-2026-12-16.md`. Six files.

Out: links that are not machine links (a person's own skill named `bmad-*`, a real folder, a link that
leads elsewhere); the workflow's own two skills and the imported skills, which stay linked machine-wide;
the machine-wide session hooks and settings; converting any project; the plugin's skills in a cloud
session; Windows.

## Acceptance criteria

M1. **Command.** `agentic-flow skills machine check|retire|restore`, with `--project PATH` any number of
times and, for `retire`, `--except PATH` any number of times and `--dry-run`. Flags in full.
`afp workflow skills machine ...` runs the same and adds one `--project` for every recorded project
unless the caller gave `--project` or `--no-recorded-projects` themselves; a recorded project whose
`repo` is not an existing folder is passed all the same. Exit 0, 1 or 3 as below.

M2. **`check` changes nothing** (no file, no folder, no bytecode, no `backups`), and prints:
- each machine link, by folder, and each `bmad-*` entry there that is not a machine link, as "not the
  installer's, left alone";
- whether the machine is retired;
- for each project given: ready, or its reasons as `skills check` gives them; a path that is not a
  folder is "missing";
- for each ready project, every `bmad-*` skill whose real copy differs from the workflow's skill of that
  name (bytes, executable bits, names; cache names left out as in 0d1), every one the project has and the
  workflow does not, and every one the workflow has and the project does not. These are listed, in full,
  and do not affect the exit code.
Exit 0 when every project given is ready and at least one was given or `--no-recorded-projects` was;
exit 1 otherwise.

M3. **`retire` refuses, exit 3, nothing changed,** when: no project was given and
`--no-recorded-projects` was not; a project given is not ready and is not named by `--except` (every such
project is named, with its reasons); an `--except` path is not among the projects given; either machine
folder is a symlink or cannot be read; the state file's place is taken by something that is not a regular
file; the record cannot be opened. With every project ready or excepted, the excepted ones are named in
the output as losing the machine's BMAD skills.

M4. **`retire` removes every machine link and nothing else.** The plan is printed first, every link with
its target; `--dry-run` stops there, writes nothing, and exits as the run would. Each removal is recorded
(path, former target) in a record opened before the first change and kept current, as in 0d2a. Then the
state is written, by a new file renamed into place. A step that fails stops the run with exit 1, names
the step, and leaves what was done; running it again finishes. A second run removes nothing, records
nothing and exits 0. Everything else under the home folder, and every project, is unchanged: tests
compare the whole temporary home and a project before and after.

M5. **Once retired, `globals_setup` makes no machine link.** It still links the workflow's own two
skills and the imported skills, and does everything else it does today. It does not remove a machine
link that reappears by other means, and says nothing about them. Not retired, it behaves exactly as at
the base revision: a test compares the whole home after `globals` at both revisions' behaviour for the
two states.

M6. **`restore` undoes it.** It refuses (exit 3) if either machine folder is a symlink or the state
file's place is taken. Otherwise it removes the retired state and creates the machine link for every
`bmad-*` skill of the workflow whose path is empty in each machine folder, with the target `globals`
would use; an existing entry of any kind is left and named. Changes are recorded. It needs no project.
`retire` then `restore` leaves the two machine folders as `globals` at the base revision would make
them. Exit 0, or 1 if a step failed.

M7. **`afp update` and `afp install` never retire or restore.** A test of the afp dispatch shows that
only `afp workflow skills machine retire|restore` reaches those actions.

M8. **Documents.** Both READMEs: the command, what it checks, that excepted and unrecorded folders lose
the `/bmad-*` skills, that it is undone by `restore`, and that it is the step after each project is
converted with `skills own` and committed. `DECISIONS-2026-12-16.md` gains one entry.

## Known and accepted

- A folder never set up with the workflow, and a recorded project named by `--except`, has no `/bmad-*`
  skills afterwards. That is the owner's decision.
- The check reads each project's current checkout. A project that is ready today and reverted tomorrow
  is not noticed.
- A cloud session gets its skills from the plugin, not from these links; nothing changes there.
- Two runs at once are not guarded against.
- `restore` recreates links with today's targets, not the recorded former ones, when the checkout has
  moved since.

## Planned tests

`workflow/tests/test_manage.py`, class `SkillsMachine`, on `SkillsCase` (temporary home and workflow
root). One test or more per criterion; M3 one case per refusal; M4 with a failure injected at a removal
and at the state write, the record compared with the whole difference in both directions; M2 and M4 with
twelve or more links; both launchers from an isolated installation as in 0d2b, with an afp configuration
recording two projects. Mutation checks on each guard before review.

## Verification commands

`cd workflow && python3 -m unittest discover -s tests -p 'test_*.py'`
