# Story 0d1: a read-only check of a project's skills, and `init` leaves an owning project alone

First half of Story 0d (split 2026-12-21 after two grooming rounds; `bmad7-0d-committed-skills.md` is the
record of what was groomed). Second half: `bmad7-0d2-skills-own.md`.
Repository: `morphe-consulting/agentic-flow`. Base: `main` at `5ab3ff7`. Depends on 0b (merged).

## Why

A project is meant to commit its BMAD skills so every worktree and clone has them for Claude and Codex.
Nothing today can say whether a project is in that state, and `init` keeps adding absolute links to the
workflow's skills (`workflow/manage.py:401-410`) even to a project that has its own set. This story adds
the check and makes `init` respect ownership. It writes nothing into any project's skill folders except
what `init` already writes, and it converts nothing: that is 0d2.

## Owner decisions that apply (2026-12-21)

D3. A project's set of BMAD skills is complete: nothing is added to a project that has its own.
D4. The workflow's own two skills (`agentic-flow`, `executable-workflow`) do not belong in a project that
owns its skills.
D6. `_bmad` is checked and reported, never written by these commands.
D8. The check passes only when the skills are committed, so a worktree or clone really gets them.
D9. A link inside a project's own skill that points outside it is left alone and reported; the check
fails until it is fixed by hand.

## Terms

The **skill folders** are `.claude/skills` and `.agents/skills` in the project; each is the **other
folder** of the other. In a skill folder, an **entry** is a directory or a symlink whose name does not
start with `.`. Plain files and dot-names directly in a skill folder are not entries and are ignored.
**Cache names** are any path with a segment `__pycache__`, and files matching `*.pyc` or `.DS_Store`.

Each entry is the first of these that fits:

1. **real**: a directory, not a symlink, that directly holds a regular file (not a symlink) `SKILL.md`.
2. **paired**: a symlink whose text is exactly `../../<other folder>/<name>` (for example
   `../../.agents/skills/bmad-x` at `.claude/skills/bmad-x`), where the other folder's entry `<name>` is
   real.
3. **installer link**: a symlink for which `_inside(link_target(link), install_roots())` is true
   (`manage.py:205-228`), whether or not its target exists.
4. **in-project absolute link**: a symlink whose text is absolute and, normalised lexically, equals the
   path of the other folder's entry of the same name under the project (as given or resolved), where
   that entry is real.
5. **obstruction**: any other entry.

A name with no entry in a folder is **absent** there. A **BMAD skill** has a name starting `bmad-`.
A **nested outside link** is a symlink at any depth inside a real entry whose text is absolute or
lexically leaves that entry's directory. The **marker** is the path `.agents/skills/.own-in-progress`
(0d2 writes it). A project **owns its BMAD skills** when it has at least one real BMAD entry in either
folder, or the marker exists.

## Scope

In: `workflow/manage.py` (the classifier and report, a `skills check` subcommand with its exit code, the
two loops in `init`), `setup/afp.py` (usage text, `skills` in the missing-packages list at line 1098, the
earlier-checkout message), `workflow/tests/test_manage.py`, `workflow/README.md`, the root `README.md`,
one entry in `DECISIONS-2026-12-16.md`. Six files.

Out: any conversion or removal of links (0d2). The machine-wide links (0c). BMAD 7. Windows.
`workflow/terminal/`. Running the check on client repositories is not part of this story's tests.

## Acceptance criteria

K1. **Command.** `agentic-flow skills check <project>` and `afp workflow skills check <project>` print a
report and return 0, 1 or 3. They never write: no file in the project, no `backups/` folder, no
`{"changes": ...}` line. A function returns the same report as a dictionary, which the tests read.

K2. **Refusals, exit 3.** With a one-line reason and no report: the project is not a directory; its
resolved path is the resolved home folder; it is, or lies inside, a resolved install root; or any of
`.claude`, `.claude/skills`, `.agents`, `.agents/skills` exists and is a symlink or is not a directory.

K3. **Classification.** For every entry in both folders the report gives its kind from Terms. A table
test covers at least: real; paired; a relative link that reaches the real entry by another text (leaves
the project and returns, or goes through a third folder) is an obstruction; an installer link through
the stable install link, through a recorded former root that no longer exists, and dangling; an
in-project absolute link as `manage.py:410` makes it; a foreign absolute link, a dangling relative link,
a link cycle, and a directory with no `SKILL.md` or whose `SKILL.md` is a symlink, all obstructions; a
plain `README.md`, a `.DS_Store` and the marker are not entries. The three existing ownership tests
(`test_manage.py:399-422`) have equivalents through the classifier: a `..` escape out of a root and a
user link that reaches the same skill indirectly are not installer links.

