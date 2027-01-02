# Executable terminal

Run `agent` in a project. Once the managed startup block is installed in `~/.zshrc`,
new interactive terminals open the router automatically.
SSH/Termius continues using the Mini's existing tmux setup. Local `agent` launches
its own tmux session when needed. Detach with Ctrl-B then D; reconnect using `tm ls`
and `tm <session-name>`. `/exit` returns to the shell. Scripts, noninteractive SSH
commands, and nested coding-agent shells do not automatically enter the router.

```text
agent> /project ~/code/clients/my-project
agent> Why does this redirect fail?
agent> /build Fix the redirect with acceptance tests
... isolated grooming and reconciliation ...
[tests]> /loop
... red tests → implementation → checks → independent QA ...
[dev_complete]> /status
```

The interface supports read-only questions, explicit BMAD discovery, and gated
implementation. `/discover` starts a planning task that can save documents.
`/build` starts a task with audited planning before two fresh readiness reviews.
During discovery or a rejected build, the conversation keeps its task ID, original
intent, decisions and review evidence. Ask for a story or revise the premise in the
same conversation; narrative drafts use allowed planning/spec roots. If a requested
implementation-artifact directory is forbidden, the agent explains the allowed draft
path and carries it into review. A bare `/build` asks what you want built.

You can also start with an affirmative `build …`, `please implement …`, or
`I want to build …`. Questions, quoted or negative requests stay conversational.
Say `proceed`, `continue`, or `go ahead` to advance one eligible gated step.
These are shortcuts for the same preparation and /next gates, not blanket approval.
An initial readiness refusal can return to review after audited requirements revision;
An owner-declined scope can likewise be revised and reviewed again.
QA rework limits, HALT_REWORK and integrity stops still require `/regroom NOTE`.
Ordinary discussion during build preparation/recovery can save planning documents;
other questions remain read-only. Explicit planning commands can include quoted
replacement text or constraints such as “do not implement anything.” A negated,
quoted, reported, or interrogative command stays conversational. Once a build is
complete or accepted, a new build request creates a new task and retains the completed ledger.

## BMAD discovery and party mode

```text
agent> /project ~/code/my-project
agent> /discover Help me explore a customer onboarding product
agent> /agent Winston
agent> /party --installed
agent> Challenge our assumptions together
agent> /bmad bmad-prd Turn the agreed requirements into a PRD
agent> /build Implement the first bounded feature from that PRD
```

`/agents` lists installed BMAD roles. `/agent Mary`, `/agent pm`, and full installed
agent skill names select the real shared skill and the selected project's layered
customizations. `/bmad SKILL [intent]` invokes a supported discovery workflow;
`/bmad-prd ...` and `/bmad-agent-analyst` are also accepted. Follow-up messages stay
in the active discovery workflow. Switching roles or parties starts fresh provider
persona sessions and preserves the shared discussion and saved task history.

`/party` follows BMAD's configured default party. `/party --installed` brings all
installed agents into the room. `/parties` lists named groups, and `/party GROUP`
(or `--party GROUP` / `--group GROUP`) selects one, including a group named `all`.
BMAD's actual party skill supplies the conversation structure, scenes, custom
personas, open casts, and per-party memory. Follow its interactive discussion until
you choose to leave or switch. `--mode session|auto|subagent|agent-team` overrides
the configured mode; BMAD falls back to session mode if the requested mechanism is
unavailable. Session mode voices the participants in one model context; it is not
independent-agent QA. Native agent-team capabilities remain provider dependent.

Supported workflows include brainstorming, product briefs, PRDs, PRFAQs, specs,
UX, architecture, epics/stories, deep research, idea critique, elicitation and
artifact review. Implementation workflows use `/build`. Party authoring may save
only its two `_bmad/custom/bmad-party-mode[.user].toml` override files. Agent menus
that propose other project-instruction/configuration changes are outside discovery.

Discovery preserves native tools, permissions and hook trust so BMAD can use its
references, research and memory scripts. Planning files may be written beneath the
project's configured output, planning, knowledge, and selected workflow output
roots. Generated sprint status and configured implementation/test-output subtrees
are excluded. Narrative artifacts use Markdown, text, HTML, SVG or CSV. General
JSON/YAML files are excluded; BMAD `stories.yaml` is permitted beneath its configured
spec output root when its sibling SPEC kernel exists. The two party override TOML
files remain the explicit configuration exception. External or project-wide output roots, unresolved variables, and
writable symlink paths are rejected. Discovery works without Git; `/build` still
requires a Git project with a HEAD and branch. On an uninitialized project,
`/discover` offers the shared BMAD setup. Select an actual project first; the home
and `~/code` container folders cannot start discovery or builds. Developing the
shared toolkit itself uses an isolated checkout.

