Independent code review. Repository: morphe-consulting/agentic-flow.

Scope: the one commit on branch `bmad7/0d2a-skills-own-links` (base `main` at 31fcb2e).
Review with `git diff 31fcb2e..HEAD`. Six files: `workflow/manage.py`, `setup/afp.py`,
`workflow/tests/test_manage.py`, `workflow/README.md`, `README.md`, `DECISIONS-2026-12-16.md`.

Story and acceptance criteria: `docs/stories/bmad7-0d2a-skills-own-links.md` on branch `stories/bmad7`:
criteria L1 to L14, its Terms, the owner decisions it lists, and its "Known and accepted" list, which is
out of scope for findings. Terms and the classifier come from `docs/stories/bmad7-0d1-skills-check.md`,
already merged. Copying skills into a project that has none is Story 0d2b and not part of this change.

What the change does: adds `skills own <project> [--dry-run] [--drop-workflow-links]`. In a project that
has real `bmad-*` skills it creates or replaces links so that each real skill has `../../<folder>/<name>`
in the other skill folder, and removes the remaining links into the workflow. It copies nothing and does
not commit.

One deliberate reading for you to judge: L9. The run's exit is 1 when, after the run, the report built
without git still names any reason; the dry run predicts its exit from the state before the run.

Check in particular:
- any write outside the entries the plan lists: a real file, a link that leads elsewhere, a plain file,
  anything outside `.claude/skills` and `.agents/skills` (other than the manifest under `backups/`);
- any way a link is removed or replaced that the story does not allow, including without
  `--drop-workflow-links` where workflow BMAD links exist;
- any way `--dry-run`, a refusal, a held run or a project without its own BMAD skills writes anything;
- a failure between removing a link and creating its replacement: what the manifest then says, and
  whether a second run completes;
- whether after `own`, `git add` and a commit, `skills check` exits 0 and a worktree and a clone work
  without the workflow folder;
- that each new test would fail against a weakened implementation and none passes vacuously;
- `setup/afp.py`: both argument forms, exit codes passed through.

Test evidence (cloud workspace, Python 3.13, git 2.43): `cd workflow && python3 -m unittest discover
-s tests -p 'test_*.py'` ran 170 tests with one failure, `test_no_machine_specific_home_paths_are_tracked`,
which fails identically on the base revision in a container whose home is /root. 18 of the 170 are new
(class `SkillsOwn`). Mutation checks on 20 guards: 16 failed a test; 2 are equivalent; 2 showed missing
coverage and tests were added for them, without rerunning the set. No JavaScript changed, so the Node
suite was not rerun.

Grooming record: one round on the unsplit Story 0d2 (Claude not ready, size 5; Codex not ready, size 8,
split). The owner chose the split on 2026-12-22 and a lighter process for it: no second grooming round,
the implementer's own verification, then this review. A second rejection goes to the owner.

Rework count in this cycle: 0. Changed files: 6.
