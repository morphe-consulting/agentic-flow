# Story 0d1: a read-only check of a project's skills, and `init` leaves an owning project alone

Revision 2 (2026-12-21), after one grooming round (Claude and Codex both: not ready, size 5, same
blocker: the check could pass a project whose commit differs from its working tree).
First half of Story 0d; `bmad7-0d-committed-skills.md` is the record of what was groomed before the
split. Second half: `bmad7-0d2-skills-own.md`.
Repository: `morphe-consulting/agentic-flow`. Base: `main` at `5ab3ff7`. Depends on 0b (merged).

## Why

A project is meant to commit its BMAD skills so every worktree and clone has them for Claude and Codex.
Nothing today can say whether a project is in that state, and `init` keeps adding absolute links to the
workflow's skills (`workflow/manage.py:401-410`) even to a project that has its own set. This story adds
the check and makes `init` respect ownership. It converts nothing: that is 0d2.

## Owner decisions that apply (2026-12-21)

D3. A project's set of BMAD skills is complete: nothing is added to a project that has its own.
D4. The workflow's links to its own two skills (`agentic-flow`, `executable-workflow`) do not belong in a
project that owns its skills. A real skill of either name is the project's own and is treated as any
other skill.
D6. The skills commands never write `_bmad`; they report on it. `init` keeps writing what it writes
there today.
D8. The check passes only when the skills are committed, so a worktree or clone really gets them: what
is on disk under the two skill folders must be what the current commit holds.
D9. A link inside a project's own skill that points outside it is left alone and reported; the check
fails until it is fixed by hand.

## Terms

The **skill folders** are `.claude/skills` and `.agents/skills` in the project; each is the **other
folder** of the other. **Cache names** are `__pycache__` (as any path segment) and files matching `*.pyc`
or `.DS_Store`. In a skill folder, an **entry** is a directory or a symlink whose name does not start
with `.` and is not a cache name. A plain file directly in a skill folder is not an entry, but its name
is **occupied** there.

Each entry is the first of these that fits:

1. **real**: a directory, not a symlink, that directly holds a regular file (not a symlink) `SKILL.md`.
2. **paired**: a symlink whose text is exactly `../../<other folder>/<name>` (for example
   `../../.agents/skills/bmad-x` at `.claude/skills/bmad-x`), where the other folder's entry `<name>` is
   real.
3. **installer link**: a symlink for which `_inside(link_target(link), install_roots())` is true
   (`manage.py:205-228`), whether or not its target exists.
4. **in-project absolute link**: a symlink whose text is absolute and, normalised lexically, equals the
   other folder's entry path of the same name under the project root (the root as given made absolute,
   or resolved), where that entry is real.
5. **obstruction**: any other entry.

A name with no entry in a folder is **absent** there (occupied or not). A **BMAD skill** has a name
starting `bmad-`. A **nested outside link** is a symlink at any depth inside a real entry, cache names
left out, whose text is absolute, or whose target leaves that entry's directory either lexically or
when resolved. A **nested repository** is a `.git` file or directory at any depth inside a real entry.
The **marker** is the path `.agents/skills/.own-in-progress` (0d2 writes it). A project **owns its BMAD
skills** when it has at least one real BMAD entry in either folder, or the marker exists.

## Scope

In: `workflow/manage.py` (the classifier and report, a `skills check` subcommand with its exit code, the
two loops in `init`), `setup/afp.py` (usage text at lines 20 and 1087, `skills` in the missing-packages
list at line 1098, the earlier-checkout message), `workflow/tests/test_manage.py`, `workflow/README.md`,
the root `README.md`, one entry in `DECISIONS-2026-12-16.md`. Six files.

Out: any conversion or removal of links (0d2). The machine-wide links (0c). BMAD 7. Windows.
`workflow/terminal/`. Running the check on client repositories is not part of this story's tests.

## Acceptance criteria

K1. **Command.** `agentic-flow skills check <project>` and `afp workflow skills check <project>` print a
report and return 0, 1 or 3. They never write: no file in the project, no `backups/` folder, no
`{"changes": ...}` line. A function returns the report as a dictionary, which the tests and 0d2 read.
The dictionary always holds complete lists; only the printed text shortens a list longer than ten to its
count and its first ten in sorted order.

