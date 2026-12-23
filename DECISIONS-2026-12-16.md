# Decisions, 2026-12-16

Made by Henderson in one working session, phase by phase. `process/` is the result; this is the record
of what was chosen and what was set as a default without a specific choice.

## Structure
1. The process is written without tool names. Tools are adapters; clients are bindings.
2. This repository is the master. The document store holds the readable version.
3. The work tracker is the authority on status. Local files hold evidence, never status.
   (This reverses the executable-workflow policy line that made local sprint artifacts the authority.)
4. The agent keeps acting in the tracker as Henderson; no separate bot user.
5. One webhook automation per phase per project, not one per lane.
6. Applies to every delivery bot. A bot whose job is not delivery (a marketing bot, for example) is excluded.

## Delegated to the agent
7. Grooming approval. Nothing in backlog waits on Henderson; the agent also splits stories.
8. Merge to pre-production after a clean independent review.
9. Routine triage, including writing the fix story.
10. Applying the hotfix tag when the product or a major part of it is down.

## People gates
11. Hand-off is assign, comment, remind at 2 business days, flag at 5.
12. Decisions are recorded with a two-choice field at all three points; approve moves the card natively.
13. Staging QA is by risk: a person tests only what a user can see or touch.
14. Each client's staging testers are named in its bindings.

## Intake
15. The flow, including a new "pending sign off" lane after UX and before architecture.
16. One sign-off covers the brief, PRD and UX together; changes loop back three rounds, then Henderson.
17. Viability is raised to Henderson only on a concern.
18. Bugs filed through the form go to Development triage. Questions are answered and confirmed;
    silence for 5 business days closes an answered question.
19. The pull from prioritized is event-driven, one at a time. No other work-in-progress limits in Intake.
20. The form: five required questions, one for bugs only, three optional. No name or email;
    requesters are signed-in tracker users.
21. Prototypes: agent first, Henderson when a design canvas is needed.
22. Prototype hosting: the client's domain if available, otherwise a hard-to-guess name on a Morphe
    domain; always behind an email sign-in with a one-time code.
23. Henderson's OK is needed above a size threshold (default 13 points).

## Risk
24. A taxonomy of nine sensitive areas, extendable per client.
25. Three risk levels from five questions. Only High stops, for Henderson and the requester.
26. Sensitive work is flagged at Intake (viability, sign-off, architecture), and at triage for work
    that skips Intake.

## Development
27. Triage is thorough and finishes the job; an agreed bug skips backlog.
28. Backlog is sorted by priority. Point scale 1, 3, 5, 8, 13, 20. Adjacent sizes agree; take the higher.
29. Pull order: hotfix, returned from Delivery, returned from QA, priority, oldest.
30. In progress and in code review both stay. Rework returns to in progress, tagged R1 to R3 with a
    count field. After R3, re-groom.
31. Acceptance criteria are required to enter in staging.
32. Deferred is removed. Blocked stays and is made loud. Superseded cards are closed with that reason.
33. Features are parent cards; stories are children; the parent follows its stories and ships as a unit.
34. Dependencies gate movement: a dependent story cannot pass what it depends on.
35. A one-time legacy sweep before go-live, with the agent closing what is not needed.

## Delivery
36. One yes per release; the agent ships.
37. Freeze Friday end of day; ship Monday 8:00 AM Central.
38. Cards with no human requester skip stakeholder review.
39. Over-the-air mobile updates ride the weekly yes. Store builds stay a separate yes.
40. Mobile reviewers use feature flags (the simple kind) and test accounts.
41. The release check is a per-client choice.

## Capacity
42. Notify on pause, reserve capacity for hotfixes, fall back to the other provider for builds, and
    rank paying clients ahead of internal projects.

## Documentation (2026-12-17)
43. "How we work" sits at the top level of the document store; each client page has Start here,
    Requests, Releases, Product, Decisions, Guides, Process deviations, and Internal.
44. Requests and Releases are databases. A request's entry is its review page.
45. Standards live once, centrally, with per-client overrides. This replaces the 2026-12-13 decision
    to keep one copy of the release standard per client.
46. Guests see the shared core; Internal is restricted to the team.
47. The structure was applied to all clients at once.

## Defaults set without a specific choice (change freely)
- A rejected story returns alone; its feature waits.
- Mobile is delivered in two passes.
- Every release ends with a comment to whoever asked or reported.
- A failed release rolls back automatically.
- No approval by 8:00 holds the release; approved by noon it ships that day; otherwise next Monday.
- A daily digest; failed automation runs are marked; a heartbeat to uptime monitoring.
- A one-page guide for requesters and testers.
- QA returns and stakeholder returns count as rework rounds.
- Ties with no client lead named go to Henderson.
- The parent of two stories that must ship together is created by the agent at grooming.

## Proposed from the Agentic Flow codebase, not yet decided
- Named tracks by size (quick, standard, enterprise) chosen at viability.
- Typed clarification questions deciding who is asked.
- An automatic retrospective per release.
- Review findings as individual rework items.
- Escalating to a stronger model on the second and third rework round.

## Documentation, follow-ups (2026-12-17)
48. The per-client page is named "Process deviations", not "How this client differs": clients can read it
    and have not seen the internal process. Its text does not mention the internal process pages or the
    bindings file.
49. Milestones are entries in the client's Releases database. No separate milestone table.
50. On a client page only the Internal section is hidden from the client.
51. Every client page is fully reorganised to the layout; hand-written content moves into its section.
52. Repository links live in Internal, not on the client-facing page.
53. "Questions for the client" is a named item on the client page, after Guides.
54. Process deviations lives inside Internal (replaces the client-readable placement in 48). It lists only
    real differences from the standard, not defaults, settings or undecided items.
