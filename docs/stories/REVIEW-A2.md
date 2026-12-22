Independent code review. Repository: morphe-consulting/agentic-flow.

Scope: the one commit on branch `bmad7/A2-review` (base `main` at bb8cfe4). Review with
`git diff bb8cfe4..HEAD -- . ':!workflow/tests/fixtures/bmad7'`. The files under
`workflow/tests/fixtures/bmad7/` are BMAD Method 7.2.1's own, copied unchanged (see `NOTICE.md` there);
read them as the system under test, not as code to review. Reviewed files: `workflow/manage.py`,
`workflow/tests/test_manage.py`, `workflow/README.md`, `README.md`, `THIRD_PARTY_NOTICES.md`,
`DECISIONS-2026-12-16.md`.

Story and acceptance criteria: `docs/stories/bmad7-A2-review.md` (revision 2) on branch `stories/bmad7`:
criteria V1 to V10, its Terms, owner decisions F1 and F2, and its "Known and accepted" list, which is out
of scope for findings (it includes that `init` runs the project's own copy of BMAD's resolver).

What the change does: in a ready BMAD 7 project `init` writes one marked block into each of two team
files, runs BMAD's resolver to learn whether the mandatory review is effective across every layer, and
puts the files back and raises if it is not. It never edits a team's, a person's or a rules file's
content.

This is the only review this change gets. Rank the findings by what they would do on a real project and
say which kind each is: first any way the review can be reported as configured while BMAD would not run
it, any way `init` leaves a project changed after refusing, or changes bytes of a team's file other than
its own block; then other behaviour defects; then gaps in tests and documents.

Known gaps the pull request already lists, not to be reported again: no test with an outer workspace
`_bmad` root; no `render_skill.py` evidence run.

Deliberate readings for you to judge:
- The successful path writes each file, checks, puts the original back, then writes it again through
  the writer so that the backup and the record are made only for an accepted result.
- A team file holding its own entry for a built-in lens or the review lens is refused rather than
  overridden by the block that follows it.

Test evidence (cloud workspace, Python 3.13, tomlkit 0.15.3): `cd workflow && python3 -m unittest discover
-s tests -p 'test_*.py'` ran 254 tests with one failure, `test_no_machine_specific_home_paths_are_tracked`,
which fails identically on the base revision in a container whose home is /root. 9 are new (class
`Bmad7Review`) and run BMAD's real resolver. Mutation checks: 26 guards, 25 failed a test; the survivor
is the count of review-lens entries in a merged list, which BMAD's merge by `id` keeps at one.

Grooming record: one round on revision 1 (Claude not ready, narrowly, size 5; Codex not ready, size 5).
Revision 2 was not groomed, by the owner's process of 2026-12-22.

Rework count in this cycle: 0. Changed files: 6, and 5 fixture files.
