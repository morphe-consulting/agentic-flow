# Story A1: the workflow recognises a BMAD 7 project and leaves it whole

Repository: `morphe-consulting/agentic-flow`. Base: `main` at `a2ad465` (0b, 0c, 0d1, 0d2a, 0d2b merged).
First part of the old Story A (`bmad7-A-workflow.md`, kept as the record). Its criteria A1 to A3 are
here, cut down by what 0d1 and 0d2a already do; A4 and after are Story A2.
Process: the one in `README.md` ("Process from Story 0c on").

## Why

BMAD 7 is installed by its own installer, which writes real skills into the repository and pins them in
`skills-lock.json`. Run on such a repository today, `manage.py init` copies the BMAD 6 scaffold from
`baseline/_bmad` into its `_bmad` folder and writes the mandatory review into `review_layers`, a list
BMAD 7 does not declare; BMAD 7 halts a skill on a customization key it does not declare. Until Story A2
teaches `customize()` the BMAD 7 form, `init` has to recognise such a project and keep its hands off
BMAD's own files, and nothing may change for a BMAD 6 project.

## Terms

- A project **is BMAD 7** when `skills-lock.json` in its root is a JSON object whose
  `skills.bmad.source` is a string that, with surrounding whitespace trimmed, equals
  `bmad-code-org/BMAD-METHOD` without regard to case, optionally preceded by exactly one of
  `https://github.com/` or `git@github.com:` and optionally followed by `.git`.
- The lock is **damaged** when the file exists and is not a regular file, cannot be read, is not UTF-8
  JSON, or is not a JSON object.
- Every other case is **BMAD 6**: no lock; a well-formed lock with no `skills`, no `bmad` skill, a
  `bmad` entry that is not an object, or any other source (`http://`, a bare `github.com/` prefix, a
  trailing slash, another owner or name).

## Scope

In: `workflow/manage.py` (detection; `init`; `customize`), `workflow/tests/test_manage.py`, one fixture
file under `workflow/tests/fixtures/`, `workflow/README.md`, one entry in `DECISIONS-2026-12-16.md`. Five
files.

Out: the review in a BMAD 7 project's configuration (A2); running BMAD's installer and `setup/afp.py`
(B); removing links an earlier `init` left in the project (`skills own`, 0d2a); the machine-wide links
(0c); bmad-loop 0.13 (`configure_loop` still writes the 0.11 policy); `workflow/terminal/bmad-context.py`;
the three BMAD 6 defects in `customize()`, which R1 freezes as they are.

## Acceptance criteria

R1. **BMAD 6 is frozen.** For a project that is not BMAD 7, `customize()` writes byte for byte what the
base revision writes, for `bmad-build-auto` and `bmad-code-review`, with the personal layer present and
absent, including a file with `review = "none"` and unrelated settings; and `init` makes the same set of
writes, with the same contents, as the base revision. The expected bytes are a fixture generated from
the base revision and committed; the test says how it was generated. The existing suite passes
unchanged.

R2. **Detection** follows the Terms. A table test covers every accepted form, every rejected form named
there, and every damaged form.

R3. **A damaged lock stops `init` and `customize()`** before anything is written: the message names the
file and says the project's BMAD version cannot be told. No file, link or backup is created.

R4. **`init` on a BMAD 7 project** writes nothing under `_bmad` (no scaffold file, no customization
file, no migration of legacy settings) and creates no link for any skill of the workflow whose name
starts with `bmad-`. It prints one line saying the project is BMAD 7, that its BMAD files were left as
they are, and that the independent review is not yet configured there by this command. Everything else
`init` does is as for any project: the instruction blocks, the hook files and settings, the loop
configuration, the `.bmad-align` entry point where one exists, the skill links 0d1 defines (for a project
that owns its BMAD skills, only the relative links for its own Claude skills; otherwise the workflow's
skills that are not BMAD's), and the settings file, which keeps the name the project already has and
whose `baseline` says `BMAD 7 (the project's own install; see skills-lock.json)`. A test compares the
whole project before and after against the difference it states, for a BMAD 7 project with real skills
in `.agents/skills` and for one whose lock is present but whose skills are not installed yet.

R5. **`customize()` called on a BMAD 7 project** writes nothing and raises an error that names the
project and says the BMAD 7 form is not supported yet.

R6. **A second `init`** on a BMAD 7 project changes nothing.

R7. **Documents.** `workflow/README.md` says how a BMAD 7 project is recognised, what `init` leaves
alone there, and that the mandatory review is not configured in it yet. `DECISIONS-2026-12-16.md` gains
one entry.

## Known and accepted

- Between this story and A2, a BMAD 7 project set up with the workflow has the policy text and hooks but
  no review entry in BMAD's own configuration. `init` says so each time.
- A BMAD 7 project that also holds BMAD 6 leftovers from an earlier `init` keeps them; `skills own` and
  a person remove them.
- `afp project setup` reports the BMAD version by its own reading (`bmad_version` in `setup/afp.py`),
  unchanged here.

## Planned tests

`workflow/tests/test_manage.py`, class `Bmad7Recognise`. R1 against the fixture, for both skills and the
whole of `init`; R2 as a table; R3 for `init` and `customize()` with a whole-project comparison; R4 for
the two BMAD 7 fixtures with the whole difference stated; R5; R6. Mutation checks on each guard.

## Verification commands

`cd workflow && python3 -m unittest discover -s tests -p 'test_*.py'`
