# Story B2: `afp project setup` lets BMAD install, update and upgrade itself

Repository: `morphe-consulting/agentic-flow`. Base: `main` at `f1e7a36`. Replaces parts of Story B
(`bmad7-B-setup-installer.md`). Process: `README.md` ("Process from Story 0c on"); grooming and review run on
Codex's sol tier (decision 154).

## Why

Story B ran BMAD 7's installer only when a machine pinned a version, always with fixed answers, and left a
BMAD 6 repository on BMAD 6. The owner's direction (2026-12-22): BMAD already installs, updates and upgrades
itself, so set-up should only find out what is there and run BMAD's own tool. Verified in BMAD 7.2.1:

- `npx bmad-method install` walks a person through modules and tools. On a v6 project it warns and asks to
  confirm the upgrade (with `-y` it does not ask).
- `npx bmad-method update` re-adds each installed module at the current version.
- After an install or upgrade, `bmad setup` in an agent session finishes the job: on a v6 project it shows
  the leftovers and migrations, backs `_bmad/` up and asks before changing anything.

Owner decisions: BMAD's latest release by default, `bmad.version` an optional pin; a BMAD 6 repository is
offered the upgrade with **no** as the default.

## Terms

- The **package** is `bmad-method@<bmad.version>` when the setting holds a version, else `bmad-method@latest`.
- A run is **attended** when a person is at the terminal and `--yes` was not given.
- The repository's **generation** is what the selected workflow says (`manage.py bmad-generation`), as in B.
- **BMAD 6 here** is B's rule: the v6 manifest, or `bmad` / `bmad-*` entries in a skills folder.

## Scope

In: `setup/afp.py`, `scripts/afp_lib.py` (comment only), `workflow/tests/test_manage.py`, `README.md`,
`CHANGELOG.md`, one entry in `DECISIONS-2026-12-16.md`. Six files.

Out: BMAD's own setup and migration; what the workflow ships (B3); the `agent` terminal (B4); bmad-loop (B5).

## Acceptance criteria

U1. **Nothing there** (generation 6, no BMAD 6 here). Set-up asks whether to install BMAD (default yes).
On yes it runs BMAD's installer in the repository: attended, `npx -y <package> install` with the terminal
handed to it, so the person chooses modules and tools; not attended,
`npx -y <package> install -m <bmad.modules> -t claude-code,codex -y`. On no, set-up goes on to `init` on
the BMAD 6 baseline, as before, and says so.

U2. **BMAD 7 there** (generation 7). Set-up asks whether to update it (default yes) and runs
`npx -y <package> update`. On no, nothing is run.

U3. **BMAD 6 there.** Set-up says so and asks whether to upgrade to BMAD 7, default **no**. Not attended, it
does not upgrade. On yes it runs the installer as in U1 (attended: BMAD's own confirmation follows).
On no it stays on BMAD 6 and goes on to `init`.

U4. **After an install or upgrade** the generation must be 7, or set-up stops (B's I5). It then says: say
`bmad setup` in an agent session here, then run `afp project setup` again; `init` runs in the same set-up
without a second question (B's R5).

U5. **Node.** BMAD 7's tools need Node 22. With an older or missing Node: when `bmad.version` is set,
set-up stops (B's rule); when it is not set, set-up says BMAD 7 needs Node 22, runs none of BMAD's tools
and goes on (a repository with no BMAD is then set up on the BMAD 6 baseline).

U6. **Failures stop set-up** as in B's I6: an unusable setting, the workflow not knowing BMAD 7, a damaged
lock, BMAD's installer or update exiting non-zero or not starting, an install that leaves no BMAD 7. The
project is not recorded. A failed **update** names the modules line of BMAD's output no further than
BMAD printed it; set-up does not guess.

U7. **Settings.** `bmad.version` unset means latest; set, it must be an exact `7.x.y` (B's R1) and pins
install, upgrade and update. `bmad.modules` is used only for runs that are not attended.

U8. **Documents.** README: the three cases, attended and not, the pin, Node, the two-step finish.
`CHANGELOG.md` 2.1.0 section. One decision entry, which also records that a repository with no BMAD now
gets BMAD 7 by default.

## Known and accepted

- What our BMAD 6 tooling wrote into a project (its review entry in `_bmad/custom`) is not removed by this
  story. The evidence run below shows what BMAD's upgrade and the workflow's `init` make of it; if a BMAD 7
  skill then halts on it, that is the next story.
- `-y` on a v6 project skips BMAD's own confirmation; set-up's own question (U3) is the confirmation there,
  and a run that is not attended never upgrades.
- `@latest` means a set-up today and one next month can install different BMAD releases; the pin is the
  answer for a machine that needs them equal.

## Planned tests

`workflow/tests/test_manage.py`, class `AfpProjectSetup` (existing harness: every command recorded and
played by a fake, generation answered by the real `manage.py`): each of U1 to U7, attended and not, yes and
no, each failure. Evidence runs, not unit tests: (a) a repository set up on BMAD 6 by the current `init`,
then upgraded by the real installer and set up again; (b) `update` on a BMAD 7 repository.

## Verification commands

As in Story B, plus the `tests` workflow on the pull request.
