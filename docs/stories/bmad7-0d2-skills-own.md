# Story 0d2: `skills own` makes a project's skills real, committable files

Split 2026-12-22 into `bmad7-0d2a-skills-own-links.md` (links only) and 0d2b (the copy, to be written);
kept as the record of what was groomed.

Revision 2 (2026-12-22), brought into line with 0d1 as merged (`main` at `31fcb2e`, PR #4).
Second half of Story 0d (split 2026-12-21). It uses 0d1's Terms (`docs/stories/bmad7-0d1-skills-check.md`),
its classifier `classify_skills`, its report `skills_report` and its refusals `skills_refusal`
(`workflow/manage.py`) without changing what they return.
Repository: `morphe-consulting/agentic-flow`. Base: `main` at `31fcb2e`.
Process (owner, 2026-12-22): one grooming round, the implementer's own verification, build, then the
independent Codex review; a second rejected review goes to the owner.

## Why

`init` gives a project its BMAD skills as absolute links into the workflow's folder, and exposes a
project's own Claude skills to Codex with absolute links. Neither can be committed usefully, so a
worktree or clone has nothing. This command replaces those links with real files and relative links,
once, on request. It runs on no client repository in this story.

## Owner decisions that apply (2026-12-21)

D1. Explicit command only. `init` never copies skills into a project.
D2. One real copy per skill: copied skills go to `.agents/skills/<name>`, with a paired link at
`.claude/skills/<name>`. Real skills a project already has stay where they are.
D3. A project's set of BMAD skills is complete: nothing is copied into a project that owns its own.
D4. The workflow's own two skills are removed from the project.
D5. Every skill of the project, BMAD or not, reaches the other client through a paired link.
D7. Every change is recorded in the backup manifest. No restore command; git is the undo.
D9. Nothing inside a project's own skill is edited; a nested outside link is reported.
D10. Installer links that cannot be paired are removed and listed. Where a project owns BMAD skills and
still has installer links to workflow BMAD skills it does not have, the command changes nothing and
lists them, unless `--drop-workflow-links` is given.
D11. The BMAD licence notice travels with the copied skills.

## Terms

As in 0d1, as merged: entries, the five kinds, occupied names, cache names (a real `__pycache__`
folder, and regular `*.pyc` and `.DS_Store` files; never a symlink), the marker. In addition: a
**workflow BMAD link** is an installer link named `bmad-*` in a project that owns its BMAD skills, where
neither folder's entry of that name is real. A **temporary** is `.agents/skills/.own-tmp-<name>`. The
**source** of a skill is `<workflow root>/skills/<name>`, when it is a real directory holding a regular
`SKILL.md`. A name is **free** in a folder when it has no entry there and is not occupied.

## Scope

In: `workflow/manage.py` (`own`, the `Writer` operations it needs, the `skills own` subcommand and exit
code), `setup/afp.py` (one usage line), `workflow/tests/test_manage.py`, `workflow/README.md`, the root
`README.md`, one entry in `DECISIONS-2026-12-16.md`. Six files.

Out: `init` (0d1 settled it). The check's rules (0d1). The machine-wide links (0c). `git add`,
`git commit`. A restore command. Windows. Running it on any client repository.

## Acceptance criteria

N1. **Command and exit codes.** `agentic-flow skills own <project> [--dry-run] [--drop-workflow-links]`,
also through `afp workflow`. Exit 3 for a refusal, 1 when anything in N11 is reported or a step failed, 0
otherwise. It ends by printing 0d1's report and the next steps (`git add` the two skill folders and
`_bmad`, commit, run `skills check`).

