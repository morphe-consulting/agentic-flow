Independent code review. Repository: morphe-consulting/agentic-flow.

Scope: the one commit on branch `bmad7/B-installer` (base `main` at f88c7a9). Review with
`git diff f88c7a9..HEAD`. Reviewed files: `setup/afp.py`, `scripts/afp_lib.py`, `workflow/manage.py`,
`workflow/tests/test_manage.py`, `README.md`, `workflow/README.md`, `DECISIONS-2026-12-16.md`.

Story and acceptance criteria: `docs/stories/bmad7-B-setup-installer.md` (revision 2) on branch
`stories/bmad7`: criteria I1 to I10 as amended by R1 to R9, and its "Known and accepted" list with R8,
which are out of scope for findings.

What the change does: with `bmad.version` set on the machine, `afp project setup` runs BMAD 7's own
installer, pinned, before the workflow's `init`, in a repository that has no BMAD; any failure, and a
failed `init` with or without the setting, now exits non-zero before the project is recorded.

This is the only review this change gets. Rank the findings by what they would do on a real machine and
say which kind each is: first any way a command line can be built from a setting that was not checked,
any way set-up reports success or records the project after a failure, or installs into a repository
that already has BMAD; then other behaviour defects; then gaps in tests and documents.

Deliberate readings for you to judge:
- The generation rule is asked of the selected workflow (`manage.py bmad-generation`) and is not
  copied into `afp`.
- With no terminal and no `--yes`, questions take their defaults (existing behaviour of `confirm`), so
  the install proceeds unattended when the setting is on.
- On Windows `npx` runs through the shell, as the existing BMAD installer call does; the checks on the
  version and module names are what keep that safe.

Test evidence (cloud workspace, Python 3.13): `cd workflow && python3 -m unittest discover -s tests -p
'test_*.py'` ran 271 tests with one failure, `test_no_machine_specific_home_paths_are_tracked`, which
fails identically on the base revision in a container whose home is /root. 17 are new (class
`AfpProjectSetup`): `setup/afp.py` runs in-process, every command it would run is recorded and played by
a fake, and the generation is answered by the real `manage.py`. Mutation checks: 31 guards, all failed a
test. Evidence run, not a unit test: an empty repository, Node 22, the real installer at 7.2.1 and the
real `init`: exit 0, 26 skills pinned in `skills-lock.json`, the two-step finish printed, project
recorded; a second run did not install again. A run against an older workflow checkout stopped with
I4's message and recorded nothing.

Grooming record: one round on revision 1 (Claude not ready, size 3; Codex not ready, size 5).
Revision 2 was not groomed, by the owner's process of 2026-12-22.

Rework count in this cycle: 0. Changed files: 7.
