# Setting up a project

Written for the agent to carry out. It runs when a project is new, and again whenever a project is
found without part of its setup. Each tool's adapter says how a step is done in that tool.

**How far the agent goes.** Build whatever is missing without waiting to be asked, then tell the operator
what was created. A person is needed for exactly these, and the agent asks for all of them together,
at the start, so the rest can run without stopping:

- finishing each connection's sign-in or approval;
- inviting anyone outside the team, and sharing anything with a client;
- switching the project's automations on for the first time;
- anything that costs money, and hosting or domain changes.

Signing in and typing a password are never the agent's.

**Webhook addresses are the agent's to wire.** The agent creates its own webhooks and writes each
address directly into the tool that will call it (the tracker's rules, the error monitor's alert),
through its own connection to that tool. An address is a credential: it goes into that one setting and
nowhere else. Never into a file, a card, a comment, memory, a report or a commit, and never into any
chat except the one hand-off below.

Where the agent runner will not show the agent its own address, a person copies each one once and
gives it to the agent in the runner's own chat, on the machine that runs it, one address per message.
Never through a messaging channel the agent also listens on. The agent writes it into every rule
that needs it without repeating it, and reads the rules back. This is one of the things the agent
asks for at the start.

**Starting it.** A person starts a project's setup with one sentence to the agent: read `SETUP.md` in
the process repository and carry it out for this project. `SETUP.md` runs this page in five stages and
stops only for the things on the list above: answers to its questions, sign-ins, applying its
instructions, the webhook addresses, and the word to switch on.

## 1. Connections first

Nothing else can be built until the agent can reach the tools. That includes wherever the project is
hosted and deployed, and both model providers. List what the project needs and what is
already connected: the work tracker, the document store, the code host, the error monitor where the
project has one, and the API reference host where the product has an API. For each one missing, start
the connection and ask the operator to finish it. Confirm each is signed in to the right account and
pointed at this client before the first write.

## 2. Bindings

Create the client's Bindings page in the document store, under its team-only section, to the layout in
`templates/bindings.md`. Fill every line from what can be found (the repositories, the tracker, the
hosting, existing documents). "unknown" and "to decide" are valid answers; list them for the operator in
the report. Keep a local copy and refresh it on the daily sweep. The bindings are never kept in the
process repository.

## 3. Client page in the document store

Build the client page to the standard layout: Start here, Open questions, Sites, Requests, Releases,
Product with Decisions and Guides, and the team-only section. Existing pages are reorganised into the
layout, not kept beside it. The team-only section is set to private at the moment the page is first
shared with anyone outside the team. Where planning documents already live in a repository, the Product
pages are filled from there, and the repository stays the master.

## 4. Work tracker

Create the client's space from the project template. Check the three lists (Intake, Development,
Delivery) carry the standard lanes, fields, request form and rules, and build what is missing. Rules
that call a webhook are created switched off with a placeholder address until step 7. Record the people:
the client lead, the requesters and the testers, each named in the bindings; inviting them is the owner's.

## 5. Repositories

For each repository in the release flow: set it up for the development tooling; check it has
pre-production and main, and the release branch and tag convention; adopt test tiers by that
repository's own reviewed change; map its code paths to the sensitive areas and record the map in the
bindings. Record the deploy order across repositories.

## 6. Release and monitoring

- Release day, freeze and release check are in the bindings. The release identification standard
  applies; note in the bindings anything this client does differently.
- Error monitor, where the project has one: its alerts go to Development triage through a webhook.
- A heartbeat monitor for the daily sweep, so a sweep that stops running is noticed.
- API reference, where the product has an API: a workspace with staging and production environments,
  fed from a description generated from the code. Check nothing internal is exposed before publishing.
- Prototype hosting sits behind an email sign-in and is set up by the owner.

## 7. The agent

Assemble the agent's instructions and give it the link to the Bindings page. The instructions and the
automations hold pointers, not copies: the agent reads the process from the repository on every run,
so a change to the process reaches every project on its next run. Create its automations, all paused:
one per phase, the comment handler, the error-monitor handler, pipeline failures, the build runner,
the backstop, the release clock, dependency updates and the daily sweep. For each one
woken by a webhook, write its address into the matching rules from step 4 and the error monitor
from step 6, replacing the placeholder.

## 8. Prove it, then switch on

- Read back everything created.
- On a throwaway card, fire every rule and every webhook once, then delete the card.
- For a project with existing cards, run the legacy sweep (see the Development phase) before the new
  rules apply to them.
- Automations are switched on with the owner's yes. Where older scheduled automations exist, the ones
  being replaced are paused before the new instructions are applied, and removed after a clean week.

## 9. Report

The links to everything created, what could not be created and why, every "unknown" and "to decide"
left in the bindings, and the steps waiting on a person.
