# Set a project up on the delivery process

**First, once per machine:** clone this repository and run `./install.sh` (Windows: `install.ps1`); see
`README.md`. It installs and checks the tools, saves this machine's answers and wires the hours gate,
the pacer and the Stop hook. `afp status` shows what is still missing. The stages below assume it ran.

**For a person:** in the project's bot chat, say:

> Read `SETUP.md` in the process repository at `<where you cloned it>` and carry it out for this project.

That is the whole instruction. The repository can live anywhere on the machine that runs the bot; the
only requirement is that it stays where it is, because the bot's soul and automations will point at it. Add project-specific rules above it if the project has any (a shared
tracker space, a second experience, a client who must approve releases). You are
the operator. You will be stopped for five things only: your answers to one batch of questions,
sign-ins, two copy commands, the webhook addresses, and the owner's "go".

**For the agent:** everything below is yours to carry out. Work through the five stages in order. Stop
only where a stage says to. Create everything switched off. Never show a webhook address, key or token
anywhere. Sign every tracker comment.

Before you start, read: `process/project-setup.md`, `process/cross-cutting.md`,
`process/lane-rules.md`, `automations/README.md`, `adapters/agent-runner-orca.md`, and
`adapters/work-tracker-clickup.md` including "Building the rules through the connector". All paths in
this file are relative to the process repository, which is the folder this file is in. Use that folder's
real path everywhere a path is needed; never assume one. If you cannot read these files, say so and stop.

## Stage 1. Find out, then ask once

1. **Connections.** Check each one and show a Connect card for any that is missing. Connections belong
   to one bot; another bot having one does not give it to you.
   - the work tracker, the document store, the code host (also as an event source)
   - the error monitor and uptime monitoring
   - **wherever this project is hosted and deployed** (for example Cloudflare, Render, AWS). Read the
     repositories to find out which, and ask for those. A missing hosting connection is the most
     common reason a project stalls later.
   - both model providers. Confirm you can run a review on the second provider, by running one.
2. **Bindings.** If this client has no Bindings page under its Internal page in the document store,
   create it to `templates/bindings.md`, filled from your old local bindings file, the repositories
   and the tracker. "unknown" and "to decide" are valid. Copy no link or value that carries a key.
3. **Your instructions.** Run
   `scripts/assemble-soul.py <your bot name> --project "<Project name>" --bindings-page <link>`
   from inside the process repository. It writes the repository's own path into the soul. Give
   the operator the two copy commands, with the real paths filled in. Applying them is theirs.
4. **Look at what exists.** The three tracker lists (lanes, fields, form, rules); your automations;
   whether each release-flow repository has a pre-production branch, checks and a deploy; the error
   monitor's projects; the uptime monitors; how many open cards sit in each lane; how many cards are
   assigned to the owner and to the operator.
5. **Ask the operator, as tap questions.** Raise each question that changes what you build as its
   own Needs you question, with tap-to-answer options, your recommendation first, and enough context
   to answer without scrolling back. Raise them all at the start, so they can be answered in one
   sitting. Never put two decisions in one question, and never ask what you can find out yourself.
   Ask about:
   - the owner, the operator, the owner channel and the time zone, where the bindings don't say;
   - which account or subscription to use, wherever a connection reaches more than one, or the wrong one;
   - uptime: which sites, how often, who is alerted;
   - the error monitor: which projects, and whether to create one where a repository has none;
   - the request form: who may submit, whether each is already a workspace member, and when to make
     it active;
   - the testers, the client lead, and who accepts work;
   - the release: day and ship time, freeze, and release check;
   - whether the client pays, and whether there is a public API;
   - dependency updates: whether you merge them to pre-production after independent review, majors
     included (the default);
   - a repository with no pre-production branch or no checks, and a pre-production deploy that
     already fails: fix it now, or record it and leave it;
   - lanes with cards in them that the process doesn't have, and lanes it needs that are missing;
   - any old automation you're unsure whether to retire.

   The two copy commands for your soul are not questions: post them in the chat. Then wait for every
   answer, any sign-ins, and "soul applied".

## Stage 2. Build

Once the operator has answered and said "soul applied", read your `SOUL.md` again and build without stopping.

1. Disable the old scheduled automations this process replaces (triage, grooming, release
   preparation, driving intake through discovery). Disable, never remove.