K2. **Refusals, exit 3.** With a one-line reason and no report: the project is not a directory; its
resolved path is the resolved home folder; it is, or lies inside, a resolved install root; or any of
`.claude`, `.claude/skills`, `.agents`, `.agents/skills` is a symlink (dangling included) or exists and
is not a directory.

K3. **Classification.** For every entry in both folders the report gives its kind from Terms. A table
test covers at least: real; paired; a relative link that reaches the real entry by another text (leaves
the project and returns, or goes through a third folder) is an obstruction; a paired-text link whose
other-folder entry is itself a link is an obstruction; an installer link through the stable install
link, through a recorded former root that no longer exists, dangling, and a relative link that lands
inside a root; an in-project absolute link as `manage.py:410` makes it; an absolute link to a real entry
of another name, a foreign absolute link, a dangling relative link, a link cycle, and a directory with no
`SKILL.md` or whose `SKILL.md` is a symlink, all obstructions; a plain `README.md`, a `.DS_Store`, a
`__pycache__` directory directly in a skill folder and the marker are not entries. The cases of the two
existing ownership tests (`test_manage.py:399-422`) have equivalents through the classifier: a `..`
escape out of a root and a user link that reaches the same skill indirectly are not installer links.

K4. **Report content.** Per folder: the count of each kind and the names of every entry by kind. Also:
names real in both folders whose trees differ (file set, bytes, executable bit and link texts, cache
names left out); every nested outside link and nested repository; whether the marker exists; the git
findings of K5; and `reasons`, the list of every code from K6 that applies. The exit code is 0 exactly
when `reasons` is empty.

K5. **Committed state** (D8). Git is run in the project folder with `GIT_DIR` and `GIT_WORK_TREE`
removed from the environment and NUL-separated output. A project that is a subfolder of a repository, or
a linked worktree, is checked against that checkout's own `HEAD`.
- `git status --porcelain -z --ignored=matching --untracked-files=all` limited to the two skill folders
  must list nothing, cache names left out. Every path it lists is reported with its status: untracked,
  ignored, modified, deleted, type changed, or staged but not committed. This covers a link whose
  committed text differs from the one on disk, a committed link replaced on disk by a file or the
  reverse, an entry committed but removed on disk, an edited skill file and an ignored file.
- `git ls-tree -r HEAD` must hold at least one file under `_bmad`. Uncommitted paths under `_bmad` are
  listed for information and do not fail the check.
Tests: a committed absolute link fixed only on disk; a committed installer link removed only on disk; a
committed symlink replaced on disk by a regular `SKILL.md`; a staged new skill; an edited tracked skill
file; a `.gitignore` line `resources/`; a `.gitignore` line matching only a paired link; a skill folder
with ignored and with untracked `__pycache__` (both pass).

K6. **Reasons, each exit 1.** `no-bmad-skill` (no real BMAD entry); `installer-link`;
`in-project-absolute-link`; `obstruction`; `unpaired` (a name real in one folder and absent in the
other, with a note when the name is occupied there); `differs`; `nested-outside-link`;
`nested-repository`; `marker`; `not-a-repository`; `no-commit`; `git-failed` (git missing, or any git
failure not otherwise named, with git's message and no traceback); `uncommitted` (K5's first rule lists
a path that is not ignored); `ignored`; `bmad-not-committed`. A healthy committed project that also
holds `__pycache__` folders (in a skill and directly in a skill folder), a `.DS_Store` and a plain
`README.md` in a skill folder has no reasons.

K7. **One fixture per reason,** asserting that its code is in `reasons` (other codes may accompany it)
and the exit is 1. In addition: a project exactly as base `init` leaves it (`installer-link`,
`no-bmad-skill`); real BMAD skills in `.claude/skills` only, committed (`unpaired`); the BMAD 7 layout
committed with `_bmad` (no reasons); a project with only a real non-BMAD skill (`no-bmad-skill`); a
committed real skill named `agentic-flow`, paired (no reason from it).

