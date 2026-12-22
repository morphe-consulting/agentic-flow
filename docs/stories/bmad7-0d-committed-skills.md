# Story 0d: a project carries its BMAD skills as real, committable files

Superseded 2026-12-21 by `bmad7-0d1-skills-check.md` and `bmad7-0d2-skills-own.md`; kept as the record of
what was groomed.

Revision 2 (2026-12-21), after the first Claude grooming pass and the owner's answers.
Repository: `morphe-consulting/agentic-flow`. Base: `main` at `5ab3ff7` (Story 0b merged). Replaces 0a.
Origin: owner, 2026-12-21: BMAD's skills belong to the project; worktrees and clones must have them for
Claude and Codex; each project commits its skills. See `docs/stories/README.md`.

## Why

`init` gives a project its BMAD skills as absolute links to the workflow's folder
(`workflow/manage.py:401-407`). Absolute links cannot usefully be committed, so a linked worktree or a
fresh clone has no BMAD skills of its own. Its "expose Claude additions to Codex" loop
(`manage.py:409-410`) also makes absolute links, so a project that commits real skills under
`.claude/skills` (ExecutableOS: 77 skills, 1,126 files) still gives Codex nothing in a worktree.

Tracked files are present in every worktree and clone with no hook, no exclude file and no change to
`worktree-cleanup`. This story adds a command that puts a project in that state and makes `init` respect
it afterwards. It runs the command on no client repository: each is its own pull request there, on the
owner's go.

## Owner decisions (2026-12-21)

