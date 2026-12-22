# Lane rules

Each row is one rule: a lane, what wakes the agent, what it does, who (if anyone) is waited on, and
where the card goes. "Tracker" in the Moves column means the work tracker moves the card itself with
no agent run. Lane names are the process's own; an adapter maps them to a tool's statuses.

## Intake

| Lane | Wakes the agent | Agent does | Waits on | Moves to |
| --- | --- | --- | --- | --- |
| new request | Card created | Moves it to in review | nobody | in review |
| in review | Same run | Checks the request is complete. Routes bugs and questions out. Asks the requester for anything missing | Requester, if info is missing | viability check, Development triage (bug), or closed out (answered question) |
| viability check | Entered | High-level check against the existing product. Tags sensitive areas and rates risk | The owner, only on a concern or High risk | prioritized, or closed out with a reason |
| prioritized | Entered, or the brief lane emptied | Orders by the form's priority. Flags ties. Pulls the top parent or standalone card that is not on hold when the brief lane is empty | Client lead, only for ties | discovery brief and PRD |
| discovery brief and PRD | Entered | Writes both, with a code review for dependencies and blockers. Picks the UX level | nobody | UX and mockups, or pending sign off |
| UX and mockups | Entered | Produces a UX spec or a prototype | The owner, only when a design canvas is needed | pending sign off |
| pending sign off | Entered, or reminder date reached | Posts the review page to the requester, assigns them, sets the reminder | Requester. The owner too when the request is over the size threshold or High risk | architecture and stories (Tracker, on approve), or back to the brief (changes needed) |
| architecture and stories | Entered | Writes the architecture and the stories as child cards | The owner, for High risk | ready for development |
| ready for development | n/a | n/a | n/a | Development backlog (Tracker) |

## Development

| Lane | Wakes the agent | Agent does | Waits on | Moves to |
| --- | --- | --- | --- | --- |
| triage | Card created or entered | Confirms, finds the cause, rates severity and risk, checks duplicates, decides, tells the reporter, writes the story | The owner for hotfix deploys when production is up, scope, priority, High risk. Reporter if info is needed | ready to start, closed, or backlog |
| backlog | Entered | Grooms with two independent passes, in priority order. Records dependencies. Splits large stories | Requester, only for missing information | ready to start |
| ready to start | Build runner (scheduled pull, and on entry) | Takes the next card whose dependencies are done | nobody | in progress |
| in progress | n/a | Builds test-first, opens a draft pull request | nobody | in code review |
| in code review | n/a | Independent review on a different model provider. Merges to pre-production on a clean approve | nobody | in staging, or in progress (rework) |
| in staging | Entered | Verifies against acceptance criteria. Sends user-visible changes to a tester | Tester, for user-visible changes | ready for delivery (Tracker, on Passed), or ready to start (Failed) |
| blocked | Entered, reminder date reached, or dependency cleared | Records the reason, links the dependency, assigns whoever can clear it | The assigned person | wherever it came from |
| ready for delivery | n/a | n/a | n/a | Delivery stakeholder review (Tracker; parent and standalone cards only) |

## Delivery

| Lane | Wakes the agent | Agent does | Waits on | Moves to |
| --- | --- | --- | --- | --- |
| stakeholder review | Entered, or reminder date reached | Assigns the requester with what to test and where. Cards with no requester skip this lane | Requester | ready for release (Tracker, on Accepted), or return to dev |
| return to dev | n/a | n/a | n/a | Development ready to start, high priority (Tracker) |
| ready for release | Entered | Merges the change into the week's release branch after the branch checks | nobody | approved for prod |
| approved for prod | The owner approves the release summary | Marks every card in the release. At the ship time: merges, deploys, watches, merges back | The owner, once per release | released, or in store review |
| in store review | Store decision | Records the outcome | The store | released |
| released | Entered | Tells the requester or reporter, resolves the error-monitor issue, closes the parent when its last story is out | nobody | closed |

## Scheduled, because they are time-based by nature

| Job | When |
| --- | --- |
| Build runner | Regularly, and whenever a card reaches ready to start |
| Release freeze and summary | Friday 5:00 PM |
| Release ship | Monday 8:00 AM, on approval |
| Dependency updates | Weekly, the day after the release |
| Daily sweep and digest | Once a day |
