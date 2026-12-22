Independent code review. Repository: morphe-consulting/agentic-flow.

Scope: the one commit on branch `bmad7/0c-machine-links` (base `main` at 91b0a20).
Review with `git diff 91b0a20..HEAD`. Six files: `workflow/manage.py`, `setup/afp.py`,
`workflow/tests/test_manage.py`, `workflow/README.md`, `README.md`, `DECISIONS-2026-12-16.md`.

Story and acceptance criteria: `docs/stories/bmad7-0c-machine-links.md` (revision 2) on branch
`stories/bmad7`: criteria M1 to M8, its Terms, the owner decisions it lists, and its "Known and accepted"
list, which is out of scope for findings.

What the change does: adds `skills machine check|retire|restore`. `retire` removes the `bmad-*` links
this installer made in `~/.claude/skills` and `~/.agents/skills`, after reading the recorded projects from
afp's settings file and refusing unless each passes `skills check` or is named with `--except`; it marks
the machine retired, after which `globals_setup` makes no BMAD links. `restore` puts them back.

This is the only review this change gets. The owner has asked that findings be ranked by what they would
do on a real machine, so please order them: first anything that removes or overwrites something that is
not the installer's, retires while a recorded project is not ready and not excepted, or leaves the
machine in a state the command cannot recover from; then other behaviour defects; then gaps in tests and
documents. Say for each which of the three it is.

Deliberate readings for you to judge:
- M7 is tested by the `globals` path after `retire` and by a scan showing afp names the command only in
  its usage text, not by an in-process run of `afp update` and `afp install`.
- M5's "everything else equals the not-retired run's" is tested by running `globals` again on the same
  home after `retire` and stating the whole difference from the home as set-up first left it.
- `check` exits 0 with no project recorded and none given.

Test evidence (cloud workspace, Python 3.13, git 2.43): `cd workflow && python3 -m unittest discover
-s tests -p 'test_*.py'` ran 236 tests with one failure, `test_no_machine_specific_home_paths_are_tracked`,
which fails identically on the base revision in a container whose home is /root. 21 are new (class
`SkillsMachine`). Mutation checks: 32 guards, 31 failed a test; a test was added for the survivor and it
then failed too. No JavaScript changed, so the Node suite was not rerun.

Grooming record: one round on revision 1 (Claude not ready, size 5; Codex not ready, size 5). Revision 2
was not groomed, by the owner's choice of process on 2026-12-22.

Rework count in this cycle: 0. Changed files: 6.
