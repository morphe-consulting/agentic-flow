# Executable workflow defaults

Owner: John Henderson. Adopted 2026-09-11 for current and future projects.

## Scope and authority

Use the ExecutableOS development process for implementation work in any project.
Preserve each project's architecture, languages, commands, acceptance criteria,
external account IDs, and deployment restrictions. This adoption supersedes older
Claude-only development routing. Status authority was revised on 2026-12-17: the work
tracker is the authority (see "Intake and status"), replacing the 2026-09-11 rule that
local sprint artifacts were.
It does not migrate historical data, change external resources, authorize a merge,
or make an unconfigured tracker integration operational. Explicit user instructions win.
Read both AGENTS.md and CLAUDE.md when both exist, including applicable parent policies.

## Intake and status

The work tracker is the authority on story status. A card's lane in the tracker is
its status; no local file overrides it. Local epic/story/spec artifacts remain the
source of implementation truth (what to build, acceptance criteria, planned tests)
and hold the evidence: grooming passes, review findings, test receipts, merge records.

For a native BMAD project, sprint-status.yaml is a generated mirror of the tracker,
written by its existing generator. Never hand-edit it, and never treat it as the
record when it disagrees with the tracker: fix the mirror. Keep project-configured
artifact paths, and keep project metadata in its existing sidecar/schema and writer.

Status changes are made in the tracker, through the existing adapters. If the tracker
is unreachable, work continues on what is already claimed, new session-originated
work is recorded locally, and both are reconciled to the tracker when it returns.
A project without a tracker uses local story IDs and its local status file.

Preserve in-flight stories under their existing status until their next deliberate
migration; do not relabel or close them in bulk. Documentation remains in the
project's configured source of truth; do not copy ExecutableOS's Notion/ClickUp IDs,
module lanes, or production cutover milestones.

## Development and review

Either Claude or Codex may implement. Use the same BMAD planning, readiness,
grooming, test-first, implementation, review, and retrospective sequence.
Use the BMAD skills installed in the project, and treat that set as complete. Only
where a project has no BMAD skills at all (for example a folder not yet set up), use
the workflow's own copy: ~/.local/share/agentic-flow/skills, or the plugin's skills in
a cloud session. Retain project customizations from _bmad/custom.
Prefer bmad-build-auto over its deprecated bmad-dev-auto alias for automated work.
For ordinary coding, choose the relevant workflow rather than starting an
unattended loop automatically. Read-only questions do not require project setup.

Delegated model routing (owner rule, 2026-09-24): every subagent, background
task, workflow script, implementation lane, grooming pass, and helper agent
runs on Sonnet. Pass `model: "sonnet"` explicitly on every Agent/Workflow
launch; never let delegated work inherit the interactive session's model
(Fable/Opus). Lane agents apply the same rule to any agents they spawn. The
interactive session may run on a larger model; delegated work does not.

Subagent pacing (owner rule, 2026-10-17): end every brief you give a subagent,
background task, helper agent or workflow-script agent with this exact sentence:
"Time matters here: do not spend time that can be avoided, and the earlier a correct result is obtained, the better."
It applies to exploration, research, extraction and implementation lanes. It does
not apply to the independent Codex and Grok QA reviews or to the double-blind
grooming passes, which stay thorough.

