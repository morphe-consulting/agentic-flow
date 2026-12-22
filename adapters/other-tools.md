# Adapters: other tools

## Document store = Notion

Structure built on 2026-12-17.

**Top level**
- **How we work** (`439647cbac0b816ba867fbb0df611fc7`): the readable copy of `process/`. Pages: 1. Intake,
  2. Development, 3. Delivery, Rules across phases, Lane rules, Tools we use today, Standards, Templates,
  Decision log, Open items. Created as a private page; the owner places it.
- **Clients** (`371647cbac0b812991aeca8e3ddae1ba`): one page per client.

**Each client page** (the Templates page under How we work is the reference)
1. Start here: how to send a request, tracker links, the current prototype. No repository links and no
   status. Directly under it:
   - Open questions: a plain table (not a database): Question, What we need from you, Asked, Answer.
     Direction-level questions only; a question about one piece of work goes on its tracker card.
     Answered questions move to Decisions. Empty shows "None right now". No separate questions page.
   - Sites: one row per site, with a Staging and a Production column, and a Development column
     before Staging where a site has a development environment the client can reach. Omitted where the client has no
     sites of ours to list.
2. **Requests** database: one entry per request. Three things only: the request (title), the documents
   to review (the entry's body: brief, PRD, UX, then architecture), and "Sign off here", the link to the
   tracker card. It also links to the release it shipped in. Sign-off happens on the tracker card,
   never here; status, requester, type, size, sensitive areas and risk level are not copied over.
3. **Releases** database: one entry per release. Milestones are release entries too. Properties: Version,
   Ship date, Status, Type, Release branch, Approved by, Approved on, Code host release.
4. Product: standing documents not tied to one request
5. Decisions
6. Guides: how-tos and anything the client acts on or reviews (next steps, drafts, costs, notes from
   meetings held with them)
7. Internal, alone under a "Team only" heading: the only thing hidden from the client. Holds Process
   deviations, research, internal meetings, working notes, repository links, archive.

Process deviations lives inside Internal because clients have not seen the standard process. It lists
only real differences from the standard. A default, a client setting or an undecided item is not a
deviation: those stay on the client's Bindings page and in OPEN-ITEMS.md.

**Rules for building a client page**
- Standard intro and the sections above, nothing else. Hand-written content is moved into its section.
- Requests and Releases headings hold only their database. No separate milestone table.
- Nothing is stated twice.
- Rewriting a page through the connector does not move its sub-pages, and a content rewrite does not
  change a title. Read the page back and check order and titles before reporting it done.

**Rules**
- A request entry carries no status. Status and sign-off live in the work tracker.
- Standards live once, under How we work. A client page records only its differences.
- Guests see everything except Internal. Restricting Internal is done by hand on each client page;
  the connector cannot change sharing. Whenever a client page is shared with a guest for the first
  time, Internal is set to private in the same sitting.
- Requesters need access to their client page. Sharing outside the team is the owner's to grant.

**Where the agents write, per client.** The client page and its Requests and Releases data sources are
listed on the client's Bindings page and on the team-only notes page in the document store, not here.

## Preview host and access gate = Cloudflare

- Pages publishes each client's prototypes repository on push.
- Zero Trust puts an email sign-in with a one-time code in front of every prototypes site.
- The same setup can serve frontend previews per change or per release branch.

## Code host = GitHub

- One branch per change from main; draft pull requests to pre-production; a weekly release branch
  named for its ship date.

## Error monitor = Sentry, uptime = Better Stack

- Sentry files production errors into Development triage and is told when a fix ships.
- Better Stack receives the daily sweep's heartbeat.

## API reference host = Postman

- One workspace per client. Published documentation is readable by anyone with the link, so clients
  and testers need no seat.
- One editing seat: The owner's. The agents reach Postman through its MCP server, added to each bot in
  the agent runner as a custom connector by URL (Postman is not one of the runner's built-in
  connectors). Postman's hosted server is at mcp.postman.com; the /minimal path is the small tool set
  and /mcp the full one. Sign in with OAuth as the owner where the runner supports it; otherwise an API
  key, which is a credential: never in a card, a document, a chat or this repo.
- Not yet tried: whether the runner completes Postman's OAuth sign-in, and whether the minimal tool
  set is enough to import a description and publish. Test on one bot before adding it to the rest.
- Each workspace has a staging and a production environment matching the client's Sites table.
- The agents import the generated API description; they do not edit requests or descriptions by hand
  in Postman.
- To set up per client: the workspace, the two environments, the API key on the runner, and the
  published link on the client's API page.
- Plans changed in March 2026: the free plan is one user with no team. Check the pricing page before
  adding a second editor.

## Model providers

- Claude builds; Codex reviews. Review always runs on a different provider than the build.
- Grooming: one blind pass on Claude and one on Codex (decided 2026-12-17), so the two sizes come from
  different models. Claude does the writing and building; Codex does one grooming pass and the code review.
