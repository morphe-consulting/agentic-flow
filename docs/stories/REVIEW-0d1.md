Independent code review. Repository: morphe-consulting/agentic-flow.

Scope: the single commit on branch `bmad7/0d1-skills-check` (base `main` at 5ab3ff7).
Review with `git diff 5ab3ff7..HEAD`. Six files: `workflow/manage.py`, `setup/afp.py`,
`workflow/tests/test_manage.py`, `workflow/README.md`, `README.md`, `DECISIONS-2026-12-16.md`.

Story and acceptance criteria: `docs/stories/bmad7-0d1-skills-check.md` on branch `stories/bmad7`
(revision 4): criteria K1 to K11 with K8a, the Terms section, owner decisions D3, D4, D6, D8, D9, D12,
and the "Known and accepted" list, which is out of scope for findings. The follow-on story
`docs/stories/bmad7-0d2-skills-own.md` is not part of this change; read it only to judge whether the
report gives it what it needs.

What the change does: adds a read-only `skills check <project>` command (exit 0, 1 or 3) that classifies
every entry of `.claude/skills` and `.agents/skills` and compares the commit at HEAD with the disk
without using git's index; and makes `init` add no workflow skill to a project that owns BMAD skills, and
link no skills where a skill folder is a symlink or blocked.

Two deliberate readings of the story, for you to judge:
- K5 says the object id of a file's raw bytes is compared, naming `git hash-object --no-filters`. The
  code computes that id in-process (`_blob_id`) and a test asserts it equals git's `--no-filters` id. No
  filter can run and no path-resolution trap applies.
- Besides the variables K5 names, git is also run with `GIT_NO_REPLACE_OBJECTS=1`.

Check in particular:
- any way a project can exit 0 while a fresh clone or worktree of HEAD would lack a skill, a link, or
  hold different bytes, modes or link texts (outside the story's known limits);
- any way a healthy committed project exits 1;
- any write by the check: to the project, to the workflow's `backups/`, or to anything under `.git`;
- `init`: that a project which does not own BMAD skills gets exactly what the base revision gives, and
  that nothing existing in an owning project's skill folders is changed or removed;
- that each new test would fail on the base revision or against a weakened implementation, and none
  passes vacuously; that the tests isolate git configuration and the home folder;
- `setup/afp.py`: exit codes passed through, the earlier-checkout message before the missing-packages
  check, both argument forms.

Test evidence (cloud workspace, Python 3.13, git 2.43): `cd workflow && python3 -m unittest discover
-s tests -p 'test_*.py'` ran 128 tests with one failure, `test_no_machine_specific_home_paths_are_tracked`,
which fails identically on the base revision in a container whose home is /root. 50 of the 128 are new.
Mutation checks: removing the content comparison fails 3 tests; disabling ownership in `init` fails 5;
dropping `--no-index` fails 1; not listing `.claude` and `.agents` fails 1. No JavaScript changed, so the
Node suite was not rerun. The check was also run by hand on two real repositories without changing them.

Grooming record: four rounds. Round 4: Claude ready, size 5; the Codex pass on revision 4 was not run,
and the owner approved scope and build on 2026-12-21 after the implementer's own verification of the git
mechanics.

Rework count in this cycle: 0. Changed files: 6.