Independent QA is two blind, read-only passes over the same prompt: a NEW Codex session using the newest sol model at high effort
(the owner's default since 2026-12-23; a machine may choose another tier) and a NEW Grok session (`grok-4.7`, high effort), even
when either wrote the implementation. Neither pass sees the other's output. Overall APPROVE needs both to approve; HALT_REWORK beats
REQUEST_CHANGES, and the halt reason is chosen by priority safety, uncertain_effects, owner_decision, budget. The combined result keeps
every finding from both rejections in one findings line, and the receipt records each pass (`passes`: provider, model, verdict, result,
usage, fallback_reason). A role switch in the developer session is not an independent review. If one provider is unavailable due to
authentication, quota, a missing install or sandbox prerequisite, or provider service failure, use a NEW Claude/Opus high-effort review
session for THAT pass only (`fallback_reason` `codex_unavailable` or `grok_unavailable`). A rejection, malformed or non-completed review
never triggers provider switching and is never an approval; a failed Codex pass ends the review before Grok runs.
Grok runs as `grok --prompt-file <file> --sandbox read-only --always-approve --output-format json --no-memory --disable-web-search
--no-subagents -m grok-4.7 --reasoning-effort high` (overrides `GROK_MODEL_VERIFY`, `GROK_EFFORT_VERIFY`, binary `EXECUTABLE_GROK_BIN`);
it counts only on exit 0 with `stopReason` `end_turn`. Its read-only sandbox needs bubblewrap on Linux and still allows writes under
`/tmp`, so a project under a temporary directory is reviewed by Claude for that pass. Grok may discover project hooks, MCP servers and
plugins; review only repositories you trust. Use `agentic-flow qa <output.json> <prompt>`;
include the project root, exact base/head (or uncommitted scope), acceptance criteria,
test evidence, and rework count. Run from the project directory. This runner is
read-only and never resumes an existing session. Reviewers do not implement fixes,
commit, merge, deploy, or post externally. They report findings to the implementer.
If EXECUTABLE_QA_SESSION=1, you ARE that independent reviewer: perform the review
directly and never recursively launch another QA session.
APPROVE, REQUEST_CHANGES, and HALT_REWORK are distinct terminal verdicts. Provider
failure, missing evidence, or malformed output cannot count as approval. If both
providers are unavailable, save the task for retry. The third ordinary rejection in one groomed cycle starts one bounded upstream
recovery round for the task, with at most three audited planning attempts through
relevant installed architecture, UX and discovery roles. Each resolved attempt
requires two fresh isolated readiness grooms, evidence-based reconciliation and
explicit owner scope approval before one atomic cycle reset. Preserve original
intent, all review/developer findings and lifetime rejection history. Three failed
attempts, an actual owner product decision, or the second cycle's third rejection
requires a human decision. Safety halts, unknown effects, missing integrity
evidence and owner permissions always stop automatic recovery. Historical untyped
HALT_REWORK remains a hard human stop; only typed budget exhaustion qualifies.
Manual regroom cannot replenish this round; provider changes never reset counters.
Planning cannot implement, weaken tests, authorize merge/release or answer owners.

## Double-blind grooming and evidence

After native BMAD readiness, run two fresh isolated grooming sessions on the same
story and project facts. Run one on Codex and one on Grok (owner rule, 2026-12-28; replaces Claude + Codex), so
the two estimates come from different models. Commands (run from the project, prompt in a file outside it):
Codex `codex --ask-for-approval never exec --model <sol> -c model_reasoning_effort="high" --sandbox read-only --skip-git-repo-check --output-last-message <out> - < <prompt>`;
Grok `grok --prompt-file <prompt> --sandbox read-only --always-approve --output-format json --no-memory --disable-web-search --no-subagents -m grok-4.7 --reasoning-effort high > <out.json>`
(the estimate is the `text` field). Claude replaces a pass only when that provider is unavailable. Neither receives the other's estimate, reasoning, or
session history. Keep their outputs outside the project and withhold both from
subsequent prompts until both passes finish. Reconcile only afterward using
checkable codebase evidence; never average ordinal estimates. Record both passes,
acceptance criteria, planned test files, scope, commands, and the resolution.
Missing readiness, oversized work, or unresolved material disagreement returns
the item to split/discovery rather than implementation.

The `agent` terminal records these gates and task evidence in
`~/.local/state/agentic-flow` (`~/.local/state/executable-workflow` on a machine set up before the rename). Use /build and /next (or assisted /loop) for
implementation; ordinary questions and follow-ups are read-only. Its ledger is
execution evidence, not a replacement writer for native BMAD sprint status.
Direct native CLI sessions must follow the same policy; prompt instructions alone
are not a machine-enforced state gate. Do not claim universal enforcement outside
the managed terminal flow or existing project-specific guards.

## Gates and delivery

Only ready stories are claimable. Acceptance criteria become named failing tests
before implementation where executable; QA inspects their diff first. Never
weaken, skip, or delete tests merely to obtain a pass. Non-executable acceptance
criteria need an explicit verification method. Run the project's actual checks;
never transplant ExecutableOS's pnpm/TypeScript commands to other stacks.
More than 8 changed files or work outside the groomed scope triggers re-grooming.
User-authorized estate-wide configuration rollouts are assessed as that explicit
scope, not as a succession of unrelated single-project stories.
Choose the branch/lane before committing. Isolate concurrent story work in
worktrees; fix shared/main breakage in its proper lane. Respect project-specific
branch conventions. Open PRs as drafts until independent QA approves. New loops
start assisted (L2); humans retain merge/release/acceptance authority. Record merge
evidence and retrospective findings locally. A merged PR is not proof of deployment
or acceptance; done means deployed, accepted, and verified under the project's DoD.
Ask the owner concise structured questions for actual product/scope decisions;
resolve routine implementation choices within authorization. Separate resolved
items, information, and decisions when reporting a substantial workflow outcome.

## Test tiers: how much to run, and where

Owner direction, 2026-12-11: tests run locally before a push, sized to the change; GitHub Actions runs
the minimum. This applies to every project. It does not change which tests exist, and it never permits
weakening, skipping or deleting a test to obtain a pass.

The pre-push hook (lefthook) runs `agentic-flow test-tier run`. It compares the branch with its
merge base on the default branch and picks a tier:

| Tier | The change | What runs |
|---|---|---|
| 0 | documentation only | nothing |
| 1 small | up to 8 files and 300 lines, in one package, no full-suite path | lint, typecheck, and the tests related to the changed files |
| 2 medium | more than that, or more than one package | the full tests of the affected packages |
| 3 full | lockfiles and manifests, migrations and schema, build, CI and hook configuration, infrastructure, any path the project lists as high risk, over 40 files or 2,000 lines, or a release branch | the whole suite |

Each project keeps its thresholds, its full-suite paths and the commands for each tier in
`.test-tiers.json` at its root (`agentic-flow test-tier init` writes a starting file for the
stack; the project's own commands go in it, never another stack's). `agentic-flow test-tier`
shows the tier and the commands without running anything.

Rules:
- **Say the tier.** A report of test evidence names the tier that ran and why. A tier-1 pass is not
  evidence for a change that needed tier 3.
- **Raise, never lower.** Anyone may ask for a higher tier (`--tier 3`). Nothing lowers the tier the
  change earns. A small change with no related test found runs the next tier up.
- **One receipt per commit.** A pass is recorded for the commit; the same commit is not tested again
  at the same or a lower tier. A new commit is tested again.
- **Protect the machine.** Tiers 2 and 3 are heavy: one heavy run per machine at a time, none started
  while the load is above the core count, at most two packages and four test workers at once. The
  tool enforces this; do not run a second suite around it. A run on two commits (head and base) is
  sequential, and the base is only run when the head fails.
- **GitHub Actions is the backstop, not the gate.** A workflow triggered by a push or a pull request
  may check that the receipt exists, build and deploy. Full suites and security scans run there on a
  schedule (nightly on the default branch at most) or by hand, not on every push. Draft pull requests
  start nothing. Existing project rulings that are stricter stay in force.
- **The pull request shows the local result.** With `"report": "commit-status"` the tool posts a
  `local-tests` status on the pushed commit (tier and pass or fail). It uses no Actions minutes.
- **A commit made on GitHub has no status until someone tests it.** "Update branch", an accepted
  suggestion and Dependabot create commits that never went through a hook. Run
  `agentic-flow test-tier pr --pr N`: it tests that commit in a temporary worktree (your
  checkout is not touched) and posts its `local-tests` status. Pull requests from forks are refused.
- **A failure that is not new.** With `"base_compare": "report"` the tool re-runs the failed commands at
  the merge base, after the head run and under the same machine lock, and says which also fail there;
  `"allow"` lets the push through when nothing new failed and records the count on the status. The
  comparison is per command, not per test: a command that already fails at the base hides a new
  failure inside it. Default is `"off"`. Both this and `pr` need `"worktree_setup"` (the install
  commands for a fresh worktree).
- `--no-verify` is for an owner's emergency only; say so in the PR when it was used.
- **Adoption is per project, by pull request.** A project is on test tiers once `.test-tiers.json`
  and the lefthook step are merged there; until then its existing checks apply unchanged. Do not add
  the file or change a project's GitHub workflows as a side effect of other work: it is its own
  change, reviewed by the owner, and the workflow triggers come off only in that change.

## Setup and safety

For a new implementation project, run `agentic-flow init <project-root>`
once if .executable-workflow.json is absent. This installs local configuration,
adds missing BMAD resources, and preserves existing project facts and customizations.
Use `agentic-flow loop <project-root> --dev claude|codex` to select the
implementation client for native BMAD loops; the executable-review profile routes the review
coordinator Codex-first, with Claude fallback on availability failure. Native loop
review sessions may write their required review artifacts; code QA uses the
read-only runner above. Run bmad-loop validate before starting an automated loop.
No loop, external sync, commit, merge, or deployment starts merely by opening a project.
Do not read .env, .env.*, or secrets/** for routine development or review; use
authorized process-level credentials. Never print credentials. Preserve native
permission checks and hook trust; do not add blanket bypass flags to achieve parity.

## Merge evidence and worktree retirement (both providers)

After an authorized merge, Claude and Codex record PR identity, original head,
actual destination, verified merge commit and merge time in the existing local
merge evidence. Then invoke `agentic-flow worktree-cleanup --apply` and
report its removed/eligible/retained/busy result and receipt path. This applies to
managed terminal, native CLI/Termius and Telegram delivery; never substitute a
provider-specific deletion command. If the checkout or parent repository has an
active session/lock, leave the checkout and close the session normally. Report
cleanup as deferred; the hourly sweep retries after release and the 24-hour grace.
Do not terminate sessions or remove locks to make a candidate eligible. Recording
a merge is not deletion authority: the shared evaluator independently verifies it.
A merge made on GitHub needs no session registration for the hourly evaluator.
Only configured registered roots qualify. Keep branches, task records and jobs.
Unknown state or process evidence retains the checkout. See TERMINAL.md for
configuration, dry-run and durable receipts. Instructions cover both providers;
native CLI compliance is policy, not a universal machine-enforced lifecycle hook.

Cleanup enablement is shared persistent host configuration, not provider- or service-only
environment state. Use the owner-controlled worktree-cleanup-config.json described in
TERMINAL.md. Preserve prior generation receipts, report audit failures accurately, and
use only its ownership-verified manual crash-lock recovery. Never restart/install
through an active sweep; OS force-kill deadlines can exceed the application's control.

Create worktrees only under `~/code/.worktrees/<repository-name>/` or the repository's
`.claude/worktrees`; never as siblings of the repository in its parent folder,
and never in `/tmp`, which the sweep cannot see. Review and verification checkouts you
create for one step are removed with `git worktree remove` when that step ends. Write
run logs and evidence under the project's `_bmad-output/` evidence paths or `$TMPDIR`,
never into new folders beside the repository.

Cleanup coordination and recovery belong to the canonical Git common directory's
executable-workflow-cleanup directory, not configurable report paths. Any malformed
receipt or incomplete per-process filesystem snapshot retains before deletion.
