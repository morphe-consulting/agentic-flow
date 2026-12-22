# Story A2: the independent review is effective in a BMAD 7 project's own configuration

Repository: `morphe-consulting/agentic-flow`. Base: `main` at `bb8cfe4` (A1 merged).
Second part of the old Story A (`bmad7-A-workflow.md`, the record). Its criteria A4 to A12 are replaced
by a different design: instead of reading and rewriting every valid layout of a team's files and
re-implementing BMAD's merge, `init` adds one marked block and then asks BMAD's own resolver whether the
review is effective, and puts everything back if it is not.
Process: the one in `README.md` ("Process from Story 0c on").

## Why

After A1, `init` leaves a BMAD 7 project's configuration alone and says the review is not configured.
BMAD 7 runs its review step from two lists, `workflow.quick_lenses` and `workflow.thorough_lenses`, chosen
by `workflow.review`; each lens's `instruction` is its whole recipe and may run an external reviewer; an
empty `instruction` disables a lens; lists merge across layers by `id` (a later layer replaces an entry
with the same `id` and appends a new one). The layers, lowest first: the skill's shipped
`customize.toml`; per `_bmad` root, matching rules of `rules.toml` then `<skill>.toml`; then per root,
matching rules of `rules.user.toml` then `<skill>.user.toml` (with a worktree's main checkout standing in
for missing personal files). BMAD ships the merge and a schema check as
`_bmad/scripts/resolve_customization.py` (`--skill`, `--project-root`, `--key`, `--check`). Verified
against BMAD 7.2.1 (`bmad-code-org/BMAD-METHOD` at `466d382`).

## Owner decisions

From 2026-12-22:
- F1. If the team's file or a rules file defeats the review (turns it off, blanks or conditions the
  review lens, re-enables a built-in lens), `init` stops, writes nothing in that project, and names what
  to change. It does not rewrite the team's content.
- F2. The same for a person's own files (`<skill>.user.toml`, `rules.user.toml`): never edited; `init`
  stops on that machine and names the file.
Kept from the old story: only `bmad-build-auto` and `bmad-code-review` carry the mandatory review;
"writes nothing" covers the whole of `init` for that project.

## Terms

- The **two skills** are `bmad-build-auto` and `bmad-code-review`. A skill is **installed** when
  `.agents/skills/<skill>` or `.claude/skills/<skill>` is a real skill (0d1) holding a regular
  `customize.toml`; the first such, in that order, is its **skill folder**.
- The **resolver** is the regular file `_bmad/scripts/resolve_customization.py` in the project.
- The project is **ready for the review** when it is BMAD 7 (A1), both skills are installed and the
  resolver exists.
- The **recipe** is the instruction string `customize()` writes for BMAD 6, unchanged. The **review lens**
  is `id = "executable-codex-qa"`, `name = "Independent Codex/Astra QA"`, `instruction =` the recipe.
- The **block** for a skill is the text between `# agentic-flow:review:start` and
  `# agentic-flow:review:end` holding, for each of the two lists: one entry `id = <id>`,
  `instruction = ""` for every lens `id` the skill's shipped `customize.toml` has in that list, then the
  review lens.
