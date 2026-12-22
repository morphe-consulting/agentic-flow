# Story 0b: the policy and instructions say "the project's own skills"

Repository: `morphe-consulting/agentic-flow`. Base: `main` at `16e1d14`. Depends on nothing.
Origin: owner, 2026-12-21: BMAD's skills belong to the project, not the machine; where a project's own
copy differs from the shared one, the project's copy wins. See `docs/stories/README.md`.

## Why

Three texts tell an agent to prefer the machine's shared BMAD skills over a project's own:

- the block `init` and the machine set-up write into `AGENTS.md` and `CLAUDE.md`
  (`workflow/manage.py:190-191`: "For shared BMAD skills prefer `<shared>/skills` and apply this
  project's `_bmad/custom` overrides.");
- `workflow/POLICY.md:43-44` ("Use the shared skill baseline at ~/.local/share/agentic-flow/skills when
  a same-named local skill differs; retain project customizations from _bmad/custom.");
- `workflow/skills/agentic-flow/SKILL.md:8-11` ("Use the installed shared BMAD skill baseline under this
  skill's parent directory ...").

With those in place a project cannot carry its own version of BMAD. This story changes the words only.
It removes no link and changes no behaviour of the tools.

## Scope

In: `workflow/manage.py` (the text in `instructions()` only), `workflow/POLICY.md`,
`workflow/skills/agentic-flow/SKILL.md`, `workflow/AGENTS.md`, `workflow/CLAUDE.md` (this repository's
own copies of the block), `workflow/README.md` (the sentence at line 48 about the shared library being
discoverable), `workflow/tests/test_manage.py`, one decision-log line. Eight files.

Out: the machine-wide links (0c). Worktrees (0a). The block in client repositories: each gets the new
wording the next time `init` runs there. `workflow/terminal/bmad-context.py`.

## Acceptance criteria

T1. **The block.** The sentence `instructions()` writes becomes exactly:
"For BMAD skills use the ones installed in this project (`.claude/skills`, `.agents/skills`) and apply
this project's `_bmad/custom` overrides. Where the project has none, use the workflow's copy at
`<shared skills path>`."
where `<shared skills path>` is what `shared('skills', path)` returns today. The rest of the block is
unchanged, byte for byte. The old sentence no longer appears.

T2. **The policy.** `POLICY.md` replaces its sentence with:
"Use the BMAD skills installed in the project. Where a project has none (a cloud session, or a folder
not yet set up), use the workflow's own copy: ~/.local/share/agentic-flow/skills, or the plugin's skills
in a cloud session. Retain project customizations from _bmad/custom."
No other line of `POLICY.md` changes.

T3. **The workflow's skill.** `skills/agentic-flow/SKILL.md` tells the agent to use the BMAD skills
installed in the target project and, where it has none, the copy beside this skill; it keeps the
instruction to resolve project-root to the actual target and never to the shared skill directory.

T4. **This repository's own copies.** `workflow/AGENTS.md` and `workflow/CLAUDE.md` equal what
`instructions()` generates for them. The test computes that without writing into the repository.

T5. **Everywhere the block is written.** `init` (a project's `AGENTS.md` and `CLAUDE.md`) and the machine
set-up (`~/.claude/CLAUDE.md`, `~/.codex/AGENTS.md`) carry the new sentence; an existing block with the
old sentence is replaced, not duplicated; text outside the block is kept.

T6. **Nothing else moves.** Apart from that sentence, `init` and the machine set-up write what they write
on the base revision. The existing tests pass with only the assertions on this wording changed.

T7. **The README sentence** no longer says the shared library is what both clients discover; it says
projects carry their own skills and the shared copy is the fallback.

## Known and accepted

Until Story 0c runs on a machine, its machine-wide links still take precedence in Claude Code, so on
that machine the new wording describes the intended state before it is fully true. Client repositories
keep the old sentence until they are next set up.

## Planned tests

`workflow/tests/test_manage.py`: `instructions()` on an empty file, on a file with the old block and on
a file with surrounding text (new sentence present once, old absent, surroundings kept); the generated
block for this repository's two files equals their contents; `globals_setup` and `init` fixtures carry
the new sentence; `POLICY.md` and the skill contain the new text and not the old.

## Verification commands

`cd workflow && python3 -m unittest discover -s tests -p 'test_*.py'`
(In a container whose home folder is `/root`, `test_no_machine_specific_home_paths_are_tracked` fails
on the base revision too; that one failure is the expected baseline there.)
