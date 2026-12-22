# Story 0d2b: `skills own` copies the workflow's skills into a project that has none

Second half of 0d2 (split 2026-12-22). 0d2a is merged (`main` at `7cd85b2`, PR #5): `skills own` pairs a
project's own skills and removes the workflow's links, and leaves a project with no BMAD skills of its
own unchanged. This story adds the copy for that project. It was rewritten from
`bmad7-0d2-skills-own.md` revision 2 with both grooming reports on it and the two reviews of 0d2a in hand.
Repository: `morphe-consulting/agentic-flow`. Base: `main` at `7cd85b2`.
It uses, without changing what they return: 0d1's Terms, `classify_skills`, `skills_report`,
`skills_refusal`, `_walk_tree` (`workflow/manage.py`), and 0d2a's `plan_own`, its link operations and the
record opened before the first change (`Writer.reserve`).

## Why

A project that has no BMAD skills of its own (canwe-services) gets them from `init` as absolute links
into the workflow's folder. They cannot be committed usefully, so a worktree or clone has none. This
adds the one-time, explicit copy: real files under `.agents/skills`, relative links under
`.claude/skills`.

## Owner decisions that apply

From 2026-12-21: D1 explicit command only. D2 copied skills go to `.agents/skills/<name>` with the paired
link at `.claude/skills/<name>`. D3 nothing is copied into a project that has BMAD skills of its own.
D4, D5, D7, D9 as in 0d2a. D11 the BMAD licence notice travels with the copied skills.

From 2026-12-22:
D13. A run that resumes an interrupted copy finishes as the uninterrupted run would have: the listed
skills are copied and every other link into the workflow is removed and listed. No flag is needed and
nothing is held.
D14. Of leftover temporaries, only those the interrupted run's own list names may be deleted. Any other
`.own-tmp-*` folder is left alone and mentioned.
D15. If anything other than a regular file is at the notice's path, the command stops before copying and
changes nothing.

## Terms

As in 0d1 and 0d2a. In addition:
- The **marker** is `.agents/skills/.own-in-progress` (0d1). It is **valid** when it is a regular file
  holding a JSON list of distinct strings, each a single path segment that starts with `bmad-` and
  contains no `/`, `\` or NUL and is not `.` or `..`.
- The **temporary** of a name is `.agents/skills/.own-tmp-<name>`.
- A **source** is `<workflow root>/skills/<name>`, named `bmad-*`, a real folder holding a regular
  `SKILL.md`. It is **copyable** when, leaving out real `__pycache__` folders with all they hold and
  regular `*.pyc` and `.DS_Store` files, everything in it is a regular file or a real folder that could be
  read. Anything else anywhere in it (a symlink, a special file, a `.git`, an unreadable folder) makes it
  not copyable.
- A name is **open** in a skill folder when nothing exists at its path there, or the entry is an
  installer link.
- The **notice** is `.agents/skills/BMAD-NOTICE.md`; its text is the section headed "BMAD Method and its
  modules" of `THIRD_PARTY_NOTICES.md` beside the workflow folder, up to the next `## ` heading.
- **Copy mode**: no marker, and the project has no BMAD skills of its own. **Resume mode**: a valid
  marker. In every other case 0d2a's behaviour applies unchanged.
- The **list**: in copy mode, every source that is copyable and whose name is open in both skill folders,
  sorted; in resume mode, the marker's names.

## Scope

In: `workflow/manage.py`, `workflow/tests/test_manage.py`, `workflow/README.md`, the root `README.md`,
one entry in `DECISIONS-2026-12-16.md`; `setup/afp.py` only if its usage text needs a word. Six files at
most.

Out: `init`; the check's rules; 0d2a's behaviour for a project that has its own BMAD skills; updating a
project's copied skills later; the machine-wide links (0c); `git add`, `git commit`; a restore command;
Windows; running it on any client repository.

## Acceptance criteria

C1. **Same command.** `agentic-flow skills own <project> [--dry-run] [--drop-workflow-links]`, flags in
full, both launchers, exit 3 / 1 / 0 as in 0d2a. In copy and resume mode `--drop-workflow-links` is
accepted and changes nothing about the run. The 0d2a tests pass unchanged except the two that pin "a
project without its own BMAD skills is left as it is" and "the marker is a refusal", which this story
replaces.

C2. **Refusals in copy and resume mode: exit 3, one line, nothing written, no `backups/` folder.**
Every 0d2a refusal other than "the marker exists", and:
- the marker's path exists and the marker is not valid (a link, a folder, unreadable, not JSON, not such
  a list, an empty list);
