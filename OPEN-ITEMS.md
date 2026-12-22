# Open items

## To decide
- Two people running bots on the same project: who owns which cards. Not the plan today (one developer per client or project); resolve after the rest is finished.
- The order of rollout across clients.
- The five proposals carried over from Agentic Flow (see the decisions file).
- Which of our own domains hosts prototypes for clients without their own.
- Which projects count as paying clients for capacity ranking.

## To find out
- Per client, where the planning documents live in the repository: a docs folder, a planning-output folder, or elsewhere. Record the path in the bindings.
- Whether an invited client user's form submission records them as the creator.
- Whether requesters can open the client's pages in the document store.

## To build
- The one-page guide for client requesters and testers (already listed below; wanted).
- The daily-sweep check that each client's Product pages have content and match the repository.
- Regenerate every bot's instructions with the API reference rule and the client page layout.
- Tracker: the "pending sign off" lane, the fields, the rebuilt form, the rules (see the ClickUp adapter).
- Agent runner: three phase automations per project, the release clock, the daily sweep and digest.
- The bots' instructions regenerated from `process/`, the adapters and each client's bindings.
- A script that copies the generated instructions to the Mini, so nothing is edited there by hand.
- A Bindings page for every client that does not have one yet.
- A prototypes site and access rule per client.
- The code-path map for sensitive areas, per project.
- The one-page guide for requesters and testers.

## To do once
- Set Internal to private on a client page at the moment it is first shared. Done for the clients
  already shared; the rest are not shared yet.
- Review each client's Process deviations when its Bindings page is written.
- The legacy sweep, per client, before its new rules are switched on.
- Update the release identification standard: when cards reach Delivery, the two names for a release,
  and who creates the tag.
- Update the executable-workflow policy: the tracker is the status authority for delivery work.
- Correct the Development and Intake list descriptions and retire the June triage page, which describe
  earlier versions of the flow.

## Portability (from the installer, 2026-12-20)
- Two developers' machines running bots for the same project: card ownership is undecided (above), and
  each machine keeps its own pacer and daily worker budget, so two machines would together start twice
  the project's daily budget. Until decided, one machine runs a project's bots.
- The workflow is now `workflow/` in this repository (docs/ROLLUP-PLAN.md). Its machine-wide set-up
  (`afp workflow globals`) has not been run on another person's machine yet.
- Windows: the installer, the gate, the pacer and the Stop hook are written to run there (Python, with
  `.sh` wrappers only for macOS and Linux), but none has been run on Windows yet.
- Work trackers other than ClickUp: the hours gate keeps to business hours with any tracker; its hotfix
  exception and the "nothing changed" precheck read ClickUp only.
- The model providers' usage is read through Orca; a different agent runner needs its own reading for
  the pacer.

## For later
- The support portal: make sure what it sends into triage carries everything triage needs.
- Temporary review environments: frontend previews are cheap; a full temporary environment is a
  project per client.
- The Mini's runtime: resolve the SSH-started runtime against the launchd-managed server.
- Renamed 2026-12-21: the repository is `agentic-flow` on the code host (it was `agentic-flow-process`
  from 2026-12-17); the runner machine's clone stays at `code/agentic-flow-process`
  on disk (was `orca-config` and `code/orca`). Still to check: whether any bot or automation in the agent
  runner points at the old path.
- The original process deck has not been compared against this yet.

## From the development tooling review (2026-12-17)

- **Who reviews.** Decided 2026-12-17: Claude builds, Codex reviews, and grooming is one pass on each.
  The tooling policy still says either may build and that review prefers a new Codex session even when
  Codex built; reword it to match. Not decided: what grooming does when one provider is out of usage
  (wait for the reset, or run both passes on the other).
- **Size scale.** `process/` uses points 1, 3, 5, 8, 13, 20. The older loops spec uses an ordinal 1 to 5.
  The tooling's grooming skills have not been checked for which they produce.
- **Retrospectives.** The older loops spec has a note per merge plus a weekly synthesis whose every
  finding must end in a filed card, a policy change, a comment in the code or a skill edit. The live
  policy only says findings are recorded locally. Not in `process/`; decide whether to adopt it.
- **Definition of done.** The older spec separates build phase (merged is not done until cutover) from
  post-launch (deployed, accepted and monitored). `process/` relies on the Delivery phase; not compared.
- **Status wording still to change** in two projects' own instruction files and two projects' pipeline
  workflows (listed in the document store), in 14 adoption blocks in active working copies, and in
  section 9 of the older loops spec.
- The tooling's own tests for the adoption block were not run after the wording change (needs a newer
  Python than the review session had).

## Decided and pinned on 2026-12-17 (review of what was pulled in from the tooling)

- **Pinned for discussion: what happens after R3.** The process keeps the declared rule (back to
  re-grooming). The tooling policy sends the story back to planning first, with an owner approval of
  the revised scope. Henderson sees value in going back to planning but not necessarily immediately.
- **The 8-file limit is dropped** from the process: size is about the change, not the number of files.
  It still appears in the tooling policy ("more than 8 changed files ... triggers re-grooming"), in
  project instruction files (">8 files = stop and split"), and as the tier 1 threshold in test tiers
  ("up to 8 files and 300 lines", kept as written). Remove or restate the first two.
- **Working copies are not being cleaned up.** Seen 2026-12-17: working copies inside client folders,
  several for work already merged. The tooling policy forbids that location and its clean-up only
  covers registered locations. Find out why bots create them there, and clear the merged ones.
- **Consolidate the development tooling into this repository.** Direction from Henderson: this
  repository is the master. `executable-workflow`, `bmad-loops` and `bmad-align` are to be deprecated,
  with whatever is worth keeping merged in here, so a new developer needs one repository. Not started;
  needs a plan, because `executable-workflow` is live (hooks, a link at `~/.local/share`, and an
  adoption block in each project that points at its policy file).

## Client information in this repository (2026-12-17)

Henderson: client information does not belong in the process repository. Bindings live in the document
store, one team-only page per client. The per-client bot folders, automation prompts, old soul
snapshots, the README history and the client detail in the adapters were removed from the repository
on 2026-12-17; client-specific decisions and open items moved to a team-only page in the document
store. A complete copy of the repository as it was, with its history, is kept privately by Henderson.

## Found in the first three projects (2026-12-18)

- **Hung work has no watchdog.** A backstop item sat in progress for 15 hours. The daily sweep now
  counts anything in progress for more than 6 hours; nothing stops or restarts it.
- **Usage has no visible brake.** The 85% reserve relies on each bot reading its own usage. Which
  window the runner's percentage measures, and when it resets, is not recorded anywhere.
  Partly answered 2026-12-19 (decision 115): business hours, per-run and per-day worker limits. Still
  open: a daily usage report per project, and whether webhook-woken phase runs triggered by the agent's
  own card changes are a large share of usage.
- **"Held for Henderson" is not a field.** A deliberate hold looks the same as any card assigned to
  him. Decision 106 tells the agent to ask; a field or tag would let it know.
- **Unproven on real work:** grooming on two providers, the Changes needed and QA Failed loops, a
  reminder date firing, the freeze, the release summary and the ship.
- **Credentials during setup.** The soul forbids touching credentials, so a storage token or a
  hosting secret always waits on a person. Decide whether setup work may be an exception.
- **Old paused automations** are to be removed a week after each project's cutover.
- **The owner channel is untested.** Decision 110 sends reserved questions to an owner who is not the
  operator through a channel named in the bindings. No project has one yet: pick the channel (a team
  chat the agent can post to and read), and prove the agent accepts an answer only from the owner.