A complete bounded project-file scan audits every discovery turn. It skips VCS,
dependency and cache directories (`.git`, `node_modules`, `__pycache__`, `.venv`,
`venv`, `.cache`), with limits of 20,000 entries and 256 MiB of file contents.
Unreadable or over-limit scans stop work. This is detection after native tool use,
not a filesystem sandbox: it cannot prove containment of external actions or
transient edits restored between scans. Native permission controls still apply.

Interrupted turns preserve their request and pre-turn snapshot. `/reconcile NOTE`
rescans that evidence, requires unexpected source/status/config edits to be
restored, records your inspection, and accounts for the interrupted request without
replaying it. A note cannot waive unresolved changes. Resume discussion with a new
message after reconciliation. Saved artifact hashes and executable modes must still
match before `/build`; if an artifact changed separately, continue discovery to
refresh the evidence first. Full discussion and discovery provenance remain in the task record;
the model receives recent discussion and artifact references, so record lasting
requirements in the planning documents before handoff.

`/next` advances one implementation stage; `/loop` advances the same gated stages
until QA passes, a gate stops work, or the 12-stage safety bound is reached. It is
not an alias for raw `bmad-loop run`. Native `bmad-loop` remains available with its
own readiness, sprint, and lock rules.

## Commands

- `/new TEXT`: a separate question task.
- `/discover [TEXT]`, `/agent NAME`, `/party [GROUP]`: BMAD planning and discussion.
- `/build [TEXT]`: prepare a managed build, retaining identity when continuing discovery or revising an active build.
- `/next`, `/loop`: advance the current implementation.
- `/tasks`, `/resume ID`, `/status`: find saved work and inspect progress.
- `/project PATH`: switch project; locks prevent two routers owning the same root.
- `/reconcile NOTE`: record inspected progress after possible partial actions.
- `/regroom NOTE`: record the owner’s root-cause/split/discovery resolution and
  restart grooming. Lifetime rework and prior evidence are retained.
- `/accept`: record deployment and owner acceptance/retrospective evidence after QA.
  This records evidence; it does not deploy, merge, or verify the truth of a claim.
- `/exit`: return to the shell. `agent --help` prints command help.
- `agent --doctor`: inspect installed clients, Codex auth/hooks, and local routing.

## Routing and independent review

Ollama estimates effort. Defaults use `llama3.2:3b` at loopback port 11434, matching
the executive team's code defaults without loading its `.env` or business tools.
`LOCAL_LLM_BASE_URL` and `LOCAL_LLM_MODEL` override these. Ambiguous/unavailable local
classification uses high effort. Grooming and independent QA use high effort;
implementation uses the task classification. Highest-tier models are not selected
silently.

Claude is preferred for implementation; Codex is the fallback for authentication,
quota, and recognized provider availability failures. Models are configurable with
`EXECUTABLE_CLAUDE_SIMPLE|STANDARD|HARD` and
`EXECUTABLE_CODEX_SIMPLE|STANDARD|HARD`. Codex models/efforts are checked against the
logged-in account's catalog. A provider failure after possible tool actions stops
for reconciliation rather than replaying those actions automatically. Cooldowns
last two minutes. Both providers unavailable means saved work awaiting retry.

Related requests retain task history and provider-specific sessions. `/status` shows
readiness reasons, planning paths, the next action and the durable evidence path.
After restarting, `/tasks` and `/resume ID` recover the same original intent and both
review reasons. Long histories stay on disk; providers receive bounded valid
structured context with retained evidence paths and explicit truncation metadata.
Blind grooming receives a separate requirements/artifact manifest under the private
state planning directory; this manifest excludes dialogue, provider sessions and review
results. Git-ignored planning artifacts are still verified independently of source scope. Interrupted requests stay pending
until reconciliation; they are never automatically replayed. Switching
providers sends bounded task/phase context and requires the new agent to inspect
the current project. This is a handoff, not transfer of provider-internal reasoning.