55. A client's bindings may fix a risk level for a kind of change (first use confirmed 2026-12-17).
56. Each client page has a Sites table under Start here: one row per site, Staging and Production columns.
57. Staging hostnames follow staging-<site>.<domain>.
58. API base addresses are rows in the client's Sites table.
59. A new role, API reference host, played by Postman. The reference is fed from a description generated
    from the code, never hand-written. Published docs are readable by link; Henderson holds the only
    editing seat and the agents publish through the API.
60. An API change updates the description in the same pull request, and the agent publishes the
    reference when a release ships. This goes into every bot's instructions.
61. A Requests entry has three things only: the request, the documents to review, and "Sign off here"
    (the tracker card link), plus the release it shipped in. Sign-off happens in the tracker, never in
    the document store. The other eleven properties were removed from all seven databases.
62. Open questions are a plain table on the client page under Start here, not a page or a database.
    Direction-level questions only; work-level questions go on the tracker card. Answered ones move to
    Decisions. Replaces the "Questions for the client" page (53).
63. A client whose product runs on its own systems has no Sites table.
64. Product pages in the document store must match the repository's planning documents; the daily sweep
    checks for empty or out-of-date pages and fills them.
65. (Client-specific; recorded in the document store.)
66. The repository is the master for product documents; the document store is filled from it. Projects
    that predate the document store have empty pages there for that reason.
67. One product with more than one experience gets one documentation set, not a page per experience.
68. A client with more than one experience still gets one page; the differences go in Process deviations.
    A client with separate engagements gets a project page for each.
69. Internal is set to private at the moment a client page is first shared with a guest.
70. A draft not yet sent to the client stays in Internal until it is sent.
71. Two experiences of one product share one Intake, Development and Delivery set, split by a field on
    the request form. Work outside delivery (marketing campaigns, for example) stays separate.
72. The Sites table may carry a Development column where a site has a development environment.
73. The process and the "How we work" pages never name a client. Client-specific decisions, deviations
    and open items live with the client (in `clients/` here; in the client's Internal section in the
    document store).
74. A "Getting started" page under How we work takes a new team member from invitation to working. It is
    the one page there, with Tools we use today, that names tools.
75. Release history: named releases and anything with a released card get their own entry; a weekly
    synopsis from commits to main covers 2026, and a monthly one covers earlier years where the history
    is the project's own (not an inherited template's).
76. (Client-specific; recorded in the document store.)
77. (Client-specific; recorded in the document store.)
78. Status authority reconciled (2026-12-17): the tracker wins. The development tooling policy said the
    local sprint-status file was the authority; its policy and README now say the tracker is, and the local
    file is a generated mirror. Still to change: the adoption block the tooling writes into each project
    (and the copies already in projects), and any repo guard that requires a status-file edit per pull request.
79. Reviewed 2026-12-17 what was pulled in from the development tooling: test tiers stay in the
    Development phase as written; a merge leaves a record; every story is built in its own working copy
    in an allowed location and cleaned up after merge or abandonment; the 8-file limit is dropped in
    favour of scope and size; the rule after R3 stays as declared and is pinned for discussion.
80. This repository becomes the master for the development process and its tooling. The separate
    tooling repositories are to be deprecated and what is kept merged in here.
81. Request forms (2026-12-17): a date question is a date field; one question asks for one thing; follow-ups
    go in the single closing "Anything else we should know?" box. Applies to every client's form.
