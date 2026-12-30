# Rules that apply in every phase

## Who decides: the owner and the operator

Every project has two roles on the delivery team. One person can hold both; the project's bindings
name who holds each.

- **The owner** is accountable for the project and keeps the reserved decisions: the yes for each
  release and each store submission, merges to main, production deploys and hotfix deploys while
  production is up, High-risk work, lowering a risk level, viability concerns, requests over the size
  threshold, sign-offs that have stalled, questions of product direction, price, policy, scope and
  priority, spending money, giving anyone outside the team access, sharing anything with a client, and
  the first switching-on of a project's automations.
- **The operator** runs the agent: finishes sign-ins, applies the agent's instructions, hands over
  webhook addresses, receives the daily digest, and answers the agent's day-to-day questions
  (implementation choices, which of two readings is meant, whether a stale card is still wanted).

**A reserved question goes to the owner and is answered only by the owner.** Where the owner is also
the operator, it is asked like any other question. Where they are different people, the agent sends it
through the owner channel named in the bindings and acts only on an answer that arrives there from the
owner. It never offers a reserved decision to the operator to tap, and an operator's answer to one does
not count. Until the owner answers, the work waits and the digest says so.

## Who is being waited on

- A card assigned to a person is waiting on that person. An unassigned card is the agent's turn.
- **Hand-off to a person:** assign them, comment with what is needed and where, set a reminder date
  2 business days out. At the reminder, nudge. At 5 business days, flag to the owner.
- **Hand-back.** When the person's answer arrives, the agent confirms what it understood and removes
  them as assignee. The tracker wakes the phase's agent when an assignee is removed, and that agent
  carries on with the lane. A person can hand a card back the same way, by removing themselves.
- **One owner of lane work.** Only the phase's agent does a lane's work. The comment handler passes
  messages between people and the agent and never moves a card to another lane.
- **Look again before writing.** A card can move while the agent works. The agent reads the card's lane
  again immediately before it changes anything, and stops if the card has left the lane it was working
  on. Before it finishes, it reads the card once more and carries on if the card is now in another
  lane the agent owns, until the card is waiting on a person or at rest.
- **Independent work runs side by side.** When pieces of work do not depend on each other (several
  cards, the two grooming passes, repositories in a dependency run), the agent hands them to separate
  workers at the same time, up to its launch limit, and waits for all of them. Work stays in sequence
  only where the process says so: one request in the brief lane, one merge at a time, and the deploy
  order.
- **Backstop.** Events can be missed, and a card that was in a lane before a project's cutover never
  produced one. A backstop every 2 hours in business hours finds every card that is the agent's turn and that nothing is
  working on. Missed events are all handled on each run. Cards from before the cutover are taken five
  per run, highest priority first. The backstop adds no lane logic of its own: each card is handled
  exactly as its phase's agent would handle it. It never takes a card on hold (the bindings' hold tag
  on the card or on its parent), and in Intake and Delivery it takes parent and standalone cards only.
- **Anything that needs a person on the team is asked, not parked.** When work cannot continue without
  the operator or the owner (a decision, a merge to main, a deploy, access, a credential), the agent
  raises it at that moment as a question that can be answered with a tap: what is needed, why, the
  options, and the agent's recommendation first. One question per decision. Before asking, the agent
  checks whether the process lets it do the thing itself. Having the access is not enough: anything
  rated High risk, anything reserved for the owner, and anything a person deliberately held for review
  is asked, never done. Where a missing connection is the real blocker, the agent says so. A card or
  item is never marked as waiting on the operator or the owner unless that question has been sent. A
  question still unanswered is repeated in the daily digest, oldest first.
- **Sign every comment.** Every comment the agent posts ends with the project's signature from the
  bindings, on its own line. The signature is how the agent's comments are told apart from a person's,
  so a comment is never posted without it.
- Reminders are pushed by the tracker when the date arrives, not polled.

## When a move rule is missing

Three moves between lists are the tracker's: Intake *ready for development* to the Development backlog,
Development *ready for delivery* to Delivery, and Delivery *return to dev* to Development at ready to
start with high priority. Where a project's rule for one of these is missing or did not fire, the phase
agent that sees the card in that lane makes the move itself, says on the card that it did so because
the rule is missing, and the daily sweep lists the missing rule until it is built. The agent never
builds the rule by another route; building it is the operator's.

## Decisions by field

Three decisions are made by people outside the delivery team. All three work the same way: a field
with an approve choice and a changes-needed choice.

