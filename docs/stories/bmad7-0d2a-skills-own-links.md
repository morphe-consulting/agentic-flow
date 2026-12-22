# Story 0d2a: `skills own` pairs a project's own skills and removes the workflow's links

First half of 0d2, split 2026-12-22 after one grooming round on `bmad7-0d2-skills-own.md` (Claude: not
ready, size 5; Codex: not ready, size 8, split). Every blocker both passes found was in copying skills
into a project that has none (interruption, the marker, temporaries, the notice). This half does no
copying: it only creates, replaces and removes links, each a single step that is safe to repeat. The
copy is 0d2b.
Repository: `morphe-consulting/agentic-flow`. Base: `main` at `31fcb2e`. Builds on 0d1 as merged: its
Terms (`bmad7-0d1-skills-check.md`), `classify_skills`, `skills_report` and `skills_refusal`, unchanged.
Process (owner, 2026-12-22): the implementer's own verification, build, then the independent Codex
review; a second rejected review goes to the owner.

## Why

A project that commits real skills under one client's folder still gives the other client nothing in a
worktree or clone, because `init` linked the other folder to the workflow's copy or to an absolute path
(`workflow/manage.py`, the two loops in `init`). ExecutableOS is that case: 77 real skills in
`.claude/skills`, and in `.agents/skills` installer links for the same names plus the workflow's own two.
This command replaces those links with relative ones that can be committed, and removes the workflow's
links the project should not carry.

## Owner decisions that apply

D1 explicit command only. D2 real skills stay where they are; the other folder gets the paired link.
D3 a project's set of BMAD skills is complete. D4 the workflow's own two skills are removed from the
project. D5 every skill, BMAD or not, is paired. D7 every change is recorded in the backup manifest; no
restore command. D9 nothing inside a project's own skill is edited. D10 installer links that cannot be
paired are removed and listed; where the project still has installer links to workflow BMAD skills it
does not have, nothing is changed unless `--drop-workflow-links` is given.

## Terms

As in 0d1. In addition: a **workflow BMAD link** is an installer link named `bmad-*` where neither
folder's entry of that name is real. A path is **empty** when nothing exists there, not even a dangling
link or a file the classifier leaves out.

## Scope

In: `workflow/manage.py` (`skills own`, three `Writer` operations: create, replace and remove a link),
`setup/afp.py` (usage text), `workflow/tests/test_manage.py`, `workflow/README.md`, the root `README.md`,
one entry in `DECISIONS-2026-12-16.md`. Six files.

Out: copying skills into a project (0d2b). `init`, the check's rules. The machine-wide links (0c).
`git add`, `git commit`. Running it on any client repository.

## Acceptance criteria

L1. **Command.** `agentic-flow skills own <project> [--dry-run] [--drop-workflow-links]`, also through
`afp workflow` in both argument forms. Both flags must be written out in full; an abbreviation is an error
and changes nothing. Exit 3 for a refusal, 1 when anything in L9 applies, 0 otherwise.