K8. **`init` in an owning project** creates no link to anything in the workflow's skills folder, the
two own skills included, and changes or removes no existing entry or file. Where a name is real in
`.claude/skills` and absent and not occupied in `.agents/skills`, it creates the paired link there;
it creates no other skill entry. If any K2 condition on the four folders holds, it creates no skill
entry at all. Fixtures, each run twice with the second run changing nothing, and with the texts and
bytes of everything already present compared before and after:
- real BMAD skills and one real non-BMAD skill in `.claude/skills` only;
- one real skill in `.agents/skills` with a paired link in `.claude/skills`;
- real skills only in `.agents/skills` and no `.claude/skills` folder (`init` must not fail);
- the marker present with no real BMAD entry;
- an owning project that also holds an installer link only in `.claude/skills`, a foreign link, an
  obstruction, and a plain file occupying the paired link's name in `.agents/skills`: none is changed,
  and no `.agents` link is made for the installer link's name or the occupied name;
- `.agents/skills` a symlink.

K9. **`init` in a project that does not own its BMAD skills** creates exactly the entries the base
revision creates. The test compares every entry's name and link text in both folders with literal
expected mappings using placeholders for the workflow root, the install link and the resolved project
root, for: an empty project with no install link on the machine; the same after the machine set-up has
made the install link; a project with one real non-BMAD skill in `.claude/skills`. The existing tests
pass unchanged, `test_moved_checkout_repairs_project_skill_links` and the wording assertions at
`test_manage.py:350-360` included.

K10. **Through `afp`.** Subprocess tests run `setup/afp.py workflow skills check <project with spaces>`,
and the `workflow -- skills check` form, with `HOME` and `XDG_CONFIG_HOME` in a temporary folder and
`AGENTIC_FLOW_CONFIG` naming a file there, keeping the Python packages importable; exit codes 0, 1 and 3
are passed through. Run so the packages `manage.py` needs cannot be imported, it prints the existing
missing-packages message. When this machine's workflow is the earlier checkout (`setup/afp.py:713-731`;
in the test a link at the temporary home to a folder holding a stub `manage.py`), it says that checkout
has no `skills` command and to run `afp workflow switch`, returns 1, and the stub is never run; this
message comes before the missing-packages check. `afp workflow` with no arguments lists the command.

K11. **Documents.** `workflow/README.md` and the root `README.md` describe the command, its three exit
codes and what exit 0 certifies, and say that `init` adds no workflow skill to a project that has its own
BMAD skills and that such a project's skills do not follow a moved workflow checkout
(`workflow/README.md:25-29`). `DECISIONS-2026-12-16.md` gains one entry.

## Known and accepted

- An owning project can still hold installer links until 0d2's command runs there; `init` no longer
  repoints them after the workflow's checkout moves. The check names them.
- A project with one custom `bmad-` skill counts as owning. `init` then links nothing more there. 0d2
  handles its leftover links only on an explicit flag.
- Exit 1 from `afp` can also mean the check did not run (missing packages, earlier checkout). A
  workflow folder named in the settings that predates this command answers with the argument parser's
  exit 2.
- `_bmad` passes with a single committed file; which of its files a skill needs is not judged here.
- A project checked through a path alias the operating system resolves differently (`/var` and
  `/private/var`) can see an in-project absolute link as an obstruction.
- Case-insensitive name clashes are not detected.

## Planned tests

`workflow/tests/test_manage.py`, new test classes on a temporary workflow root, home and project, with
`bmad-*` fixture skills (one with an executable script, a `resources/` folder and a `__pycache__`, and
one fixture set of more than ten names for K1's shortening). Starting states are built by hand, not by
running `init`, except in K8 and K9. Git tests set `GIT_CONFIG_GLOBAL` and `GIT_CONFIG_SYSTEM` to an empty
file and pass an identity by environment. K1's no-write property is asserted in every check test by
comparing the project tree and the workflow root's `backups/` before and after. Then K2 (one test per
refusal), K3 (table), K4, K5, K6 and K7 (one per reason and per named layout), K8, K9, K10.

## Verification commands

`cd workflow && python3 -m unittest discover -s tests -p 'test_*.py'`
(In a container whose home folder is `/root`, `test_no_machine_specific_home_paths_are_tracked` fails
on the base revision too.)
