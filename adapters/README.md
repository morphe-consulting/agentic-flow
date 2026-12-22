# Adapters

`process/` says what happens; an adapter says how one tool does it. The team's tools today:

| Role | Tool | Adapter |
| --- | --- | --- |
| Agent runner | Orca | `agent-runner-orca.md` |
| Work tracker | ClickUp | `work-tracker-clickup.md` |
| Code host | GitHub (and GitHub Enterprise) | `code-host-github.md` |
| Development tooling | agentic-flow workflow | `dev-tooling-agentic-flow.md` |
| Document store, error monitor, uptime, API reference, previews, model providers | Notion, Sentry, Better Stack, Postman, Cloudflare, Claude and Codex | `other-tools.md` |

## Using a different tool

1. Choose it when `./install.sh` (or `afp install --reconfigure`) asks. The installer starts
   `adapters/<role>-<tool>.md` for you.
2. Write that file to the same headings as the adapter it replaces, so a bot can carry out every
   step in `process/` with the new tool: where things live, how each lane, rule or event is built,
   what the tool cannot do and the workaround.
3. Open a pull request. Until it is merged, bots on your machine cannot use that tool for that role.

Two things are wired to the current tools in code, not only in adapters:

- The hours gate's hotfix exception and the "nothing changed" precheck read the work tracker. Both
  support ClickUp today (`scripts/precheck_hours.py`, `scripts/precheck_clickup_changed.py`). With
  another tracker the gate still keeps to business hours; hotfixes wait for them.
- The pacer reads usage from the agent runner (`scripts/pace.py`, Orca's `account list`).