L2. **Refusals, exit 3, nothing written, no `backups/` folder,** each with one line: every refusal
`skills_refusal` gives; either skill folder or an entry in it could not be read (the classification
reports an error); the marker exists (a copy was interrupted; that is 0d2b's to finish); the project is
inside a git work tree whose `core.symlinks` is `false`; the workflow's `backups` folder, where changes
are recorded, is a symlink or not a folder, or the record for this run cannot be started there.

L3. **A project that does not own its BMAD skills is left exactly as it is.** The command says it has no
BMAD skills of its own and that copying the workflow's into a project is not available yet, and exits 1.

L4. **Hold.** In an owning project with workflow BMAD links and no `--drop-workflow-links`, nothing at
all is changed; the links are listed and the exit is 1. With the flag they are removed (L6).

L5. **Pairing, for every name, BMAD or not.** Where one folder's entry is real and the other folder's is
an installer link or an in-project absolute link, that link is replaced by the paired link. Where the
other folder has no entry and the path is empty, the paired link is created (its parent folders too, if
missing). Where the other folder's name is occupied or the path is otherwise not empty, nothing is
written there and the name is reported as blocked. Where both are real, or the pair already exists,
nothing is touched.

L6. **Removal.** Every installer link whose name is real in neither folder is removed and listed: the
workflow's own two, a workflow BMAD link (only with the flag, L4), and any other.

L7. **Never touched:** real entries and everything in them, obstructions, plain files, dot-names, and
everything outside the two skill folders. Every writing test compares the whole project before and after
(bytes, file and folder modes, link texts) and a sentinel folder outside it: only top-level links of the
two skill folders may differ, and each test states which. Obstructions pointing at the sentinel are in
the obstruction tests.

L8. **Afterwards.** After a run that was not held and in which no step failed, no entry in either folder
is an installer link or an in-project absolute link (by 0d1's Terms that kind always has the real skill
opposite it; an absolute link to anywhere else is an obstruction and stays). A second run plans nothing, writes nothing, creates
no `backups/` folder, and exits as the first did unless that was a failure.

L9. **Exit 1:** L3; L4's hold; a step that failed; and, after the run, any reason `skills check` would
give other than those about git and the commit (a blocked name shows as `unpaired`; also `obstruction`,
`differs`, `nested-outside-link`, `nested-repository`, `inspection-failed`).
A special file directly in a skill folder is blocked and gives exit 1 too. The command names them. Whether the result is committed does not affect this command's exit.

L10. **Plan and dry run.** The command prints its plan before writing: every link to create, to replace
(with the former text) and to remove, and every name blocked or held, however many. `--dry-run` prints the same plan,
writes nothing at all, and returns the exit code the run would have without a failed step.

L11. **Steps, failures and the record.** The manifest is opened in a new folder of its own before the first
link is touched (nothing existing is reused or followed) and rewritten after every change; if it cannot be
brought up to date, the changes made are printed and the exit is 1. A replacement is: remove the link, then create the paired link.
No sibling file is used. If a step fails, the command stops, names it and exits 1; what was done stays
done. The manifest written at the end holds exactly what persisted: a link created (path, text), a link
replaced (path, former text, new text), a link removed (path, former text); a replacement whose second
half failed is recorded as a removal. Created parent folders are not recorded. A run that changes
nothing writes no manifest. After a failed run, running the command again completes it.

L12. **Closing output.** After a run that was not refused, held or failed, the command prints 0d1's
report for the project and the next step: `git add` with only those of `.claude/skills`, `.agents/skills`
and `_bmad` that exist, commit, then `skills check`.

L13. **Worktree and clone.** An ExecutableOS-like project (real BMAD skills and one other real skill in
`.claude/skills`; installer links for the same names in `.agents/skills`; installer links for the
workflow's own two in both; `_bmad`) is committed with only its real files, then `own`, then `git add`
of both skill folders and a commit. `skills check` exits 0. In a `git worktree` and in a `git clone`,
with the workflow root renamed away, every skill's `SKILL.md` is readable through both folders, no
tracked symlink has an absolute text, and `skills check` there (run from a second copy of the workflow)
exits 0.

L14. **Documents.** `workflow/README.md` and the root `README.md` describe the command, its flags, its
exit codes, the commit step and what it removes, and no longer call it planned.
`DECISIONS-2026-12-16.md` gains one entry.

## Known and accepted

- A project with no BMAD skills of its own gets nothing from this command until 0d2b.
- The classification follows the project path as the caller spelled it, as 0d1's does.
- `--dry-run` predicts the exit from the state before the run. In one corner it can say 0 where the run
  says 1: a relative link whose only target was a workflow link the run removes.
- Two runs on one project at the same time are not guarded against.
- A killed process leaves no manifest for that run; running the command again finishes the links.
- Until 0c the machine-wide links exist and Claude Code prefers them.

## Planned tests

`workflow/tests/test_manage.py`, with 0d1's fixtures and helpers. One test or more per criterion: L2 each
refusal; L3; L4 without and with the flag; L5 for real/installer, real/in-project absolute, real/empty
with and without the other folder, real/occupied, real against a cache-named plain file of the same
name, real/obstruction, real/real, already paired; L6; L7 in every writing test; L8; L9 each reason;
L10 dry run against the real run; L11 with the link creation failing after the removal, the manifest
compared with the disk, and a second run; L12; L13 with real git; L1 through `afp` in both forms.

## Verification commands

`cd workflow && python3 -m unittest discover -s tests -p 'test_*.py'`
