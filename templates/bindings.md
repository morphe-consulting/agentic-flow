# Bindings: <client>

Fill every line. "unknown" is a valid answer and means someone has to find out.

## People
- Owner (keeps the reserved decisions: releases, merges to main, High risk, money, access):
- Operator (runs the agent, gets the digest, answers day-to-day questions):
- Owner channel (where a reserved question is sent when the owner is not the operator):
- Client lead (breaks priority ties):
- Staging testers (user-visible changes):
- Paying client (yes/no, for capacity ranking):

## Work tracker
- Space, and the Intake, Development and Delivery lists:
- Webhook automations registered (Intake / Development / Delivery / Comment):

## Code
- Organisation and active repositories:
- Release-flow repositories (have pre-production and main):
- Deploy order across repositories:
- Code paths → sensitive areas:

## Thresholds
- Daily worker budget (optional ceiling; the pacer sets the number from usage left, hotfixes excluded):
- Business hours (default weekdays 8:00 to 18:00 in the project's time zone):
- The owner's OK needed above (points across a request's stories): 13
- Reminder / escalation (business days): 2 / 5
- Hold tag (optional; a card with it, or under a parent with it, is skipped by the backstop and the Intake pull until the owner removes it):

## Risk
- Extra sensitive categories:
- Fixed risk levels:

## Release
- Time zone for every time in this project (default America/Chicago):
- Release day and time: Monday 8:00 AM
- Freeze: Friday 5:00 PM
- Release check: automated tests with rollback | weekend release candidate | temporary environment
- Release identification standard (link):

## Mobile
- Has a mobile app (yes/no):
- Feature flags: none | simple table | vendor
- Test programme reviewers invited by:

## Sites
| Site | Staging | Production |
| --- | --- | --- |

## API
- Has an API (yes/no):
- Description generated from the code (yes/no):
- Reference workspace and published link:

## Prototypes
- Host: prototypes.<client domain> | <random name>.<Morphe domain>
- Sign-in allow-list:

## Documents
- Planning documents in the repository (path):
- Project page in the document store:
- Requesters have access (yes/no):

## Document store
- Client page:
- Requests and Releases data sources:

## Error monitoring
- Error monitor organisation and projects:
- Where each error-monitor project's alerts are filed (default: this project's Development list), and
  any mapping to a category field:
- Uptime, logs and the daily sweep's heartbeat:

## Agent
- Agent name, and the machine it runs on:
- Connections it has (tracker / document store / code host / error monitor / uptime / API reference):
- Hosting and deploy connections it has, and any it lacks (for example Cloudflare, Render, AWS):
- Automations registered and switched on:
- AI providers and accounts this project may use:

## Branches

- Pre-production branch:
- Branch-flow document (repository and file):
- Protected branch patterns:

## Dependency updates

- Dependency managers per repository:
- Intentional pins, and why:
- Standing authorization to push `chore/deps-*` branches and open draft pull requests (who, when):

## Comments

- Signature every agent comment ends with:
- Testers' tracker mentions:

## Cutover

- Cutover date (the day this project moved to event-driven automations):
- Legacy sweep (cards already in the lists before that date): not started / in progress / done

## Project rules

Rules the owner has given for this project only. Nothing here may loosen a rule of the process.

-
