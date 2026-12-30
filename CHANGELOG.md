# Changelog

What changed for someone who installs or updates. Decisions and their reasons are in
`DECISIONS-2026-12-16.md`.

## 2.2.0 (unreleased)

**Machine capacity.** Adaptive weighted host admission keeps provider usage budgets separate from CPU, memory, swap, disk and I/O pressure, with a shared FIFO, bounded telemetry freshness, recovery hysteresis and optional exact-project concurrency caps. `afp host-capacity` reports headroom; the explicitly wrapped foreground command takes a lease. An optional durable non-interactive lifecycle holds unresolved launches instead of reclaiming them on a crash.

**Existing projects.** `afp project reconcile` audits local repository enrollment on install/update and offers Convert, Defer or Exclude to an operator. Non-interactive reconciliation is report-only. Existing bot and tracker identities are preserved; optional Claude Cloud pilot preference is off by default and never launches cloud work.

**Scheduled work.** Opted-in registered projects using the existing hours precheck get an instantaneous host-pressure hold before the existing hours, provider-quota and hotfix decisions. A precheck is not a reservation. Unmanaged native chat, Run now, saved-session restore and other unwrapped paths remain outside this cooperative gate. No native app modification or automatic launch is part of this release. Native Codex everyday defaults remain at medium effort, while explicit independent QA stays high.

## 2.1.0 (2026-12-23)

**Releases.** A new install follows the `stable` branch, which moves only at a release. `afp update` says
which branch a clone follows; `afp update --channel stable` or `--channel main` changes it. Machines set up
before this keep following `main` until someone moves them.

**BMAD 7.**
- A project whose `skills-lock.json` names BMAD's own repository is recognised as BMAD 7: set-up adds no
  BMAD 6 skills, scaffold or review customization to it.
- In a BMAD 7 project the mandatory independent review is written into the skills' team files under
  `_bmad/custom` and accepted only when BMAD's own resolver finds it effective.
- The review is written the way each BMAD skill takes one today (review levels since BMAD 7.3, lens lists
  before), into `bmad-code-review` and every building skill a project has (`bmad-build`, `bmad-build-auto`,
  `bmad-agent-dev`).
- `afp project setup` lets BMAD install, update and upgrade itself. A repository with no BMAD is offered
  BMAD 7 (`npx -y bmad-method@7 install`; default yes), one with BMAD 7 is updated
  (`bmad-method update`), and one with BMAD 6 is offered the upgrade with no as the default. At a terminal
  BMAD's installer asks its own questions; with `--yes` or no terminal the answers are fixed and BMAD 6 is
  never upgraded. `bmad.version` is now an optional pin; unset means the latest release, no longer "off".
- A set-up that fails now exits non-zero and records nothing.

**Project skills.**
- `agentic-flow skills check` says whether a project carries and has committed its own skills.
- `agentic-flow skills own` makes a project's skills its own (links, or a copy with the licence notice).
- `agentic-flow skills machine check|retire|restore` deals with the machine-wide BMAD skill links.

**The machine guard.** `afp guard` lists what ended agent sessions left running and, with `--apply`, stops
it; `afp guard install` runs that every 10 minutes. Not installed by anything else.

**The banner.** The installer opens with the Agentic Flow banner; the logo is in the README.

**Fixes.**
- Set-up stays inside the BMAD generation it knows (`bmad-method@7`, the newest 7.x, when no version is pinned),
  and updates BMAD only when BMAD's files have no uncommitted changes (decision 157).
- `afp --version`. In the installer: answering `n` to a checklist is "none, and done"; the Python line says what
  the workflow needs (3.11); the workflow's link and command are created under the name `agentic-flow`.
- `afp hours --apply` and other first arguments starting with a dash were refused by the command line.
- Saving settings dropped any nested key named `version`.

**Tests.** The suites run on Linux and macOS for every pull request and nightly.
A nightly canary (`workflow/tests/canary_bmad7.py`) installs the latest BMAD and sets a repository up end to end, fresh and upgraded from BMAD 6.

## 2.0.0 (2026-12-21)

The development workflow (`workflow/`) moved into this repository; the npm launcher, the installer and the
process ship together.
