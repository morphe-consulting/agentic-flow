# Story A: the workflow recognises a BMAD 7 project and enforces the independent review in it

Repository: `morphe-consulting/agentic-flow`. Base: `main` at `16e1d14`.
Origin: owner, 2026-12-21, "build the tooling now, pilot later"; split out of closed PR #2 after three
rejected reviews (decision to split: owner, 2026-12-21).

## Why

BMAD 7 is installed by its own installer, which writes the skills into the repository and pins them in
`skills-lock.json`. Run on such a repository today, `manage.py init` would copy the BMAD 6 scaffold over
it, link the BMAD 6 skills this workflow ships, and write the mandatory independent review into
`review_layers`, a list BMAD 7 does not read. BMAD 7 reads two lists, `quick_lenses` and
`thorough_lenses`, and picks one with its `review` setting. The project would end up with no effective
independent review.

## Scope

In: `workflow/manage.py`, `workflow/tests/test_manage.py`, one test fixture under `workflow/tests/fixtures/`.
Three files.

Out: `setup/afp.py` and anything that runs BMAD's installer (Story B). The cloud plugin's skills.
bmad-loop 0.13. Moving a BMAD 6 repository to BMAD 7. Documentation outside a decision-log line.

## Acceptance criteria

A1. **BMAD 6 is untouched.** For a project that is not BMAD 7, `init` and `customize()` write exactly
what they write on the base revision. Test: a fixture of the base revision's output for a team file and
a personal file, compared byte for byte; a second run makes no changes.

A2. **Detection.** A project is BMAD 7 only when `skills-lock.json` is a JSON object whose `skills.bmad.source`
names the repository `bmad-code-org/BMAD-METHOD`, compared whole and without regard to case, with or
without a `https://github.com/` or `git@github.com:` prefix and a `.git` suffix. Any other file (missing,
not JSON, wrong shape, a look-alike repository name) is not BMAD 7. Test: a table of accepted and
rejected locks.

A3. **init on a BMAD 7 project** copies nothing from `baseline/_bmad`, does not link any skill in
`workflow/skills` whose name starts with `bmad`, and still links this workflow's own skills. The settings
file it writes names BMAD 7 as the baseline. Test: one init on a fixture project.

A4. **The review is effective in both lists.** After `customize()` on a BMAD 7 project, for
`bmad-build-auto` and `bmad-code-review`, in each customization layer that exists and in the merged
result (lenses merged by `id`, personal over team):
- `executable-codex-qa` is present in `quick_lenses` and in `thorough_lenses`, with the review recipe as
  its instruction and no `when`;
- each of `quick`, `blind-hunter`, `edge-case-hunter`, `verification-gap`, `intent-alignment` has an
  empty instruction in both lists;
- `review` is not `none` (a `none` becomes `quick`).

A5. **Whatever the team or personal file looks like.** A4 holds for every valid TOML form of the two
lists (absent, empty, inline array, array of tables, a list split around another table, an inline
`workflow` table), with or without a final newline, in the team layer, the personal layer or both. The
layer's own lenses and its other settings are kept. Test: the combinations as one parametrised test.

A6. **Nothing is written unless all of it is right.** If either layer cannot be read as a file, does
not parse, or has a list of the wrong shape, or the merged result would not satisfy A4, `customize()`
raises and writes no file. This includes a customization path that exists but is not a regular file.
Test: each failing case asserts zero writes.

A7. **Idempotent.** A second `init` or `customize()` on any of the above makes no changes.

A8. **Checked against BMAD itself.** Evidence, not a unit test: on a real BMAD 7 install, BMAD's own
`resolve_customization.py` resolves every built-in lens as off and the review as on in both lists, for
both skills, including with a team and a personal file that try to switch lenses back on.

## Known trade-off to accept or reject at grooming

When a team or personal file is laid out so that a comment-preserving edit does not reproduce the
required content exactly, the file is rewritten from its data and its comments are lost.

## Planned tests

`workflow/tests/test_manage.py`: BMAD 6 fixture comparison; detection table; init on a BMAD 7 fixture;
the A5 combinations; the A6 failure cases with zero writes; idempotence in each.

## Verification commands

`cd workflow && python3 -m unittest discover -s tests -p 'test_*.py'`
