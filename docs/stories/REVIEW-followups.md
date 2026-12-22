Independent code review. Repository: morphe-consulting/agentic-flow.

Scope: the one commit on branch `bmad7/follow-ups` (base `main` at 24d8c5f). Review with
`git diff 24d8c5f..HEAD`. One file: `workflow/tests/test_manage.py`. Tests only; no product code changes.

What it adds: two tests that close follow-ups recorded in `docs/stories/README.md` on branch
`stories/bmad7` ("Follow-ups closed").
- `Bmad7Review.test_an_outer_workspace_root_that_defeats_the_review_stops_the_run`: BMAD 7 also reads a
  `_bmad` root in a folder above the project. The test runs BMAD's real resolver (fixtures) and expects
  `init` to refuse when that outer root sets `workflow.review = "none"`, and to keep a harmless outer lens.
- `AfpProjectSetup.test_update_install_and_project_setup_run_no_machine_command`: `afp update` (which runs
  install) and `afp project setup` run in-process with every command recorded; none may contain `machine`.

This is the only review this change gets. Report, ranked: any way either test can pass while the
behaviour it names is broken (a vacuous or mis-aimed assertion); any way a test writes outside its
temporary folder or reaches the network; then anything else.

Test evidence (cloud workspace, Python 3.13): `cd workflow && python3 -m unittest discover -s tests -p
'test_*.py'` ran 274 tests with one failure, `test_no_machine_specific_home_paths_are_tracked`, which
fails identically on the base revision in a container whose home is /root.

Rework count in this cycle: 0. Changed files: 1.