- copy mode and the list is empty (the workflow has no copyable BMAD skill whose name is open);
- the notice's text cannot be read from the workflow;
- something other than a regular file is at the notice's path, or anything at all is at
  `.claude/skills/BMAD-NOTICE.md`;
- the temporary of a listed name exists and is not a real folder;
- `.agents/skills/.own-in-progress.new` exists and is not a regular file.

C3. **Plan, in full, before any write.** The plan names every skill to copy, every listed name skipped
with its reason, every leftover temporary to delete, every link to create, replace or remove, every
blocked name, and whether the notice will be written. `--dry-run` prints it and writes nothing at all:
no temporary is deleted, no folder made, no marker.

C4. **Order of a run.** (1) the record is opened; (2) in resume mode, the temporaries of listed names are
deleted, without following any link in them; (3) in copy mode the marker is written, as
`.own-in-progress.new` then renamed; (4) each listed name in order (C5); (5) with the marker's names
counted as the project's own, 0d2a's pairing and removal for every name, with no hold (D13); (6) the
notice (C7); (7) the marker is removed. A failed step stops the run there: exit 1, the step is named, the
marker stays, what was done stays done, no next steps are printed.

C5. **One listed name.**
- `.agents/skills/<name>` is already a real skill: nothing is copied (resume).
- The name is open in both folders and its source is copyable: the source is copied to the temporary;
  then an installer link at `.agents/skills/<name>` is removed and the temporary is renamed to
  `.agents/skills/<name>`; then `.claude/skills/<name>` becomes the paired link (an installer link there
  replaced). The copy has exactly the source's regular files with their bytes, 0755 where the source
  file is executable by its owner and 0644 otherwise, folders 0755, cache names left out.
- Otherwise the name is skipped and reported with the reason (no source, source not copyable and why,
  the name is taken in which folder and by what). Nothing at a taken path is changed.
- If the copy to the temporary fails, the temporary is removed if it can be. If the rename fails after
  the link was removed, the link stays removed and the temporary stays. Either way C4's failed-step rule
  applies, and the next run (resume) deletes the temporary and copies the name again.

C6. **Never touched.** Everything in the project except: the top-level links 0d2a may change;
`.agents/skills/<name>` created for a listed name; the notice; the marker and `.own-in-progress.new`; the
temporaries of listed names; and the four folders `.claude`, `.claude/skills`, `.agents`,
`.agents/skills`, which may be created. Any other `.own-tmp-*` is left as it is and named in the output
(D14); it does not change the exit code. Every test compares the whole project and a sentinel folder
outside it before and after against the whole difference the test states, as 0d2a's helper does,
extended to created folders and files.

C7. **Notice.** After step 5, if at least one listed name is a real skill in `.agents/skills` and no
file is at the notice's path, the notice is written there with the text C2 read. An existing regular
file is left as it is.

C8. **Exit.** 1 when a step failed; when a listed name was skipped; and when, after the run, the report
built without git names any reason (as 0d2a). Otherwise 0. After a run with no failed step the marker is
gone, also when names were skipped, and the project then has whatever was copied: if that is nothing, it
is unchanged apart from removed workflow links and still has no BMAD skills of its own.

C9. **Record.** As 0d2a: opened before the first change, rewritten after every change, printed if it
cannot be updated; and it holds exactly what persisted, in order: a link removed, replaced or created
(as 0d2a), a skill folder created (path, number of files), the notice (path). The marker,
`.own-in-progress.new`, temporaries and created parent folders are not recorded. Tests compare the
record with the whole difference in both directions, after failed runs too.