2. **Tracker.** Bring the three lists to the standard lanes, fields, request form and rules. Every rule
   that calls a webhook gets a placeholder address on a public host. A rule that reacts to one field
   is built on that field's own trigger. Where the lists do not exist yet, create them from the
   project template with its automations included, so the move rules below come with them.
   **The three move rules between lists.** Check each exists and is on:
   1. Intake: status becomes *ready for development* → move to Development, landing in *backlog*.
   2. Development: status becomes *ready for delivery* → move to Delivery, landing in *stakeholder
      review*. Tasks only, not subtasks.
   3. Delivery: status becomes *return to dev* → move to Development, landing in *ready to start*, and
      set priority High.
   The tracker's connector cannot build these (they need a status map only the tracker's own app can
   set; see the ClickUp adapter). For any that is missing, ask the operator to build it, as a Needs you
   question naming the exact settings above, in the same hand-off as the webhook addresses. The
   operator can build them in the app, or have a Claude session with a browser signed in to the
   tracker do it. Until a rule exists, the phase agent makes that move itself (see "When a move rule
   is missing" in the rules across phases).
3. **Automations.** The eleven in `automations/README.md`, with the names, triggers and models given
   there. Each stores the pointer prompt printed by `scripts/pointer-prompt.py <name>`, unchanged; the
   script writes the repository's own path into it.
   Never paste a file's contents into a prompt, and never add project values to one: they come from
   the bindings. Give every automation the README marks as gated the hours-gate precheck it names. Set each automation's time zone to the project's time zone from the bindings.
   Where an old automation becomes one of the eleven (the scheduled build job, the
   comment webhook, dependency updates, error-monitor intake), replace its prompt, rename it
   "<Project>: <name>" and keep its id.
4. **Monitoring,** as answered: uptime monitors, the daily sweep's heartbeat, error-monitor
   projects and their alert to your intake automation. The heartbeat's address is looked up from the
   uptime connector on each run and stored nowhere.
5. **Bindings.** Record everything you built, set the cutover date to today, refresh
   `state/bindings.md`.
6. **Read back everything you created.** For each tracker rule check the trigger type, the condition,
   the scope (tasks or all) and that it is off. For each automation check that its prompt equals the
   pointer exactly. Fix what is wrong before you report.

Then tell the operator which webhook addresses you need, by automation name, and any move rule they
must build, and stop.

## Stage 3. Wire

The operator sends each address in its own message in this chat. Write each into every rule and alert that needs
it, and never repeat it. Do not list or get the rules afterwards to check them: the connector returns
the address whatever you ask for. The proof is the test card in stage 5.

## Stage 4. Switch on

Show the operator one list of everything that is off, in the order you would switch it on: the tracker rules
per list (including the ones that move a card on Approved, Passed and Accepted), then the automations.
Leave "due date arrives" off on any list holding more than about 50 cards from before today. Switch it
all on when the owner says "go", then confirm each is on and each webhook shows live. Switching a
project on for the first time is the owner's decision: where the owner is not the operator, get that
"go" through the owner channel. Nothing is switched on before it.

## Stage 5. Prove it and report

1. File one throwaway request, named so it is obviously a test. Confirm the Intake automation wakes
   and moves it, then delete it. Build nothing from it.
   Then prove the Development and Delivery webhooks the same way: in each list, move a throwaway card
   into a lane (cards reach Delivery by moving, so creating one there proves nothing), confirm the
   phase automation started and left the card alone, and delete it. Every webhook-driven list is
   proven by its own card.
   Then prove the move rules: set one throwaway card to *ready for development* and confirm the
   tracker alone moved it to the Development backlog; set it to *ready for delivery* and confirm it
   reached Delivery; set it to *return to dev* and confirm it came back to Development at ready to
   start with priority High. Delete it. A rule that did not move the card is reported as missing.
   A step that fails at any stage (a write the document store rejects, a rule the tracker refuses) is
   retried once, and if it still fails it is raised as a Needs you question, not left as a line in the
   report.
2. From an unattended run, raise one test question to the operator and confirm with them that it
   appeared under Needs you with options to tap. Where the owner is a different person, send one test
   question through the owner channel too and confirm it arrived.
3. Do not work cards that were in the lists before the cutover date; the backstop takes them five per
   run. Count them per lane.
4. Everything assigned to the owner or the operator: sort into what the process lets you do yourself, what is stale,
   and what truly needs a person. Ask about the last group five at a time, highest priority first.
5. Final report, as a table with one row per item and a yes or no:
   connections (each, including hosting and the second model provider); Bindings page; soul applied;
   lanes; fields; form; each tracker rule (built, correct trigger, wired, on); each of the eleven
   automations (exists, prompt is the pointer, model, schedule, on); uptime monitors; heartbeat;
   error-monitor alert; test request passed; test question reached the operator (and the owner).
   Under it: everything that is not a yes and why, every "unknown" left on the Bindings page, and
   anything only a person can do.
