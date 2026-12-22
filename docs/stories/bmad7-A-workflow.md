# Story A: the workflow recognises a BMAD 7 project and enforces the independent review in it

Repository: `morphe-consulting/agentic-flow`. Base: `main` after Story 0 is merged. Depends on Story 0.
Origin: owner, 2026-12-21, "build the tooling now, pilot later"; split out of closed PR #2 after three
rejected reviews. Revision 2, after both blind grooming passes returned "not ready, size 5".

## What changed in this revision

- Depends on Story 0, which stops the machine's BMAD 6 skills overriding a project's own.
- BMAD 7 halts a skill when a customization file sets a key the skill does not declare. "Other settings
  are kept" is replaced by A5 and A6 below.
- BMAD 7 has four customization layers, not two: `rules.toml`, `<skill>.toml`, `rules.user.toml`,
  `<skill>.user.toml`, in that order. A4 and A7 cover the rules files.
- The evidence step renders the skills; merging alone does not run BMAD's checks.
- Tests give the team and personal layers different content.

## Why

BMAD 7 is installed by its own installer, which writes the skills into the repository and pins them in
`skills-lock.json`. Run on such a repository today, `manage.py init` would copy the BMAD 6 scaffold over
it, link the BMAD 6 skills this workflow ships, and write the mandatory independent review into
`review_layers`, a list BMAD 7 does not declare. BMAD 7 reads two lists, `quick_lenses` and
`thorough_lenses`, and picks one with its `review` setting.

## Scope

In: `workflow/manage.py`, `workflow/tests/test_manage.py`, fixtures under `workflow/tests/fixtures/`,
one decision-log line. Four files.

Out: `setup/afp.py` and anything that runs BMAD's installer (Story B). The cloud plugin's skills.
bmad-loop 0.13 (`configure_loop` still writes the bmad-loop 0.11 policy; intended until its own story).
Moving a BMAD 6 repository to BMAD 7, beyond A6's handling of what an earlier `init` left behind.
`bmad-build` (interactive): only `bmad-build-auto` and `bmad-code-review` carry the mandatory review, as
on BMAD 6. The three BMAD 6 defects in `customize()` found at grooming (certain valid files are
rewritten as invalid TOML before it raises): filed separately; A1 freezes current BMAD 6 behaviour.

## Acceptance criteria

A1. **BMAD 6 is untouched.** For a project that is not BMAD 7, `customize()` writes byte for byte what
the base revision writes, for both skills (their disabled lists differ), with the personal layer present
and absent, including a file with `review = "none"` and unrelated settings. `init` on a BMAD 6 project
makes the same set of writes as the base revision. Test: fixtures of base-revision output; the existing
suite still passes.

A2. **Detection.** A project is BMAD 7 only when `skills-lock.json` is a JSON object whose
`skills.bmad.source`, after trimming surrounding whitespace, is `bmad-code-org/BMAD-METHOD` compared
without regard to case, optionally preceded by exactly one of `https://github.com/` or
`git@github.com:` and optionally followed by `.git`. Nothing else is accepted: not `http://`, a bare
`github.com/` prefix, a trailing slash, or a look-alike name. A missing lock means BMAD 6.
A lock that exists but cannot be read, is not JSON, or is not an object is an error: `init` and
`customize()` stop and say so, because the project's BMAD version is then unknown. A well-formed lock
with no `bmad` skill, or with another source, means BMAD 6. Test: a table of accepted, rejected and
error locks.

A3. **init on a BMAD 7 project** copies nothing from `baseline/_bmad`, creates no link for any skill in
`workflow/skills` whose name starts with `bmad`, removes any such link an earlier `init` left in the
project's `.claude/skills` or `.agents/skills` (same ownership rule as `own_link`; the installer's own
skill folders and links are never touched), still links this workflow's own skills in both client
trees, keeps the settings file name the project already has, and writes a baseline string naming BMAD 7.
That the skills then need BMAD's own `bmad setup` before they run is expected and outside this story.

A4. **The review is effective in both lists.** After `customize()` on a BMAD 7 project, for
`bmad-build-auto` and `bmad-code-review`, in BMAD's own merge of all four layers:
- `executable-codex-qa` appears exactly once in `quick_lenses` and once in `thorough_lenses`, with the
  review recipe (the string `customize()` writes on the base revision) as its instruction and no `when` key;
