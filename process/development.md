# Phase 2: Development

Stories and bugs become tested changes running on pre-production.

**Lanes:** triage → backlog → ready to start → in progress → in code review → in staging →
ready for delivery. Side lane: blocked. There is no deferred lane.

## How work arrives

| Source | Lands in |
| --- | --- |
| A request from Intake, with its stories as child cards | backlog |
| Support portal tickets | triage |
| Production errors from the error monitor | triage |
| Bugs filed through the request form | triage |
| A card returned from Delivery | ready to start, high priority |
| Weekly dependency-update pull requests | in code review |

## Human touchpoints

| Who | When |
| --- | --- |
| The owner | Hotfix deploys when production is up. Scope and priority questions out of triage. High-risk fixes |
| Testers (per client) | User-visible changes in staging |
| Reporter or requester | Missing information |

Nothing else waits on a person. In particular, grooming never waits on the owner.

## triage

For support tickets, reported bugs and production errors. Do all of this before deciding:

1. Confirm it: reproduce it, or find it in the error monitor and logs.
2. Find the likely cause in the code; name the repo and area.
3. Say who is affected and how badly.
4. Check for duplicates and for a fix already merged.
5. Tag sensitive areas and rate the risk. A High-risk fix is raised to the owner before the story is written.
6. Decide: fix, not a bug, or needs information from the reporter.
7. Tell the reporter the outcome on the card.

- **Systemic:** if the whole product or a major part of it is down, apply the `hotfix` tag without
  waiting for confirmation. The card goes to the top of the pull order. If the agent has confirmed
  from monitoring that production is down, it may fix and deploy and report at once. If production is
  up, the deploy waits for the owner's yes.
- **Fix:** triage writes the story (steps to reproduce, cause, acceptance criteria, size). One
  independent pass checks the size using the agreement rule below. Agreed → ready to start, skipping
  backlog. Not agreed → backlog for full grooming.
- **Not a bug, duplicate, already fixed:** close with a one-line reason the reporter can read.

## backlog

- Sorted by priority, then age. Grooming works in that order.
- Two independent grooming passes on each story, one on each model provider; neither sees the other.
  If one provider is out of usage, both passes run on the other, in separate fresh sessions, and the
  card records that one provider did both.
- **Point scale:** 1, 3, 5, 8, 13, 20.
- **Agreement:** adjacent sizes agree, and the higher one is the story's size. Two or more steps apart
  is a disagreement.
- **On disagreement:** the agent works out why from the code and re-runs the passes. If they still
  differ, it splits the story, or asks the requester for the missing information.
- **Splitting** is done by the agent, inside the parent card, so new stories stay with their feature.
- A story is ready when it has acceptance criteria, planned tests, owned paths, scope, a branch target
  and an agreed size. Check first that it is still needed.
- Grooming records dependencies as real dependencies with verified card ids.
- A card with child stories is never groomed or built itself.

## ready to start

**Pull order**
1. Hotfix
2. Returned from Delivery
3. Returned from QA
4. Priority
5. Oldest

- Only cards whose dependencies are finished can be pulled. Priority sorts within that set.
- A card inherits the highest priority of anything waiting on it.
- Within a feature, stories are sequenced by their dependencies.
- No fixed limit on work in progress; the agent starts work when the machine has room.

## in progress and in code review

Both lanes are kept, though both are agent-driven: a pile in one shows which side is stuck.

- One branch per change, from current main. Tests first.
- **A change's branch takes updates only from main.** Never merge pre-production or another change into
  it, even to fix a conflict: the branch is merged twice, into pre-production and later into the
  release, and anything else it carries would ship unapproved. Resolve a conflict with pre-production
  in the merge into pre-production. A change that truly needs an unreleased change is cut from that
  change's branch, and the dependency is recorded on both cards.
- **Additive changes only** to databases and APIs within one release: timestamped migrations; add,
  never rename or drop, in the same release. The previous web build and the previous app version must
  keep working, because the backend ships before the app and a rejected change's migration has already
  run on pre-production. Backend work for an unreleased app feature stays invisible in production.
- Draft pull request to pre-production → in code review.
- **Independent review** runs on a different model provider than the build, in a fresh read-only
  session, against the exact commit.
- **Rework** returns the card to in progress, tagged R1, R2, R3 as rounds accumulate, with the count
  in a **Rework rounds** number field. Review findings are listed as individual items to clear.