| Decision | Lane | Choices |
| --- | --- | --- |
| Requester sign-off | pending sign off | Approved / Changes needed |
| QA result | in staging | Passed / Failed |
| Stakeholder acceptance | stakeholder review | Accepted / Changes needed |

- Approve: the tracker moves the card and stamps the date. No agent run.
- Changes needed: the tracker wakes the agent, which collects the reason and sends the card back.
  A rejection always carries a reason.
- **Dragging a card is handled, not forbidden.** Forward is treated as approve, backward as
  changes-needed. A move that makes no sense is reversed with a comment and reported to the operator.
- The agent acts in the tracker as the operator, whose account its tracker connection uses. The
  operator's and the owner's own card moves are authoritative. Moves by anyone
  else are checked.

## Questions

- A product question (what it should do, scope, who may do what) goes to the requester on the card.
- An implementation question (architecture, data model, sequencing) goes to the operator.
- One question at a time, with options and a recommendation.

## Sensitive areas and risk

Every card carries two fields: **Sensitive areas** (what it touches) and **Risk level** (how much it matters).

### Sensitive areas

| # | Category | Covers |
| --- | --- | --- |
| 1 | Authentication | Sign-in, sessions, tokens, passwords, multi-factor, single sign-on, account recovery |
| 2 | Authorization and entitlement | Roles and permissions, who can see or do what, plan and tier access, admin tools, separation between customers' data |
| 3 | Payments and money | Charges, refunds, payouts, pricing, subscriptions, in-app purchases, invoices, tax |
| 4 | Personal data | Collecting, storing, showing, exporting or deleting personal information; personal data in logs or analytics |
| 5 | Legal and consent | Age checks, identity verification, consent, terms and privacy wording, anything a regulation governs |
| 6 | Security controls | Encryption, secrets and keys, rate limits, upload handling, audit logs; any change that removes or loosens a control |
| 7 | Destructive data changes | Migrations that alter or delete existing data, bulk updates, backfills, anything that cannot be undone |
| 8 | Data leaving the system | New vendors, outbound integrations, AI features that send user data to a model provider |
| 9 | Production infrastructure | Hosting, DNS, networking, the deploy pipeline, anything that changes cost or availability |

Clients add their own categories in the bindings.

### Risk level

Answer five questions and take the highest answer.

| Question | Pushes toward High when |
| --- | --- |
| New in kind, or more of what we already do? | A type of data, payment or access the product has never handled |
| Does a law or standard specifically govern it? | Children under 13, government ID numbers, card numbers, health data, special categories |
| Who is affected? | Minors, or every user at once |
| Can it be undone? | Deleted or altered data, money that has moved, something already disclosed |
| Does it remove or loosen a protection? | Any control made weaker, any check skipped |

| Level | Meaning | What happens |
| --- | --- | --- |
| Low | More of the same, reversible, nothing regulated | Moves on. Tagged and recorded |
| Medium | A real extension, but ordinary and reversible | Moves on. Called out to the requester at sign-off and in the release summary |
| High | New in kind, regulated, irreversible, or weakens a protection | Stops. Raised to the owner and the requester before design work |

Examples: adding a middle name is Low. Showing a government ID number is High. Asking adults for a
date of birth where that is standard is Low. Anything bringing children under 13 into scope is High.

**Rules**
- State the level with a one-line reason against the five questions, on the card.
- When unsure between two levels, pick the higher.
- Only the owner lowers a level. Anyone can raise one.
- A client's bindings may fix a level for a kind of change.

**Where it is checked**
1. Viability, by what is being asked.
2. Brief and grooming, by the code that would be touched. The bindings map code paths to categories.
3. Triage, for anything that did not come through Intake.
4. Code review, as a backstop: a built change touching an untagged sensitive path stops.

## Prototypes: hosting and access

1. If the client has a domain and gives DNS access: `prototypes.<client domain>`.
2. Otherwise: a hard-to-guess name on a domain Morphe controls, one per client.
3. Path: `/<card id>/v1/`, a new folder per review round, never overwritten.
4. **Every prototypes site sits behind an email sign-in with a one-time code.** Allow the client's
   email domain plus the owner; other addresses are added individually by the owner.
5. Pages are marked not indexable. Prototypes never contain real data.
6. The agent publishes by committing to a prototypes repository. It holds no hosting credentials.
   Creating the site and its access rule is a one-time setup the owner approves per client.

## Feature flags

