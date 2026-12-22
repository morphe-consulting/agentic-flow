# Agentic Flow: the delivery process

This folder is the master copy of how work moves from a request to a release. It names no tools.
Tools are described by the role they play; the current tool for each role is in `../adapters/`.
Values that differ per client are that client's bindings, kept in the document store.

Decided with Henderson on 2026-12-16. The reasoning and each decision are in `../DECISIONS-2026-12-16.md`.
Things not yet decided or not yet built are in `../OPEN-ITEMS.md`.

## The three layers

| Layer | Holds | Changes when |
| --- | --- | --- |
| `process/` | Phases, lanes, who decides what, rules | The way we work changes |
| `adapters/` | How one tool implements the process | A tool is configured differently, or swapped |
| The client's Bindings page (document store, team only) | One per client, to the layout in `templates/bindings.md` | A client's people, repos or thresholds change |

A bot's instructions are assembled from all three: the process, the adapters for the tools in use,
and the client's bindings. A change to the process is made here once and every project picks it up.

## Roles the process needs

| Role | What the process requires of it |
| --- | --- |
| Work tracker | Lanes (statuses), fields, parent and child cards, dependencies, a request form, comments with mentions, and pushing an event out when a card is created or changes |
| Document store | Pages that people outside the team can be given access to |
| Agent runner | Runs an agent when an event arrives and on a schedule, across more than one model account |
| Code host | Branches, pull requests, checks |
| Development tooling | Sets up a project for the process, runs the two blind grooming passes, picks and runs the test tier before a push, runs the independent review in a fresh read-only session, records merges and retires working copies |
| Error monitor | Reports production errors and tracks which release they belong to |
| Preview host and access gate | Hosts prototypes behind an email sign-in |
| API reference host | Publishes an API reference anyone with the link can read, fed from a description generated from the code, with staging and production environments. Needed only where a product has an API |

Before swapping a tool, check the candidate against its row. The lanes and rules move to any tracker;
the event wiring is built differently in each one.

## The phases

1. **Intake** (`intake.md`): a request becomes an approved, designed set of stories.
2. **Development** (`development.md`): stories and bugs become tested changes on pre-production.
3. **Delivery** (`delivery.md`): accepted changes ship in a weekly release.

`lane-rules.md` lists every lane with what wakes the agent there and what moves the card on.
`cross-cutting.md` holds the rules that apply in every phase.
`project-setup.md` is what the agent does to set a project up for the process.

## Principles

- **Push, not poll.** The tracker tells the agent runner when something happened. One daily sweep
  catches anything missed. Only work that is time-based by nature runs on a clock.
- **The tracker is the authority on status.** Local files hold evidence (grooming passes, review
  results, rework counts) and never status.
- **A card assigned to a person is waiting on that person.** An unassigned card is the agent's turn.
- **People decide with a field, not by dragging.** Approve moves the card with no agent involved;
  changes-needed wakes the agent to collect the reason.
- **Risk decides what stops, not category.** Every card is tagged with the sensitive areas it touches
  and rated Low, Medium or High. Only High stops.
- **Nothing waits silently.** Every wait has an owner, a reminder date and a place in the daily digest.

## Who this applies to

Every project where we deliver software for a client or for ourselves. Work of a different kind, such as
running marketing campaigns, is outside it.

Nothing in `process/` names a client or a tool. Client-specific material lives in the document store, on each client's team-only pages, never in this repository.
