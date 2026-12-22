# Story G1: the machine guard stops leftovers and reports idle agent sessions (revision 2)

Repository: `morphe-consulting/agentic-flow`. Base: `main` at `c1c10bd`.
Process: the one in `README.md` ("Process from Story 0c on").

## Revision 2 (after the one grooming round; these override the text below where they differ)

Both grooming passes said not ready: the first definition could stop live work. Settled on the cautious side:

- R1. **Split.** This story stops leftovers and only reports idle sessions. Closing idle sessions (C3) is
  dropped here and becomes its own story after one session has been closed by hand and seen to reopen.
  There is no `guard.close_idle_sessions` setting.
- R2. **Any agent protects.** Every Claude or Codex process, however started (the runner, tmux, launchd, by
  hand, through node), protects itself, everything below it, and every worktree those work in or name in
  a command. An agent of this user whose working folder cannot be read stops the run.
- R3. **A leftover** must: be this user's; have no terminal; work (by its working folder, never by what its
  command names) in a worktree; hang by a chain of this user's processes from an orphan whose parent is
  the first process; that orphan itself works in a worktree; none of the chain is protected; none of
  those worktrees is busy; and nothing it runs works in a busy worktree.
- R4. **Never a leftover, nor anything below it:** a process with a terminal; tmux, screen, mosh, ssh,
  sshd, ssh-agent, login, the runner and its daemon and `orca-provider-exec`, git's fsmonitor, docker,
  colima, postgres, redis; a command matching `guard.keep`; the guard itself and what started it. The
  worktrees such processes work in are busy.
- R5. **Signals.** Before signalling, the machine is read a second time and the decision made again; only
  what both agree on is signalled, and each process's start time is read once more just before. A
  leftover is asked (SIGTERM), and killed (SIGKILL) only when it was asked at least five minutes earlier
  and is still a leftover. The record keeps when it was asked; leaving the leftover list clears both
  times. A signal that fails is not recorded as asked.
- R6. **Idle (report only):** samples no more than 25 minutes apart covering the whole window, the same
  set of processes throughout, CPU never falling, under 20 seconds used.
- R7. **Settings fail closed.** A settings file that cannot be read stops the run (the defaults would drop
  the keep list). Workspace folders that are the home folder or above it are refused. Minutes are numbers
  from 5 to 1440.
- R8. **Install.** The launch agent carries `ORCA_USER_DATA_PATH`, `AGENTIC_FLOW_CONFIG` and
  `XDG_CONFIG_HOME` when set at install, so the scheduled run reads what the manual one reads.
  `afp uninstall` removes it. If `launchctl` refuses, nothing stays installed.
- R9. **Found while building:** `afp hours --apply` (and any first argument starting with a dash to
  `pace`, `overnight`, `hours`) was refused by the command line. Fixed for all four.
- Evidence: run against the process list saved on the machine at the failure (1,506 processes), the rule
  lists 146 leftovers, the same 146 that were stopped by hand that day, and none in a worktree with a live
  session.

## Why

On 2026-12-22 the machine that runs the bots (a Mac mini, 64 GB) ran out of memory. A read-only look at
its process list (saved on that machine) found:

- 206 processes, 14 GB, whose parent had exited: local test servers, esbuild helpers, headless Chrome and
  test workers started by agent sessions that had since ended. Orca ends the agent when it closes a
  session; what the agent started in another process group lives on. Some were six days old.
- 47 agent sessions open at once, 37 of them idle. Each idle session holds its agent plus its own tool
  servers, about 0.36 GB. Orca's command line can list agents but has no command to close one.

Owner decisions, 2026-12-22: stop a leftover once it has been orphaned for 30 minutes; do not cap work,
close idle sessions sooner instead.

## Terms

- The **workspace roots** are the folders the agent runner keeps worktrees in: setting `guard.workspaces`,
  default `["~/orca/workspaces"]`. A **worktree** is `<root>/<project>/<name>`.
- A process's **worktree** is the worktree its working folder is in; when its working folder is not in
  one, the first worktree path named in its command line; otherwise none.
- An **agent session** is a process whose program is named `claude` or `codex` and whose parent is the
  runner's `orca-provider-exec`.
- A **leftover** is a process owned by the user running the guard that has a worktree, has no agent
  session among its ancestors, whose topmost ancestor owned by that user has the system's first process
  as parent (it was orphaned), and whose worktree has no agent session working in it (no agent session,
  and no descendant of one, has that worktree).
