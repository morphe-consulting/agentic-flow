<p align="center"><img src="https://raw.githubusercontent.com/morphe-consulting/agentic-flow/main/assets/agentic-flow-logo.png" alt="Agentic Flow" width="480"></p>

# agentic-flow

A delivery process for software teams whose work is done by AI agents ("bots") under human approval,
and the tooling to run it on a machine.

It has three parts:

- **The process** (`process/`): how a request becomes a release, in three phases (Intake,
  Development, Delivery), written without naming any tool.
- **The installer** (`afp`): sets a machine up to run the bots: tools, sign-ins, settings, working
  hours, usage pacing and hooks.
- **The development workflow** (`agentic-flow`, in `workflow/`): what a bot or a developer runs inside
  a repository: project set-up, grooming, tests sized to the change, independent review, and removal
  of merged working copies. It is built on the [BMAD Method](#built-on-the-bmad-method).

## Contents

- [Install](#install)
- [What the installer asks](#what-the-installer-asks)
- [Set up a project](#set-up-a-project)
- [Commands](#commands)
- [Working hours and the pacer](#working-hours-and-the-pacer)
- [Host capacity and project enrollment](#host-capacity-and-project-enrollment)
- [Models](#models)
- [What it does not do](#what-it-does-not-do)
- [What is in this repository](#what-is-in-this-repository)

## Install

```sh
npx @morphe-consulting/agentic-flow
```

You need first:

- **Node 18 or later (22 or later to install BMAD 7), git, and Python 3.11 or later.** On a new Mac: install Homebrew, then
  `brew install node python` (`xcode-select --install` brings git). The installer itself runs on
  Python 3.9; the development workflow needs 3.11.

What the command does:

1. Clones this repository's `stable` branch, which moves only at a release, to `~/code/agentic-flow`.
   `--ref main` follows every merge instead. `--directory <path>` puts it
   somewhere else. A clone that is already there is used as it is (so is one at
   `~/code/agentic-flow-process`, the repository's earlier name).
2. Starts the guided set-up described below.
3. Puts `afp` (this machine's set-up) on your PATH and, when you accept the workflow's machine-wide
   set-up, `agentic-flow` (the development workflow).

The npm package is only this launcher. Everything else is the clone, and `afp update` keeps it
current. Most `afp` commands also work through npx, for example
`npx @morphe-consulting/agentic-flow status`. Host capacity deliberately uses the installed
`afp` command (Python 3.12+ for enforcement); npm must not change a foreground command's
working directory or arguments.

Without npm: clone the repository and run `./install.sh` (macOS, Linux, or Windows through WSL), or
on Windows `powershell -ExecutionPolicy Bypass -File .\install.ps1`.

**Leave the clone where it is.** Each bot's instructions and this machine's hooks point at that
folder.

## What the installer asks

It is safe to run again: it asks only what it does not know yet. The team's standard tools are the
defaults; press Enter to accept, or pick another from the numbered list.

1. **Tools,** one per role:

   | Role | Default | Other choices |
   | --- | --- | --- |
   | Agent runner (runs the bots) | Orca | GitHub Actions with Claude Code, cron or launchd running Claude Code |
   | Work tracker | ClickUp | Linear, Jira, GitHub Projects, Asana, Azure Boards |
   | Code host | GitHub | GitHub Enterprise, GitLab, Bitbucket, Azure Repos |
   | Document store | Notion | Confluence, Google Docs, Coda |
   | Error monitor | Sentry | Datadog, Rollbar, BugSnag, none |
   | Uptime | Better Stack | Checkly, UptimeRobot, Pingdom, none |
   | API reference | Postman | Bruno, Insomnia, none |
   | Previews | Cloudflare | Vercel, Netlify, Render, Fly.io, none |
   | Model that builds | Claude | Codex, Gemini |
   | Model that reviews | Codex | Claude, Gemini (must differ from the builder) |
   | Development tooling | the built-in workflow | BMAD Method on its own, none |

   The full list, with each tool's install commands and links, is in `setup/catalog.py`. Only the
   default tools have a finished adapter today (see [What it does not do](#what-it-does-not-do)).
2. **Models and effort,** for building and for review (see [Models](#models)).
3. **Working hours and limits:** time zone, the days and hours bots may start work, the usage
   reserve, and whether worker limits are dynamic (set by the pacer) or fixed numbers.
4. **Command-line tools:** checks each one the chosen tools need and offers to install the missing
   ones with each tool's own installer (Homebrew, apt, dnf, pacman, zypper, winget, npm, or the
   vendor's script). Then a checklist of sign-ins and API tokens. Tokens go into the system's secret
   store (macOS Keychain, Linux Secret Service, or a file only you can read).
5. **Work tracker:** stores your tracker token, checks it, and lets you pick this machine's projects.
6. **Development tooling:** installs what the workflow needs and offers its machine-wide set-up
   (session hooks, skills, Codex settings).
7. **Wiring and next steps:** saves your answers, installs the fast-test Stop hook, and lists what
   is still missing, with a link for each thing you must do by hand.

Without questions: `afp install --yes` takes every default and installs missing tools;
`--set tools.work_tracker=linear` changes one answer; `--answers my-answers.json` takes them from a
file (the settings' shape, plus an optional `tracker_token`; the `AFP_TRACKER_TOKEN` variable works
too); `--install-missing` installs tools while still asking the other questions.

Your answers are saved per machine, outside this repository (`afp config show` prints where). Only
answers that differ from the team defaults are saved, so a change to the defaults reaches you on
`afp update`. Nothing prints a token or key.

## Set up a project

Two steps per project, in this order.

**1. The repository.**

```sh
afp project setup <path to the repository> --name <Project>
```

It adds only what is missing (the workflow's settings, the BMAD skills, hooks, the instruction
block in `CLAUDE.md` and `AGENTS.md`) and never replaces a file. A BMAD 7 repository (its
`skills-lock.json` names BMAD's own repository) gets no BMAD 6 skills, scaffold or review
customization from set-up: its BMAD files are left as they are. Once BMAD's own setup has run there,
set-up adds the mandatory independent review to the two team files under `_bmad/custom` (one block,
from `# agentic-flow:review:start`), has BMAD's resolver confirm it is effective across every layer,
and otherwise puts the files back and stops, saying what to change; it will never edit what a team
or a person wrote there. A repository that already has BMAD
skills of its own gets none of the workflow's added, and nothing in its skill folders is changed or
removed; the one thing set-up may add there is a relative link in `.agents/skills` (to
`../../.claude/skills/<name>`) for a real `.claude/skills` skill whose name is free, so Codex sees it. In
such a repository set-up no longer repoints workflow links after the workflow's checkout moves: one
that went through `~/.local/share/agentic-flow` keeps working, one that pointed straight at the old
folder dangles until it is removed (`skills check` names them; `skills own` removes them). Set-up links no skills where a skill folder (`.claude`, `.claude/skills`, `.agents`,
`.agents/skills`) is a symlink or is blocked by a file, and says so. It reports the repository's BMAD
version, proposes a fast-test command for `.agentic/fast-test`, and records the project on this
machine. It commits nothing: review what it left and open a pull request.

**BMAD installs, updates and upgrades itself; set-up drives it.** Before the workflow's `init`,
set-up finds out what the repository has and runs BMAD's own tool there, with Node 22 or later:

- **No BMAD.** It asks "Install BMAD?" (default yes) and runs BMAD's installer, which installs BMAD 7.
  Declining sets the repository up on the workflow's BMAD 6 baseline.
- **BMAD 7.** It asks "Update BMAD?" (default yes) and runs `npx -y bmad-method@7 update`. With no pin that
  is the newest 7.x: a later BMAD generation is taken up only by a release of agentic-flow that knows it.
  BMAD keeps a project's own settings (`_bmad/custom`) apart and its updater leaves them alone, but it
  rewrites its skills, so the update runs only when BMAD's files have no uncommitted changes (attended,
  it asks; unattended, it skips and says so). A
  failed update is a warning: the repository is still BMAD 7 (possibly with some modules updated and
  others not), and set-up goes on.
- **BMAD 6** (a `_bmad` folder, or `bmad` skills in a skills folder). It says so and asks
  "Upgrade to BMAD 7?", default **no**. On yes it runs BMAD's installer, which asks you to confirm
  once more; on no the repository stays on BMAD 6.

A run is **attended** when a person is at the terminal (input and output both) and `--yes` was not
given. Attended, the installer is `npx -y bmad-method@7 install` with the terminal handed to it, so
you choose modules and tools; BMAD's installer will not ask its questions inside an agent session, so
use a plain terminal. Not attended, set-up takes each default, installs with fixed answers
(`install -m <bmad.modules> -t claude-code,codex -y`; `bmad.modules` is a list, by default
`["method"]`) and never upgrades a BMAD 6 repository.

Set-up follows BMAD's latest release. `afp config set bmad.version 7.2.1` (an exact 7.x.y release)
pins `bmad-method@7.2.1` instead for install, update and upgrade; `afp config set bmad.version null`
goes back to the latest. The pin holds BMAD's installer still, not the skills it downloads, which come
from each module's repository as they are that day. Without Node 22 a machine with a pin stops;
one without runs none of BMAD's tools, says so and goes on (a repository with no BMAD is then set up
on the BMAD 6 baseline).

The finish takes two steps: after an install or upgrade, say `bmad setup` in an agent session in the
repository (BMAD's own setup, which asks you questions and, after an upgrade, shows the BMAD 6
leftovers and backs `_bmad/` up before changing anything), then run `afp project setup` there again,
which configures and checks the mandatory review. Until then the review is not in place.

**A set-up that fails stops.** If a setting cannot be used, BMAD's installer fails, is declined at
its own question or leaves no BMAD 7 install, the workflow does not know BMAD 7, or the workflow's
`init` fails, the command exits non-zero and the project is not recorded on this machine. A failed
installer may leave part of an install: look at `git status` and discard it before running set-up
again.

**2. The bot.** Use the project's existing bot in the agent runner. Only create a bot for a genuinely new project. In its chat:

> Read `SETUP.md` in the process repository at `<the clone's folder>` and carry it out for this project.

The bot works through five stages and stops for you five times: one batch of questions, sign-ins,
two copy commands, the webhook addresses, and your "go". `afp connectors` lists the connectors each
bot needs and how to add them.

## Commands

### `afp`: this machine

| Command | What it does |
| --- | --- |
| `afp status` | What is installed, signed in and configured, and what is missing. `--full` also checks the bots and automations |
| `afp update` | Pull the latest process and apply anything new. It says which branch the clone follows; `--channel stable` moves it to releases only, `--channel main` to every merge |
| `afp install` | The guided set-up again; `--reconfigure` asks every question again |
| `afp config show` / `get KEY` / `set KEY VALUE` | Read or change a saved answer, for example `afp config set limits.worker_limits static` |
| `afp project setup PATH --name NAME` | Set a repository up and record the project |
| `afp project reconcile [--yes]` | Audit local repositories; attended Convert, Defer or Exclude. `--yes` reports only |
| `afp host-capacity --mode report` | Adaptive host headroom, no launch or reservation |
| `afp host-capacity --mode enforce --project NAME --kind standard --wait 45 -- COMMAND ARG...` | Explicit cooperating foreground admission and lease; use installed `afp` from the project, not npm |
| `afp project add NAME --space ID --bot NAME` | Record a project without touching a repository |
| `afp project discover` / `list` / `remove NAME` | Pick projects from the tracker; list them; forget one |
| `afp connectors [PROJECT]` | Walk through each bot's connectors |
| `afp pace` | The pacer: how fast the bots may start work now, and why. `--refresh` reads the accounts now; `--json` prints the raw figures |
| `afp overnight on` / `off` / `status` | Let the bots run outside working hours. `on` lasts until the next working day; `--until TIME` and `--project NAME` narrow it |
| `afp hours` | Show what the working-hours gate would change on this machine's automations. `--apply` changes them (after a backup); `--restore` puts them back |
| `afp guard` | The machine guard: show the agent sessions and what ended sessions left running. `--apply` stops leftovers; `install` runs that every 10 minutes; `uninstall`; `status` |
| `afp workflow models` | Which Codex version each tier means on this machine; `--refresh` asks Codex again |
| `afp uninstall` | Remove the Stop hook and the `afp` command; `--purge` also removes the saved answers |

`afp pace`, `afp overnight` and `afp hours` work on the machine where the bots run, and need Orca.

### `agentic-flow`: inside a repository

| Command | What it does |
| --- | --- |
| `agentic-flow init <project>` | Set a repository up for the workflow (what `afp project setup` runs) |
| `agentic-flow loop <project> --dev claude\|codex` | Add the automated build loop to a repository |
| `agentic-flow globals` | Set this machine up: session hooks, skills, Codex settings, the commands themselves |
| `agentic-flow skills check <project>` | Say whether a project carries its own skills and has them committed, so worktrees and clones get them. Changes nothing. exit 0: complete and committed; exit 1: not yet, with the reasons; exit 3: the folder cannot be judged |
| `agentic-flow skills own <project> [--dry-run] [--drop-workflow-links] [--set-aside-temporaries]` | Make a project's skills its own. A project with no BMAD skills gets a copy of the workflow's: real files in `.agents/skills/<name>` and a relative link to each in `.claude/skills/<name>`, all or nothing, with the licence notice `BMAD-NOTICE.md`. The copy needs `THIRD_PARTY_NOTICES.md` beside the workflow folder, and the copied skills are the workflow's as of that day: updating them later is a change in the project. An interrupted copy is finished by running the command again, or abandoned by deleting `.agents/skills/.own-in-progress`. `--set-aside-temporaries` applies to `.agents/skills/.own-tmp-<name>` for a skill about to be copied, found when no interrupted copy is on record: it is moved into the run's record folder; any other `.own-tmp-*` is left alone. In a project that has its own BMAD skills: give each skill a relative link in the other client's folder, and remove the workflow's links. Then `git add`, commit, and `skills check`. `--dry-run` shows the plan and writes nothing; `--drop-workflow-links` is needed before links to workflow BMAD skills the project lacks are removed. exit 0: done; exit 1: something is left, held or failed; exit 3: refused |
| `agentic-flow skills machine check\|retire\|restore` | The machine-wide BMAD skill links, which Claude Code prefers over a project's own. `skills machine check` says whether every recorded project is ready (it carries its own committed skills) and lists where a project's copy differs from the workflow's; every recorded project is checked whatever `--project` adds. `skills machine retire [--except NAME-OR-PATH] [--dry-run]` removes the links this installer made, once every project is ready or excepted, and machine set-up stops making them; excepted projects and folders never set up lose the machine's `/bmad-*` skills (skills of their own are untouched). `skills machine restore` puts them back. On a retired machine the links can return in two ways, `globals` run from an earlier checkout that predates this command and `init` run on the home folder; `check` then shows them beside "retired" and `retire` removes them again. Run it after each project is converted with `skills own` and committed |
| `agentic-flow test-tier show\|run\|init\|check\|report\|pr` | Decide how much testing a change needs (`show`), run it (`run`, meant for a pre-push hook), or set a repository up for it (`init`) |
| `agentic-flow qa <output.json> <prompt>` | An independent review in a new read-only session; `qa-file` takes the prompt from a file |
| `agentic-flow worktree-cleanup` | Show merged working copies that can be removed; `--apply` removes them. Only repositories in your own cleanup list are touched |
| `agent` | The interactive terminal: `/build`, `/next`, `/loop` |

`afp workflow <command>` runs the same tool, with `review`, `review-file` and `cleanup` as plainer
names for `qa`, `qa-file` and `worktree-cleanup`. `executable-workflow` is this command's earlier
name and still works, because repositories set up before the rename call it.

The rules these commands carry out are in `workflow/POLICY.md`, which every agent session reads.

## Working hours and the pacer

- **Working hours.** Bots start scheduled work only inside the hours you set (default weekdays 8:00
  to 18:00, your time zone). Outside them a scheduled run ends at once, at no cost. Hotfix cards,
  comments addressed to a bot, production-error intake, pipeline failures and the release clock
  are not held back. `afp overnight on`
  lifts the gate for one night.
- **The pacer.** It reads each model account's usage and reset time and compares what was actually
  spent over the last three hours with what the accounts can afford until they reset. The result is
  a pace: `fast` (up to 4 new workers per run), `normal` (2), `slow` (1), `hold` (none; runs still
  do their bookkeeping) or `pause`. A reserve (default 15%) is kept on the account that resets last.
  Codex is paced separately on its own usage. `afp pace` prints the pace and the reasons.
- **Dynamic or fixed.** With `limits.worker_limits` set to `dynamic` (the default) the pacer decides
  and there is no daily count. Set it to `static` to use `limits.daily_workers` and
  `limits.workers_per_run` as fixed numbers; the pacer then only pauses them.

## Host capacity and project enrollment

Host pressure and provider quotas are independent. The weighted host gate considers
logical CPU count, load, memory reserve, swap growth, disk and available I/O pressure.
Optional exact-project caps apply at the same lease admission point. New enrolled
work defers when the host is saturated or evidence is uncertain; already-running
work is not stopped. It supports native macOS/Linux (enforced launcher Python 3.12+).

Start with `afp project reconcile --yes` and `afp host-capacity --mode report` on the
actual execution host. Convert only a verified existing repository after confirming its
identity; preserve its existing bot and tracker. Enroll one cooperating launch path
and cap at a time. See [Host capacity](docs/HOST-CAPACITY.md) for setup, explicit
foreground invocation, scheduled precheck, project caps and optional durable lease.
Nothing here installs or modifies the native agent runner or automatically starts
bots. Native chat, native Run now, restore and unwrapped automations remain unmanaged.

## The machine guard

The agent runner ends the agent when it closes a session. What the agent started in another process
group (a local test server, a build helper, a headless browser) keeps running and keeps its memory, for
days. `afp guard` deals with that on the machine where the bots run.

- **`afp guard`** looks and signals nothing: the open agent sessions, how long each has been open and
  whether it has been idle, the leftovers by worktree, and each process `--apply` would signal now. It
  does write one thing, the guard's own record: when it first saw each leftover. The 30 minutes count from
  that first look, so a later `--apply` may act at once on what an earlier look already found.
- **`afp guard --apply`** asks a leftover to stop once it has been seen as one for 30 minutes, and kills
  it if it is still there five minutes after being asked. Each signal is written to `guard.log` in the
  runner's folder (no command lines).
- **`afp guard install`** runs `--apply` every 10 minutes (a macOS launch agent; elsewhere it prints the
  cron line). `afp guard uninstall` removes it, and so does `afp uninstall`. No other command installs it.
  Run `afp guard` by hand first and read what it lists.

A **leftover** is a process of yours with no terminal, working in a worktree under `guard.workspaces`
(default `~/orca/workspaces`), whose parents have all exited back to the system's first process, where
the orphan at the top was itself working in a worktree, and where no agent and no terminal is working in
those worktrees. Never stopped: anything under a Claude or Codex process however it was started, anything
with a terminal or below one, the runner itself, tmux, ssh and similar shared programs with what they
run, another user's processes, and any command matching a pattern in `guard.keep`. If the process list,
the working folders or the settings cannot be read, the run stops and signals nothing.

Settings: `guard.workspaces`, `guard.leftover_minutes` (30), `guard.idle_minutes` (30, used only to
report idle sessions), `guard.keep` (patterns, for example `afp config set guard.keep '["storybook"]'`).
The guard does not close idle sessions; it reports them.

## Models

You name a tier, not a version, so the newest model is used without changing anything.

- **Claude:** `opus`, `sonnet`, `haiku` or `fable`. Claude Code resolves these to the newest
  version it knows, so keep Claude Code up to date (`claude update`).
- **Codex:** `astra`, `sol` or `luna`. Codex has no such names of its own, so the workflow picks
  the newest version of the tier from Codex's own model list. `afp workflow models` shows the
  result. Keep Codex up to date too.
- **To pin a version,** save a full model name instead:
  `afp config set models.reviewer.model gpt-6-astra`.
- **Defaults:** Claude builds and reviews on `opus`; Codex builds on `sol` and reviews on `sol` at high
  effort. `astra` uses the Codex allowance roughly three times as fast, so it is a choice, not the default:
  `afp config set models.reviewer.model astra`.

`models.builder` and `models.reviewer` each hold a `model` and an `effort`. By default Claude builds
and review runs in a new Codex session at high effort; a new Claude session reviews only when Codex
is unavailable.

## What it does not do

- **It does not create accounts, bots or sign-ins.** You create accounts on the web services, sign
  in to each tool when asked, and create each project's bot in the agent runner.
- **It does not commit, push or merge for you during set-up.** `afp project setup` leaves changes in
  the repository for you to review. Merging and releasing stay human decisions in the process.
- **It does not print or store secrets in this repository.** Tokens live in the system's secret
  store; saved answers live in your user folder.
- **Only the default tools have finished adapters:** Orca, ClickUp, GitHub, Notion, Sentry, Better
  Stack, Postman and Cloudflare. Choosing another tool gives you a starter adapter file to write
  (`adapters/README.md` explains how). The installer can still install and sign in to it.
- **Pacing, the hours gate and the overnight switch need Orca.** They read Orca's accounts and
  change Orca's automations. With another agent runner you get the process and the workflow, and
  set limits yourself.
- **Orca has no installer on Linux or Windows.** The installer gives the download link there.
- **The cleanup command removes nothing until you list repositories for it.** The list is a file of
  your own (`workflow/TERMINAL.md` gives its place and format).
- **It does not move a project's history into the work tracker.** Existing in-flight work keeps its
  status as it is.

## What is in this repository

| Folder | Holds |
| --- | --- |
| `process/` | The delivery process. Start here |
| `adapters/` | How each current tool carries the process out |
| `templates/` | The layout of a client's bindings (the bindings themselves live in the document store) |
| `automations/` | The prompts for each bot's scheduled and event-driven runs |
| `souls/` | The core of a bot's instructions; `scripts/assemble-soul.py` builds the rest from the process |
| `setup/` | The installer (`afp`) |
| `scripts/` | What the bots and the agent runner call: pacer, hours gate, checks |
| `workflow/` | The development workflow (`agentic-flow`) and the BMAD skills |
| `SETUP.md` | What a bot carries out to put a project on the process |
| `DECISIONS-2026-12-16.md` | What was decided, and why |
| `OPEN-ITEMS.md` | What is not yet decided or built |

## Built on the BMAD Method

The development workflow in this repository (`workflow/`) uses the
[BMAD Method](https://github.com/bmad-code-org/BMAD-METHOD) by BMad Code, LLC, under its MIT licence:
its skills for planning, building, review and test design, and bmad-loop. This installer's guided,
checklist style of set-up follows `npx bmad-method install`. This project is independent: it is not
affiliated with, sponsored by or endorsed by BMad Code, LLC. BMad™, BMad Method™ and BMad Core™ are
their trademarks. To use the BMAD Method on its own, choose it as the development tooling at set-up
or run `npx bmad-method install`.

## License

MIT, copyright Morphe Consulting LLC: see [LICENSE](LICENSE). The licence covers the code, not the
Morphe, agentic-flow or Executable names: see [TRADEMARK.md](TRADEMARK.md).