D1. Skills become real files only by an explicit command, `afp workflow skills own <project>`.
D2. One real copy per skill. A skill copied in goes to `.agents/skills/<name>`; `.claude/skills/<name>`
is a relative link to it (BMAD 7's own layout). Real skills a project already has stay where they are.
D3. A project's set of BMAD skills is complete (decision 144): nothing is added to a project that
already has BMAD skills of its own.
D4. The workflow's own two skills (`agentic-flow`, `executable-workflow`) are removed from a project that
owns its skills. They stay available machine-wide and through the cloud plugin.
D5. A project's other skills (not BMAD) also reach the other client through relative links.
D6. `_bmad` is checked and reported, not written or committed by this command.
D7. Every change is recorded in the existing backup manifest. There is no restore command; git is the
undo.

## Terms

For a skill name in one of the two **skill folders** (`.claude/skills`, `.agents/skills`), the entry is
exactly one of:

- **real**: a directory, not a symlink, holding a `SKILL.md`;
- **paired**: a relative symlink that resolves to the real entry of the same name in the other skill
  folder of this project;
- **installer link**: a symlink whose target is inside a recorded install root, as `own_link` decides
  today (`manage.py:241-253`, `install_roots()`), dangling or not;
- **in-project absolute link**: an absolute symlink that resolves to the real entry of the same name in
  the other skill folder of this project (what `manage.py:410` makes);
- **obstruction**: anything else that exists (another link, a dangling link, a file, a directory with no
  `SKILL.md`);
- **absent**.

A **BMAD skill** has a name starting with `bmad-`. A project **owns its BMAD skills** when it has at
least one real BMAD skill entry. Names are compared exactly, case included.

## Scope

In: `workflow/manage.py` (`own_skills`, new `Writer` operations it needs, the `skills` subcommand and its
exit code in `main`, the two loops in `init`), `setup/afp.py` (usage text and the missing-packages list
near line 1098), `workflow/tests/test_manage.py`, `workflow/README.md`, the root `README.md`, one line in
`DECISIONS-2026-12-16.md`. Six files.

Out: running the command on any client repository. Removing the machine-wide links (0c). BMAD 7
detection, installation and customization (A1, A2, B). `workflow/terminal/bmad-context.py`. Windows and
case-insensitive name clashes. `git add` and `git commit`: the command never runs them. A restore command.

## Acceptance criteria

C1. **Refusals.** `own` (and `--check`) exits 2, writes nothing and says why when: the project is not a
directory; it is the user's home folder; it is, or lies inside, a recorded install root; any of
`.claude`, `.claude/skills`, `.agents`, `.agents/skills` is a symlink; or the project is a git repository
with `core.symlinks=false`.

C2. **A project with no BMAD skills of its own gets the full set.** For every `bmad-*` skill in the
workflow's `skills` folder whose entry is absent or an installer link in both folders, `own` puts a real
copy at `.agents/skills/<name>` and a relative link `../../.agents/skills/<name>` at
`.claude/skills/<name>`. This holds whether or not `init` ever ran there. The copy equals the workflow's
directory in file names, bytes and modes, leaving out `__pycache__`, `*.pyc` and `.DS_Store`.

C3. **A project that owns its BMAD skills gets nothing added** (D3). No skill is copied from the
workflow. Installer links to BMAD skills, in either folder, are removed and their names reported.

C4. **Pairing, for every skill name, BMAD or not** (D5). Where one folder's entry is real and the
other's is absent, an installer link or an in-project absolute link, the other becomes a relative link
to the real one. Where both are real, both stay; if their file trees differ, the name is reported.

C5. **Nothing real is touched.** No real entry is overwritten, moved or deleted. An obstruction is left
exactly as it is and reported by name and folder.

C6. **The workflow's own two skills** (D4). Installer links named `agentic-flow` or
`executable-workflow` are removed from both folders. A real entry of either name is the project's and is
treated as any other skill.

C7. **No machine path is left.** After `own`, no symlink under either skill folder has an absolute
target, except obstructions C5 reported.

C8. **All or nothing for the copy.** `own` first writes the names it will copy to
`.agents/skills/.own-in-progress`, copies each skill to a temporary sibling and swaps it into place, and
removes the marker last. If a copy fails, the skill being copied keeps its previous entries in both
folders, no temporary directory remains, and the command exits 1 naming the skill. A later `own` that
finds the marker copies the names it lists that are not yet real, although the project now owns BMAD
skills. `--check` reports a marker and exits 1.

C9. **Worktree and clone.** In a test repository set up by `init`, then `own`: `git add` both skill
folders, commit, `git worktree add`, and separately `git clone`. In each, with the workflow's folder
renamed away, every BMAD skill's `SKILL.md` is readable through both folders, no tracked symlink has an
absolute target, and `git ls-files` under `.agents/skills` lists exactly the files C2 copied.

C10. **Ignored files are found per file.** `own` and `--check` pass every file path that is, or would
be, under the two skill folders to `git check-ignore` and report each ignored path (count, and the first
ten). A `.gitignore` line `resources/` in the test project is reported with the files it hides. Outside a
git repository the command writes, says the folder is not a repository, and `--check` exits 1.

C11. **`_bmad` is reported** (D6). `own` and `--check` say whether `_bmad` exists and whether git tracks
any file in it. Neither writes there.

C12. **Check mode.** `afp workflow skills own <project> --check` writes nothing. It prints, per folder,
the count of entries of each kind in Terms, naming every installer link, in-project absolute link and
obstruction. It exits 0 only when all hold: there is at least one BMAD skill; every skill name present is
real in one folder and real or paired in the other; no file is ignored; `_bmad` has tracked files; no
marker exists. Otherwise it exits 1 (or 2 under C1).

C13. **Second run and record.** A second `own` changes nothing and says so. The backup manifest holds one
entry for each link removed or replaced (path and former target), each directory created (path and file
count) and each link created (path and target). Nothing in this story reads the manifest back.

C14. **`init` respects ownership.** In a project that owns its BMAD skills, `init` creates no link to
any skill in the workflow's folder, the two own skills included, and exposes a real `.claude` skill that
is absent from `.agents/skills` with a relative link. It changes no existing entry. Fixtures: an
ExecutableOS-like project (real skills in `.claude/skills` only) and a BMAD 7-like one (one real skill
in `.agents/skills`, a relative link in `.claude/skills`); in both, `init` adds no BMAD name. In a
project that does not own its BMAD skills, the entries `init` creates in both folders equal a fixture
taken from the base revision.

C15. **Through `afp`.** `afp workflow skills own <project> --check` reaches the command and returns its
exit code; on a machine without the Python packages `manage.py` needs, it prints the existing
missing-packages message and not a traceback.

## Known and accepted

- Until 0c, the machine-wide links still exist and Claude Code prefers them over a project's skills.
- A project that has run `own` holds the workflow's BMAD version as of that day. Updating it is a
  deliberate change in that repository, not something `afp update` does.
- An owning project that has not yet run `own` can still hold installer links; `init` no longer repoints
  them after the workflow's checkout moves. `own` removes them.
- A project's `.gitattributes` or LFS rules can change bytes in a clone. C9 is tested without them.
- The `agent` terminal still loads its skills from the workflow's folder.
- The client pull request is large (1,126 files). A repository's own linters or scanners may pick the
  files up; that is found by the first trial on a pilot repository, outside this story.

## Planned tests

`workflow/tests/test_manage.py`, on a temporary project and a temporary workflow root with `bmad-*`
fixture skills (one with an executable file, a `__pycache__` and a `resources/` folder): C1, one test per
refusal, comparing the file tree before and after; C2 after `init` and on a never-set-up folder; C3 and
C6 on an ExecutableOS-like project after `init`; C4 for real-in-`.claude`, real-in-`.agents`, both real
and equal, both real and different, and a non-BMAD skill with an in-project absolute link; C5 with a
foreign link, a dangling link, a file and a directory without `SKILL.md`; C7 by walking both folders;
C8 with the copy patched to fail on the second skill, then a rerun; C9 with real `git`; C10 with
`resources/` ignored and outside a repository; C11 with and without tracked `_bmad`; C12 exit codes for
each failing condition and no writes; C13; C14 with the three fixtures; C15 by running `setup/afp.py`
as a subprocess.

## Verification commands

`cd workflow && python3 -m unittest discover -s tests -p 'test_*.py'`
(In a container whose home folder is `/root`, `test_no_machine_specific_home_paths_are_tracked` fails
on the base revision too.)