82. Rules carried over from the previous shared soul into the process (2026-12-17), each approved singly:
    a change's branch takes updates only from main; additive-only database and API changes within a
    release; every agreed requirement has a story or an explicit deferral; read back what you wrote; a
    change to instructions starts nothing. Not carried: the monetization rule (we build the
    implementation, not the client's model) and "unattended loops only when authorized" (the process is
    unattended by design; the human gates and the list of decisions that are always Henderson's carry it).
83. Pipeline failures (2026-12-17): the agent watches every build, check and deploy run in the project's
    repositories and fixes failures whoever caused them, event-driven from the code host with the daily
    sweep as backstop. Production deploys stay Henderson's unless production is down.
84. Model roles (2026-12-17): Claude does the writing and the building; Codex does the code review; the
    two blind grooming passes are split, one on Claude and one on Codex.
85. Bindings live in the document store (2026-12-17), on a team-only Bindings page under each client's
    Internal page, not in this repository. The bot keeps a local copy and refreshes it on the daily
    sweep, so it can work when the store is down. Client information is not kept in the process repository.
86. Project setup (2026-12-17) is a process page the agent carries out: connections first, then bindings,
    client page, tracker, repositories, release and monitoring, the agent's own instructions and
    automations (created paused), a test pass, and a report. The agent builds what is missing without
    being asked; sign-ins, webhook addresses, outside invitations and switching automations on stay with
    a person.

87. Automations (2026-12-17): each project runs ten, built by the agent from the templates in
    `automations/`: three phase automations, build runner, release clock, daily sweep, pipeline
    failures, comment handler, error-monitor intake and dependency updates. The older scheduled
    triage, grooming, release-prep and discovery automations are retired at cutover.
88. A decision written as a comment is not the decision (2026-12-17). When a requester, tester or
    stakeholder writes "approved" or "this fails" without setting the field, the agent replies once
    asking them to set it. The field is what moves the card.
89. Cutover and schedules (2026-12-17): the retiring automations are paused before the new soul is
    applied, not run alongside it; the daily sweep is the safety net. The build runner runs hourly and
    on ready to start, and one run starts every ready card the machine has room for. The release clock
    also runs at noon on the ship day.
90. Grooming when a provider is out of usage (2026-12-17): both passes run on the other provider, in
    separate fresh sessions, and the card records it. Grooming does not wait for a reset; code review
    still does.
91. Dependency pull requests (2026-12-17) follow the normal path, majors included: independent review,
    then the agent merges to pre-production on a clean approve with green checks. This replaces the
    2026-12-13 wording "draft pull requests only: Henderson merges". The dependency run itself never
    merges; production still waits for the weekly release approval.
92. Work in progress has no per-project cap (2026-12-17): the earlier limit of three workers on one
    project is dropped. The machine's room and provider usage are the limits.
93. Webhook addresses (2026-12-17): the agent wires its own. It writes each address directly into the
    tool that will call it, through its own connection, and nowhere else. This replaces the part of
    decision 86 that kept webhook addresses with a person. The aim: someone given a project connects
    the tools, and the agent does the rest of the setup. A person pastes an address only where the
    agent has no connection that can set it.
94. Webhook addresses, amended (2026-12-17): the agent runner shows an address only to its owner and
    has no command that prints one, so setup cannot be fully scripted. A person copies each address
    once and gives it to the agent in the runner's own chat; the agent wires every rule from there.
    Open: ask the runner's maker for a setup-time way for an agent to read its own address.
95. Sign every comment (2026-12-17): every comment the agent posts ends with the project's signature
    from the bindings. It is how the agent's comments are told apart from a person's, so the comment
    handler can ignore them. Found in the first live test, where one comment went out unsigned.
96. Hand-back and one owner of lane work (2026-12-17, from the first live test): the comment handler
    passes messages and never does a lane's work. When a person's answer arrives it confirms it and
    removes them as assignee; the tracker wakes the phase's agent on "assignee removed", and that agent
    carries on. One more tracker rule per list. Replaces "continue the lane's work" in the comment
    handler, which left a card stranded and had two automations acting on one card.
97. Look again before writing (2026-12-17, from the first live test): a phase run re-reads the card's
    lane immediately before changing anything and stops if the card has moved; before finishing it
    re-reads once more and carries on through any further agent-owned lane until the card is waiting
    on a person or at rest. Found when a run assigned the requester for sign-off after they had
    already approved, and the next lane's event was folded into that run and lost.
98. The daily sweep leaves pre-cutover cards alone (2026-12-17). Its missed-events step handles only
    cards that entered their lane on or after the project's cutover date, recorded in the bindings.
    Older cards belong to the one-time legacy sweep (decision 33) and are only counted in the digest.
    Without this, the first daily sweep on an existing project would start work on every old card.
99. Models for the automations (2026-12-17): the three phase automations run on the mid-tier model; the
    comment handler and error-monitor intake stay on the small model; writing lanes go to a worker on
    the strongest model. The small model slipped on simple coordination steps in the first live test.
    Revisit as a cost measure once the prompts have settled, with a test, not by assumption.
100. A hotfix card reports as it goes (2026-12-17): a comment at every step, mentioning the reporter,
    Henderson and the testers, with what happens next and when the next update comes, and at least one
    comment every 30 minutes until the fix is verified in production. A stuck hotfix says so.
101. A waiting card does not hold the brief lane (2026-12-17): a card assigned to a person is waiting,
    not being worked. The agent pulls the next request while it waits and finishes the waiting card
    first when the answer comes. Found when one request waiting eight days on a decision stopped all
    new Intake work.
102. A kickoff prompt starts a project's setup (2026-12-17): `templates/project-setup-kickoff.prompt.txt`.
    Five stages: find out and ask once; build everything switched off; wire the webhook addresses;
    switch on at one word from Henderson; prove it with a throwaway request and report a yes/no table.
    The agent switches its own automations and rules on, but only on that word.
103. Backstop (2026-12-17): an hourly automation per project finds cards that are the agent's turn and
    that nothing is working on. Missed events are all handled; cards from before the cutover are taken
    five per run. This replaces "the daily sweep leaves pre-cutover cards alone" (98) as the way old
    cards get worked. Each project now runs eleven automations.
104. Independent work runs side by side (2026-12-17): the agent hands independent pieces to separate
    workers at once, up to its launch limit. Sequence is kept only for the brief lane, merges and the
    deploy order.
105. Anything that needs Henderson is asked, not parked (2026-12-18): the agent raises it at once as a
    question he can answer with a tap, recommendation first, one per decision, after checking it cannot
    do the thing itself. Nothing is marked as waiting on him without that question. Unanswered ones
    repeat in the daily digest. Found when a bot listed seven parked items, two waiting on him, that
    it had never raised.
106. Access is not authority (2026-12-18): before asking Henderson, the agent checks whether the process
    lets it act, not whether its access does. High risk, anything reserved for him, and anything
    deliberately held for his review is asked, never done. Found when a bot merged a held deploy-trust
    change to pre-production because it could.
107. Pointers, not copies (2026-12-18): a bot's soul and its automations no longer hold copies of the
    process. The soul carries only how the agent works; the rules across phases, the lane rules and
    the phase files are read from the repository at the start of every run. Each automation stores a
    few-line pointer to its file in `automations/`. A change is released by `git pull` on the machine
    that runs the bots. Project values live in the bindings, never in a prompt; a credential is never
    stored in a prompt.
108. `SETUP.md` is the whole setup procedure (2026-12-18): a person tells a project's bot to read it and
    carry it out. It replaces the kickoff prompt. `CONVERT.md` moves an existing project onto pointers.
109. The repository can live anywhere (2026-12-18): no file assumes a folder. The scripts write the path
    of the clone they are run from, and files refer to each other by paths relative to the repository.
110. Owner and operator (2026-12-18): the process no longer names one person. The owner keeps the
    reserved decisions; the operator runs the agent and answers day-to-day questions; the bindings
    name who holds each, and one person may hold both. A reserved question goes to the owner and only
    the owner's answer counts: where the owner is not the operator, it travels through the owner
    channel in the bindings and is never offered to the operator to tap.
111. Time zone (2026-12-18): each project names its time zone in the bindings; every time, schedule and
    reminder in that project is read in it, wherever the agent's machine is. US Central where unset.
112. Reading back never prints a credential (2026-12-18): a read-back of a rule, automation or monitor reports a webhook address, key or token only as placeholder or set, with its host. A tool that prints one anyway is reported at once and the operator rotates it. Two bots leaked an address during setup by reading their own rules back.
113. Setup asks in tap questions (2026-12-18): stage 1 of SETUP.md raises each question that changes what is built as its own Needs you question, all at the start, recommendation first, instead of one long message. The list now covers release day and ship time, dependency-update merges, which account when a connection reaches more than one, whether submitters are workspace members, lanes the process lacks, and a pre-production deploy that already fails.
114. Move rules between lists (2026-12-18): the three cross-list move rules are built from the project template for new lists, or by the operator in the tracker app (the connector cannot set their status map). Setup asks for them alongside the webhook addresses and proves them with a card. Until one exists, the phase agent makes that move itself and says so, and the daily sweep lists the missing rule. Found when Executable had none.
115. Business hours and run limits (2026-12-19): the bots used about 40% of a weekly allowance in 12 hours, mostly overnight. Gated automations (phases, build runner, backstop, dependency updates, daily sweep) now run only on weekdays 8:00 to 18:00 in the project's time zone, enforced by an Orca precheck (`scripts/precheck-hours.sh`) so a skipped run costs nothing. The overnight switch (`scripts/overnight.py on|off|status`, a file on the runner machine) lets them run outside those hours, for all projects or named ones, until a set time (default 8:00 the next weekday). An open card tagged hotfix always passes the gate; comment replies, error-monitor intake, pipeline failures and the release clock are not gated. The build runner and backstop move to every 2 hours. A run starts at most 2 new workers and a project at most its daily worker budget (bindings, default 6), counted in `~/.orca/budget/`; hotfixes are outside both. This replaces decision 92 (no per-project cap) and the hourly schedules in decision 89.
116. The pacer (2026-12-19): `scripts/pace.py` reads each account's weekly usage and reset time from `orca account list --json` (no credentials) every 30 minutes at most and sets a pace: pause, slow, normal or fast, which gives the workers per run (0, 1, 2, 4) and a factor on the daily worker budget (0, 0.5, 1, 2). Claude is a pool: Orca switches only at 100%, so each account may be run out and the 15% reserve is held on the account that resets last; headroom is lost at each reset, so the affordable rate is the sum of each account's headroom over its working hours left. Codex is one account: while it is used up the pace drops a level, since Claude covers grooming. A failed or stale reading is unknown, never 0%, and caps the pace at slow. Fast only in business hours; overnight still needs the owner's switch. The cost of a worker-hour is learned from the readings in `~/.orca/pace-history.jsonl`. Review still waits for Codex (decision 84 is unchanged).
117. Hotfix exception narrowed (2026-12-20): two hotfix cards waiting in staging for QA kept one project's gate open all weekend (about 200 runs outside hours). A hotfix card now opens the gate only while an agent can move it: triage, backlog, ready to start, in progress or in code review.
118. Pacer measures workers started (2026-12-20): counting running processes made a worker look ten times cheaper than it is, so the pace read normal with 0.6 points per working hour left. The cost is now weekly points per worker started (budget ledgers), run overhead included, assumed 1.0 until 5 starts are observed; the pace comes from affordable starts per project per hour (projects from `active_projects` in ~/.orca/limits.json, default 7), and the daily budget factor follows the same arithmetic (0.25 to 2). A signed-in account with no usage reading is listed and caps the pace at slow.
119. Fast tests before a worker stops (2026-12-20): a Claude Code Stop hook (`scripts/stop-hook-tests.sh`, installed in every Claude config on the runner machine by `scripts/install-stop-hook.py`) runs the first line of the client repository's `.agentic/fast-test` when a worker that changed files on a working branch tries to finish, and sends it back if the tests fail, at most 3 times per session so a broken suite cannot burn usage. Without the file it does nothing, so coordinator sessions and chats are unaffected. `scripts/check-config.py` now also fails any automation, bot or Claude config still set to a retired model (Sonnet 4.6 left the model list) and reports whether the hook is installed.
120. A machine is set up by an installer (2026-12-20): clone the repository and run `./install.sh` (macOS, Linux, WSL) or `install.ps1` (Windows). Like the BMAD installer, it is a guided set-up with the team's tools as defaults, safe to re-run, with a headless form (`--yes`, `--set KEY=VALUE`, `--answers FILE`) and `status`, `update`, `project`, `config` and `uninstall` commands through `afp`. A different tool for a role is allowed and gets a starter adapter to write. Each machine's answers are saved outside the repository (only what differs from the defaults); secrets go to the system's secret store. The scripts read those answers instead of the owner's values written into them: the time zone, business hours and limits, the agent runner's folder and command (`orca`, or `orca-ide` on Linux), the tracker workspace, each project's space and the token's name. The hours gate, the change precheck and the Stop hook are now Python, with the old `.sh` paths kept as wrappers so existing automations and hooks keep working.
121. The installer installs the tools and ships through npm (2026-12-20): `afp install` installs every missing command-line tool itself, in dependency order and with the system's own package manager (Homebrew, apt/dnf/pacman/zypper, winget, the Claude Code installer, npm for Codex), after one confirmation or none with `--yes`, then offers the GitHub and Codex sign-ins. Orca on Linux and Windows stays a download. `npx @morphe-consulting/agentic-flow` (public, under the morphe-consulting npm account) is a small launcher that clones the repository (a release tag, or `main`) and runs `afp`; it never switches an existing clone, because bots read it live. Releasing is in `PUBLISHING.md`.
122. The installer knows every tool's alternatives and sets projects up (2026-12-20): `setup/catalog.py` lists, per role, the team's tool and its alternatives, each with its command-line tool, install commands per system, sign-in and links. The installer asks BMAD-style: a list of roles to keep or change, then checklists (all ticked) for the installs and the sign-ins, then the API tokens; whatever it cannot do is listed with its link. executable-workflow is set up machine-wide (its `globals`, default yes), which brings the BMAD skills. `afp project setup <repo>` runs executable-workflow's `init` (adds only what is missing), checks the repository's BMAD version against the workflow's baseline and the latest release, proposes the `.agentic/fast-test` command and records the project. The workflow's BMAD baseline is 6.11.0 while the latest release is 7.2.1; updating it is work in executable-workflow.
123. Worker limits follow the usage left, or fixed numbers (2026-12-20): the installer asks whether workers per day and per run are dynamic (default) or static. Static uses the two numbers it then asks for (`limits.daily_workers`, `limits.workers_per_run`); the pacer can still pause them. Dynamic: the pacer sets both: per run from its level (0, 1, 2 or 4) and per day as `daily_workers`, what the account pool can afford per working hour times a day's working hours, shared across the active projects (a quarter less while Codex is used up; 3 while no reading is available). A project's "Daily worker budget" binding, or `limits.max_daily_workers` in the settings, is only a ceiling.
124. The installer asks for the model and effort of each job, and every choice is picked from a list (2026-12-20): after the tools, it asks which model builds and at what effort, and which model reviews and at what effort, from the provider's own list (`MODEL_CHOICES` in `scripts/afp_lib.py`; defaults Claude opus, high, to build and Codex gpt-6-astra, high, to review). They are saved under `models` in the settings. `afp project setup` writes the builder's into the repository's `.bmad-loop/policy.toml` (`adapter.dev`), and executable-workflow's review reads the reviewer's from the settings file (its environment variables still win). Tools, models and efforts are chosen by number from fixed lists; nothing is typed by name. The agent runner now lists GitHub Actions with Claude Code and cron running Claude Code headless as alternatives to Orca; neither has an adapter yet.
125. The installer walks through each bot's connectors and never shows a token (2026-12-20): after the projects, it lists for each project's bot the connector every chosen tool needs (`CONNECTORS` in `setup/catalog.py`: GitHub built in; ClickUp, Notion, Sentry, Better Stack, Postman and Cloudflare by their vendors' hosted MCP addresses, added in Orca under Custom > Add by URL and signed in by a person), asks after each one and records what was added; `afp connectors [project]` repeats it and `afp status` lists what is still missing. Sentry is signed in by a token typed hidden and written to `~/.sentryclirc` (0600), because `sentry-cli login` echoes the token. A sign-in already provided by an environment token (GH_TOKEN, CLOUDFLARE_API_TOKEN) counts as signed in, so `wrangler login` is no longer offered when it would refuse.
126. The pacer limits by spending, not by a count of workers (2026-12-21): the 3-a-day limit came from a guessed cost of 1 point per worker that was never checked, because the history line the pacer learns from failed silently since decision 118 (it called a removed function), and it held every project idle by mid-morning while the second Claude account sat at 0% and Codex at 26%. Now every reading is kept per account, and each run compares what the accounts actually spent over the last 3 hours with what they can afford before each resets: under half, fast (4 per run); under 85%, normal (2); under 100%, slow (1); at or over, hold (no new workers, bookkeeping only). Stale readings still cap at slow and nights at normal; nothing affordable is pause. There is no daily worker count in dynamic mode; `limits.max_daily_workers` and the bindings line are ceilings. Codex is paced the same way on its own usage, so grooming and review run on Codex's spare capacity. Until 90 minutes of readings exist after an update, the pace is normal. A failed history write is now reported, never silent.
127. Public release (2026-12-21): the repository is MIT with the trademark notice in `TRADEMARK.md` (so the licence is detected as MIT), the README credits the BMAD Method and states this project is not affiliated with BMad Code, LLC, and nothing owner-specific is built in: the tracker workspace has no default (the installer asks), and the projects the config check treats differently are settings (`check.gate_without_space`, `check.not_on_process`).
128. One repository and one name (2026-12-21): executable-workflow is rolled into this repository under `workflow/`, BMAD moves to version 7 installed by its own installer, and the tooling is named agentic-flow throughout, with the old names forwarding for one release (`docs/ROLLUP-PLAN.md`). Stage 1 is a copy that nothing uses yet; the pilot for BMAD 7 is ExecutableOS; the repository goes public, with a fresh history, only at the last stage.
129. The cleanup tool's list is the owner's own file (owner, 2026-12-21): the repositories and worktree folders that merged-worktree cleanup may touch were written into its code, so widening them took a reviewed code change. They name clients, so in the public code the list is empty and is read from `~/.local/state/executable-workflow/worktree-cleanup-allowlist.json`, a file that must be owned by the user and not writable by anyone else. A host configuration can still only select from the list and narrow it. The owner accepted that widening the list no longer needs a code review: it is a change made by hand to that file, never by a task.
130. Roll-up order changed (owner, 2026-12-21): the one name and the switch of the runner machine come next, then the public release on BMAD 6.11, and BMAD 7 afterwards. BMAD 7's pilot project, ExecutableOS, first moves its record of story status to ClickUp (owner ruling the same day), because its status generator runs a script inside the BMAD 6 sprint-planning skill, which BMAD 7 does not have. `afp workflow <sub>` now runs the workflow in `workflow/`; nothing calls it yet.
131. The workflow's settings under agentic-flow names (2026-12-21): `workflow/names.cjs` lists each environment setting's new name beside the one the code reads, and copies a new name to the old one, when the old one is unset, as a command starts (the Python tool and the shell launcher do the same). An old name already set wins. A repository's settings file is `.agentic-flow.json` when newly written; an existing `.executable-workflow.json` is kept and either is accepted. The state and install folders keep their old paths until the switch on the runner machine.
132. The cloud plugin lives here, as agentic-flow (owner, 2026-12-21: "Go straight to agentic-flow"). The plugin that cloud sessions load was synced from a repository that has since been deleted, and 26 of its files (the cloud start-up and hooks, the question guard, the Codex sign-in guard, the BMM subagents and the manifests) were in no other repository. They were recovered from an installed copy into `workflow/`, renamed, and stripped of the owner's name; the one remaining owner-specific item is `workflow/cloud/legacy-homes`. The sign-in guard now stops a review that is run, not a command that only reads the runner's file.
133. One repository to install (2026-12-21): the installer no longer clones executable-workflow; the workflow is `workflow/` in this clone. A machine set up earlier, whose install link points at the separate checkout, keeps using that checkout until `afp workflow switch`, so that running the installer or `afp workflow` there cannot re-point its hooks by accident. The Claude Agent SDK is declared in `workflow/package.json` and installed there on request.
134. The runner machine's uncommitted policy edits are brought in before the switch (2026-12-21): its separate checkout carried six edited files that were in no repository. They record two owner rules of 2026-12-17: the work tracker is the authority on story status, with a native BMAD project's sprint-status file a generated mirror of it and local artifacts holding the plan and the evidence; and the two grooming passes run one on Claude and one on Codex. They are applied to `workflow/` unchanged (policy, the instruction block `manage.py` writes into projects, README and terminal notes), so the switch does not drop them. The checkout was otherwise 19 commits behind `main` with nothing of its own.
135. The switch is one command with an undo (2026-12-21): `afp workflow switch` moves a machine from the earlier executable-workflow checkout to `workflow/`. It reads the cleanup list out of the earlier checkout's code and writes it to the owner's file, so no client name is in this repository; it reports files edited in the earlier checkout and never committed, running sessions and working hours before asking; it changes nothing without a yes; and `--undo` restores the earlier checkout from a record it keeps in the state folder. The folder and command names stay as they are.
136. The tool's id and its adapter take the new name (owner, 2026-12-21: renames before publishing): the development tooling's id in the settings is `agentic-flow` and its adapter is `adapters/dev-tooling-agentic-flow.md`. A machine that saved `executable-workflow` is read as the new id, and the old adapter path holds a two-line pointer, because bots' assembled instructions may still name it. Not renamed here: the `executable-workflow` command, the two folders under `~/.local`, and the adoption block in each project's instruction files, which are written into every client repository and need their own decision.
137. Models follow the newest version without being named (owner, 2026-12-21): the settings hold Claude's aliases, which Claude Code resolves, and for Codex, which has no such names, a tier (`astra`, `sol`, `luna`). `workflow/codex-models.cjs` turns a tier into the newest version of it in Codex's own model list: the terminal resolves against the list it already reads at the start of each Codex session and saves it; the review, the Codex configuration and a project's loop policy resolve against that saved list, which `afp update` and `afp workflow models --refresh` also renew. With no saved list a tier means the version named in the code. A full model name pins a version. A project's `.bmad-loop/policy.toml` still holds a concrete Codex name, written when the project is set up, because bmad-loop passes it straight to Codex.
138. The command and the folders take the new name, and the earlier names keep working (owner, 2026-12-21: "add new names, keep old working"): the command is `agentic-flow` and the install link `~/.local/share/agentic-flow`; `executable-workflow` is the same command and the same link under the earlier name, kept because repositories set up before the rename call them from their instruction blocks, hooks and skill links. Global hooks and skill links are rewritten to go through the new link. The state folder is `~/.local/state/agentic-flow` on a machine that has none yet; a machine that already has `~/.local/state/executable-workflow` keeps it, because it holds running tasks, locks and receipts that record their own paths, and the cleanup tool refuses linked state, so a link cannot bridge the two names. Moving a live state folder is not done here. Client repositories get the new command name in their blocks the next time they are set up.
139. The repository is `morphe-consulting/agentic-flow` (owner, 2026-12-21), the same name as the npm package. The launcher clones the new address into `~/code/agentic-flow`, and uses a clone already at `~/code/agentic-flow-process` as it is, so a machine set up earlier keeps its folder: bots' assembled instructions and the install link hold that path.
140. One README for the repository and the npm page, and the scripts a person runs are `afp` commands (owner, 2026-12-21): the README says what the package is, what each command does and what it does not do. `afp pace`, `afp overnight` and `afp hours` run the pacer, the overnight switch and the hours gate, which were scripts with no command.
141. Ready to go public (2026-12-21): the file that listed the owner's home folder for cloud sessions is gone; a cloud session reads those folders from the instruction files of the repositories it holds, accepting only `/Users/<name>` and `/home/<name>`, or from `AGENTIC_FLOW_LEGACY_HOMES`. Setting a project up no longer fails when its customization had the review layer as its only layer and it was disabled (an emptied list was written as `review_layers = []`, which the appended tables could not extend). Two client names in a workflow note are removed. `PUBLISHING.md` lists the owner's steps for the public release, with the fresh history made in a new repository so no branch is rewritten.
142. Two notes about the owner's own runner machine leave the repository before it is public (owner, 2026-12-21): the Orca runtime plan and the draft Orca support report. They remain in the private archive's history.
143. Public history starts here (owner, 2026-12-21): this repository begins from one commit, version 2.0.0. The earlier history, which named clients in three commits, stays in a private archive (`agentic-flow-private`). Decision numbers and dates above refer to work done there.
144. BMAD's skills belong to the project, not the machine (owner, 2026-12-21): the policy, the workflow's skill and the block written into `AGENTS.md` and `CLAUDE.md` now say to use the BMAD skills installed in the project and to treat that set as complete; the workflow's copy is used only where a project has no BMAD skills at all. A project is expected to commit its skills, so worktrees and clones carry them with no hook. This changes the words only: the machine-wide links stay until their own story removes them, and until then they can still take precedence on that machine. The `agent` terminal still loads its skills from the workflow's folder.
145. A project's skills can be checked, and `init` leaves a project's own set alone (owner, 2026-12-21): `agentic-flow skills check <project>` is read-only and passes only when the project has BMAD skills of its own, each skill is real files in one of `.claude/skills` and `.agents/skills` and real files or a relative link in the other, and all of it with at least one `_bmad` file is in the current commit exactly as on disk (raw bytes, executable bits and link texts, compared without git's index, so nothing git is told to overlook can hide a difference). It exits 1 with named reasons otherwise and 3 when the folder cannot be judged. `init` adds no workflow skill to a project that has a real `bmad-*` skill, and links no skills where a skill folder is a symlink or blocked; its other writes are unchanged. Turning linked skills into real files is the next story.
146. A project's own skills are paired by an explicit command, links only (owner, 2026-12-22): `agentic-flow skills own <project>` works in a project that has BMAD skills of its own. It gives every real skill a relative link in the other client's folder (replacing a link into the workflow or an absolute link into the project), removes every other link into the workflow, and records each change; it touches no real file and nothing outside the two skill folders, and it does not commit. Links to workflow BMAD skills the project lacks are removed only with `--drop-workflow-links`; without it nothing is changed. `--dry-run` writes nothing. Copying the workflow's skills into a project that has none is a separate story (0d2b); until then the command leaves such a project unchanged and exits 1.
147. `skills own` copies the workflow's BMAD skills into a project that has none, all or nothing (owner, 2026-12-22): real files in `.agents/skills`, relative links in `.claude/skills`, the BMAD licence notice beside them. If any skill cannot be copied the command refuses before changing anything and names every obstacle. An interrupted copy is finished by running the command again, with nothing held and no flag, from the list it keeps in `.agents/skills/.own-in-progress`; of leftover temporaries only those on that list are deleted. A temporary found where no interrupted copy is on record stops the run unless `--set-aside-temporaries` is given, which moves it into the run's record folder. If anything other than a regular file is at the notice's path the command refuses. A project that has BMAD skills of its own still gets nothing copied (decision 146).
148. The machine-wide BMAD skill links are retired only by an explicit command (owner, 2026-12-22): `agentic-flow skills machine retire` reads the recorded projects from afp's settings itself and refuses unless every one passes `skills check` or is named with `--except`; `--project` only adds projects. It removes the `bmad-*` links this installer made in `~/.claude/skills` and `~/.agents/skills` and nothing else, records each, and marks the machine retired, after which `globals` (and so `afp update` and `afp install`) makes no BMAD links. `skills machine check` changes nothing and lists where a project's own copy differs from the workflow's; the project's copy is the one in use. `skills machine restore` puts the links back. The workflow's own two skills and the imported skills stay linked machine-wide.
149. `init` recognises a BMAD 7 project and leaves its BMAD files alone (owner, 2026-12-21 and 2026-12-22): a project is BMAD 7 when `skills-lock.json` is a JSON object whose `skills.bmad.source` is `bmad-code-org/BMAD-METHOD`, optionally behind `https://github.com/` or `git@github.com:` and before `.git`, in any case. There `init` writes no BMAD 6 scaffold, migrates no legacy settings, writes no `review_layers` customization and links no BMAD 6 skill; `customize()` refuses. A lock that is a link, not a regular file or not a JSON object stops `init`, since the version is then unknown. What `init` and `customize()` do for a BMAD 6 project is frozen by a fixture made from the revision before this change. The review in a BMAD 7 project's own configuration is the next story.
150. In a BMAD 7 project the mandatory review is one block in each skill's team file, accepted only when BMAD's own resolver finds it effective (owner, 2026-12-22): `init` adds the review as a lens to `workflow.quick_lenses` and `workflow.thorough_lenses` of `bmad-build-auto` and `bmad-code-review`, blanks the built-in lenses, and runs the project's `_bmad/scripts/resolve_customization.py`. If the merged result of every layer does not carry the review (a `review` of `none`, a lens blanked, conditioned or switched back on, a key BMAD rejects), both files are put back, nothing else is written in the project, and `init` stops naming what to change. A team's, a person's and a rules file's content is never edited by `init`; the owner of the file changes it.
151. `afp project setup` runs BMAD 7's installer only when the machine's settings name a version, and a failed set-up records nothing (owner, 2026-12-22): `bmad.version` (an exact 7.x.y) and `bmad.modules` (default `["method"]`) are settings; with a version set, set-up runs `npx -y bmad-method@<version> install -m <modules> -t claude-code,codex -y` before `init` in a repository the workflow calls generation 6 that holds no BMAD 6 manifest or bmad skills, on Node 22 or later, after a yes. The generation rule stays in one place, `manage.py bmad-generation`; a workflow that cannot answer stops set-up. A zero exit from the installer is not trusted: the repository must then be generation 7. Any failure, including a failed `init` with or without the setting, exits non-zero before the project is recorded. BMAD's own setup stays a person's step in an agent session, so the review is configured by a second `afp project setup` (A2). A nested settings key named `version` is now saved like any other.
152. A machine guard stops what ended agent sessions leave running (owner, 2026-12-22): on 2026-12-22 the bots' machine ran out of memory; 206 processes holding 14 GB had outlived the sessions that started them, some by six days, because the runner ends only the agent. `scripts/guard.py` (`afp guard`) lists them and, with `--apply`, asks a leftover to stop after it has been seen as one for 30 minutes (the owner's figure) and kills it five minutes later. A leftover must be the user's own, have no terminal, work in a worktree under `guard.workspaces`, hang from an orphan that itself worked in a worktree, and no agent or terminal may be working in those worktrees; anything under a Claude or Codex process, a terminal, the runner, tmux or ssh is never touched, and a run that cannot read the machine or its settings signals nothing. It runs every 10 minutes only after `afp guard install`. The owner chose not to cap open sessions; closing idle sessions sooner is a separate change, and here they are only reported. Run against the process list saved at the failure, the rule picked the same 146 processes that were stopped by hand. `afp hours --apply` and the like, which the command line used to refuse, now reach their scripts.
153. Releases are a branch, and this repository runs its tests in Actions (owner, 2026-12-22): every merge to `main` used to be live on every machine at its next `afp update`, and the repository had no automated tests. A new install now clones `stable`, which is moved only at a release (`RELEASING.md`); `afp update --channel` moves a clone between `stable` and `main`, and existing machines stay where they are. The `tests` workflow runs both suites and the launcher's on Linux and macOS for each pull request, nightly and by hand. That is an exception, for this repository only, to the test-tier rule that Actions runs no full suite on a push: it is public, the suites take minutes, and what it ships runs unattended on other machines; the first run of the guard on macOS failed on something no Linux run could show. The test that looked for the home folder's path in tracked files is skipped where the home folder is a system one such as `/root`.
154. An event-woken run checks the hours gate itself (owner, 2026-12-23): Orca runs a precheck only before scheduled runs, so tracker webhooks started phase runs and their workers overnight with the overnight switch off. A gated run started by an event now runs `scripts/precheck-hours.sh` first and stops without changing anything when it says skip; the backstop takes the card in business hours. This completes decision 115.
154. The independent review defaults to Codex's sol tier, not astra (owner, 2026-12-23): with a review on every pull request in every project, plus grooming, astra at high effort was using up the Codex allowance. The default reviewer model, the model `globals` writes into Codex's own settings, and the terminal's fallback are now `sol` at high effort; OpenAI's published estimates put sol at roughly three times astra's messages per window. A machine that saved a reviewer model keeps it, and `afp workflow models` or `afp config set models.reviewer.model astra` chooses another tier. The names used when an account's model list is not available were brought up to date (astra 6.3, sol 6.2, luna 6). A comparison of sol and luna on two reviews whose defects are known follows before luna is considered.
155. The review follows BMAD's own settings, whatever shape they have that day (owner, 2026-12-23): BMAD 7.3 replaced `bmad-code-review`'s two lens lists with review levels overnight, a version pin does not hold the skills still (the installer takes each module from its repository's main branch), and BMAD is retiring `bmad-build-auto` for `bmad-agent-dev`. `init` now reads from each skill's own `customize.toml` how it takes a review: review levels (every shipped level, the skip level included, is restated with the review as its prompt), the two lens lists (as in decision 150), or neither (nothing is written; update agentic-flow). It writes the review into `bmad-code-review` and every building skill the project has, needs the reviewer and one builder, treats a BMAD 6 manifest left by an upgrade as "BMAD's setup has not run yet", and names any other installed BMAD skill that has review settings. A refusal from the command line is a message and exit 3. The owner chose to follow BMAD's latest release, with a nightly run that installs it and sets a repository up end to end, so a change like this one is known within a day.
156. BMAD installs, updates and upgrades itself, and set-up only drives it (owner, 2026-12-22 and 2026-12-23): decision 151 ran BMAD 7's installer only on a machine that pinned a version, always with fixed answers, and left BMAD 6 alone, so moving a project to BMAD 7 was handwork that BMAD's own tools already do. `afp project setup` now asks the workflow which generation a repository is and runs BMAD's tool before `init`: with no BMAD, `install` after "Install BMAD?" (default yes), so a repository with no BMAD now gets BMAD 7 by default and the BMAD 6 baseline only when that is declined or Node 22 is missing; with BMAD 7, `update` after "Update BMAD?" (default yes), where a failed update is a warning because the repository is still what it was; with BMAD 6 (a `_bmad` folder or bmad skills), the upgrade is offered with no as the default, and never taken by a run that is not attended. Attended means stdin and stdout are terminals and `--yes` was not given: the installer then gets the terminal and the person chooses modules and tools; otherwise it runs with `-m <bmad.modules> -t claude-code,codex -y`. The package is `bmad-method@latest` by default; `bmad.version` is an optional pin (an exact 7.x.y) that holds BMAD's installer still, not the skills it downloads. Node 22 is looked at only just before a BMAD tool would run: without it a pinned machine stops and an unpinned one runs no BMAD tool and goes on. After an install or upgrade the repository must be generation 7 or set-up stops and records nothing; `bmad setup` in an agent session and a second `afp project setup` finish the job as in decision 151, which this replaces where they differ.
157. **Set-up keeps BMAD current, inside the generation it knows (owner, 2026-12-23).** Every set-up run, attended or not, updates a BMAD 7 repository with BMAD's own updater: staying current is the default. Two limits. With no pin the package is `bmad-method@7`, the newest 7.x, so a new BMAD generation arrives only with an agentic-flow release that knows how to use it. And the update runs only when BMAD's files (`.agents/skills`, `.claude/skills`, `_bmad`, `skills-lock.json`) have no uncommitted changes, so whatever it replaces is in git; a project's own settings in `_bmad/custom` are kept apart by BMAD and left alone by its updater (checked on a real update). Unattended, a BMAD 6 repository still stays on BMAD 6; an unattended 6 to 7 upgrade, with BMAD's own migration, is a later story.