The process needs one capability: turn a feature on for named accounts while it is off for everyone
else. The simple form is enough: one table, three states (off, on for listed accounts, on for
everyone), read by the app with the signed-in user's details and checked by the backend too.

- Every flag is temporary: created by the story that needs it, removed by a follow-up story once the
  feature is on for everyone.
- What a client uses (nothing, the simple table, or a vendor they already have) is in the bindings.

## Model usage

### Run limits (decision 115)

- **Business hours.** Scheduled and tracker-woken work runs on weekdays from 8:00 to before 18:00 in
  the project's time zone. Outside them the runner's hours gate skips the run before any model is
  started, unless the operator turned the overnight switch on for the project, or a card tagged
  hotfix is open. Replies to comments, error-monitor intake and pipeline failures are not gated.
- **A run woken by an event checks the gate itself (decision 154).** The runner applies the gate only
  to scheduled runs, so a gated run that an event started (a tracker webhook waking a phase
  automation, or the build runner) runs it first:
  `scripts/precheck-hours.sh "<Project>" --space <workspace id> <space id>`, with the values from its
  automation's precheck or the bindings. If it does not exit 0, stop there: read and change nothing
  else, start no worker, write no comment or item, and answer `NO_REPLY`. The backstop picks the card
  up in business hours. Runs started by a person, by a reply, or by the result of a worker already
  started are not gated, and neither are the automations listed above as not gated.
- **Pace (decisions 116, 126).** `scripts/pace.py --json` on the runner machine gives the current pace,
  set from what the accounts actually spent over the last few hours against what they can afford
  before each resets: `level` (pause, hold, slow, normal, fast), `max_new_workers_per_run` for
  Claude-run work, `codex_max_new_workers_per_run` for Codex-run work (grooming and review, when
  Codex is the reviewer), and `daily_workers`. Read it at the start of any run that may start a
  worker. If it cannot be read, use slow: 1 worker per run. At **hold** start no worker this run: do
  the bookkeeping (moves, comments, merges whose checks and review already passed) and end the report
  with "Pace is hold: spending is at the affordable rate". At pause the hours gate already skips the
  run unless a hotfix is open.
- **Per run.** A run starts at most the pace's per-run number for the model that will do the work,
  restarts of gone workers included. More ready work waits for the next run.
