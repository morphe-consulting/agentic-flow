# Story 0d2b: `skills own` copies the workflow's skills into a project that has none

Revision 2 (2026-12-22), after one grooming round on revision 1 (Claude: not ready, size 5; Codex: not
ready, size 8) and the owner's decisions D16 to D18. The main change: the copy is all or nothing. Every
condition that revision 1 handled by skipping a skill is now a refusal before anything is changed, so no
project is ever left with part of the set.
Second half of 0d2 (split 2026-12-22). 0d2a is merged (`main` at `7cd85b2`, PR #5).
Repository: `morphe-consulting/agentic-flow`. Base: `main` at `7cd85b2`.
It builds on 0d1's Terms, `classify_skills`, `skills_report`, `skills_refusal`, `_walk_tree`, and on 0d2a's
`plan_own`, link operations and the record opened before the first change (`Writer.reserve`).
`plan_own` and `skills_own` change; what the 0d1 functions return does not.
Process (owner, 2026-12-22): no second grooming round; the implementer verifies the mechanics, builds with
tests first, then the independent Codex review; a second rejected review goes to the owner.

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
skills are copied and every other link into the workflow is removed and listed. No flag, nothing held.
D14. Of leftover temporaries, only those the interrupted run's own list names may be deleted.
D15. If anything other than a regular file is at the notice's path, the command stops before copying.
D16. All or nothing: if any of the workflow's BMAD skills cannot be copied, the command stops before
changing anything and names every one that is in the way.
D17. A temporary that exists where no interrupted run is on record is the project's: the command stops
and names it, and offers a flag. With `--set-aside-temporaries` it is moved, whole, into this run's
record folder and the copy goes on.
D18. One story.

## Terms

As in 0d1 and 0d2a. In addition:
- The **marker** is `.agents/skills/.own-in-progress` (0d1). It is **valid** when it is a regular file
  holding a JSON list of one or more distinct **usable names**.
- A **usable name** is a single path segment that starts with `bmad-`, contains no `/`, `\` or NUL, and
  is at most 200 bytes.
- The **temporary** of a name is `.agents/skills/.own-tmp-<name>`.
- The **set** is every entry of `<workflow root>/skills` whose name starts with `bmad-`.
- A member of the set is **copyable** when its name is usable, it is a real folder holding a regular
  `SKILL.md`, and, leaving out real `__pycache__` folders with all they hold and regular `*.pyc` and
  `.DS_Store` files, everything in it is a regular file that can be opened for reading or a real folder
  that can be listed. Anything else anywhere in it (a symlink, a special file, a `.git`) makes it not
  copyable.
- A name is **open** in a skill folder when nothing exists at its path there, or its entry is an
  installer link.
- The **notice** is `.agents/skills/BMAD-NOTICE.md`. Its text is the section of `THIRD_PARTY_NOTICES.md`
  beside the workflow folder that begins at the line starting `## BMAD Method and its modules` and ends
  before the next line starting `## `, heading included.
- The command's **working files** are the marker, `.agents/skills/.own-in-progress.new` and
  `.agents/skills/.BMAD-NOTICE.md.new`.
- **Copy mode**: no marker, and the project has no BMAD skills of its own. **Resume mode**: a valid
  marker. In every other case 0d2a's behaviour applies unchanged.
- The **list**: in copy mode, the names of the set, sorted; in resume mode, the marker's names, sorted.
  A listed name is **done** when `.agents/skills/<name>` is a real skill, and **to copy** otherwise.

## Scope

In: `workflow/manage.py`, `workflow/tests/test_manage.py`, `workflow/README.md`, the root `README.md`,
one entry in `DECISIONS-2026-12-16.md`, and the usage text and one comment in `setup/afp.py`. Six files.

Out: `init`; the check's rules; 0d2a's behaviour for a project that has its own BMAD skills; updating a
project's copied skills later; the machine-wide links (0c); `git add`, `git commit`; a restore command;
Windows; running it on any client repository.

## Acceptance criteria

C1. **Same command, one new flag.** `agentic-flow skills own <project> [--dry-run]
[--drop-workflow-links] [--set-aside-temporaries]`, flags in full, both launchers, exit 3 / 1 / 0. In
copy and resume mode `--drop-workflow-links` changes nothing about the run; outside copy mode
`--set-aside-temporaries` changes nothing. The 0d2a tests pass unchanged except those that pin the old
behaviour for a project without BMAD skills of its own or for the marker, each of which is rewritten to
the behaviour below and named in the pull request: the non-owning test, the non-owning parts of the
no-folder test and of the launcher test, and the marker case of the refusals test. Test fixtures gain a
`THIRD_PARTY_NOTICES.md` beside the temporary workflow root, and no test writes into this checkout's
`workflow/backups`.

C2. **Refusals in copy and resume mode.** Exit 3, nothing in the project changed, and the workflow's
`backups` folder as it was (except that a failed attempt to start the record may leave an empty
`backups` folder, as in 0d2a). Every obstacle found is named, not only the first. They are: every 0d2a
refusal other than "the marker exists"; and
- the marker's path exists and the marker is not valid;
- copy mode: the set is empty; or a member is not copyable (with why); or a member's name is not open in
  both skill folders (with which folder and what is there);
- resume mode: a listed name is to copy and is not a copyable member of the set, or is not open in both
  skill folders. The message says the copy can be abandoned by deleting the marker;
- the notice's text cannot be read; something other than a regular file is at the notice's path;
  anything at all is at `.claude/skills/BMAD-NOTICE.md`;
- `.own-in-progress.new` or `.BMAD-NOTICE.md.new` exists and is not a regular file;
- an entry of `.agents/skills` differs only in case from the temporary of a listed name;
- copy mode without `--set-aside-temporaries`: anything exists at the temporary of a listed name. The
  message names each and the flag;
- resume mode: the temporary of a listed name exists and is not a real folder.

C3. **Plan, in full, before any write.** The plan is worked out from the disk as it is, with every listed
name taken as a real skill in `.agents/skills`. It names every skill to copy, every temporary to set
aside or to delete, every link to create, replace or remove (0d2a's rules, with no hold), every blocked
name, and whether the notice will be written. `--dry-run` prints it and writes nothing at all. Its exit
is 3 where the run would refuse, 1 where the plan has a blocked name or the report built without git
names one of 0d2a's unfixable reasons, otherwise 0.

C4. **Order of a run, after the plan.**
1. The record is opened. If it cannot be: exit 3, nothing changed.
2. Copy mode with the flag: each existing temporary of a listed name is moved by rename into
   `set-aside/` in this run's record folder, and recorded. If one cannot be moved (another filesystem,
   for instance) the run stops there.
3. Resume mode: each existing temporary of a listed name is deleted, following no link in it.
4. Copy mode: the marker is written with the list, as `.own-in-progress.new` and then renamed. A leftover
   regular `.own-in-progress.new` is removed first, never written into.
5. Each name to copy, in order (C5).
6. Every other change of the plan: pairs for the project's other skills, removal of every remaining link
   into the workflow.
7. The notice (C7).
8. The marker is removed.
A step that fails stops the run: exit 1, the step and its path are named, what was done stays done, the
next steps are not printed. The marker is then present exactly when step 4 completed and step 8 did not.

C5. **One name to copy.** The source is copied to the temporary: exactly its regular files outside cache
names, with their bytes, 0755 where the source file is executable by its owner and 0644 otherwise,
folders 0755 (empty ones too), whatever the umask. Then an installer link at `.agents/skills/<name>` is
removed and the temporary renamed there. Then `.claude/skills/<name>` becomes the paired link, an
installer link there replaced. If the copy to the temporary fails, the temporary is removed if it can
be. If the rename fails after the link was removed, the link stays removed and the temporary stays.

C6. **Never touched.** Everything in the project except: the top-level links 0d2a may change;
`.agents/skills/<name>` created for a listed name; the notice; the working files; the temporaries of
listed names; and the folders `.claude`, `.claude/skills`, `.agents`, `.agents/skills`, which may be
created. A regular working file left by an earlier run is removed and made anew, never written in place
(a test hard-links one to a file outside the project). Any other `.own-tmp-*` is left as it is and named
in the output with the note that `git add` would include it; a folder, file or link of that name does not
change the exit code, while a special file there is a blocked name as in 0d2a, in every run. An entry
whose name differs only in case from a listed name's temporary is a refusal (C2): on a filesystem that
ignores case it would answer to that name. Every
test compares the whole project and a sentinel folder outside it, before and after, against the whole
difference the test states.

C7. **Notice.** If no file is at the notice's path, the notice is written as `.BMAD-NOTICE.md.new` and
renamed there, so it is complete or absent. A regular file already there is left as it is.

C8. **Exit of a run.** 1 when a step failed, and when, after the run, the plan had a blocked name or the
report built without git names any reason (as 0d2a). Otherwise 0.

C9. **Record.** As 0d2a (opened first, rewritten after every change, printed if it cannot be updated),
holding exactly what persisted, in order: a temporary set aside (path, where it went); a link removed,
replaced or created (as 0d2a); a skill folder created (path, number of files); the notice (path). Where
an installer link becomes a real folder there are two entries for the path: the removal, then the
folder. Working files, deleted temporaries and created parent folders are not recorded. Tests compare the
record with the whole difference in both directions, after failed runs too; where the record itself
could not be updated, the printed record is the one compared.

C10. **Interruption.** For each of these, a first run stopped there and then a run with only the project
as argument. The first run: exit 1, the marker present or absent as C4 says, the record equal to the
difference. The second run: exit 0, and the project then equal, path for path (bytes, modes, link
texts), to the project after one uninterrupted run from the same start.
- writing the marker fails (before and at the rename);
- the copy of the second skill fails part-way;
- the rename of the second skill fails after its installer link was removed;
- the paired link of the second skill fails;
- the removal of a workflow link in step 6 fails;
- the notice fails after part of it was written;
- removing the marker fails;
- the record cannot be updated after the first skill's folder was created.
And one state planted as a killed process would leave it, with no first run to assert: a valid marker,
the first skill real and unpaired, the temporary of the second holding a partial copy and a link to the
sentinel, an unlisted `.own-tmp-other` folder holding a file. After the run: exit 0, the project equal
to an uninterrupted run's plus `.own-tmp-other`, which is unchanged and named; the sentinel unchanged.

C11. **Resume, edge cases.** A marker whose every name is done: pairs, removals and the notice are
completed, the marker removed, exit by C8. A done name whose source is gone: nothing about it is
checked or copied. A name real only in `.claude/skills`, or whose source is gone and is to copy: C2's
refusal.

C12. **Set aside.** Copy mode, a folder, a file and a link at three listed names' temporaries, the
folder holding a link to the sentinel. Without the flag: C2's refusal naming all three, nothing changed.
With it: each is in `set-aside/` of the record folder exactly as it was (the sentinel untouched), the
record says so, and the copy completes with exit 0.

C13. **Second run.** After a run that exits 0, a second run plans nothing, writes nothing, leaves the
workflow's `backups` folder as it is, and exits 0.

C14. **Worktree and clone.** A project set up by `init` (installer links in both folders), with one real
skill of its own that is not BMAD in `.claude/skills`, committed; then `own`; then `git add` of the two
skill folders and `_bmad` and a commit. `skills check` exits 0. In a `git worktree` and in a `git clone`,
with the workflow root renamed away: every file of an inventory written out in the test has the same
bytes and executable bit under `.agents/skills` and is readable through `.claude/skills`; no tracked
symlink has an absolute text; `git ls-files .agents/skills` equals the inventory, the notice and the
link for the project's own skill; `skills check` there, run from a second copy of the workflow, exits 0.

C15. **The shipped set.** One test copies this repository's real `workflow/skills` and
`THIRD_PARTY_NOTICES.md` into a temporary workflow root and runs `own` on an empty project: exit 0;
every `bmad-*` skill the repository ships is real in `.agents/skills`; the number of files copied equals
the number of regular files in the sources outside cache names; the two own skills are not there; the
notice equals the section, from its heading to the line before the next heading.

C16. **Ignored files surface.** With `resources/` in the project's `.gitignore`, after `own`, `git add`
and a commit, `skills check` exits 1 with reason `ignored`, and its report dictionary lists every file
under a `resources/` folder.

C17. **Documents.** Both READMEs: what the copy does and where; that it is all or nothing; the new
flag; the commit step; the notice; that an interrupted run is finished by running the command again and
abandoned by deleting the marker; that copied skills are the workflow's as of that day; that the copy
needs `THIRD_PARTY_NOTICES.md` beside the workflow folder. `setup/afp.py`'s usage text and its comment
on what the command writes. `DECISIONS-2026-12-16.md` gains one entry.

## Known and accepted

- A marker placed by hand, or committed, puts any project in resume mode, including one with its own
  BMAD skills: the listed names are copied and workflow links removed without `--drop-workflow-links`.
  The marker is this command's file; `skills check` reports it.
- A plugin-only install has no `THIRD_PARTY_NOTICES.md` beside the workflow folder, so the copy refuses
  there with one line.
- A process killed mid-run leaves a record current to its last completed change, and possibly a working
  file, which the next run replaces.
- A set-aside temporary can only be moved within one filesystem.
- Two runs on one project at the same time are not guarded against.
- `skills check` requires the notice committed like everything else in `.agents/skills`.
- `.gitattributes` or LFS rules can change bytes in a clone; C14 is tested without them.
- Until 0c the machine-wide links exist and Claude Code prefers them.
- The client pull request is large (about 1,125 files, 16 MB).

## Planned tests

`workflow/tests/test_manage.py`, class `SkillsOwnCopy`, on 0d2a's helper extended to folders, files, two
record entries for one path and set-asides. At least one test per criterion; C2 one case per refusal and
one with several obstacles at once; C5 with a cache-named source file, an executable, an empty folder
and a restrictive umask; C10 one test per bullet; twelve or more names in one plan; both launchers
against an isolated workflow root. Mutation checks on each guard before review.

## Verification commands

`cd workflow && python3 -m unittest discover -s tests -p 'test_*.py'`
