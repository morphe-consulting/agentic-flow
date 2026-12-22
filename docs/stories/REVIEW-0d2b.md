Independent code review. Repository: morphe-consulting/agentic-flow.

Scope: the two commits on branch `bmad7/0d2b-skills-own-copy` (base `main` at 7cd85b2).
Review with `git diff 7cd85b2..HEAD`. Six files: `workflow/manage.py`, `setup/afp.py`,
`workflow/tests/test_manage.py`, `workflow/README.md`, `README.md`, `DECISIONS-2026-12-16.md`.

Story and acceptance criteria: `docs/stories/bmad7-0d2b-skills-own-copy.md` (revision 2) on branch
`stories/bmad7`: criteria C1 to C17, its Terms, owner decisions D13 to D18, and its "Known and accepted"
list, which is out of scope for findings. It builds on `bmad7-0d1-skills-check.md` and
`bmad7-0d2a-skills-own-links.md`, both merged.

What the change does: in a project with no BMAD skills of its own, `skills own` now copies every `bmad-*`
skill of the workflow into `.agents/skills`, links each from `.claude/skills`, removes the remaining links
into the workflow, and writes the licence notice. The copy is all or nothing: every obstacle is a refusal
before any change. The list is kept in `.agents/skills/.own-in-progress` so that a rerun finishes an
interrupted copy. New flag `--set-aside-temporaries`.

Deliberate readings for you to judge:
- C1: four 0d2a tests pinned the old behaviour and were rewritten or removed; the pull request names them.
- C10: each interruption test asserts the first run's whole difference, then that a second run ends in a
  project equal path for path to an uninterrupted run in a second project built the same way.
- C15: the notice is the section with trailing blank lines trimmed to one newline.
- The record is opened for every copy or resume run, also one with nothing to record, and removed again
  if it stays empty.

Check in particular:
- any way the command changes a project and then refuses, or copies part of the set and exits 0;
- any write or delete outside what C6 allows: an unlisted `.own-tmp-*`, a temporary where no marker
  exists and the flag is absent, a leftover working file written in place, anything followed through a
  link, in the source or in the project;
- any state an interrupted run can leave from which a plain rerun does not reach the uninterrupted
  result, or reaches it while losing a record of what it changed;
- a marker that makes the command act on a path outside `.agents/skills/<name>` and
  `.claude/skills/<name>`;
- that a project with BMAD skills of its own and no marker behaves exactly as at the base revision;
- that each new test would fail against a weakened implementation and none passes vacuously, and that
  no test writes into the checkout's own `workflow/backups`.

Review 1 (REQUEST_CHANGES, 9 findings) and what the second commit does about each:
1. Resume skipped the temporary of a name already done. Every listed name's temporary is now checked:
   deleted if a folder, a refusal otherwise.
2. A name's first obstacle hid its others, and an empty set hid the notice checks. Every check now runs
   for every name and the refusal lists all of it.
3. The workflow's `skills` folder was read through a symlink. It must now be a real folder, in a copy
   and in a resume.
4. The plan left out the installer links in `.agents/skills` that the copies replace. They are now
   listed with the other removals.
5. A special file named `.own-tmp-*` counted as a blocked name. In copy and resume mode temporaries are
   left out of that check; any other special file still counts.
6. Folders made for a project with its own skills were forced to 0755. They follow the umask again, as at
   the base revision; only a copy sets modes.
7. The set-aside test could not see a changed file. It now compares everything set aside, kind, mode,
   bytes and link text, the entries themselves included.
8. The worktree and shipped-set tests ran the command outside the helper. Both now go through it with
   their whole expected difference; the shipped set's is built by a walk the test makes of the sources.
9. The root README now says the copy is the workflow's as of that day, needs `THIRD_PARTY_NOTICES.md`
   beside the workflow folder, makes relative links in `.claude/skills`, and which temporaries the flag
   applies to.

Review 2 (the runner logged `invalid_review_verdict`; the text is HALT_REWORK, safety, 9 findings). Under
the owner's process a second rejection goes to him; he chose on 2026-12-22 to have all nine fixed and then
to decide on the merge without a third review. The third commit:
1. Temporaries are told by the exact names on disk; an entry differing only in case from a listed name's
   temporary is a refusal, in a copy and in a resume.
2. A temporary is cleaned up after a failed copy only once this run has made it.
3. The notices file is opened as a regular file, without following a link or waiting on a pipe.
4. Unreadable skill folders, `core.symlinks` false and a bad `backups` folder are gathered with every
   other obstacle; the abandon hint is added in a resume.
5. A special file named `.own-tmp-*` is left out of the blocked check only when this run sets it aside;
   an unlisted one is blocked in the copy and in the unchanged second run alike.
6. A marker the JSON parser cannot take (deep nesting, bad bytes) is a refusal.
7. The umask test goes through the whole-difference helper.
8. Both launchers, in all three forms, make a real copy with `--set-aside-temporaries` from a second
   installation in a temporary folder, with the project, sentinel, record and the checkout's own
   `backups` compared.
9. A resume with only the notice left, with the record unopenable: exit 3, nothing changed.

Test evidence after the third commit (cloud workspace, Python 3.13, git 2.43): 215 tests, one failure,
`test_no_machine_specific_home_paths_are_tracked` (home is /root there). Mutation checks: 54 guards of
this change, 53 failed a test; the survivor removes the regular-file test on the notices file, which the
non-blocking open makes redundant for a pipe.

Rework count in this cycle: 2. Changed files: 6. No third review was run.
