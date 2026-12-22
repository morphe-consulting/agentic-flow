# Story B: `afp project setup` installs BMAD 7 when the machine asks for it

Repository: `morphe-consulting/agentic-flow`. Base: `main` after Story A is merged. Depends on Story A.
Origin: owner, 2026-12-21, "build the tooling now, pilot later"; split out of closed PR #2.

## Why

Story A makes the workflow handle a BMAD 7 project. Something still has to put BMAD 7 into a new
repository at a known version. BMAD's own installer does that; `afp project setup` should run it, pinned,
before the workflow's `init`, and must never report a finished set-up when any part of that failed.

## Scope

In: `setup/afp.py`, `scripts/afp_lib.py` (one settings default), `setup/tests/test_bmad7_setup.py`,
`README.md` (one paragraph), `docs/ROLLUP-PLAN.md` and the decision log (one entry each). Six files.

Out: `workflow/manage.py` (Story A). Moving a BMAD 6 repository to BMAD 7. The cloud plugin. bmad-loop.

## Acceptance criteria

B1. **Opt-in.** With `bmad.version` unset, null or empty, `afp project setup` behaves as on the base
revision: no installer is run. The default is unset.

B2. **When the installer runs.** Only when all hold: `bmad.version` is set; the repository is not already
BMAD 7 (same rule as Story A's detection, and a test keeps the two rules identical); the repository has
no BMAD 6 manifest (`_bmad/_config/manifest.yaml`); Node is 22 or later. The command is
`npx -y bmad-method@<version> install -m <modules> -t claude-code,codex -y`, run once, in the repository.

B3. **The selected workflow must be able to handle BMAD 7.** `afp` may be using an earlier checkout or a
configured external path for the workflow. Before the installer runs, `afp` checks that the selected
`manage.py` supports BMAD 7. If it does not, set-up stops before installing anything, records nothing,
and says which workflow was selected and what to do.

B4. **A zero exit is not enough.** After the installer exits 0, the repository must satisfy the BMAD 7
detection rule. If it does not, set-up stops before `init`, records nothing and says so.

B5. **Any failure stops the set-up.** If Node is too old, the installer fails, B3 or B4 fails, or the
workflow's `init` exits non-zero, `afp project setup` returns non-zero, does not record the project, and
writes nothing further to the repository.

B6. **A BMAD 6 repository stays on BMAD 6,** with a message that moving it over is not done by this command.

B7. **Declining** the installer at the prompt leaves the repository unchanged by it; set-up continues on
the BMAD 6 baseline as before.

## Planned tests

`setup/tests/test_bmad7_setup.py`, with the installer and `init` replaced by fakes: one test per branch of
B1, B2, B6, B7; B3 with a fake workflow that lacks BMAD 7 support; B4 with a fake installer that exits 0
and writes no lock, and one that writes a look-alike lock; B5 for each failure, asserting the return
code, that the project is not recorded and that `init` was not reached; the parity test for B2.

## Evidence, not a unit test

One real run on an empty repository with `bmad.version` set: installer ran, `init` ran, exit 0, and
BMAD's own resolver shows the review effective.

## Verification commands

`python3 -m unittest discover -s setup/tests -p 'test_*.py'`
