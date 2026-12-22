# Code host: GitHub

## GitHub Enterprise on its own host

A repository on GitHub Enterprise with its own host (a `<name>.ghe.com` address or a company domain) is
out of reach of the agent runner's GitHub connector, which signs in to github.com. Where that is so:

- The agent uses `gh` with `--hostname <host>` for everything on the code host, signed in with the
  account the enterprise issued. Check which git remote points at that host; it is often not `origin`.
- Pipeline failures cannot wake on a failed run. Build that automation on a schedule instead (every
  30 minutes, 7 AM to 7 PM) to check recent failed runs with `gh`, and record on the Bindings page that
  pipeline failures are polled for this project, not pushed.
- A custom MCP server for the host adds actions the agent already has through `gh`, not events, and
  needs a stored token. Do not add one for this.