- **Per day (decisions 123, 126).** With dynamic limits there is no daily count: `daily_workers` is
  null and the spending check above does the limiting. Where it is a number (a ceiling set at set-up,
  or fixed limits), a project starts at most that many a day, and the "Daily worker budget" line in
  the bindings, where set, is a ceiling too: use the lower. Either way, log every worker in
  `~/.orca/budget/<project>/<YYYY-MM-DD>.log` (the date in the project's time zone), one line per
  worker: `<HH:MM> <card id> <automation> <short reason>`, appended before you start it, creating the
  folders as needed. The pacer learns from these lines. When a daily number is reached, start no
  worker, do the bookkeeping, and end the report with "Daily worker budget reached: N of N".
- **Hotfixes** are outside the per-run and per-day limits, and are logged with `hotfix` as the reason.
  That exemption is for provider/run pacing only, not machine safety.
- **Execution host admission.** The AI budget, project/workflow readiness, and execution capacity are
  independent checks. Use fresh host telemetry and the shared adaptive weighted capacity policy in
  `docs/HOST-CAPACITY.md` for new local work, including manually requested launches, hotfixes and restarts when their launch path is enrolled.
  An eligible report is not an acquired lease: every new launch under an activated cooperating
  policy must retain a verified lease for the real workload lifetime. If it cannot, queue and report
  the integration gap. Report-only mode does not turn on native enforcement or stop existing work.
  Native chat, Run now, saved-session restore and unwrapped paths remain unmanaged; report them
  honestly and seek owner approval before enrolling a compatible path.
  Respect the heavyweight lock, preserve running jobs, and retry new starts only
  when sustained recovery permits. Optional Claude cloud work requires explicit project enrollment,
  approved GitHub access and task eligibility, provider quota and independent review; the cloud
  session ID/launch receipt is not an accepted delivery outcome.
- **Fast tests before a worker stops (decision 119).** On the runner machine a Stop hook runs the
  repository's fast tests whenever a worker that changed files tries to finish on a working branch, and
  sends it back if they fail, at most 3 times. The command is the first line of `.agentic/fast-test` in
  the client repository; without that file the hook does nothing. Keep it fast and scoped to what
  changed, within the sizing line (two packages, four test workers). After the third failure the worker
  stops anyway: say so in the report and leave the card where a person will see it.
- **Short runs.** Check, act, stop. No polling loop inside a run; the next run picks up the rest.

- Automatic account switching stays on.
- **Tell the operator when work pauses** for lack of usage: what is paused, which cards, when it resets.
- **Reserve capacity.** Routine building and grooming stop when the provider's pool is down to its
  last 15% (the pacer's pause). The runner switches accounts only when one is completely used, so the
  reserve is held on the account that resets last, not on each account. The rest is for hotfixes,
  triage and replies to people.
- **Fall back** to the other model provider for builds when the first is exhausted. Review must run on
  a different provider than the build, so it may wait for a reset.
- **Grooming does not wait.** If one provider is exhausted, both grooming passes run on the other
  and the card says so.
- **Rank projects** when capacity is short: hotfixes on any project first, then paying clients by
  nearest release, then internal projects.

### What a session leaves running (decision 152)

A worker stops what it started before it ends: local servers, watchers, browsers, background test runs.
Nothing may be left to outlive the session, and no step may depend on a process from an earlier session
still being there. On the machine where the bots run, a guard stops anything left behind in a worktree
once no session is working there, 30 minutes after it finds it.

## Keeping it visible

- **Daily digest to the operator:** waiting on the operator, waiting on the owner, waiting on others and for how long, blocked, and
  anything an automation failed on.
- **A failed automation run** marks the card and appears in the digest. A half-finished run is never silent.
- **Heartbeat:** the daily sweep reports to uptime monitoring, so silence from the agents raises an alert.
- **A one-page guide** for requesters and testers: the form, the sign-off field, the QA result field.

## API reference

Applies to any product with an API.

- **The code is the source.** The services generate a machine-readable description of the API. Nobody
  writes the reference by hand, in the reference host or anywhere else.
- **A change to an API changes its description in the same pull request.** Review fails a pull request
  that changes an endpoint, a field or an error without it.
- **The agent publishes.** When a release ships, the agent pushes the new description to the API
  reference host and checks the published reference shows the release's version. Pre-production is
  published the same way when it deploys, as its own environment.
- **One link.** The client's page links to the published reference from an API page under Product, and
  the Sites table carries the API's staging and production addresses.
- **A product with no generated description yet** gets a card to add one before anything is published.
  Until then the API page says the reference is not available; it does not hold hand-written docs.

## Product documents

- The repository is the master for product documents. Its location in the repository is in the client's
  bindings; older projects keep them in a docs folder, newer ones in the planning tool's output folder.
- A client's Product pages in the document store (brief, requirements, design, architecture) hold the
  same content as the planning documents in that client's repository. A page that exists but is empty
  is a fault, not a placeholder.
- The daily sweep checks each client: every Product page has content, and it matches the repository's
  copy. A page that is empty or behind is filled from the repository, and the sweep reports what it
  changed.

## Read back what you wrote

Read back what you wrote: status, links and dependencies. If a batch partly fails, keep the ids that
succeeded and check before retrying the rest. If the work tracker or the document store can't be
verified, finish the draft locally and tell the operator exactly what was not filed.


Reading back never repeats a credential. When you read back anything that holds an address, key or token (a tracker rule, an automation, a monitor), never print it. Report only whether it is a placeholder or set, and whether its host is the expected one. If a tool prints one anyway, say so at once and ask the operator to rotate it.

## A change to instructions starts nothing

Opening a project, or a change to an agent's instructions or to this process, starts nothing: no loop,
worker, sync, commit, merge or deploy runs because of it, and no work already in flight changes. New
instructions apply from the next authorized task.

## Pipeline failures

The agent watches every build, check and deploy run in the project's repositories,
not only the ones it started, and fixes a failure whoever caused it. A failure on the code host wakes
it; the daily sweep is the backstop. A failed run is unfinished work: find the cause, fix it test-first
on the branch it belongs to, and push until the run is green. Never get to green by weakening, skipping
or deleting a test, by re-running until it passes by luck, or by switching a check off. If a merge broke
pre-production, revert first and investigate second. A failed scheduled run (nightly suite, security
scan, dependency check) is fixed the same way, or filed in triage when the fix is more than a small
change. A failed production deploy follows the Delivery rules: roll back to the last good version, then
the fix follows the hotfix rules, and production deploys stay the owner's unless production is down.
What failed, why, and what fixed it go on the card, or in the daily digest when there is no card.
