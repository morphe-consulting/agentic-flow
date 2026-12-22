Independent code review. Repository: morphe-consulting/agentic-flow.

Scope: the one commit on branch `bmad7/0d2b-skills-own-copy` (base `main` at 7cd85b2).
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

Test evidence (cloud workspace, Python 3.13, git 2.43): `cd workflow && python3 -m unittest discover
-s tests -p 'test_*.py'` ran 206 tests with one failure, `test_no_machine_specific_home_paths_are_tracked`,
which fails identically on the base revision in a container whose home is /root. 28 are new (class
`SkillsOwnCopy`). Mutation checks: 41 guards of this change altered one at a time, 40 failed a test; the
survivor is the early opening of the record in a resume with only the notice left. 32 mutations from
0d2a that still apply were rerun and all failed a test. No JavaScript changed, so the Node suite was not
rerun.

Grooming record: one round on revision 1 (Claude not ready, size 5; Codex not ready, size 8). The owner
decided D16, D17 and D18 on 2026-12-22; revision 2 was not groomed again. A second rejection goes to the
owner.

Rework count in this cycle: 0. Changed files: 6.