- The review is **effective** for a skill when the resolver, run for its skill folder and this project,
  exits 0 for the full result and for `--check` (which must say `ok`), and in the result: `workflow.review`
  is `quick` or `thorough`, or `auto` for `bmad-build-auto`; and in each of the two lists exactly one entry
  has the review lens's `id`, its `instruction` equals the recipe and it has no non-empty `when`, and
  every entry whose `id` the shipped file has in that list has an empty `instruction`. Other entries (a
  team's own lenses) are not judged.

## Scope

In: `workflow/manage.py`, `workflow/tests/test_manage.py`, fixtures under `workflow/tests/fixtures/bmad7/`
(BMAD 7.2.1's resolver scripts it imports and the two skills' `customize.toml`, with BMAD's licence
notice), `workflow/README.md`, the root `README.md`, `THIRD_PARTY_NOTICES.md` if the fixtures need a line
there, one entry in `DECISIONS-2026-12-16.md`.

Out: running BMAD's installer or setup (B); `bmad-build`; editing rules files or personal files;
bmad-loop 0.13; moving a BMAD 6 project to BMAD 7; BMAD 6 behaviour (A1's fixture must still pass).

## Acceptance criteria

V1. **Not ready: as A1.** A BMAD 7 project that is not ready for the review gets what A1 gives, and
`init`'s line says which is missing (a skill not installed, or BMAD's setup not run: no resolver).
Nothing under `_bmad` is written.

V2. **Ready: the block is written to each skill's team file** `_bmad/custom/<skill>.toml`, at its end,
replacing an earlier block of ours; a block the BMAD 6 `init` left (`# executable-workflow:start` to
`# executable-workflow:end`) is removed. Nothing else in the file changes, byte for byte, apart from
blank lines at the join. The file is created if absent. No other file under `_bmad` is written.

V3. **Checked by BMAD itself before anything else is written.** For a ready project, `init` first works
out both files, then writes them, then runs the resolver for both skills (this Python, the project as
working directory, a time limit). Only if the review is effective for both does `init` go on to its
other writes. Otherwise both files are put back exactly as they were (removed if they did not exist),
nothing else in the project has been written, no backup is left, and `init` raises an error.

V4. **The error says what to change.** It names the skill, what was not effective (the `review` value;
the list and lens; BMAD's own check errors, with their file and key), and every customization file that
exists for that skill in the layers above the shipped one (`rules.toml`, `<skill>.toml`,
`rules.user.toml`, `<skill>.user.toml`) as the places to look. Cases tested, each with the project
unchanged afterwards: the team file sets `review = "none"`; the team file defines a list inline, so the
block cannot be appended as tables (the file with the block is not valid TOML: refused before writing);
the team file re-enables a built-in lens after our block is impossible by V2's placement, so instead a
personal file re-enables one; a personal file blanks the review lens; a personal file gives it a `when`;
a personal file sets `review = "none"`; a rule in `rules.toml` and one in `rules.user.toml` each doing
one of these; a key BMAD does not declare in the team file; the resolver exiting non-zero, printing
something that is not JSON, and running past the time limit.

V5. **A team's own content is kept.** With a team file holding its own lenses in both lists, other
settings, comments and CRLF line endings, `init` succeeds, the file's earlier bytes are a prefix of the
new file apart from V2's removals, and the team's lenses are in the resolver's result.

V6. **`customize()` on a BMAD 7 project** does this for one skill, with the same check and the same
putting back. On a project that is not ready it raises, naming what is missing.

V7. **Second run.** `init` again on a ready project changes no byte under `_bmad` and still checks.

V8. **Settings and message.** After a successful `init` the line says the review is configured and
checked by BMAD's resolver, for both skills.

V9. **Against the real thing.** The tests run BMAD 7.2.1's own `resolve_customization.py` and the two
skills' own `customize.toml`, copied into fixtures with the commit they came from recorded; no test
stands in for the resolver except the three failure cases of V4 that need it to misbehave.

V10. **Documents.** Both READMEs: what `init` writes in a BMAD 7 project, that it is checked by BMAD's
resolver, that it never edits a team's or person's content and what it says instead, and what "not
ready" means. `DECISIONS-2026-12-16.md` gains one entry.

## Known and accepted

- The check is made when `init` runs. A later edit to any layer can defeat the review until `init` runs
  again; `POLICY.md` still requires the review.
- A personal file on one machine stops `init` on that machine only.
- BMAD's resolver decides which `_bmad` roots apply (an outer workspace, a worktree's main checkout).
  `init` passes the project as the root and judges what the resolver returns.
- A newer BMAD 7 that renames the lists or the resolver's options makes the review "not effective" and
  `init` stops, saying so; that is the intended failure.
- The fixtures are BMAD's MIT-licensed files, used only by tests.

## Planned tests

`workflow/tests/test_manage.py`, class `Bmad7Review`, building each project from the fixtures. One test or
more per criterion; V3 and V4 with the whole project compared before and after and the workflow's
`backups` checked; V5 byte for byte. A1's tests and fixture unchanged. Mutation checks on each guard.

## Verification commands

`cd workflow && python3 -m unittest discover -s tests -p 'test_*.py'`
(In a container whose home folder is `/root`, `test_no_machine_specific_home_paths_are_tracked` fails on
the base revision too; that one failure is the expected baseline there.)
