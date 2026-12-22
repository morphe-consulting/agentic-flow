# Story B: `afp project setup` runs BMAD 7's installer when the machine asks for it (revision 2)

Repository: `morphe-consulting/agentic-flow`. Base: `main` at `f88c7a9` (A1 and A2 merged).
Rewritten from `bmad7-B-installer.md` (the record) for what A1 and A2 built and for what a real run of
BMAD 7.2.1's installer showed (2026-12-22, Node 22): `npx -y bmad-method@7.2.1 install -m method -t
claude-code,codex -y` exits 0 and leaves `skills-lock.json` (each skill's `source` is
`bmad-code-org/BMAD-METHOD`), real skills in `.agents/skills`, relative links in `.claude/skills`, and no
`_bmad` folder. `_bmad` is made by BMAD's own setup, which asks the person questions and is run from an
agent session ("bmad setup"); it cannot be run unattended without answers.
Process: the one in `README.md` ("Process from Story 0c on").

## Revision 2 (after the one grooming round; these override the text below where they differ)

Settled by the implementer from the two grooming reports, each on the cautious side:

- R1. `bmad.version` must be a string that is an exact `7.x.y` (no `latest`, no other major, no number);
  `bmad.modules` a non-empty list of distinct names matching `[a-z0-9][a-z0-9-]*`. Null or an empty
  string means unset. Any other value stops set-up before the generation is asked, Node is looked at,
  the installer or `init` runs.
- R2. Saving settings must keep `bmad.version` (the saver used to drop every nested key named
  `version`); setting it, recording a project and clearing it round-trip.
- R3. Order: setting, generation, already BMAD 7 (wins over a leftover manifest), BMAD 6 present, Node,
  the question, the installer, generation again, `init`. Node is not looked at for a repository that is
  not installed into.
- R4. "BMAD 6 present" is the manifest or any `bmad` / `bmad-*` entry in `.agents/skills` or
  `.claude/skills`.
- R5. Accepting the install runs `init` without a second question. With no install, `init`'s own
  question stays as it was, and declining it still records the project (unchanged behaviour).
- R6. I4's message names the fix for the kind of workflow selected: built-in `afp update`; an earlier
  checkout `afp workflow switch`; a settings path, change `dev_tooling.path`.
- R7. After an install or on a BMAD 7 repository (setting on) the report line says BMAD 7, not "none",
  and gives no baseline advice. With the setting off the old line stays (A1's known gap).
- R8. Known and accepted: a failed installer can leave part of an install, and a rerun that finds the
  `bmad` skill in the lock treats the repository as BMAD 7. The failure message says to look at
  `git status` and discard it first; A2 names missing review skills on the later run.
- R9. Declining the install is lasting: `init` then writes the BMAD 6 baseline, and this command does
  not move it later. The question says so.
- Scope stays seven files; `scripts/afp_lib.py` also gets the R2 fix.

## Why

A1 and A2 make the workflow handle a BMAD 7 project. Something still has to put BMAD 7 into a repository
at a known version. `afp project setup` should run BMAD's installer, pinned, before the workflow's `init`,
and must never report a finished set-up when a part of it failed.

## Terms

- The **setting** is `bmad.version` in afp's configuration (a string such as `7.2.1`; default unset) and
  `bmad.modules` (a list of module names; default `["method"]`).
- The **selected workflow** is the `manage.py` that `afp project setup` runs today (`workflow_home`).
- The repository's **generation** is what the selected workflow says: `manage.py bmad-generation <repo>`
  prints `6` or `7` and exits 0, or exits 3 naming a damaged lock (A1's rule, in one place).

## Scope

In: `workflow/manage.py` (the `bmad-generation` command, a few lines over A1's function), `setup/afp.py`,
`scripts/afp_lib.py` (the default), `workflow/tests/test_manage.py`, the root `README.md`,
`workflow/README.md` (one line for the command), one entry in `DECISIONS-2026-12-16.md`. Seven files.

Out: running BMAD's own setup; moving a BMAD 6 repository to BMAD 7; `dev_tooling` other than
`agentic-flow`; the cloud plugin; bmad-loop.

## Acceptance criteria

I1. **`manage.py bmad-generation <project>`** prints `6` or `7` and exits 0; for a damaged lock it prints
A1's message and exits 3; it writes nothing.

I2. **Opt-in.** With `bmad.version` unset, null or empty, no installer is run and the selected workflow
is not asked for the generation.

I3. **When the installer runs.** Only when all hold: the setting has a version; the generation is 6; the
repository has no BMAD 6 manifest (`_bmad/_config/manifest.yaml`); `node` reports version 22 or later;
the person confirms (the default, and what `--yes` takes). The command is
`npx -y bmad-method@<version> install -m <modules, comma-joined> -t claude-code,codex -y`, run once, in the
repository, before `init`. The version must match `[0-9A-Za-z][0-9A-Za-z.+-]*` and each module
`[a-z0-9][a-z0-9-]*`; otherwise set-up stops before running anything.

I4. **The selected workflow must know BMAD 7.** If asking for the generation does not give exit 0 with
`6` or `7`, or exit 3, set-up stops before installing: it names the selected workflow's folder and says to
run `afp update` (or `afp workflow switch`). Exit 3 stops too, with the workflow's message.

I5. **A zero exit is not enough.** After the installer exits 0 the generation must be 7. If not, set-up
stops before `init`.

I6. **Any failure stops the set-up:** a bad setting, Node too old or missing, the installer failing, I4,
I5, or the workflow's `init` exiting non-zero (with or without the setting). `afp project setup` then
returns non-zero, does not record the project, and writes nothing further to the repository. The
message says the project was not recorded.

I7. **A repository that is already BMAD 7** is not installed again; set-up says so and goes on to `init`.
**A BMAD 6 repository** (the manifest exists) stays on BMAD 6, with a message that moving it is not done
by this command, and goes on to `init`.

I8. **Declining** at the prompt runs no installer; set-up goes on to `init` on the BMAD 6 baseline as
before.

I9. **After a successful install** set-up says: BMAD's skills are pinned in `skills-lock.json`; say
`bmad setup` in an agent session in the repository; then run `afp project setup` again, which configures
and checks the mandatory review. `init` runs in the same set-up (A1's not-ready path).

I10. **Documents.** The root README: the setting, when the installer runs, the two-step finish, that a
failed set-up records nothing. `workflow/README.md`: the command. One decision entry.

## Known and accepted

- BMAD's own setup stays a person's step in an agent session; until it is done and set-up is run again,
  the review is not configured in the project (A2 says so each time).
- The installer needs network access and `uv` is needed later by BMAD's setup; neither is checked here
  beyond the installer's own exit code.
- `afp` on Windows runs `npx` through the shell; the checks on the version and module names are what
  keep that safe.

## Planned tests

`workflow/tests/test_manage.py`, class `AfpProjectSetup`: `setup/afp.py` imported in-process with its
configuration in a temporary folder, `subprocess.run` replaced by a fake that records every command and
plays git, node, the installer and the workflow. One test per branch of I2 to I9; I6 for each failure,
asserting the return code, that the project is not recorded, and which commands ran; I1 directly. Plus one
real run as evidence, not a unit test: an empty repository, the real installer at 7.2.1, the real `init`.

## Verification commands

`cd workflow && python3 -m unittest discover -s tests -p 'test_*.py'`
(In a container whose home folder is `/root`, `test_no_machine_specific_home_paths_are_tracked` fails on
the base revision too; that one failure is the expected baseline there.)
