# Story A2: the independent review is effective in a BMAD 7 project's own configuration

Repository: `morphe-consulting/agentic-flow`. Base: `main` at `bb8cfe4` (A1 merged).
Second part of the old Story A (`bmad7-A-workflow.md`, the record). Its criteria A4 to A12 are replaced
by a different design: instead of reading and rewriting every valid layout of a team's files and
re-implementing BMAD's merge, `init` adds one marked block and then asks BMAD's own resolver whether the
review is effective, and puts everything back if it is not.
Process: the one in `README.md` ("Process from Story 0c on").
Revision 2 (2026-12-22), after the one grooming round (Claude: not ready, narrowly, size 5; Codex: not
ready, size 5). Changed: the team file is judged on its own content too; where the block may sit; links,
markers and bytes; what a failure leaves; the diagnostics; readiness.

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
- The project is **ready for the review** when it is BMAD 7 (A1), both skills are installed, the resolver
  exists and `_bmad/config.toml` is a regular file (BMAD's own setup has run).
- The **recipe** is the instruction string `customize()` writes for BMAD 6, unchanged. The **review lens**
  is `id = "executable-codex-qa"`, `name = "Independent Codex/Astra QA"`, `instruction =` the recipe.
- The **block** for a skill is the text from a line `# agentic-flow:review:start` to a line
  `# agentic-flow:review:end` holding, for each of the two lists: one entry `id = <id>`,
  `instruction = ""` for every lens `id` the skill's shipped `customize.toml` has in that list, then the
  review lens. The **reserved ids** of a skill are those shipped ids and the review lens's.
- A team file is **in order** when: `_bmad`, `_bmad/custom` and the file are not symlinks, and the file
  is absent or a regular file; it is UTF-8 (a byte-order mark is allowed and kept); each of our two
  marker lines, and each of the BMAD 6 pair, occurs not at all or exactly once, start before end, each
  alone on its line; nothing but blank lines follows our end marker; and, read without our block and
  without the BMAD 6 block, it is valid TOML that has no entry with a reserved id in either list.
- The review is **effective** for a skill when the resolver, run for its skill folder and this project,
  exits 0 for the full result and for `--check` (which must say `ok`), and in the result: `workflow.review`
  is `quick` or `thorough`, or `auto` for `bmad-build-auto`; and in each of the two lists exactly one entry
  has the review lens's `id`, its `instruction` equals the recipe and it has no `when` key at all, and
  every entry whose `id` the shipped file has in that list has an empty `instruction`. Other entries (a
  team's own lenses) are not judged.

## Scope

In: `workflow/manage.py`, `workflow/tests/test_manage.py`, fixtures under `workflow/tests/fixtures/bmad7/`
(BMAD 7.2.1's resolver scripts it imports and the two skills' `customize.toml`, with BMAD's licence
notice), `workflow/README.md`, the root `README.md`, `THIRD_PARTY_NOTICES.md`, one entry in
`DECISIONS-2026-12-16.md`. About eleven files, five of them fixture copies.

Out: running BMAD's installer or setup (B); `bmad-build`; editing rules files or personal files;
bmad-loop 0.13; moving a BMAD 6 project to BMAD 7; BMAD 6 behaviour (A1's fixture must still pass).

## Acceptance criteria

V1. **Not ready: as A1.** A BMAD 7 project that is not ready for the review gets what A1 gives, and
`init`'s line says which is missing (a skill not installed, or BMAD's setup not run: no resolver).
Nothing under `_bmad` is written.

V2. **Ready: the block is written to each skill's team file** `_bmad/custom/<skill>.toml`, as its last
lines, in place of an earlier block of ours; a block the BMAD 6 `init` left is removed. Every other byte
of the file is kept (line endings and a byte-order mark included); only blank lines at the join may
change. The file is created if absent. No other file under `_bmad` is written. A team file that is not
in order stops `init` before anything is written, naming the file and which rule it breaks (F1: a
reserved id in the team's own entries is the team's file deciding the review; the team removes it).

V3. **Checked by BMAD itself before anything else is written.** For a ready project `init` works out
both files, then writes them (each as a new file renamed into place), then runs the resolver for both
skills (this Python, the project as working directory, output read as UTF-8, a time limit of 60 seconds
that a test can shorten). Only if the review is effective for both does `init` go on to its other
writes, and only then are the two writes recorded and backed up through the writer. On any failure, a
write that fails or an interrupt included, both files are put back exactly as they were (bytes and mode;
removed if they did not exist, and `_bmad/custom` removed if `init` made it), nothing else in the project
has been written, no backup or record is left, and `init` raises. In `apply-estate` that stops the run at
that project, as any `init` error does.

V4. **The error says what to change.** It names the skill and what was not effective: the `review`
value; the list and lens; BMAD's own check errors with their file and key. Where the resolver's check
completed, it lists the files that check read; otherwise the customization files that exist under the
project's `_bmad/custom` for that skill and the two rules files. Cases tested, each with the project
unchanged afterwards: the team file sets `review = "none"`; a personal file re-enables a built-in lens;
a personal file blanks the review lens; a personal file gives it a `when`; a personal file sets
`review = "none"`; `review = "auto"` for `bmad-code-review`; a rule in `rules.toml` and one in
`rules.user.toml` each doing one of these; a key BMAD does not declare in the team file; a personal file
the BMAD 6 `init` left, with `review_layers`; an outer `_bmad` root whose file defeats the review; the
resolver exiting non-zero, printing something that is not JSON, and running past the time limit; and
each way a team file is not in order (a link at each of the three places, a dangling link, a folder, a
list defined inline, a reserved id in the team's own entries, a duplicated or unbalanced marker, content
after our block, bytes that are not UTF-8).

V5. **A team's own content is kept.** With a team file holding its own lenses in both lists, other
settings, comments and CRLF line endings, `init` succeeds, the file's earlier bytes are a prefix of the
new file apart from V2's removals, and the team's lenses are in the resolver's result.

V6. **`customize()` on a BMAD 7 project** does this for one skill, with the same check and the same
putting back. On a project that is not ready it raises, naming what is missing and still saying the
BMAD 7 form is not supported yet in that state (A1's test of that stays as it is).

V7. **Second run.** `init` again on a ready project changes no byte under `_bmad` and still checks.

V8. **Message.** After a successful `init` the line says the review is configured and checked by BMAD's
resolver, for both skills. The settings file is as A1 leaves it. A project that is not ready keeps a line
containing A1's words "not yet configured".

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
- The fixtures are BMAD's MIT-licensed files, used only by tests; `THIRD_PARTY_NOTICES.md` lists them.
- `init` runs a Python file that belongs to the project (BMAD's resolver, as every BMAD 7 skill does on
  each run). Setting a project up for BMAD already means trusting its BMAD files; `init` and
  `apply-estate` should not be run on a repository that is not trusted.
- A process killed between the writes and the check leaves the block in the team files, unchecked; the
  next `init` checks it.
- "Effective" is about the review's configuration. A team lens that is malformed, or another setting
  BMAD rejects only when it renders the skill, stops the skill from starting; no unreviewed run results.

## Planned tests

`workflow/tests/test_manage.py`, class `Bmad7Review`, building each project from the fixtures. One test or
more per criterion; V3 and V4 with the whole project compared before and after and the workflow's
`backups` checked; V5 byte for byte. A1's tests and fixture unchanged. Mutation checks on each guard.

## Verification commands

`cd workflow && python3 -m unittest discover -s tests -p 'test_*.py'`
(In a container whose home folder is `/root`, `test_no_machine_specific_home_paths_are_tracked` fails on
the base revision too; that one failure is the expected baseline there.)