- After R3 the story goes back for re-grooming.
- **The change is checked against its scope and size.** Work outside the groomed scope, or clearly
  larger than its agreed size, stops the build and returns the story for re-grooming. There is no
  file-count limit.
- **Tests are sized to the change** and run before the change is pushed (see below). Tests are never
  weakened, skipped or deleted to get a pass.
- **A merge leaves a record:** the pull request, the commit that was merged, where it went and when,
  with anything discovered along the way filed as its own card.
- **Every story is built in its own working copy.** Working copies are created only in the locations
  the development tooling allows, so the shared clean-up can see them. One is removed after its change
  merges, or when the work is abandoned, by the shared clean-up and never by hand while a session is
  using it. A checkout made only to review or verify is removed when that step ends.
- On a clean approve with green checks, and a branch holding only main plus the change, the agent
  merges to pre-production. One merge at a time. If pre-production breaks, revert first.
- If the built change touches a sensitive area that was never tagged, stop and flag it.

## How much testing a change needs

Decided from the change itself, compared with the branch it will merge into.

| Tier | The change | What runs |
| --- | --- | --- |
| 0 | Documentation only | Nothing |
| 1 small | Up to 8 files and 300 lines, in one package | Lint, type checks, and the tests related to the changed files |
| 2 medium | More than that, or more than one package | The full tests of the affected packages |
| 3 full | Dependencies, migrations and schema, build and pipeline configuration, infrastructure, any path the project lists as high risk, more than 40 files or 2,000 lines, or a release branch | The whole suite |

- **Say the tier.** Test evidence names the tier that ran and why. A tier 1 pass is not evidence for a
  change that needed tier 3.
- **Raise, never lower.** Anyone may ask for a higher tier. A small change with no related test runs
  the next tier up.
- **One result per commit.** The same commit is not tested twice at the same or a lower tier.
- **The code host's pipeline is the backstop, not the gate.** It checks that the local result exists,
  builds and deploys. Full suites and security scans run there on a schedule, not on every push.
- **A project is on test tiers once it has adopted them** by its own reviewed change. Until then its
  existing checks apply.

## in staging

- **A card cannot enter in staging without acceptance criteria on it.**
- The agent verifies every change against its acceptance criteria on pre-production.
- **By risk:** a change a user can see or touch (screens, flows, emails, payments) goes to a tester.
  Anything else moves on. When unsure, it goes to a person. The agent says which and why.
- Hand-off to the tester: assign them, comment with what to test and where, the acceptance criteria as
  a checklist, and a reminder (2 business days; flagged to the owner at 5).
- The tester sets **QA result**:
  - **Passed** → the tracker moves the card to ready for delivery and stamps the date.
  - **Failed** → the agent reads the reason and the unticked criteria, asks once if no reason was
    given, moves the card to ready to start as "returned from QA", and adds one to **QA returns**.
- **Dependencies hold here.** A story that depends on something still in flight cannot be marked ready
  for delivery until that thing is at ready for delivery or further. A story that something else
  depends on may go ahead alone if it is safe by itself.

## blocked

- Must carry a dependency link or a stated reason, an assigned person who can clear it, and a reminder date.
- A blocked card with no assignee is not allowed.
- Everything blocked, and for how long, is in the daily digest.
- When a dependency clears, the tracker wakes the agent and the card returns to where it was.

## Closing without building

- **Superseded:** close with the reason "superseded" and a link to the card that replaced it.
- **Not now:** that decision belongs in Intake, where a request waits in prioritized. A card already in
  Development is either worked, blocked, or closed with a reason.

## Features and their stories

- A feature's status follows its stories: in progress when the first starts, in staging when all are
  there, ready for delivery when all are done. The agent keeps the parent in step.
- A feature moves to Delivery as one unit, with its stories.
- "In order" is a dependency. "Together" is a shared parent. Grooming picks which. Two standalone
  stories that must ship together are placed under a parent.

## The legacy sweep (once, before go-live)

Before the new rules are switched on for a project, the agent checks every open card:

- Close what is already built, duplicated, moot or superseded, each with a reason.
- Correct wrong statuses.
- Attach ungrouped cards to a parent feature where they clearly belong; list what could not be placed.
- Resolve every deferred card: close with a reason, or return to backlog at low priority.
- Leave anything uncertain open, and list it for the operator.
