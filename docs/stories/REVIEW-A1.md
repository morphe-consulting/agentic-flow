Independent code review. Repository: morphe-consulting/agentic-flow.

Scope: the two commits on branch `bmad7/A1-recognise` (base `main` at a2ad465).
Review with `git diff a2ad465..HEAD`. Six files: `workflow/manage.py`, `workflow/tests/test_manage.py`,
`workflow/tests/fixtures/bmad6-init-frozen.json`, `workflow/README.md`, `README.md`,
`DECISIONS-2026-12-16.md`.

Story and acceptance criteria: `docs/stories/bmad7-A1-recognise.md` (revision 2) on branch `stories/bmad7`:
criteria R1 to R7, its Terms, and its "Known and accepted" list, which is out of scope for findings.

What the change does: `init` reads `skills-lock.json` first. For a BMAD 7 project it skips the BMAD 6
scaffold, the legacy-settings migration, the `review_layers` customization and every link to the
workflow's `bmad-*` skills; `customize()` refuses such a project; a damaged lock stops both. The first
commit adds only a test and a fixture, made against `manage.py` as it was at the base, to hold BMAD 6
behaviour still.

This is the only review this change gets. Rank the findings by what they would do on a real project and
say which kind each is: first anything that writes BMAD 6 content into a BMAD 7 project, reads a damaged
or look-alike lock as BMAD 6 or as BMAD 7 wrongly, or changes what `init` or `customize()` do for a BMAD 6
project; then other behaviour defects; then gaps in tests and documents.

Deliberate readings for you to judge:
- R1's fixture holds hashes of each file with the temporary root, project and home paths replaced by
  placeholders, for eight starting projects; you can regenerate it at the base with the command in the
  test's comment and compare.
- R4's whole difference is stated by running `init` on a twin of the project without the lock and
  comparing the two results, less the paths the test names.
- For a BMAD 6 project `customize()` now reads `skills-lock.json` before it does anything else.

Test evidence (cloud workspace, Python 3.13, git 2.43, tomlkit 0.15.3): `cd workflow && python3 -m unittest
discover -s tests -p 'test_*.py'` ran 245 tests with one failure,
`test_no_machine_specific_home_paths_are_tracked`, which fails identically on the base revision in a
container whose home is /root. 8 are new (class `Bmad7Recognise`). Mutation checks: 20 guards, 19 failed a
test; a case was added for the survivor and it then failed too. No JavaScript changed.

Grooming record: one round on revision 1 (Claude not ready, narrowly, size 3; Codex not ready, size 3).
Revision 2 was not groomed, by the owner's process of 2026-12-22.

Rework count in this cycle: 0. Changed files: 6.
