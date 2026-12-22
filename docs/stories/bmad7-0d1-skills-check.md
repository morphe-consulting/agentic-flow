# Story 0d1: a read-only check of a project's skills, and `init` leaves an owning project alone

Revision 3 (2026-12-21). Round 1 (Claude and Codex): not ready, size 5; the check could pass a project
whose commit differs from its working tree. Round 2 (both): not ready, size 5; `git status` misses
differences (file mode tracking off, assume-unchanged, skip-worktree), passes a skill folder that is a
submodule, lists an ignored folder and not its files, and can rewrite the index. Revision 3 compares the
commit with the disk directly and uses no index.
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
D12. Where one of `.claude`, `.claude/skills`, `.agents`, `.agents/skills` is a symlink or not a
directory, `init` adds no skill entry to that project and says so. Nothing else `init` does changes:
this story touches only how it handles skill entries.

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

A name with no entry in a folder is **absent** there (occupied or not); the report lists occupied
names per folder. A **BMAD skill** has a name
starting `bmad-`. A **nested outside link** is a symlink at any depth inside a real entry, cache names
left out, whose text is absolute, or whose target leaves that entry's directory either lexically or
when resolved. A **nested repository** is a `.git` file or directory at `.claude`, `.agents`, either skill folder or
any depth inside an entry, or a path of mode `160000` in the commit at or under either skill folder or
at `.claude` or `.agents`.
The **marker** is the path `.agents/skills/.own-in-progress` (0d2 writes it). A project **owns its BMAD
skills** when it has at least one real BMAD entry in either folder, or the marker exists.

## Scope

In: `workflow/manage.py` (the classifier and report, a `skills check` subcommand with its exit code, the
two loops in `init`), `setup/afp.py` (usage text at lines 20, 1087 and 1190, `skills` in the
missing-packages list at line 1098, the earlier-checkout message), `workflow/tests/test_manage.py`, `workflow/README.md`,
the root `README.md`, one entry in `DECISIONS-2026-12-16.md`. Six files.

Out: any conversion or removal of links (0d2). The machine-wide links (0c). BMAD 7. Windows.
`workflow/terminal/`. Running the check on client repositories is not part of this story's tests.

## Acceptance criteria

K1. **Command.** `agentic-flow skills check <project>` and `afp workflow skills check <project>` print a
report and return 0, 1 or 3. They never write: no file in the project, no `backups/` folder, no
`{"changes": ...}` line, and no change to any git file, the index included. A function returns the
report as a dictionary, which the tests and 0d2 read; for a refusal it returns the reason and no report.
The dictionary always holds complete lists; only the printed text shortens a list longer than ten to its
count and its first ten in sorted order.

K2. **Refusals, exit 3.** With a one-line reason and no report: the project is not a directory; its
resolved path is the resolved home folder; it is, or lies inside, a resolved install root (each also
when reached through a symlinked alias); or any of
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

K5. **Committed state** (D8): what is on disk under the two skill folders is what the commit holds.
The check does not use `git status` or the index. Git is run in the project folder with
`--no-optional-locks`, NUL-separated output, and `GIT_DIR`, `GIT_WORK_TREE` and `GIT_INDEX_FILE` removed
from the environment. A project that is a subfolder of a repository, or a linked worktree, is checked
against that checkout's own `HEAD` and only for paths under the project.
- *The commit's list:* `git ls-tree -r HEAD` for the two skill folders and `_bmad`: mode, object id and
  path of every entry.
- *The disk's list:* every regular file and symlink under the two skill folders, found without following
  any symlink, cache names left out. Plain files directly in a skill folder and files in obstruction
  directories are included.
- *Each disk path* must be in the commit's list, else it is **uncommitted**; an uncommitted path that
  `git check-ignore` matches is **ignored** instead. `check-ignore` is only ever given paths from the
  disk's list, so never a path below a symlink. A path in the commit must agree with the disk, else it is
  **changed**: a symlink must be mode `120000` with the same text; a regular file must be `100644` or
  `100755`, its executable bit must match, and `git hash-object` for that path must give the commit's
  object id.
- *Each commit path* under the two skill folders, cache names left out, must be on disk, else it is
  **changed** (missing).
- `_bmad` must hold at least one `100644` or `100755` entry in the commit.
- If any file cannot be read, any folder cannot be listed, or any git command fails, the check reports
  that and cannot exit 0.
Every uncommitted, ignored and changed path is in the dictionary, file by file.
Tests: a committed absolute link fixed only on disk; a committed installer link removed only on disk; a
committed symlink replaced on disk by a regular `SKILL.md`; a staged, uncommitted new skill; an edited
tracked skill file; the same edit hidden by `update-index --assume-unchanged`; a tracked resource deleted
under `--skip-worktree`; a committed `100755` script made non-executable with `core.fileMode` false; a
`.gitignore` line `resources/` over three files, each listed; a `.gitignore` line matching only a paired
link; ignored and untracked `__pycache__` (both pass); `.agents/skills` as a submodule holding real
skills, and `.agents` as one; `_bmad` holding only a submodule; a file name containing a space; a
subfolder project beside a sibling project whose skills are uncommitted and whose `_bmad` is committed
(neither's findings appear in the other's report); a linked worktree whose `HEAD` lacks the skills the
main checkout has committed; an unreadable skill file. In every one the bytes and modification time of
the checkout's index file are unchanged, the linked worktree's included, after a tracked file's
timestamp was touched.

