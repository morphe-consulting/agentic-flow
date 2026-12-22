Independent code review. Repository: morphe-consulting/agentic-flow.

Scope: the commits on branch `guard/G1-cleaner` (base `main` at c1c10bd). Review with
`git diff c1c10bd..HEAD`. Files: `scripts/guard.py` (new), `scripts/tests/test_guard.py` (new),
`scripts/afp_lib.py`, `setup/afp.py`, `README.md`, `process/cross-cutting.md`, `DECISIONS-2026-12-16.md`.

Story and acceptance criteria: `docs/stories/guard-G1-cleaner.md` (revision 2) on branch `stories/bmad7`:
criteria C1, C2, C4 to C9 as amended by R1 to R9 (C3 is dropped by R1), and its "Known and accepted"
list, which is out of scope for findings.

What the change does: `afp guard` lists agent sessions and processes that ended sessions left running in
the agent runner's worktrees; `--apply` sends SIGTERM to a leftover seen as one for 30 minutes and SIGKILL
five minutes after that; `install` schedules `--apply` every 10 minutes on macOS. It runs unattended on
the machine where all the bots work.

This is the only review this change gets. Rank the findings by what they would do on a real machine and
say which kind each is: first any way a signal can reach a process that is doing live work, belongs to a
person's terminal or to another user, or is not the process that was judged (id reuse, a change between
reading and signalling); any way a run that could not read the machine or its settings still signals;
then other behaviour defects; then gaps in tests and documents.

Deliberate readings for you to judge:
- Recognition of agents is wide on purpose (program name or one of the first three words of the command
  is claude or codex, any letter case), because a false agent only protects.
- Only a working folder inside a worktree can make a process a leftover; a worktree named in a command
  line can only protect.
- A process with a controlling terminal is never a leftover, and neither is anything below it.
- `lsof` exits non-zero when one listed process has gone; its output is still used. A process with no
  working folder read is never a leftover; an agent with none stops the run.

Test evidence (cloud workspace, Linux, Python 3.13): `python3 -m unittest discover -s scripts/tests -p
'test_*.py'` ran 32 tests, all passing; `cd workflow && python3 -m unittest discover -s tests -p
'test_*.py'` ran 274 with one failure, `test_no_machine_specific_home_paths_are_tracked`, which fails
identically on the base revision in a container whose home is /root. Mutation checks: 36 guards; 31 failed
a test, 5 survivors are second checks of a condition another line already enforces. Evidence, not a unit
test: on the process list saved from the machine at the failure (1,506 processes, macOS) the rule lists
146 leftovers, exactly the 146 stopped by hand that day; nothing on the mini has been run from this code.

Grooming record: one round on revision 1 (Claude not ready, size 5; Codex not ready, size 8, split).
Revision 2 was not groomed, by the owner's process of 2026-12-22.

Rework count in this cycle: 0. Changed files: 7.
