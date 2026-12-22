Independent code review. Repository: morphe-consulting/agentic-flow.

Scope: the two commits on branch `bmad7/0d1-skills-check` (base `main` at 5ab3ff7).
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

Review 1 (REQUEST_CHANGES, 11 findings) and what the second commit does about each:
1. A folder named `*.pyc` or `.DS_Store` was skipped with its contents. Now only `__pycache__` folders
   and `*.pyc` / `.DS_Store` files are left out; such folders are inspected and classified.
2. A nested link whose target does not exist was accepted without resolving. Now it is resolved as far
   as it goes and must land inside the skill; the "resolved only" fixtures are lexically inside.
3. The path was validated before `..` was collapsed and inspected after. Now the resolved folder is both
   validated and inspected, and the report names it.
4. A pipe was treated as a regular file and read. Now special files are reported as inspection failures
   and never opened, in the commit comparison and the two-copy comparison.
5. A nested repository's `.git` was dropped from the per-file findings. Now its own files are listed as
   uncommitted alongside `nested-repository`.
6. Any failure to read HEAD was `no-commit`. Now only an unborn branch is; a HEAD whose commit cannot be
   read is `git-failed` with git's message.
7. The printed report named only problem kinds. Now it names real and paired entries too.
8. Failure tests bypassed the no-write proof. Now they run through it, under the injected failure.
9. `afp` exit 1 and 3 were tested in one argument form. Now both forms, with the no-changes-line
   assertion on each, and a direct run of the command.
10. Fixtures kept inherited git overrides. Now every inherited `GIT_` variable is dropped.
11. The root README lacked blocked-folder and moved-checkout behaviour. Both READMEs now state them, and
    the test checks both.

Test evidence (cloud workspace, Python 3.13, git 2.43): `cd workflow && python3 -m unittest discover
-s tests -p 'test_*.py'` ran 135 tests with one failure, `test_no_machine_specific_home_paths_are_tracked`,
which fails identically on the base revision in a container whose home is /root. 57 of the 135 are new.
Mutation checks: removing the content comparison fails 3 tests; disabling ownership in `init` fails 5;
dropping `--no-index` fails 1; not listing `.claude` and `.agents` fails 1; skipping resolution of a
missing link target fails 1; skipping cache-named folders fails 1; treating a pipe as a file hangs the
pipe test; validating the unresolved path fails 1; treating an unreadable HEAD as no commit fails 1. No
JavaScript changed, so the Node suite was not rerun. The check was also run by hand on two real
repositories without changing them.

Grooming record: four rounds. Round 4: Claude ready, size 5; the Codex pass on revision 4 was not run,
and the owner approved scope and build on 2026-12-21 after the implementer's own verification of the git
mechanics.

Rework count in this cycle: 1. Changed files: 6.
