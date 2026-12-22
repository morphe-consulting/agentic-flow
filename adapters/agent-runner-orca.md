# Adapter: agent runner = Orca

How Orca implements the process today. Orca is a tool; if the runner changes, this file is rewritten
and `process/` is not.

## Target shape, per project

| Automation | Woken by | Covers |
| --- | --- | --- |
| Intake | Webhook from the tracker | Every agent-owned Intake lane |
| Development | Webhook from the tracker | Triage, grooming, staging verification and hand-off, blocked cards, tester replies |
| Delivery | Webhook from the tracker | Stakeholder hand-off, merging accepted changes into the release branch, closing the loop |
| Comment | Webhook from the tracker (exists) | Replies from people; routes "approved", answers and follow-ups |
| Error monitor → triage | Webhook from the error monitor (exists) | Files production errors as triage cards |
| Build runner | Every 2 hours at 15 past, business hours (hours gate) | Starts every buildable card the machine has room for |
| Release clock | Friday 5:00 PM, Monday 8:00 AM and Monday noon Central | Freeze and summary; ship on approval |
| Dependency updates | Weekly (exists) | |
| Pipeline failures | Event from the code host: a failed build, check or deploy run (Orca's GitHub connector can start an automation on a failed CI run) | Finds the cause and fixes it, per "Pipeline failures" in the rules across phases. Not built yet |
| Backstop | Every 2 hours at 45 past, business hours (hours gate) | Missed events, all of them; cards from before the cutover, five per run |
| Daily sweep and digest | Once a day | The digest, reminders, counts of stuck work, the heartbeat, and refreshing the local copy of the bindings |

Each phase automation has a short prompt, the same in every project: read the card, read its lane, do
what the process says for that lane. It runs on the mid-tier model (Sonnet) and hands the writing
lanes (brief and PRD, architecture and stories) to a worker on the strongest model. The comment
handler and error-monitor intake only route, and run on the small model (Haiku). The phase automations
started on Haiku; the first live test showed it slipping on simple coordination steps (an unsigned
comment, a missed assignee, fields left empty), so they were moved up (decision 99).

Three webhook automations per project instead of one per lane keeps the count manageable across
projects and keeps lane logic in one place.

## Moving a project from scheduled automations to these

A project that already runs scheduled automations (hourly triage, grooming and merge passes, a
scheduled "drive work forward" job) is cut over in one sitting (decision 89). The triage, grooming,
merge and discovery passes are **paused before the new soul is applied**, so no old prompt runs under
the new rules or handles a card twice. The daily sweep is the safety net for a missed event. The
paused automations can be switched back on if the new set fails, and are deleted after a clean week.
The scheduled build job is kept as the build runner and rewritten from the process; the comment
webhook, the error-monitor webhook and dependency updates are kept. What a given project runs today is
recorded on that client's team-only pages in the document store, not here.

Schedules: the build runner runs every 2 hours and when a card enters ready to start, and one run
starts at most 2 workers within the project's daily budget. Business hours are enforced by an Orca
precheck, `scripts/precheck-hours.sh`, so a run outside them is skipped before any model starts; the
overnight switch (`scripts/overnight.py`) and an open hotfix card let it through (decision 115). The release clock runs at the freeze, at the ship time and
at noon on the ship day. The daily sweep runs once each morning.

## Pointers, not copies (from 2026-12-18)

A bot holds no copy of the process. Its soul and its automations point at the process repository on
the machine that runs it, and the bot reads from there on every run.

**Where the repository lives.** Anywhere. Nothing in the process assumes a folder. The two scripts
write the path of the clone they are run from into the soul and the pointers, and every file refers to
the others by paths relative to the repository. The one requirement is that the clone stays put: if it
moves, rebuild the soul and the pointers from its new place (`CONVERT.md`).

- **Soul.** `scripts/assemble-soul.py <bot> --project "<Project name>" --bindings-page <link>` writes
  `generated/<bot>.SOUL.md`: a short header plus `souls/core.md`. It tells the bot to read the rules
  across phases, the lane rules and the phase it is working in at the start of every run. A soul is
  rebuilt only when `souls/core.md` changes. Applying one is a manual copy over
  `~/.orca/bots/<bot>/SOUL.md`, keeping a dated backup; the script prints both commands.
- **Automations.** Each stores the few lines printed by `scripts/pointer-prompt.py <name>`: read the
  rules, then read the automation's file in `automations/`, and follow it. `automations/README.md`
  lists the eleven with their triggers and models.
- **Bindings.** In the document store, with a local copy at `state/bindings.md` refreshed on the daily
  sweep. Project values never go into a prompt.

**Releasing a change.** Commit and push it, then `git pull` in the repository on the machine that runs
the bots. Every bot follows it on its next run. Until that pull, the bots keep running the version
that is checked out there, so the pull is the release switch, and `git checkout <earlier commit>`
there is the way back from a bad change. A bot that cannot read the repository stops and raises it;
it never runs from memory.

**Why.** With copies, one rule change meant rebuilding each soul, copying it, and asking each bot to
rewrite eleven prompts; bots also kept their own additions in prompts, so "matches the template"
stopped being checkable (decision 107).

`souls/core.md` was built on 2026-12-17 from the previous shared soul: its sections on knowing where
you are, orchestration, connectors and events, how you work, when to ask, the lines never crossed and
reporting were carried over. Changed: status of record (the tracker is the authority), the standing
automations paragraph (now the target shape above), where bindings live (the document store, not a
file in the project), and a leftover host-capacity sentence that the line after it contradicted. The
old sections on where things live, the workflow stage by stage and the executable workflow were
dropped; five of their rules that existed nowhere else were moved into `process/` (decision 82).

State: the first assembled soul was applied to a live bot on 2026-12-17, with a dated backup of the old one beside it. Which bots run an assembled soul is recorded on each client's team-only pages.

Connections (checked against Orca's documentation, 2026-12-17): the tracker, the document store, the
error monitor and the API reference host are not built-in connectors. Each is added to a bot as an
MCP server, which the bot can be asked to add for itself; the document store is also reachable
through Composio. A bot cannot finish a connection alone: it shows a Connect card and a person
completes the sign-in. The built-in GitHub connector can start an automation on pull requests,
pushes, CI results and merges, which is how the pipeline-failures automation is woken.

## Setting a project up, and converting one

`SETUP.md` at the top of this repository is the whole procedure for a new project: a person tells the
bot to read it and carry it out. `CONVERT.md` moves a project that was set up with copied prompts onto
pointers.

Webhook addresses: Orca shows one only through **Copy URL** on the automation's card; no command
prints it, to the bot or to a script (`orca webhooks show --help`, checked 2026-12-17). A person
copies each address once and sends it to the bot in its Orca chat, one per message, never through a
messaging channel. The bot writes it into every rule that needs it and reads the rules back. A new
webhook starts paused and goes live when its automation is switched on.

## To carry into every bot's instructions at the next regeneration

- The API reference rule in `process/cross-cutting.md`: an API change updates the generated description
  in the same pull request, and the bot publishes the reference when a release ships. Each bot needs to
  know its client's reference workspace and that the publishing key is on this machine.
- The client page layout in `adapters/other-tools.md`, including the Sites table and that milestones
  are release entries.

## Setting up a bot (checked against Orca's documentation, 2026-12-17)

- Install: `brew install --cask stablyai/orca/orca` (always the full name). Update: `brew upgrade --cask stablyai/orca/orca`.
- Sign in to Orca before adding connectors or webhooks.
- Accounts: Settings → Accounts, or `orca account list|add|select|rm`. "Switch accounts automatically" moves work to the next saved account at a limit. Accounts are per person and never shared.
- Create: Bots → + → New bot → Start from scratch → name → "Who it is and what it does" → check where it runs → Create.
- Files: `~/.orca/bots/<bot>/`. The owner writes `SOUL.md`; the bot writes `MEMORY.md`; Orca writes and overwrites `AGENTS.md`, `CLAUDE.md` and `bot.json`.
- Connectors: the bot's Connectors tab → Add a connector. Each is per bot. An MCP server not in the list is added under Custom → Add by URL.
- Automations: ask the bot in chat, or `orca automations create|edit|list|run`. Schedules: hourly, daily, weekdays, weekly, cron.
- Webhooks: ask the bot in chat, then Copy URL on the automation's card. Rotate key… replaces a leaked address.
- Permissions: a bot inherits the chat setting (full access by default). "Ask for approval" in the bot's settings applies to conversations started afterward.
- The readable version for a new developer is the Getting started page under How we work.

## Runtime notes

- The bots run on the Mac Mini. On 2026-12-16 a second runtime, started through the "Mini" SSH host
  entry, took the server's profile and stopped the launchd-managed server. See
  the owner's runtime plan (kept outside this repository since 2026-12-21) before removing or using
  that SSH host entry; earlier notes in
  this repo say the SSH-started runtime was the intended one and a server cutover was rolled back.
- Accounts are stored per runtime profile. The server's profile is `~/.orca`; the desktop app's is
  `~/Library/Application Support/orca`. Point the CLI at the server with `ORCA_USER_DATA_PATH`.
- "Full access" for new agents does not change chats and workers that already exist.

## How a bot asks Henderson (tested 2026-12-18)

In a chat, the ask-user-question prompt reaches him and waits. In an unattended automation run there
is nobody to answer, so the bot creates an Orca item set to **Needs you**, holding the question and
quick-reply options. It appears in the Needs you list on desktop and phone, and he answers with a tap.
Tested from a one-time automation: the item arrived within the minute. "Needs you" is his queue;
nothing that is his sits under Waiting. A lock-screen banner depends on the phone's own notification
settings and is not something the bot controls.
