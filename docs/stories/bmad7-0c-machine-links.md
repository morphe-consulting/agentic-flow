# Story 0c: the machine-wide BMAD skill links are retired by an explicit command

Revision 2 (2026-12-22), after one grooming round on revision 1 (Claude: not ready, size 5; Codex: not
ready, size 5; six files; no owner question). The main change: the command reads the recorded projects
itself, so no way of calling it can leave one out.
Repository: `morphe-consulting/agentic-flow`. Base: `main` at `91b0a20` (0b, 0d1, 0d2a and 0d2b merged).
It builds on 0d1's `skills_report` and `_tree_signature`, and on the record opened before the first change
(`Writer.reserve`, 0d2a). Function names are `workflow/manage.py`'s at the base revision.

## Why

`globals_setup` links every skill of the workflow into `~/.claude/skills` and `~/.agents/skills` (the
loop over `ROOT/'skills'`). Claude Code gives a personal skill precedence over a project skill of the same
name, so a project that carries its own BMAD skills, and later a BMAD 7 project, still runs the machine's
BMAD 6 copy. The links have to go, but only once every project this machine works on carries its own.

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

- The **machine folders** are `~/.claude/skills` and `~/.agents/skills`. One that does not exist counts
  as empty. They are **unusable** when `~/.claude`, `~/.agents` or either machine folder is a symlink or
  exists and is not a folder, or a machine folder cannot be listed.
- A **machine link** is an entry of a machine folder whose name starts with `bmad-` and which is a
  symlink whose target, resolved lexically (`link_target`), lies inside an install root
  (`install_roots()`): the rule `own_link` uses for what is the installer's. Every other entry named
  `bmad-*` is **someone else's** and is never touched.
- The **configuration** is afp's settings file, at the path `scripts/afp_lib.py` `config_path()` gives on
  macOS and Linux (`$AGENTIC_FLOW_CONFIG`, else `$XDG_CONFIG_HOME/agentic-flow/config.json`, else
  `~/.config/agentic-flow/config.json`). The command reads it itself. No file there means nothing is
  recorded. A file that cannot be read as a JSON object whose `projects`, if present, is an object of
  objects is **unreadable**.
- The **recorded projects** are the entries of `projects` in the configuration, by name. The **projects
  considered** are the recorded ones plus every `--project PATH`.
- A project considered is **ready** when it has a path, and `skills_report(path)` is not refused and has
  no reasons. A recorded entry with no `repo`, a path that is not a folder, and a refused report are not
  ready, each with that as its reason.
- **Retired** is a machine state: the file `machine-skills.json` in `state_home()` holding exactly
  `{"bmad": "retired"}` as JSON. No file means not retired. Anything else at that path is **foreign**.

## Scope

In: `workflow/manage.py` (the command, the state, the change in `globals_setup`), `setup/afp.py` (usage
text only: the forwarding needs no change), `workflow/tests/test_manage.py`, `workflow/README.md`, the
root `README.md`, one entry in `DECISIONS-2026-12-16.md`. Six files.

Out: entries that are someone else's; the workflow's own two skills and the imported skills, which stay
linked machine-wide; the session hooks and settings; converting any project; the plugin's skills in a
cloud session; Windows; `scripts/afp_lib.py`.

## Acceptance criteria

M1. **Command.** `agentic-flow skills machine check|retire|restore`, the same through `afp workflow` in
both argument forms. `check` and `retire` take `--project PATH` any number of times; `retire` also takes
`--except NAME-OR-PATH` any number of times and `--dry-run`. Flags in full (an abbreviation is argparse's
error, exit 2, nothing changed). Otherwise exit 0, 1 or 3 as below. A test asserts that the command's
configuration path equals `afp_lib.config_path()` for the same environment, with and without each
variable.

M2. **`check` changes nothing** (no file, folder, bytecode or `backups`) and prints, every list in full:
- each machine link with its target, by folder; each entry that is someone else's, as left alone;
- whether the machine is retired, or that the state file is foreign;
- each project considered: its name if recorded, its path, and ready or every reason;
- for each ready project, by skill name: every `bmad-*` skill whose real copy differs from the workflow's
  skill of that name (`_tree_signature`: bytes, executable bits, names, nested link texts, cache names
  left out), every one the project has and the workflow does not, and every one the workflow has and the
  project does not. These never affect the exit code.
Exit 0 when the machine folders are usable, the configuration is readable, the state is not foreign and
every project considered is ready (none considered is allowed). Exit 1 otherwise, each cause named.