K6. **Reasons, each exit 1.** `no-bmad-skill` (no real BMAD entry); `installer-link`;
`in-project-absolute-link`; `obstruction`; `unpaired` (a name real in one folder and absent in the
other, with a note when the name is occupied there); `differs` (two real copies of one name differ);
`nested-outside-link`; `nested-repository`; `marker`; `not-a-repository`; `no-commit`; `uncommitted`;
`ignored`; `changed`; `bmad-not-committed`; `inspection-failed` (a file or folder could not be read);
`git-failed` (git missing, or any git failure not otherwise named, with git's message and no
traceback). A healthy committed project that also holds `__pycache__` folders (in a skill and directly
in a skill folder), a `.DS_Store`, and a committed plain `README.md` in a skill folder has no reasons.

K7. **One fixture per reason,** asserting that its code is in `reasons` (other codes may accompany it)
and the exit is 1. In addition: a project exactly as base `init` leaves it (`installer-link`,
`no-bmad-skill`); real BMAD skills in `.claude/skills` only, committed (`unpaired`); the BMAD 7 layout
(real entries in `.agents/skills`, a paired link for each in `.claude/skills`) committed with `_bmad` (no
reasons); a project with only a real non-BMAD skill (`no-bmad-skill`); a
committed real skill named `agentic-flow`, paired (no reason from it).

K8. **`init` in an owning project** creates no link to anything in the workflow's skills folder, the
two own skills included, and changes or removes nothing that exists in the two skill folders. Where a
name is real in `.claude/skills` and absent and not occupied in `.agents/skills`, it creates the paired
link there; it creates no other skill entry. Fixtures, each run twice with the second run changing nothing, and with the texts and
bytes of everything already present compared before and after:
- real BMAD skills and one real non-BMAD skill in `.claude/skills` only;
- one real skill in `.agents/skills` with a paired link in `.claude/skills`;
- real skills only in `.agents/skills` and no `.claude/skills` folder (`init` must not fail);
- the marker present with no real BMAD entry;
- an owning project that also holds an installer link only in `.claude/skills`, a foreign link, an
  obstruction, and a plain file occupying the paired link's name in `.agents/skills`: none is changed,
  and no `.agents` link is made for the installer link's name or the occupied name.

K8a. **`init` with a linked or blocked skill folder** (D12). When any of `.claude`, `.claude/skills`,
`.agents`, `.agents/skills` is a symlink (dangling included) or exists and is not a directory, `init`
creates, changes and removes no skill entry in either folder, for an owning project or not, prints one
line naming the path and saying no skills were linked, and does everything else it does today. One
fixture per path, each with a sentinel folder outside the project that the link points at: nothing is
written under the sentinel's `skills` folder or the project's skill folders.

K9. **`init` in a project that does not own its BMAD skills** creates exactly the entries the base
revision creates. The test compares every entry's name and link text in both folders with literal
expected mappings using placeholders for the workflow root, the install link and the resolved project
root, for: an empty project with no install link on the machine; the same after the machine set-up has
made the install link; a project with one real non-BMAD skill in `.claude/skills`; a project whose real
`.claude/skills` skill has the name of a workflow skill. The existing tests
pass unchanged, `test_moved_checkout_repairs_project_skill_links` and the wording assertions at
`test_manage.py:350-360` included.

K10. **Through `afp`.** Subprocess tests run `setup/afp.py workflow skills check <project with spaces>`,
and the `workflow -- skills check` form, with `HOME` and `XDG_CONFIG_HOME` in a temporary folder and
`AGENTIC_FLOW_CONFIG` naming a file there, keeping the Python packages importable; exit codes 0, 1 and 3
are passed through. Run so the packages `manage.py` needs cannot be imported, it prints the existing
missing-packages message. When this machine's workflow is the earlier checkout (`setup/afp.py:713-731`;
in the test a link at the temporary home to a folder holding a stub `manage.py`), it says that checkout
has no `skills` command and to run `afp workflow switch`, returns 1, and the stub is never run, in both
argument forms; this message comes before the missing-packages check, also when the packages are
missing. `afp workflow` with no arguments lists the command.

K11. **Documents.** `workflow/README.md` and the root `README.md` describe the command, its three exit
codes and what exit 0 certifies, and say that `init` adds no workflow skill to a project that has its own
BMAD skills, that such a project's own skills do not follow a moved workflow checkout while any
installer links left in it still go through the install link (`workflow/README.md:25-29` and `85-92`),
and that `init` links no skills where a skill folder is a symlink. `DECISIONS-2026-12-16.md` gains one entry.

## Known and accepted

- An owning project can still hold installer links until 0d2's command runs there; `init` no longer
  repoints them after the workflow's checkout moves. The check names them.
- A project with one custom `bmad-` skill counts as owning. `init` then links nothing more there. 0d2
  handles its leftover links only on an explicit flag.
- Exit 1 from `afp` can also mean the check did not run (missing packages, earlier checkout). A
  workflow folder named in the settings that predates this command answers with the argument parser's
  exit 2.
- `_bmad` passes with a single committed file; which of its files a skill needs is not judged here.
- `init` with a symlinked `.claude` still writes its settings file through the link, as today (D12).
- A project whose skill folder is a symlink gets no new skill links from `init`; the machine-wide links
  still serve it until 0c.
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
refusal), K3 (table), K4 (separate cases for a differing file set, bytes, executable bit and link text,
and an equal-tree control), K5, K6 and K7 (one per reason and per named layout), K8, K8a, K9, K10.

## Verification commands

`cd workflow && python3 -m unittest discover -s tests -p 'test_*.py'`
(In a container whose home folder is `/root`, `test_no_machine_specific_home_paths_are_tracked` fails
on the base revision too.)
