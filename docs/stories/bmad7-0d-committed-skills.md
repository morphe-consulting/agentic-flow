# Story 0d: a project carries its BMAD skills as real, committable files

Repository: `morphe-consulting/agentic-flow`. Base: `main` at `5ab3ff7` (Story 0b merged). Replaces 0a.
Origin: owner, 2026-12-21: BMAD's skills belong to the project; worktrees and clones must have them for
Claude and Codex; each project commits its skills. See `docs/stories/README.md`.

## Why

`init` gives a project its BMAD skills as absolute links to the workflow's folder
(`workflow/manage.py:401-407`). Absolute links cannot usefully be committed, so a linked worktree or a
fresh clone has no BMAD skills of its own, and the project cannot carry a BMAD version different from the
workflow's. Its "expose Claude additions to Codex" loop (`manage.py:409-410`) also makes absolute links,
so a project that does commit real skills under `.claude/skills` (ExecutableOS: 77 skills, 1,126 files)
still gives Codex nothing in a worktree.

Tracked files are present in every worktree and clone with no hook, no exclude file and no change to
`worktree-cleanup`. This story gives the workflow a command that puts a project in that state, and makes
`init` respect it afterwards. It runs the command on no client repository: each is its own pull request
in that repository, on the owner's go.

## Proposed, for the owner to confirm

P1. **Explicit command, not `init`.** Skills become real files only when someone runs
`afp workflow skills own <project>`. `init` never copies 1,126 files into a repository unasked.

P2. **One real copy per skill, a relative link in the other folder.** A skill the project already holds
as real files stays where it is. A skill copied in by this command goes to `.agents/skills/<name>` as
real files, with `.claude/skills/<name>` a relative link to it (`../../.agents/skills/<name>`), which is
how BMAD 7's own installer lays a project out. Cost: about 16 MB once per repository, not twice.

## Terms

- **The installer's link**: a symlink whose target is inside a recorded install root, as `own_link`
  decides today (`manage.py:241-253`, `install_roots()`).
- **Own skill**: a directory with a `SKILL.md` under `.claude/skills` or `.agents/skills` that is real
  files, or a relative link that resolves to real files inside the same project.
- **BMAD skill**: a skill whose name starts with `bmad-`. The workflow's two own skills (`agentic-flow`,
  `executable-workflow`) are not BMAD skills and are never copied.
- **A project owns its BMAD skills** when it has at least one own BMAD skill.

## Scope

In: `workflow/manage.py` (a new `own_skills`, the two loops in `init`), `setup/afp.py` (the command and
its help line), `workflow/tests/test_manage.py`, `workflow/README.md` and the root `README.md` (the
command), one line in `DECISIONS-2026-12-16.md`. Six files.

Out: running the command on any client repository. Removing the machine-wide links (0c). BMAD 7
detection, installation and customization (A1, A2, B). `workflow/terminal/bmad-context.py`. Windows.
Committing: the command never runs `git add` or `git commit`.

## Acceptance criteria

C1. **Copy.** For every BMAD skill name that the project reaches only through the installer's link (in
either folder), `own` replaces it with a real copy of the workflow's skill directory at
`.agents/skills/<name>` and a relative link at `.claude/skills/<name>`. The copy is byte-identical to
the workflow's directory, file modes included, and contains no `__pycache__`.

C2. **The project's copy wins.** An own skill is never overwritten, moved or deleted. Where the project
has it in one folder only, the other folder gets a relative link to it, replacing the installer's link
there if one exists.

C3. **What is not the installer's stays.** A link that is neither the installer's nor relative into the
project, and any real file or directory in the way, is left as it is and listed in the report.

C4. **Workflow's own skills.** `agentic-flow` and `executable-workflow` keep their existing links and
are never copied.

C5. **No absolute path is left behind.** After `own`, every BMAD skill entry under `.claude/skills` and
`.agents/skills` is real files or a relative link that resolves inside the project, except those C3
reports. No file written contains this machine's home or checkout path.

C6. **Worktree and clone.** In a test repository: run `own`, `git add` both folders, commit,
`git worktree add`, and separately `git clone`. In each, every BMAD skill's `SKILL.md` is readable
through both `.claude/skills/<name>/SKILL.md` and `.agents/skills/<name>/SKILL.md`, with the workflow's
folder absent from disk.

C7. **Ignored paths are reported.** If `git check-ignore` says `.claude/skills` or `.agents/skills`
(or a skill inside) is ignored in the project, `own` still writes and says which paths are ignored and
so will not be committed. In a folder that is not a git repository it writes and says so.

C8. **Check mode.** `afp workflow skills own <project> --check` writes nothing and prints, per folder:
how many BMAD skills are own, how many are the installer's links, how many are other links or
obstructions (named), and whether the folder is ignored. Exit 0 when the project owns every BMAD skill
it has and nothing is ignored or obstructed; exit 1 otherwise.

C9. **Idempotent and undoable.** A second `own` reports no change. Every change goes through the
`Writer`, so the existing backup manifest records each replaced link and each path created.

C10. **`init` respects ownership.** In a project that owns its BMAD skills, `init` creates no link to any
of the workflow's BMAD skills, including names the project lacks (owner: the project's set is
complete), and still links the workflow's own two skills. Where it exposes a project's own `.claude`
skill to Codex, the link is relative. In a project that does not own its BMAD skills, `init` writes
exactly what it writes on the base revision.

C11. **Failure leaves the project usable.** If a copy fails partway (disk full, permission), the skill
being copied keeps its previous entry in both folders and the command exits non-zero naming it;
skills already converted stay converted.

## Known and accepted

- Until 0c, the machine-wide links still exist and Claude Code prefers them over a project's skills.
- A project that has run `own` holds the workflow's BMAD version as of that day. Updating it later is a
  deliberate change in that repository, not something `afp update` does.
- The `agent` terminal still loads its skills from the workflow's folder.

## Planned tests

`workflow/tests/test_manage.py`, each on a temporary project and a temporary workflow root: C1 to C5
on a project freshly set up by `init`; C2 on a project with a real skill in `.claude/skills` only and
in `.agents/skills` only; C3 with a foreign absolute link and with a plain file in the way; C6 with real
`git` (worktree and clone, workflow root renamed away before reading); C7 with a `.gitignore` entry and
outside a repository; C8 exit codes and no writes; C9 second run and manifest; C10 `init` after `own`
(no new links, relative Codex link) and `init` on an untouched project compared with the base
behaviour; C11 with a copy function patched to fail on the second skill.

## Verification commands

`cd workflow && python3 -m unittest discover -s tests -p 'test_*.py'`
(In a container whose home folder is `/root`, `test_no_machine_specific_home_paths_are_tracked` fails
on the base revision too.)