M3. **`retire` refuses, exit 3, with every cause named and nothing changed** (a failed attempt to open
the record may leave an empty `backups` folder, as in 0d2a) when: the machine folders are unusable; the
configuration is unreadable; the state file is foreign; the workflow's `backups` or the state folder is
a symlink or not a folder; a project considered is not ready and no `--except` matches it; an `--except`
matches no project considered; the record cannot be opened. `--except` matches a recorded project by its
name, and any project by path after `expanduser` and `realpath` on both sides. An excepted project is
named in the output as losing the machine's BMAD skills, ready or not.

M4. **`retire` removes every machine link and nothing else.** The plan is printed first, every link with
its target. `--dry-run` stops there and writes nothing; its exit is 3 for any refusal that can be known
without writing, otherwise 0. Then, in order: the record is opened; each link is removed and recorded
(path, former target); the state folder is created if neither of its two names exists, as `globals` does;
the state is written as a new file and renamed into place, and recorded. The record is kept current, and
printed if it cannot be updated, as in 0d2a. A step that fails stops the run with exit 1 and names the
step; what was done stays done; running the command again, the projects still ready, finishes. A run with
nothing to remove on a retired machine records nothing and exits 0. Everything else under the home
folder, the projects and a sentinel folder outside both are unchanged: tests compare all of it before and
after against the whole difference they state.

M5. **Once retired, `globals_setup` makes and repoints no machine link.** Tests state the expected
contents of both machine folders outright: not retired, every skill of the workflow, the imported skill
and nothing else, as today; retired, the same without the `bmad-*` names. In the retired case a `bmad-*`
link with an old target that reappeared is left exactly as it is, and everything else `globals` writes
(hooks, settings, commands, instructions) equals the not-retired run's.

M6. **`restore` undoes it.** It refuses, exit 3 and nothing changed, when the machine folders are
unusable, the state file is foreign, `backups` or the state folder is a symlink or not a folder, the
record cannot be opened, or the install link does not lead to this checkout while its path is not a real
folder (the message says to run `globals` first). Otherwise it creates the machine link for every
`bmad-*` skill of the workflow whose path in a machine folder is empty, with the target the base
`globals_setup` uses in that situation (through the install link, or this checkout where the install
path is a real folder), leaves and names every occupied path, removes the state file, and records each
change. It works the same whether or not the machine was retired. Starting from a home that `globals`
has just set up: `retire` then `restore` leaves both machine folders exactly as they were. A failed step:
exit 1, rerun finishes.

M7. **Nothing but this command retires or restores.** With `subprocess.run` replaced in an in-process
test of `setup/afp.py`, `afp update`, `afp install` and `afp project setup` run no command whose
arguments contain `machine`. And after `retire`, the `globals` that those commands run leaves the
machine folders without `bmad-*` links (M5).

M8. **Documents.** Both READMEs: the three actions; that every recorded project is checked whatever
`--project` adds; `--except`; that excepted projects and folders never set up lose the machine's
`/bmad-*` skills (their own, if they have any, are untouched); that `restore` undoes it; that it comes
after each project is converted with `skills own` and committed; and the two ways the links can come
back (an earlier checkout's `globals`, `init` run on the home folder). `setup/afp.py`'s usage text.
`DECISIONS-2026-12-16.md` gains one entry.

## Known and accepted

- A folder never set up with the workflow, and a project named by `--except`, has no machine-provided
  `/bmad-*` skills afterwards.
- A project recorded without a repository path can only be passed by `--except` with its name.
- The check reads each project's current checkout. A project that is ready today and reverted tomorrow
  is not noticed.
- `globals` run from an earlier checkout that predates this change, and `init` run on the home folder,
  recreate machine links on a retired machine. `check` then shows them beside "retired".
- A link into a former checkout that `install_roots()` no longer knows is someone else's by the rule
  above and stays.
- `state_home()` moves to its newer name if that folder is created later by other means; the retired
  state does not follow.
- A cloud session gets its skills from the plugin, not from these links.
- Two runs at once are not guarded against.

## Planned tests

`workflow/tests/test_manage.py`, class `SkillsMachine`, on `SkillsCase` with an imported skill added to
the fixture and an afp configuration in the temporary home. At least one test per criterion; M3 one case
per refusal and one with several at once; two recorded projects, one unready, through the direct command
and both `afp workflow` forms from an isolated installation, with and without `--project` and `--except`
(by name and by path); ownership fixtures (a real folder, a foreign link, a link escaping with `..`, a
link through the earlier install name, a leftover `bmad-x.new`); twelve or more links and differences;
failures injected at a removal, at the state write and at the record. Mutation checks on each guard
before review.

## Verification commands

`cd workflow && python3 -m unittest discover -s tests -p 'test_*.py'`