K4. **Report content.** Per folder: the count of each kind, and the names (sorted) of every installer
link, in-project absolute link and obstruction. Also: names real in both folders whose trees differ
(file set, bytes, executable bit and link texts, cache names left out); every nested outside link;
whether the marker exists; whether the folder is a git repository; and the lists K5 needs. A list
longer than ten shows its count and its first ten in sorted order.

K5. **Committed state.** In a git repository, using the commit at `HEAD`:
- every file under every real entry, cache names left out, is in `HEAD`;
- every paired link's own path is in `HEAD` as a symlink;
- `_bmad` has at least one file in `HEAD`.
Paths that are not in `HEAD` are listed as uncommitted. Of those, the ones `git check-ignore` matches are
listed as ignored; `check-ignore` is given only files under real directories and the paths of links
themselves, never a path below a symlink. A `.gitignore` line `resources/` and a line matching only a
paired link are both reported in tests. Uncommitted content changes to a tracked file are not examined.

K6. **Exit 0** only when all hold: there is at least one real BMAD entry; every name that has an entry
in either folder is real in one folder and real or paired in the other; no two real entries of one name
differ; there is no nested outside link; the folder is a git repository with a `HEAD`; nothing K5 lists
is uncommitted; no marker exists. Otherwise exit 1. Not a repository, no commit yet, or git failing for
another reason are each a reported finding with exit 1, never a traceback. A healthy committed project
that also holds `__pycache__` folders, a `.DS_Store` and a plain `README.md` in a skill folder exits 0.

K7. **Exit 1 cases, each tested alone:** no BMAD skill at all; only installer links (a project as `init`
leaves it); a real skill in one folder and absent in the other; real opposite an installer link; an
obstruction; differing real copies; a nested outside link; skills present but never committed; `_bmad`
absent, and present but not committed; an ignored file; the marker present; not a repository.

K8. **`init` in an owning project** creates no link to anything in the workflow's skills folder, the
two own skills included, and changes or removes no existing entry. Where a name is real in
`.claude/skills` and absent in `.agents/skills` it creates the paired link there. Fixtures: real BMAD
skills in `.claude/skills` only; one real skill in `.agents/skills` with a paired link in
`.claude/skills`; real skills only in `.agents/skills` with no `.claude/skills` folder at all (`init`
must not fail); the marker present with no real BMAD entry. In each, `init` adds no skill name to either
folder beyond the paired links described, and a second `init` changes nothing.

K9. **`init` in a project that does not own its BMAD skills** creates exactly the entries the base
revision creates. The test compares every entry's name and link text in both folders with a literal
expected mapping written with placeholders for the workflow root and the project root, for: an empty
project; a project with one real non-BMAD skill in `.claude/skills`. The existing tests pass unchanged,
`test_moved_checkout_repairs_project_skill_links` included.

K10. **Through `afp`.** A subprocess test runs `setup/afp.py workflow skills check <project with spaces>`
with `HOME`, `XDG_CONFIG_HOME` and `AGENTIC_FLOW_CONFIG` pointed at a temporary folder, and sees exit
codes 0, 1 and 3 passed through. Without the Python packages `manage.py` needs it prints the existing
missing-packages message. When this machine's workflow is the earlier checkout (`setup/afp.py:713-731`),
it says that checkout has no `skills` command and to run `afp workflow switch`, and returns 1.
`afp workflow` with no arguments lists the command.

K11. **Documents.** `workflow/README.md` and the root `README.md` describe the command, its three exit
codes and what exit 0 certifies, and say that `init` adds no workflow skill to a project that has its own
BMAD skills. `DECISIONS-2026-12-16.md` gains one entry.

## Known and accepted

- An owning project can still hold installer links until 0d2's command runs there; `init` no longer
  repoints them after the workflow's checkout moves. The check names them.
- A project with one custom `bmad-` skill counts as owning. `init` then links nothing more there. 0d2
  handles its leftover links only on an explicit flag.
- The check reads `HEAD` of the checkout it is given; another branch may differ.
- Case-insensitive name clashes are not detected.

## Planned tests

`workflow/tests/test_manage.py`, new test classes on a temporary workflow root, home and project, with
`bmad-*` fixture skills (one with an executable script, a `resources/` folder and a `__pycache__`). Starting
states are built by hand, not by running `init`, except in K8 and K9. Git tests set
`GIT_CONFIG_GLOBAL` and `GIT_CONFIG_SYSTEM` to an empty file and pass an identity by environment.
One test per bullet of K2, K3 (table), K4, K5, K6, K7, K8 and K9; K10 as a subprocess; K1's no-write
property by comparing the project tree and the workflow root's `backups/` before and after every check.

## Verification commands

`cd workflow && python3 -m unittest discover -s tests -p 'test_*.py'`
(In a container whose home folder is `/root`, `test_no_machine_specific_home_paths_are_tracked` fails
on the base revision too.)