C10. **Interruption.** For each of these, a first run stopped there and a second run with no arguments
but the project: the second run exits 0, and the project then equals, path for path (bytes, modes, link
texts), the project after one uninterrupted run:
- the copy of the second skill fails part-way;
- the rename of the second skill fails after its installer link was removed;
- the paired link of the second skill fails;
- the removal of a workflow link in step 5 fails;
- writing the notice fails;
- removing the marker fails;
- a state planted as a killed process would leave it: a valid marker, the first skill real and unpaired,
  the temporary of the second holding a partial copy and a link pointing at the sentinel, an unlisted
  `.own-tmp-other` folder holding a file. After the second run `.own-tmp-other` is unchanged and named,
  and the sentinel is unchanged.
Each first run's immediate state is asserted too: exit 1, the marker present, the record equal to the
difference.

C11. **Resume when the list no longer fits.** A listed name whose source is gone, or is no longer
copyable, or whose name is now taken: skipped and reported, the other names finished, the marker
removed, exit 1. A marker whose every name is already real: the pairs, removals and notice are
completed, the marker removed, exit 0.

C12. **Second run.** After a run that exits 0, a second run plans nothing, writes nothing, makes no
`backups/` folder, and exits 0 (the project now has its own BMAD skills, so this is 0d2a's path).

C13. **Worktree and clone.** A project set up by `init` (installer links in both folders), with one real
skill of its own that is not BMAD in `.claude/skills`, committed; then `own`; then `git add` of the two
skill folders and `_bmad` and a commit. `skills check` exits 0. In a `git worktree` and in a `git clone`,
with the workflow root renamed away: every file of an inventory written out in the test has the same
bytes and executable bit under `.agents/skills` and is readable through `.claude/skills`; no tracked
symlink has an absolute text; `git ls-files .agents/skills` equals the inventory, the notice and the
link for the project's own skill; `skills check` there, run from a second copy of the workflow, exits 0.

C14. **The shipped set.** One test copies this repository's real `workflow/skills` and
`THIRD_PARTY_NOTICES.md` into a temporary workflow root and runs `own` on an empty project: every
`bmad-*` skill the repository ships is real in `.agents/skills`, the number of files copied equals the
number of regular files in the sources outside cache names, the two own skills are not there, and the
notice begins with the section's heading.

C15. **Ignored files surface.** With `resources/` in the project's `.gitignore`, after `own`, `git add`
and a commit, `skills check` exits 1 with reason `ignored` and its report lists every file under a
`resources/` folder.

C16. **Documents.** Both READMEs: what the copy does and where, the commit step, the notice, that an
interrupted run is finished by running the command again, and that copied skills are the workflow's as
of that day. `DECISIONS-2026-12-16.md` gains one entry.

## Known and accepted

- A name skipped in copy mode leaves the project with a partial set; nothing later fills it (D3).
- A process killed while the marker is being renamed can leave `.own-in-progress.new`; the next run
  overwrites it.
- A process killed mid-run leaves a record that is current to its last completed change.
- Two runs on one project at the same time are not guarded against.
- `skills check` requires the notice committed like everything else in `.agents/skills`.
- `.gitattributes` or LFS rules can change bytes in a clone; C13 is tested without them.
- Until 0c the machine-wide links exist and Claude Code prefers them.
- The client pull request is large (about 1,125 files, 16 MB).

## Planned tests

`workflow/tests/test_manage.py`, class `SkillsOwnCopy`, on 0d2a's helper extended per C6. At least one
test per criterion; C2 one case per refusal; C5 one case per skip reason, with a cache-named source file
and an executable; C10 one test per bullet; twelve or more names in one plan; both launchers.
Mutation checks on each guard before review.

## Verification commands

`cd workflow && python3 -m unittest discover -s tests -p 'test_*.py'`
