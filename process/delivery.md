# Phase 3: Delivery

Changes that passed staging are accepted by whoever asked for them and ship in a weekly release.

**Lanes:** stakeholder review → ready for release → approved for prod → (in store review) → released.
Side lane: return to dev.

## Human touchpoints

| Who | When |
| --- | --- |
| Requester | Accepts or rejects in stakeholder review |
| The owner | One yes per weekly release. A separate yes for each store submission |

## stakeholder review

- The feature arrives with its stories; standalone cards arrive alone.
- **Cards with no human requester skip this lane** and go to ready for release: production errors,
  dependency updates, internal fixes.
- Hand-off: assign the requester, comment with what to test and where, set the reminder (2 business
  days; flagged to the owner at 5, who may accept in their place).
- **Web:** reviewed on pre-production.
- **Mobile:** reviewed in a test build (see Mobile below).
- The requester sets **Stakeholder acceptance**:
  - **Accepted** → the tracker moves the card to ready for release.
  - **Changes needed** → the agent collects the reason. The card goes to return to dev, and the
    tracker sends it to Development at ready to start, high priority. It counts as a rework round.
- **A rejected story returns alone.** Its feature waits in stakeholder review until it comes back, so
  the pieces still ship together.
- A request that goes beyond the acceptance criteria is new scope: recommend a new Intake request.

## ready for release

- Entering this lane wakes the agent. It merges the change into the week's release branch as its own
  merge commit, so any change can be reverted alone.
- Before adding a change: its branch holds only main plus the change; everything it depends on is in
  the release or already in main. Otherwise refuse and report.
- A feature spanning repos releases in order: services, then web, then mobile.

## The weekly release

Every time here, and every schedule and reminder in a project, is read in the project's time zone,
named in its bindings (US Central where none is named), wherever the agent's machine is.

| When | What |
| --- | --- |
| Friday 5:00 PM | **Freeze.** The release stops accepting changes. Anything accepted later goes into next week |
| Friday, at the freeze | The agent sends the owner the **release summary** as one item |
| Monday 8:00 AM | **Ship,** if approved |

**The release summary** lists what is in the release, what was tested, what is missing, and in their
own sections: cards tagged with sensitive areas (grouped by category, with risk level), cards that
skipped stakeholder review, and over-the-air mobile updates.

**One yes per release.** On approval the agent marks every card approved for prod. At the ship time it
merges to main, deploys, watches every run to the end, watches error monitoring for the day, and
merges main back into pre-production.

- **No approval by 8:00:** the release holds and the agent reminds. Approved by noon, it ships that
  day. After that it rolls to the next Monday.
- **A failed release:** if health checks fail after shipping, the agent rolls back to the last good
  release and tells the owner.
- **Release check** (per client, in the bindings): automated tests with rollback, a weekend release
  candidate on pre-production, or a temporary environment.

## Naming

The release branch and the card's release tag use the ship date. The version is assigned when the
release ships and written to each card's Version field. The release identification standard holds the
formats; the agent creates the tag.

## Mobile

- **Two passes.** Test builds point at production, so the backend and web parts of a feature are
  reviewed on pre-production and ship first. The app build is cut after that, reviewed in a test
  build, then submitted. The second pass runs about a week behind the first.
- **Feature flags.** New mobile features ship switched off in production and are turned on only for
  named reviewer accounts. Reviewers are invited to the stores' test programs, and use test accounts
  where the feature writes data. See `cross-cutting.md`.
- **Over-the-air updates ride the weekly yes.** They are listed under their own heading in the
  release summary and published Monday after the backend is live.
- **Store builds are a separate yes,** each time. Each build has its own Delivery card through in
  store review to released.

## released

- Comment on each card for whoever asked or reported: what shipped and where to see it.
- Resolve the error-monitor issue against the release, so it reopens as a regression if it returns.
- Close the Intake feature when its last story is out.

## Hotfixes

Outside the weekly rhythm. Production comes first; a rollback to the last good release counts as a
fix. After a hotfix ships, carry it back the same day into the open release branch and pre-production.

**A hotfix card reports as it goes.** From the moment a card is tagged hotfix, the agent comments on
the card at every step: started and the suspected cause; cause confirmed; fix in review; on
pre-production; waiting for the owner's go; deployed; verified in production. Each comment mentions
the person who reported it, the owner and the project's testers, says what happens next, and says when
the next update will come. If no step is reached within 30 minutes, the agent comments anyway with
where it is and what it is waiting on. A hotfix never goes quiet: a stuck hotfix says it is stuck and
why.