N2. **Refusals, exit 3, nothing written, no `backups/` folder,** each with a one-line reason: every
refusal `skills_refusal` gives (the path as given is not a folder; it is the home folder; it is or lies
inside an install root; one of the four folders is a symlink or not a folder); either skill folder or any
entry in it could not be read (0d1's classification reports an error); the project is a git repository
with `core.symlinks` false; the marker path exists and is not a regular file holding a JSON list of
strings; a temporary's path exists and is not a real directory. Everything after the refusals works on
the resolved project folder, as the check does.

N3. **Plan first.** The command works out every change from 0d1's classification before making any, and
prints it: names to copy, links to create, links to replace, links to remove, names skipped and why.
`--dry-run` prints the plan, writes nothing and returns the exit code the run would end with if no step
failed.

N4. **A project that does not own its BMAD skills gets the full set.** For every source named `bmad-*`
whose name, in each folder, is free or an installer link: a real copy at `.agents/skills/<name>` and a
paired link at `.claude/skills/<name>`. It holds whether or not `init` ever ran there. The copy has the
source's files, bytes and executable bits, cache names left out. A source that holds a symlink or a
special file anywhere is skipped and reported. Where the name in either folder is an obstruction, an
in-project absolute link, a paired link or occupied, the skill is skipped and reported with the reason,
nothing at that name is changed, and an installer link of that name in the other folder is removed.

N5. **A project that owns its BMAD skills gets nothing copied.** If it has workflow BMAD links and
`--drop-workflow-links` is absent, the command makes no change at all, lists them and exits 1. With the
flag they are removed and listed.

N6. **Pairing, for every name, BMAD or not.** Where one folder's entry is real and in the other the name
is free, an installer link or an in-project absolute link, the other becomes the paired link. Where the
name is occupied there, nothing is written and it is reported. Where both are real, neither is touched.

N7. **Other installer links are removed.** Any installer link left after N4 to N6, whatever its name
(the two own skills, a name the workflow no longer ships, any other), is removed and listed. In an owning
project N5's rule decides for workflow BMAD links.

N8. **Never touched:** real entries and everything inside them; obstructions; plain files and dot-names
in the skill folders other than this command's marker and temporaries; anything outside the two skill
folders. Tests compare bytes, modes and link texts of all of these before and after, with a sentinel
file outside the project that an obstruction link points at.

N9. **After a run that exits 0 or 1 without a failed step,** no entry in either folder is an installer
link or an in-project absolute link, except workflow BMAD links held back by N5.

N10. **Notice.** When at least one skill is copied, `.agents/skills/BMAD-NOTICE.md` is written from the
"BMAD Method and its modules" section of `THIRD_PARTY_NOTICES.md` in the workflow's repository, unless a
file of that name exists. If the section cannot be read, the copy proceeds and that is reported.

N11. **Reported, exit 1:** a skipped skill; an obstruction; an occupied name that kept a real skill
unpaired; a nested outside link; a nested repository; real copies of one name that differ; workflow BMAD
links held back; an unreadable notice; a marker name that is not usable. Whether the result is
committed is not part of this command's exit code: `skills check` says that after the commit.

N12. **Interruption and recovery.**
- Before the first copy the command writes the marker, by rename from a temporary file, holding the
  names it will copy. It removes the marker after the last name is real or skipped.
- Each skill is copied to its temporary. Then an installer link at `.agents/skills/<name>` is removed
  and the temporary renamed there; then `.claude/skills/<name>` gets the paired link.
- If copying fails: the temporary is removed, both entries of that name are as they were, the command
  stops with exit 1 naming the skill, the marker stays, and skills converted earlier stay converted.
- If a step after the rename fails: the real copy stays, the command stops with exit 1, the marker
  stays; the next run pairs it (N6).
- At the start of a run, after the refusals and before the plan, leftover temporaries are removed.
- `--drop-workflow-links` given while a marker exists is refused (N2's exit 3): the interrupted copy is
  finished first.
- A run that finds the marker copies each listed name that is a `bmad-*` source and meets N4's
  condition, although the project now owns BMAD skills, and N5 does not hold back installer links for
  listed names. A listed name that is not a single path segment starting `bmad-`, or has no source, is
  reported and not acted on.
Tests inject a failure during the second skill's copy, at the rename, and at the paired link; each is
followed by a second run whose result equals an uninterrupted run's. One test starts from a planted
marker and a planted temporary.

N13. **Record.** The manifest written at the end holds exactly the changes that persisted: a link
removed (path, former target), a link replaced (one entry: path, former target, new target), a link
created (path, target), a directory created (path, file count, and the former target if it replaced a
link), the notice. Temporaries and the marker are not recorded. After a failed run the manifest covers
what persisted up to the failure. A run that changes nothing creates no manifest and no `backups/` folder.

N14. **Second run.** After a clean run, a second run plans no change, writes nothing and exits 0.

N15. **Worktree and clone.** A project is set up by `init` (it owns nothing, so it gets installer links), then `own`, then `git add` of both skill folders and `_bmad`, and a commit.
`skills check` exits 0. Then `git worktree add` and, separately, `git clone`. With the workflow root
renamed away, in each: every file of an expected inventory written out in the test has the same bytes
and executable bit under `.agents/skills`, and is readable through `.claude/skills`; no tracked symlink
has an absolute text; `git ls-files .agents/skills` equals the inventory plus the notice; `skills check`
run there against a second copy of the workflow exits 0.

N16. **Ignored files surface.** With `resources/` in the project's `.gitignore`, after `own`, `git add`
and commit, `skills check` exits 1 with reason `ignored` and lists each file under `resources/`.

N17. **Documents.** `workflow/README.md` and the root `README.md` give the command, its flags, the
commit step, what it removes, and how to recover from an interrupted run; `workflow/README.md` lines
25-29 and 85-92 no longer say a converted project's skill links follow the workflow's checkout.
`DECISIONS-2026-12-16.md` gains one entry.

## Known and accepted

- A skill skipped for an obstruction leaves an owning project with a partial set; nothing later fills
  it. The report says so.
- A killed process leaves no manifest for that run. The marker and the next run cover the files.
- Two runs of the command on one project at the same time are not guarded against.
- The notice is a plain file in `.agents/skills`; `skills check` lists it among plain files and requires
  it committed like everything else there.
- ExecutableOS today (77 real skills in `.claude/skills`, installer links in `.agents/skills`) needs only
  N6 and N7: 77 paired links and the two own links removed. canwe-services (no own skills) needs N4.
- A project holds the workflow's BMAD version as of the day it ran. Updating is a deliberate change in
  that repository.
- `.gitattributes` or LFS rules can change bytes in a clone; N15 is tested without them.
- Until 0c the machine-wide links exist and Claude Code prefers them.
- The client pull request is large (about 1,125 files, 16 MB).

## Planned tests

`workflow/tests/test_manage.py`, with 0d1's fixtures. Starting states with installer links in an owning
project are built by hand. One test per criterion N2 to N16; N8's comparison runs in every writing test;
git tests isolate global and system configuration as in 0d1.

## Verification commands

`cd workflow && python3 -m unittest discover -s tests -p 'test_*.py'`