QA runs `qa-runner.cjs`: a fresh Codex and a fresh Grok high-effort pass (both must approve), each replaced by a fresh Claude/Opus high-effort
session only on that provider's availability failure. (The engine's own claude/codex implementation routing is unchanged.) Claude QA exposes only Read/Glob/Grep;
review prompts need exact diff and test evidence. The terminal supplies its captured
before/after diff. `CODEX_MODEL_VERIFY` and `CLAUDE_MODEL_VERIFY` override review
models. Rejection, malformed output, or missing evidence cannot become approval by
switching providers. Reviewers never resume the developer's session.

The native BMAD `executable-review` profile also routes its coordinator Codex-first
with Claude availability fallback. That coordinator may write BMAD's required
review artifacts; its inner independent code QA uses the read-only runner. The
wrapper owns native lifecycle signals so child QA cannot prematurely complete a
parent loop.

## Enforced boundaries and readiness

The terminal persists grooming evidence, failing acceptance-test hashes, passing
check snapshots, review decisions, and rework. Three rejected reviews in a groomed
cycle return the item to discovery. A new cycle requires a recorded owner resolution
and new grooming; provider switches never reset the counter. Changes to acceptance
tests or work outside groomed scope stop progression. QA approval is tied to the
checked file snapshot. Human inspection still matters: a nonzero test exit alone
cannot prove the intended acceptance failure, so the red gate asks for confirmation.

Red-test evidence is bound to the exact test contents, command, and workspace
snapshot captured before execution. Changes during execution, confirmation, or
resume return the task to discovery. Snapshots also include executable permissions;
mode-only changes are checked against scope and included in QA evidence. Older task
records without that metadata remain readable, but require a newly groomed task
from an inspected baseline before implementation can continue.

State lives privately under `~/.local/state/executable-workflow`, outside project
source control. It includes task prompts, code evidence, and tool/phase summaries.
The work tracker is the authority on story status. The native BMAD sprint-status writer
remains the only writer of the local sprint-status file, which mirrors the tracker; the
terminal ledger records execution evidence and does not rewrite legacy schemas.
Direct native CLI use follows the same shared policy but does not run through the
terminal's state gates. Existing project guards continue to apply.

Claude loads user/project/local settings and the coding preset, including native
skills and hooks, with an interactive tool permission callback. Codex uses App
Server in the project with native settings and approval requests. Review/trust new
Codex hooks through native `/hooks`; the router does not bypass hook trust. Unknown
approval request types are refused rather than silently allowed. Native CLI remains
the escape hatch for UI features this terminal does not expose.

Dependencies: Node 20+, Python provisioning dependencies, Git, Claude/Codex clients,
and the Claude Agent SDK installed with `~/code/exec-team`. tmux provides live
session persistence. No Telegram token, business `.env`, or separate API key is
loaded by the router.

