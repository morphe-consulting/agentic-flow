# Adapter: work tracker = ClickUp

How ClickUp implements the process today. If the tracker changes, this file is rewritten and
`process/` is not. What has been built for a given client is recorded on that client's team-only pages in the document store.

## Structure per client

One space with three lists: **Intake**, **Development**, **Delivery**. A card moves between lists;
it is the same card throughout. Stories are subtasks of the request card.

## Lanes → statuses

| List | Statuses, in order | Change needed |
| --- | --- | --- |
| Intake | new request, in review, viability check, prioritized, discovery brief & prd, ux & mockups, **pending sign off**, architecture & stories, ready for development, closed out | Add "pending sign off". ClickUp limits status length; longer names were rejected before |
| Development | triage, backlog, ready to start, in progress, in code review, in staging, blocked, ready for delivery, Closed | Remove "deferred" once the sweep has emptied it |
| Delivery | return to dev, stakeholder review, ready for release, approved for prod, in store review, released | None |

## Fields to build

| Field | Type | List | Purpose |
| --- | --- | --- | --- |
| Requester | People | Intake | The real requester; filled from the creator on form submissions |
| Requester sign-off | Dropdown: Approved, Changes needed | Intake | Decision at pending sign off |
| QA result | Dropdown: Passed, Failed | Development | Decision at in staging |
| Stakeholder acceptance | Dropdown: Accepted, Changes needed | Delivery | Decision at stakeholder review |
| Sensitive areas | Multi-select (the nine categories plus client extras) | All three | What the card touches |
| Risk level | Dropdown: Low, Medium, High | All three | What stops |
| Rework rounds | Number | Development | Count of review rework; tags R1, R2, R3 mirror it |
| QA returns | Number | Development | Count of failed staging tests |
| Request type | Dropdown | Intake | From the form |
| Why needed | Text | Intake | From the form |

Existing and kept: Category, Version, Target.

**Notes from the first build (2026-12-17)**

- A space may already have a number field for the rework count under another name; use it, do not
  add a duplicate.
- The form's date question uses its own Date needed field, not the card's due date (the reminder clock
  uses due dates). Its answers need three more Intake fields: What happened (text), Date needed (date),
  Anything else (text).
- The field rules do not check which lane the card is in when the field is set.
- "All immediate subtasks resolved" counts a subtask at ready for delivery or Closed, so a feature whose
  stories were all closed without building also moves.
- Nothing moves stories with their parent inside Delivery.
- Tested on throwaway cards: sign-off Approved, QA Passed on each of two stories, the parent rule and
  the move to Delivery, and Accepted all behaved as designed.

## The form

The space template comes with a "Project Intake Form". Rename it to "Intake Form" and rebuild it to
the questions in `process/intake.md`; forms support showing a question based on an earlier answer.

Requester identity: a signed-in workspace member is recorded as the card's creator. A submission from
a browser that is not signed in, or from someone without access to the list, is recorded as created by
ClickBot. Test with one invited client user before relying on it. ClickUp has a workspace-wide setting
that requires sign-in for forms.

## Automations

**In the space template**

| Where | Rule |
| --- | --- |
| Space | Comment added (including threaded) → call webhook |
| Intake | Status → ready for development → move to Development at backlog |
| Development | Status → ready for delivery → move to Delivery at stakeholder review. **Change: limit to tasks, not subtasks,** so stories wait for their feature |
| Delivery | Status → return to dev → move to Development at ready to start, priority high |

**To build, per list** (one webhook address per phase)

| List | Trigger | Action |
| --- | --- | --- |
| Intake | Task created | Call the Intake webhook |
| Intake | Status changes to an agent-owned lane | Call the Intake webhook |
| Intake | Requester sign-off = Approved | Status → architecture & stories |
| Intake | Requester sign-off = Changes needed | Call the Intake webhook |
| Development | Task created | Call the Development webhook |
| Development | Status changes to triage, backlog, in staging, blocked | Call the Development webhook |
| Development | QA result = Passed | Status → ready for delivery |
| Development | QA result = Failed | Call the Development webhook |
| Development | Task unblocked | Call the Development webhook |
| Development | All immediate subtasks resolved | Status → ready for delivery (on the parent) |
| Delivery | Status changes to stakeholder review, ready for release | Call the Delivery webhook |
| Delivery | Stakeholder acceptance = Accepted | Status → ready for release |
| Delivery | Stakeholder acceptance = Changes needed | Call the Delivery webhook |
| All three | Due date arrives | Call that phase's webhook (the reminder clock) |
| All three | Assignee removed | Call that phase's webhook (the hand-back after a person answers) |

