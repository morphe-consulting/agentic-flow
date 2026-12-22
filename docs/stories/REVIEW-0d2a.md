Independent code review. Repository: morphe-consulting/agentic-flow.

Scope: the two commits on branch `bmad7/0d2a-skills-own-links` (base `main` at 31fcb2e).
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

Review 1 (HALT_REWORK, safety, 6 findings; the owner chose to fix all six and review once more) and what
the second commit does about each:
1. A symlink at the workflow's `backups` redirected the manifest. Now `own` refuses, before any link is
   touched, when that folder is a symlink or not a folder (L2).
2. `--dro` was accepted for `--drop-workflow-links`. Abbreviations are now off for `skills own`; a test
   runs five abbreviations through `main` and finds exit 2 and an unchanged project (L1).
3. The plan showed ten entries per category. It now prints every entry, one to a line; tests use twelve
   replacements, twelve removals and twelve held links (L10).
4. The dry run classified the resolved path while the plan classified the path as given. Both now use the
   path as given; a test gives the project through a symlinked alias with an absolute link spelled
   through it and finds exit 0 from the dry run and from the run.
5. The writing helper left out skill links, allowed any new folder and ignored folder modes. It now
   compares the whole project with folder modes and a sentinel folder outside it on every run; only
   top-level links of the two skill folders may differ (and the two folders may be created), runs that
   must not write must leave no difference, and the links that changed are compared in each test with
   what it expects. An obstruction pointing at the sentinel is in the obstruction tests, not in every
   fixture; the story's L7 now says so.
6. The failure test did not prove every change was recorded. Every run now compares the manifest with the
   full before-and-after difference in both directions; the failure test states the whole expected
   difference: four removals, one replacement, and the failed replacement as a removal.

Review 2 (HALT_REWORK, safety, 6 findings). Under the lighter process a second rejection goes to the owner,
who chose on 2026-12-22 to have all six fixed and then to decide on the merge without a third review. The
third commit:
1. and 2. The record is opened before the first change, in a folder made exclusively for the run, with
   the manifest created without following anything; it is rewritten after every change. If it cannot be
   opened, exit 3 and nothing is changed; if it cannot be updated, the changes made are printed.
3. A special file directly in a skill folder is listed as blocked and gives exit 1, in the dry run too.
4. The failure message names the step and the link in the project.
5. Runs that must not write are compared complete, folders included; a fixture without `.agents` covers a
   dry run, a refusal, a hold and a project without its own BMAD skills.
6. Every writing run in the tests is given the whole difference it expects and fails on any other.

Test evidence after the third commit (cloud workspace, Python 3.13, git 2.43): 178 tests, one failure,
`test_no_machine_specific_home_paths_are_tracked` (home is /root there). 26 are new. Mutation checks: 37,
of which 36 failed a test; the survivor is an early return in `plan_own` that `skills_own` repeats.

Rework count in this cycle: 2. Changed files: 6. No third review was run.
