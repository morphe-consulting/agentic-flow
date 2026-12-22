# Phase 1: Intake

A request comes in, is checked, prioritized, designed, signed off by the person who asked, and
broken into stories.

**Flow:** new request → in review → viability check → prioritized → discovery brief and PRD →
UX and mockups (if needed) → pending sign off → architecture and stories → ready for development.

## Human touchpoints

| Who | When |
| --- | --- |
| Requester | Answers missing-information questions. Signs off the review package, up to three rounds |
| Client lead | Breaks priority ties |
| The owner | Viability concerns. Questions the agent cannot answer. Requests over the size threshold. High-risk requests. Sign-offs stalled past 5 business days or three rounds. Prototypes that need a design canvas |

Everything else is the agent.

## The request form

Requesters are invited users of the work tracker, so the form does not ask who they are: the card's
creator is the requester. Two conditions make that hold: they are signed in when they submit, and
they have access to the Intake list. A card whose creator is the tracker's own bot account is held at
in review as "unknown requester".

**Required**
1. Give this request a short name
2. What kind of request is it? Something new / A change to something we already have / Something isn't working / A question
3. What do you need? Describe it in your own words
4. Why is it needed? What will it help you or your users do?
5. How important is it? Urgent / High / Normal / Low

**Only when "Something isn't working" is chosen**
- What were you trying to do, and what happened instead?

**Optional**
- Anything to show us? Screenshots, mockups, links or examples
- Is there a date you need this by? (a date picker, so the answer arrives as a date)
- Anything else we should know? For example what's driving the date, who it affects, or where in the
  app you saw it

**How every request form is built**
- A question whose answer is a date is a date field, never a text box.
- One question asks for one thing. A follow-up such as "tell us what's driving it" is not attached to
  another question; it goes into the single closing "Anything else we should know?" box.
- The requested date is its own field. It does not set the card's due date, which belongs to the
  reminder clock.

A **Requester** people field holds the real requester when someone files on another person's behalf.
The agent fills it from the creator on form submissions.

## in review

- Check every required answer is present and specific enough to act on. If not, comment to the
  requester with what is missing and assign them.
- Check for duplicates and overlap across Intake, Development and Delivery.
- **Something isn't working** → move to Development triage and tell the requester where it went.
- **A question** → answer it on the card if the code, documents or project pages allow. Assign the
  requester and ask them to reply "answered" or with a follow-up. "Answered" closes the card. No
  reply after 5 business days closes it with a note that replying reopens it. If the agent cannot
  answer, or the question is about product direction, price or policy, assign the owner; the owner's answer
  is posted and the same confirmation applies. If the question is really a request, say so, change
  the type and continue.
- Otherwise → viability check.

## viability check

- Can this be done within the existing product without reshaping it?
- Tag the sensitive areas it touches and rate the risk (`cross-cutting.md`).
- No concern and risk Low or Medium → move to prioritized.
- A concern, or risk High → assign the owner, who decides. Closing out with a reason is the owner's.

## prioritized

- The form's priority sets the order. Stories inherit their request's priority later.
- Two requests at the same priority are a tie: assign the client lead named in the bindings
  (the owner if none) to rank them.
- **Pull:** event-driven, one at a time. When the brief lane empties, or a card is prioritized while
  it is empty, pull the top card. Highest priority first, then longest waiting. Only parent and
  standalone cards are pulled, never a story. A card that carries the bindings' hold tag is skipped
  until the owner takes the tag off.
- **A waiting card does not hold the lane.** A card that is assigned to a person is waiting, not being
  worked, and does not hold the brief lane. The agent pulls the next card while it waits. When the
  answer comes, the waiting card is finished first.

## discovery brief and PRD

- Write the brief and the PRD in the document store, with a review of the code for dependencies and
  blockers. This is a deeper check than viability.
- Estimate the size.
- Re-rate the risk against the code that would be touched.
- Decide the UX level:

| Level | When | Produced |
| --- | --- | --- |
| None | Nothing a user sees changes | Nothing; the lane is skipped |
| UX spec | Changes inside screens and patterns that already exist | Flows, screen states and copy, with diagrams |
| Prototype | A new screen, a new flow, or changed navigation | A clickable prototype |

  State the level and why on the card.

## UX and mockups

- **Prototype: agent first, the owner when needed.** The agent builds a clickable prototype from the
  project's own styles and components with made-up data, phone-framed for mobile. If the owner or the
  requester wants more, the card is assigned to the owner to build a design canvas.
- Hosting and access rules are in `cross-cutting.md`.

## pending sign off

One sign-off covers the brief, the PRD and the UX together.

- Create one **review page** in the document store holding the brief, the PRD, the UX spec and a link
  to the prototype. The card links to that page, and the page links back to the card as the place to
  sign off. The requester reads in the document store and signs off on the card, never the reverse.
- Comment to the requester with the link, assign them, set the reminder (2 business days; flagged to
  the owner at 5).
- The card, not the page, carries the estimated size and any sensitive areas with their risk level.
- The requester sets the **Requester sign-off** field:
  - **Approved** → the tracker moves the card to architecture and stories and stamps the date.
  - **Changes needed** → the agent collects what to change, returns the card to the brief lane,
    revises and asks again. Three rounds, then it goes to the owner.
  - Withdrawn → closed out with the reason.
- Sign-off is on a version. Record on the card which version of the page and prototype was approved;
  prototype rounds are never overwritten.
- Silence is never approval.
- **The owner's OK is also needed** when the estimate is over the size threshold in the bindings
  (default 13 points across the request's stories), or the risk is High.

## architecture and stories

- Write the architecture and the stories. Stories are child cards of the request, created at backlog,
  each one a testable slice with acceptance criteria.
- Record dependencies between stories as real dependencies, with verified card ids.
- Mobile work is split from backend and web work, so it can be delivered in its own pass.
- Every agreed requirement has a story or an explicit deferral. Check this before the breakdown is
  called done.
- A High-risk request's architecture is assigned to the owner before stories are written.
- When all stories exist → ready for development. The tracker moves the request and its stories to
  Development.

## After Intake

The request card is the feature. It is never built directly; its stories are. Its status follows its
stories, and it closes when the last one is released, with a comment to the requester saying what
shipped.