References: [Codex App Server](https://learn.chatgpt.com/docs/app-server) and
[Claude SDK configuration](https://code.claude.com/docs/en/agent-sdk/claude-code-features).

## Merged worktree cleanup

Both Claude and Codex use `agentic-flow worktree-cleanup --dry-run`
(the default), then the same command with `--apply` after recording merge evidence.
The shared Node evaluator resolves beside manage.py; installed launchers resolve
that source directory, POLICY.md and TERMINAL.md. Report retained reasons and receipt
paths. An active checkout or parent session/lock defers removal; leave the checkout
and close the session normally. No session is terminated by cleanup.

Service, native CLI and Telegram all load the same owner-owned host file:
`~/.local/state/executable-workflow/worktree-cleanup-config.json`. An explicitly
configured `WORKTREE_CLEANUP_CONFIG` selects another owner-owned file. Its schema is
`{version:1, enabled:boolean, settings:{repositories, auditDir, stateRoots,
stateRootsComplete, jobsDirs, maxCandidates}}`. The file must not be group/world
writable. Missing configuration disables apply. `WORKTREE_CLEANUP_ENABLED=0` can
also disable; an environment variable alone cannot enable cleanup. Host configuration
is a deployment artifact, never task-generated input. `--config FILE` is an explicit
operator-only configuration override; `--config-stdin` is the service adapter interface.

The repositories and worktree folders cleanup may ever touch are the owner's own list, in a second
owner-owned file that must not be group/world writable:
`~/.local/state/executable-workflow/worktree-cleanup-allowlist.json`
(`WORKTREE_CLEANUP_ALLOWLIST` selects another). Nothing is built into the code, so without this file
cleanup has nothing it may remove.

```json
{ "version": 1, "repositories": [
  { "path": "products/widget", "github": "ExampleOrg/widget", "default": true,
    "roots": ["products/widget/.claude/worktrees", ".worktrees/widget"] }
] }
```

A path is absolute, starts with `~/`, or is relative to the code root (`~/code` unless
`EXECUTABLE_CODE_ROOT` is set). An entry marked `default` is used when the host file names no
repositories of its own. Adding to this list is the owner's decision, made by hand: it is never
task-generated input.

New worktrees go under `~/code/.worktrees/<name>/` (or the repository's
`.claude/worktrees`). A sibling placed directly beside a repository in its parent folder is never a
candidate, because a root may not contain its repository. Up to 20 repositories may be selected.

Only direct registered children of the selected roots are candidates. Paths resolve
from the host home directory. Persistent owner configuration selects a nonempty,
unique subset of the list's exact path/GitHub pairs and may narrow each tuple's roots.
Crossed identities, alternate paths, parent roots, empty roots and duplicates are
rejected. Missing-config disabled behavior is unchanged; the list does not enable cleanup automatically.

### Retirement evidence

A clean, inactive candidate qualifies through exactly one kind of evidence, recorded
in its receipt (`evidence.kind`; absent means merged PR):

1. **Merged PR** (unchanged): a merged, same-repository PR whose head is the
   checkout's exact HEAD, 24 hours after merge, with the merge commit on the
   freshly fetched destination.
2. **Ancestry** (`kind: "ancestry"`): no merged PR matches (or the checkout is
   detached), but HEAD is already contained in the freshly fetched default branch
   (`defaultBranch`, default `main`) and the registration is at least 72 hours old.
   This covers detached review/verification checkouts, local merges and squash
   merges whose PR head was rewritten. Nothing unique is lost; branches are kept.
3. **Pushed** (`kind: "pushed"`, opt-in per repository with
   `retirePushedAfterDays`, an integer from 7 to 365): a branch that is not merged,
   whose exact HEAD is contained in its freshly fetched `origin/<branch>`, has no
   open PR, and whose HEAD commit and registration are both older than the window.
   The local branch is kept, so `git worktree add <path> <branch>` restores it.
   Without the setting, unmerged checkouts are always retained.

Ignored content may only be regenerable caches: any `node_modules/`,
`__pycache__/`, `.pytest_cache/`, `.turbo/`, `.next/`, `.parcel-cache/`, `.cache/`,
`coverage/` directory, root `tmp/` and `log/`, and `.DS_Store`. Other ignored
files (`.env*`, local data, notes) retain the checkout. Symlinks are allowed only
when tracked (a clean status proves they match a commit), or inside a cache with a
relative target that stays in the checkout and lands in a cache or a tracked
directory (pnpm store and workspace-package links). Absolute, escaping, or
file-targeting cache links, nested repositories and special files retain.

To retire worktrees for some repositories only, the owner selects only those tuples (or a
subset) in `settings.repositories`; unrelated repositories are not traversed. Preserve enablement and all other host settings, including complete
state/job-root coverage. Runtime installation follows test-first verification and
fresh independent approval of the exact delta. Recheck live baseline hashes,
launcher resolution and absence of active sweeps/removal children before installing;
save the old/new hashes and a recoverable runtime/configuration backup, then read
back the persistent owner file. Use canonical `--dry-run` and `--apply`, preserving
candidate inventories, retention reasons and receipt paths as separate release
evidence. Incomplete inspection (including ENOBUFS), dirty, unmerged, locked, active
or unknown worktrees remain retained; never use manual or force removal, clear
locks, terminate sessions, or discard branch/task/job/sprint history.

CLI task JSON is read completely with a task-only 8MiB byte ceiling. The reader
uses a nonblocking, no-follow descriptor, rejects nonregular files, bounds each
read (including the extra byte used to detect growth), and checks descriptor/path
identity, size and modification metadata before strictly decoding UTF-8 and parsing
the entire record. These checks conservatively compare observed metadata; they are
not an atomic guarantee against changes after the check. Later cleanup guards
remain required.
Parent symlinks, replacements, changes, unreadable files, malformed JSON/schema
and records above 8MiB retain the checkout, even for unrelated projects. Accepted
records still undergo every ownership and process check; saved running flags do
not establish live process state. Generic JSON evidence keeps its existing 2MiB
limit. Task bytes are never compacted or changed. The writer is unbounded, so this
is a bounded accommodation and does not support every possible writer snapshot;
larger records remain retained for separate work.

Expansion needs reviewed source configuration and owner approval. The host owner confirms every CLI state
root before setting `settings.stateRootsComplete:true`. Include the standard
`~/.local/state/executable-workflow`, any EXECUTABLE_STATE_DIR override, and every
known launcher override. jobsDirs must cover EXEC_TEAM_DATA_DIR when set. State/job
and audit paths are explicit absolute paths. maxCandidates is 1..25. Service and
native defaults come from the shared loader; the Exec Team script's `--print-config`
shows its actual resolved configuration without requiring Telegram credentials.

Ownership and recovery are fixed per repository, independent of auditDir, environment
and invocation configuration. Resolve the canonical Git common directory with
`git -C <repository> rev-parse --path-format=absolute --git-common-dir`.
Its `executable-workflow-cleanup/` directory contains `sweep.lock`, `receipts/` and
`cursor.json`; there is no public override for these safety paths. The lock records
version1, PID, token and canonical common directory. Every overlapping configuration
of that repository must acquire this same lock and validate this same recovery history.
auditDir is report-only; changing it cannot bypass ownership or interrupted receipts.

Receipts outside removable worktrees retain identity/generation and every attempt's verified
PR/head/base. A failed final check records `cancelled-before-remove` and may be retried.
An attempted but uncertain removal keeps `prepared` evidence and blocks that generation;
a later absent checkout is reconciled without replay. Reusing a registered path creates
a new identity receipt and keeps previous history. A deletion followed by audit-write
failure reports `removed-with-error`, never retained. latest-report.json and service
logs expose bounded per-candidate reasons and receipt paths. Dry-run may update audit/
cursor state and fetch into a unique cleanup-owned temporary ref, but never modifies
FETCH_HEAD or remote-tracking refs. No disk savings are claimed.

### Ownership-verified crash recovery

Cleanup never steals a sweep lock. The actual lock is `<canonical Git common dir>/executable-workflow-cleanup/sweep.lock`, never auditDir/sweep.lock. For a lock left by a crash, an operator first
disables the host setting and stops every configured scheduler/CLI invocation. Save
the lock's exact path, inode, device, PID, token and content with the relevant receipts.
Verify on that same host that the recorded PID is gone (PID reuse, permission failure
or unavailable process evidence is ambiguity), that no cleanup/Git removal child is
still running, and that the lock inode/token/content have not changed. Reconcile all
prepared receipts against actual registration and filesystem state without replaying
removal. An extant uncertain checkout stays retained for manual inspection.

Only after those ownership checks may the operator archive that exact stale lock
outside its active name, preserving the evidence, then run dry-run and re-enable the
host. A changed identity or any uncertainty stops recovery; do not delete arbitrary
locks, rewrite task history, terminate sessions, or automate this procedure.

Git removal has no inspection timeout and the service drains its active child on
SIGTERM/SIGINT. The operating system can still force-kill it: configure launchd's
ExitTimeOut appropriately for the host, and guarded restart/install procedures must
refuse an active sweep. Never restart through an active removal just because the
application has a graceful handler. Native processes can start after the last check;
process inspection remains a snapshot, not universal coordination. Incomplete process
records or inaccessible/oversized evidence retain the checkout. The typed lsof snapshot
must include a resolved absolute cwd for every process and resolved absolute names for
every filesystem-backed record; socket-only or unresolved-name records are incomplete.
Darwin CHAN records are recognized only with a nonempty uppercase UUID, an unsigned
decimal port in brackets, and a mandatory space followed by the emitted flags:
optional monitor-tx, monitor-rx or monitor-tx-rx (optionally -no-copy), then optional
exclusive, then optional user-packet-pool. A flagless name retains its trailing
space. This grammar follows Apple's dchannel.c at lsof commit
b23f1e74e06a02504927d3d867aad062e1bcffba; lookup errors, empty/missing names,
unsupported flags and trailing garbage retain the checkout. Channel recognition
does not establish inactivity or authorize removal: every process still needs cwd
coverage and all subsequent filesystem records and cleanup safeguards are checked.
Other incomplete Darwin records can still cause conservative refusal; this is not
a claim of universal macOS process compatibility.
All canonical receipts are schema-checked before any candidate is evaluated. Missing
fields, unsupported versions/phases, invalid types or unexpected receipt artifacts
retain the repository and leave ambiguous evidence unchanged. Restore/repair such
records only after manual evidence review; never delete them to bypass retention.