- An agent session is **idle** when, over the whole idle window, the CPU time of the agent and its
  descendants together grew by less than 20 seconds, and it has no descendant other than
  `orca-provider-exec` that started more than 5 minutes after the agent did.
- The guard's **record** is `guard-state.json` in the runner's data folder: for each process it is
  watching, keyed by process id and start time, when it was first seen as a leftover and its CPU samples.

## Scope

In: `scripts/guard.py` (new), `scripts/tests/test_guard.py` (new), `scripts/afp_lib.py` (defaults),
`setup/afp.py` (the `afp guard` command and its install), `README.md`, `process/cross-cutting.md` (one
paragraph), one entry in `DECISIONS-2026-12-16.md`. Seven files.

Out: the memory warning and pacer hold (Story G2); testing rules and test-tier adoption (Story G3);
changing Orca; the scripts that launch Chrome in a client project.

## Acceptance criteria

C1. **Looking changes nothing.** `afp guard` (and `scripts/guard.py` with no flag) prints: the agent
sessions with their worktree, age and whether idle; the leftovers grouped by worktree with their age and
size; and what `--apply` would stop now. It sends no signal. It does update the record (first-seen times
and CPU samples), and nothing else.

C2. **Leftovers.** With `--apply`, a leftover first seen as one at least `guard.leftover_minutes`
(default 30) ago is asked to stop (SIGTERM). One that was asked on an earlier run and is still there is
killed (SIGKILL). A process that stops being a leftover (a session starts in its worktree) loses its
first-seen time.

C3. **Idle sessions.** With `--apply` and `guard.close_idle_sessions` true (default false), an agent
session idle for `guard.idle_minutes` (default 30) is asked to stop (SIGTERM to the agent process only).
With the setting false it is only reported. It is never killed with SIGKILL.

C4. **The same process, checked again.** Immediately before any signal the guard reads the process's
start time again; if it differs from the recorded one, or the process is gone, no signal is sent.

C5. **Never touched:** a process of another user; a process with no worktree; the runner's own daemon and
`orca-provider-exec`; a process whose command matches a pattern in `guard.keep` (default empty); anything
when the process list or the working folders could not be read (the run then stops with a non-zero exit
and sends nothing).

C6. **One run at a time, and a log.** A second run while one is going exits at once. Every signal is
written to `guard.log` in the runner's data folder: time, signal, process id, program, worktree, reason.
The log holds no command lines.

C7. **Install.** `afp guard install` writes a macOS launch agent that runs `guard.py --apply` every 10
minutes and loads it; `afp guard uninstall` unloads and removes it; `afp guard status` says whether it is
installed and when the guard last ran. On another system, install prints the line to add to cron and
changes nothing. None of `afp install`, `afp update` or `afp project setup` installs it.

C8. **Settings.** `guard.workspaces`, `guard.leftover_minutes`, `guard.idle_minutes`,
`guard.close_idle_sessions`, `guard.keep`. A value of the wrong type stops the run before anything is read.

C9. **Documents.** README: what the guard does, its settings, the dry run, install. `process/cross-cutting.md`:
agents do not rely on a process outliving its session; anything left behind is stopped. One decision entry.

## Known and accepted

- Ending an agent from outside Orca is what Orca's own eviction does (it ends the agent process), but how
  Orca shows a session whose agent ended this way is not yet observed. `guard.close_idle_sessions` stays
  false until one idle session has been closed by hand on the machine and seen to reopen.
- A leftover's working folder decides its worktree; a process that changed folder out of its worktree and
  names no worktree in its command is not found.
- A process started by an agent, detached, in a worktree whose session is still open is not a leftover
  while that session lives.
- Memory is not measured here (G2).

## Planned tests

`scripts/tests/test_guard.py`: the classification and the decisions are pure functions over a list of
process records and a clock, so every rule above gets a case with invented processes; signals go through
an injected function that the tests record. One test runs the real reader against this machine's own
process list and checks it returns records with the fields the rules use. The launch agent's content and
the commands `afp guard install` would run are checked with the commands faked.

## Verification commands

`python3 -m unittest discover -s scripts/tests -p 'test_*.py'` and
`cd workflow && python3 -m unittest discover -s tests -p 'test_*.py'`
(the second has one known failure in a container whose home is `/root`).