- each of `quick`, `blind-hunter`, `edge-case-hunter`, `verification-gap`, `intent-alignment` appears
  with `instruction = ""` in both lists;
- `review` is `quick`, `thorough` or `auto`. A `none` in a skill file becomes `quick`.
The team file `<skill>.toml` is created when absent; a personal file is edited only when it exists.

A5. **Whatever valid form the skill files take.** A4 holds for every valid TOML form of the two lists
(absent, empty, inline array, array of tables, a list split around another table, an inline `workflow`
table), with LF or CRLF endings, with or without a final newline or a UTF-8 byte-order mark, with the
team and personal layers holding different layouts, different own lenses, a shared own id with different
instructions, different `review` values, and opposing attempts to switch a built-in lens on or the
review off. Each own lens keeps its complete contents and its order relative to the layer's other own
lenses; every declared setting other than the two lists and `review` keeps its value.

A6. **Keys BMAD 7 does not declare.** The block an earlier `init` wrote (`[[workflow.review_layers]]`
between this workflow's markers) is removed. Any other key the skill's shipped `customize.toml` does
not declare makes `customize()` stop, naming the file and the key, and write nothing; it does not
delete a team's content.

A7. **Rules files.** If `rules.toml` or `rules.user.toml` holds a rule matching either skill that sets
`review = "none"`, blanks or conditions `executable-codex-qa`, or gives a built-in lens an instruction,
`customize()` stops, naming the file and the rule, and writes nothing. It does not edit rules files.

A8. **Shapes that are refused.** `workflow` not a table; a list that is not a list of tables; a lens
with a missing, empty or non-string `id`; a missing or non-string `instruction`; a non-string `name` or
`when`; two entries with the same `id` in one list; a customization path that exists and is not a
regular file (directory, dangling link, link to a file); a file that is not UTF-8 or not TOML. Each
stops `customize()` with a message naming the file, and writes nothing.

A9. **Nothing is written unless all of it is right.** `init` on a BMAD 7 project works out both
skills' customization, and checks A4 on the result, before it writes anything at all. If either skill
fails A6, A7 or A8, `init` writes nothing: no instruction block, link, hook or policy file. `customize()`
called alone gives the same guarantee for its skill's files.

A10. **Idempotent.** A second `init` or `customize()` on any accepted input changes no bytes and no
links. On any refused input it raises again and still writes nothing.

A11. **Comments.** A file whose two lists are arrays of tables in one place keeps its comments. When the
layout cannot be edited in place the file is rewritten from its data, its comments are lost, the
original is in the writer's backup, and the run says which file it rewrote.

A12. **Checked against BMAD itself.** Evidence, not a unit test, on BMAD 7.2.1 (lock commit recorded):
after BMAD's own setup has created `_bmad/config.toml`, `render_skill.py` renders both skills without a
halt, with a team file and a different personal file that try to switch lenses on; the rendered review
step contains the recipe under both lists and no built-in lens; a `review_layers` block from a base
`init` is gone and the skills still render. Commands, inputs and output are attached to the pull request.

## Owner decisions taken into this revision (confirm at scope approval)

1. A damaged `skills-lock.json` stops the run; it is not treated as BMAD 6. (A2)
2. Undeclared keys: our own leftover block is removed; anything else stops the run. (A6)
3. A rules file that defeats the review stops the run; rules files are not edited. (A7)
4. A linked customization file is refused, not replaced. (A8)
5. "Writes nothing" covers the whole of `init` for a BMAD 7 project. (A9)
6. Comments may be lost only in the rewrite case, with a backup and a message. (A11)
7. `bmad-build` does not get the mandatory review in this story.

## Planned tests

`workflow/tests/test_manage.py`: BMAD 6 fixtures for both skills; the A2 table; `init` on a BMAD 7
fixture including leftover BMAD 6 links and both client trees; A4 on generated files; the A5 combinations
with different content per layer; A6, A7 and A8 one case each, asserting the message names the file and
that the writer recorded nothing and no file changed; A9 with the second skill invalid; A10 after each;
A11 both ways. The declared keys for A6 come from fixtures of BMAD 7.2.1's two `customize.toml` files.

## Verification commands

`cd workflow && python3 -m unittest discover -s tests -p 'test_*.py'`
(In a container whose home folder is `/root`, `test_no_machine_specific_home_paths_are_tracked` fails
on the base revision too; that one failure is the expected baseline there.)