Confirmed available in this workspace's automation catalog on 2026-12-16: triggers for task created,
status changed, custom field changed, due date arrives, all immediate subtasks resolved, task
unblocked, comment added; a "triggered by" condition; a call-webhook action.

## Building the rules through the connector (read before creating any)

Checked against two projects. Getting these wrong produces rules that look right and misbehave.

- **A rule that reacts to one field is built on that field's own trigger.** The trigger type is
  `cf_<field id>`, with the condition `{"after": ["<option id>"]}` and the input
  `{"trigger_on": "ALL", "cf_trigger_advanced_options": {"on_task_create": false, "on_task_update": true}}`.
  Never the general `custom_field` trigger with a `field / op / value` condition: that one fires on a
  change to any field while the value still holds, so "sign-off Approved" would pull a card back to
  architecture and stories every time another field on it was set.
- **The move from Development to Delivery fires for tasks only** (`trigger_on: "TASK"`), so stories
  wait for their feature. The connector can change this on an existing rule with `automation.update`
  by sending the trigger again with the same condition.
- **A webhook step's placeholder address must be on a public host**, or the rule is rejected.
- **Every rule a decision field needs is switched on together**: Approved, Passed and Accepted move
  the card with no agent involved, and are as much part of a phase as its webhook rules.
- **A lane added after a move rule was built does not need adding to that rule's status map.** The
  map only matters for the status a card is in when it moves, and the Intake rule moves cards from
  ready for development. The connector refuses map edits; that is not a gap.
- **Closing a parent's last open subtask fires "all subtasks resolved", whatever the reason.** Closing
  a story as superseded or duplicate pushes its parent to ready for delivery, and on into Delivery.
  Straight after closing a last open child for any reason other than done, read the parent and put it
  back where it belongs, with a comment.
- **Delivery has no blocked lane, on purpose.** A Delivery card that is waiting stays in its lane,
  assigned to whoever it waits on, with a reminder and a comment saying why.
- **After building, read every rule back** and check the trigger type, the condition, the scope and
  that it is on or off as intended.

## Known limits

- No native rule moves a parent when one subtask starts. The agent rolls the parent's status up.
- The connector refuses automations that move cards between lists ("Needs Status Map", error
  AUTO_132); those are built in the ClickUp app, by the operator or by a Claude session with a browser
  signed in to ClickUp. The three, each built in the list it triggers from:
  1. Intake: status becomes *ready for development* → move to Development, landing in *backlog*.
  2. Development: status becomes *ready for delivery* → move to Delivery, landing in *stakeholder
    review*. Tasks only, not subtasks.
  3. Delivery: status becomes *return to dev* → move to Development, landing in *ready to start*, and
    set priority High.
  In the app: the list → Automate → Add automation → trigger "When status changes" → action "Move to
  list", then map every status in the source list to its nearest one in the target.
- Lists created from a list or folder template through the API (create list from template) can carry
  the template's automations with the `automation: true` option. Prove each move with a card before
  relying on it: a copied rule may still point at the template's lists.
- A webhook address is a credential. The agent writes its own addresses into these rules through its
  tracker connection (`automation.update`, the webhook step's `endpoint`), and nowhere else: never a
  file, ticket or chat. Rules are built switched off with a placeholder address on a public host
  (the tracker rejects an address that does not resolve), then the agent replaces the placeholder.
- Reading a rule back (`automation.get`, `automation.list`) returns its webhook step's full `endpoint`.
  When you read back anything that holds an address, key or token (a tracker rule, an automation, a monitor), never print it. Report only whether it is a placeholder or set, and whether its host is the expected one. If a tool prints one anyway, say so at once and ask the operator to rotate it. Two bots printed an address this way during setup before this rule existed.
- So once addresses are wired, do not list or get the rules to check them: the connector returns the
  endpoint whatever you ask for, and it lands in your session. Check the wiring by firing it instead:
  move a throwaway card through each list and confirm each phase automation woke. Check triggers and
  on/off state before the addresses go in, while the rules still hold placeholders.
- Dragging cards cannot be prevented without stricter roles; the process handles drags instead.
- The agent acts as the operator's ClickUp user, so the activity log shows that person's name for agent actions.
