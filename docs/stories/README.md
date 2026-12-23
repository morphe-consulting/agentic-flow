# BMAD 7: where the work stands

Nothing here is merged or built. Pull request #2 (a single-story attempt) was closed after three rejected
reviews. The work was then split and groomed twice, each time by two blind passes (Claude and Codex).
Both rounds returned "not ready". This file records what was learned and decided, and the story list
that follows from it.

## What grooming established

1. **The machine's BMAD 6 skills override a project's own.** `manage.py globals` links all 77 into
   `~/.claude/skills` and `~/.agents/skills`; Claude Code gives a personal skill precedence over a
   project skill of the same name. A project that installs BMAD 7 would still run BMAD 6. Codex documents
   no precedence between the two, only that both appear, so there the risk is ambiguity.
2. **Worktrees and clones do not carry a project's skill links.** `init` makes them as untracked links.
   Claude Code 2.1.277 and later loads the main checkout's project skills in a linked worktree that has
   no `.claude/skills` folder; Codex has no such fallback, and bmad-loop reads `.agents/skills`. Today
   the machine-wide links cover this.
3. **Nothing in this workflow creates the worktrees work is done in.** bmad-loop, Claude Code's
   `--worktree` and the agents themselves do. There is no single place to link skills "when a worktree is
   made".
4. **BMAD 7 halts a skill on a customization key it does not declare,** has four customization layers
   (`rules.toml`, `<skill>.toml`, `rules.user.toml`, `<skill>.user.toml`), inherits personal files from a
   worktree's main checkout and from an outer workspace, and accepts `review = "auto"` in build-auto
   only. `resolve_customization.py` merges without checking; `render_skill.py` is what halts.
5. **The earlier `init` leaves an unmarked review entry in personal files,** so "remove our marked block"
   does not clean up after it.
6. **`afp update` runs the machine set-up without asking,** for every user of the public package.
7. **Three existing BMAD 6 defects in `customize()`**: a team file with `review_layers = []`, a personal
   file with an inline `workflow` table, and a personal file with no final newline after a
   `review_layers` entry are each rewritten as invalid TOML before it raises. To be filed on their own.

## Owner decisions (2026-12-21)

- BMAD's skills belong to the project, not the machine. A folder never set up with the workflow loses
  the `/bmad-*` skills.
- Worktrees must keep BMAD for both Claude and Codex: skills are linked into them by the workflow.
- The machine-wide links are removed only by an explicit command that first checks every recorded
  project; `afp update` leaves them alone.
- Where a project's own copy of a skill differs from the shared one, the project's copy wins; the check
  lists every difference.
- The mandatory review is guaranteed in a project's saved configuration. An explicit "skip review" at
  invocation is a policy matter (`POLICY.md`), not something these stories prevent.

## Stories, in order

Each is groomed by two blind passes and approved in scope before any code, then reviewed independently.

| | Story | Depends on | Expected size |
| --- | --- | --- | --- |
| 0a | Replaced by 0d (see below) | | |
| 0d1 (merged, PR #4) | A read-only `skills check` says whether a project's skills are real, paired and committed; `init` adds no workflow skill to a project that owns its BMAD skills. `bmad7-0d1-skills-check.md` | 0b | 3 to 5 |
| 0d2a (merged, PR #5) | `skills own` pairs a project's own skills across the two folders with relative links and removes the workflow's links; no copying. Covers ExecutableOS. `bmad7-0d2a-skills-own-links.md` | 0d1 | 3 |
| 0d2b (merged, PR #6) | `skills own` copies the workflow's skills into a project that has none, with a resumable copy and the licence notice. Covers canwe-services. `bmad7-0d2b-skills-own-copy.md` | 0d2a | 5 |
| 0b (merged, PR #3) | The texts say "the project's own skills": the block `init` writes, `POLICY.md`, the workflow's skill, with a fallback to the workflow's or plugin's copy where a project has none | none | 2 |
| 0c (merged, PR #7) | An explicit command checks every recorded project, lists differing copies, then removes the machine-wide BMAD links this installer made; afterwards the machine set-up no longer creates them; undo restores them. `bmad7-0c-machine-links.md` | 0b, 0d2b | 5 |
| A1 (merged, PR #9) | The workflow recognises a BMAD 7 project: detection, no BMAD 6 scaffold, no BMAD 6 customization, BMAD 6 output frozen by fixtures. `bmad7-A1-recognise.md` | 0c | 3 |
| A2 (merged, PR #10) | The independent review is effective in a BMAD 7 project's saved configuration, checked by BMAD's own resolver across all layers, and nothing is written unless it is. `bmad7-A2-review.md` | A1 | 5 |
| B (merged, PR #11) | `afp project setup` runs BMAD's installer when the machine asks for it, and stops on any failure. `bmad7-B-setup-installer.md` | A2 | 3 |

`bmad7-0-project-skills.md`, `bmad7-A-workflow.md` and `bmad7-B-installer.md` in this folder are the
texts that were groomed; they are superseded by this list and kept as the record of what was reviewed.

## 0d was split (2026-12-21)

Two grooming rounds on the single story `bmad7-0d-committed-skills.md` returned not ready; the second
round's sizes were 5 (Claude) and 8 (Codex, split required). The owner chose two stories, and decided:
the check passes only for committed skills; a link inside a project's own skill that points outside it is
left and reported; installer links that cannot be paired are removed, with a flag required before an
owning project's workflow BMAD links are dropped.

## 0a is replaced: projects commit their skills (owner, 2026-12-21)

Both grooming passes of 0a (link skills into a worktree at session start) returned not ready, size 5,
for the same reason: `worktree-cleanup` keeps any worktree holding ignored non-cache content or untracked
absolute symlinks, and those links are both. They also found that the shared exclude file hides a
same-named uncommitted skill in the main checkout, that a worktree made mid-session gets nothing, that
the first Claude session would not see the skills, and that read-only terminal phases would write.

The owner chose the other route: each project commits its BMAD skills, as BMAD 7's installer lays a
project out and as ExecutableOS already does for Claude. Tracked files are in every worktree and clone
with no hook. `bmad7-0a-worktree-skills.md` is kept as the record; a new story, to be written and
groomed, covers what `init` must do for that (real files in both folders, not links to the workflow's
copy) and the per-repository pull requests.

## Not covered by any story above

- `workflow/terminal/bmad-context.py` loads BMAD 6 skills from the shared folder for the `agent`
  terminal's discovery and party modes, whatever the project carries.
- bmad-loop 0.13; the cloud plugin's BMAD 7 skills; moving a BMAD 6 repository to BMAD 7; the pilot.

## Process from Story 0c on (owner, 2026-12-22)

One grooming round, no regroom. The implementer verifies the mechanics, builds with tests first and runs
mutation checks. One Codex review, run in the cloud session (Codex is signed in there). The implementer
fixes the findings that are real behaviour defects, lists the others in the pull request as follow-ups,
and asks the owner once to merge.

Follow-ups closed (merged, PR #12, tests only):

- 0c (M7): `afp update` (which runs `afp install`) and `afp project setup` are run in-process and no command
  they start contains `machine`.
- A2: an outer workspace `_bmad` root (team file, personal file or rules file) that sets `workflow.review`
  to `none` stops `init`, names the outer file and changes nothing in either root; a harmless outer lens is
  kept. No code change was needed.
- A2 evidence run, 2026-12-22, not a unit test: empty repository, BMAD 7.2.1 from its installer, BMAD's own
  setup run with default answers, then `afp project setup` again. `init` reported the review configured and
  checked. BMAD's `render_skill.py` then rendered `bmad-code-review` and `bmad-build-auto` (exit 0), and the
  rendered review step of each lists exactly one lens, `executable-codex-qa`, with the review's instruction.

## Machine guard (after the 2026-12-22 memory failure on the bots' machine)

| Story | What | State |
|---|---|---|
| G1 | `afp guard`: list and stop what ended agent sessions left running; report idle sessions. `guard-G1-cleaner.md` | merged, PR #13 and #14. Two Codex reviews, both safety halts (15 and 9 findings), fixed; the last fixes unreviewed. Read the mini correctly in a look-only run. Schedule not installed: the owner waits for `afp update` |
| G1b | Close idle sessions sooner (owner: no cap on work). Needs one idle session closed by hand on the machine and seen to reopen first | not started |
| G2 | Slack warning at 40 GB, pacer hold at 48 GB (owner's figures) | not started |
| G3 | Testing: no suites outside `test-tier`; full suite nightly in CI and on the release branch; a `test-tier` adoption pull request per project, each on the owner's go. Only hot-racket and webapp have adopted it | not started |

Also open: the scripts in pixel-perfect that launch headless Chrome and never close it; who watches the
worktrees (`fseventsd` growth), which needs admin rights on the machine.

## BMAD 7, second pass (owner, 2026-12-22 afternoon)

BMAD upgrades and updates itself; we do not write a migration. Verified in BMAD 7.2.1: `npx bmad-method
install` guards a v6 project and asks to confirm the upgrade; `bmad setup` in an agent session then lists
v6 leftovers, stale settings, retired skills and migrations, backs `_bmad/` up and asks before changing
anything; `npx bmad-method update` updates a v7 install; `npx bmad-method@6 install` stays on v6.

Owner decisions:
- `afp project setup` checks whether BMAD is there and which generation, then runs BMAD's own tool: no BMAD,
  the installer, interactively (the person walks through the options; fixed answers only for unattended
  runs); BMAD 7, `update`; BMAD 6, offer the upgrade with **no** as the default (unattended runs leave it).
- Version: BMAD's **latest** release by default; `bmad.version` stays as an optional pin.
- This makes BMAD 7 the default for a repository with no BMAD. Story B's "stays on BMAD 6" and its `-y`
  install are to be replaced.

Still ours: the independent review in the project's BMAD settings, and removing what our tooling added to a
BMAD 6 project that BMAD 7 rejects (our `review_layers` entry) if BMAD's own clean-up does not.

| Story | What | State |
|---|---|---|
| B2 | Rework `afp project setup` to the three cases above | not started |
| B3 | What the workflow ships is BMAD 6.11 (77 skills: the cloud plugin, `skills own` copy, machine links); decide what it ships once projects carry their own BMAD 7 | not started |
| B4 | The `agent` terminal reads the workflow's own skills and loader, not the project's | not started |
| B5 | bmad-loop on a BMAD 7 project (init writes for 0.11) | not started |
| Pilot | One real project end to end, BMAD 6 to 7, on the owner's go | not started |

## Package (owner: "handle steps 1 through 5 on your own", 2026-12-22)

Merged as PR #15: the `tests` workflow (Linux and macOS, pull requests, nightly, by hand), the `stable`
release branch and `afp update --channel`, the `/root` test now a skip, Node 22 noted for BMAD 7, version
2.1.0 and `CHANGELOG.md`, `RELEASING.md`. **2.1.0 is not released:** no tag, no `stable` branch, nothing
published; it waits for B2, since it would otherwise ship the set-up behaviour the owner asked to change.
npm publishing is the owner's step (this workspace has no npm sign-in). Windows: not tested, by the
owner's choice. Open product question: worktree clean-up refuses on any machine with git-lfs installed.

## 2026-12-23: reviewer tier, and BMAD moved under us

**Reviewer default is Codex sol** (merged, PR #17, decision 154). Comparison on two reviews whose defects
were known from astra's reviews (the guard at d22255f, 15 defects; the release change at ab9e94d, 6):

| Tier | Guard (15 known) | Release change (6 known) | Notes |
|---|---|---|---|
| sol 6.2, high | all 15, 44 findings in all | all 6, 25 findings in all | also found most of what astra's second reviews found; more marginal findings to sort; its first guard run failed outright (exit 1, no output) and passed on a rerun |
| luna 6, high | 4 | 1 | the release run did not follow the verdict format, so the runner could not use it |

Grooming and review in this repository run on sol from here on. Luna is not fit for the independent review.

**BMAD's review settings changed overnight** (7.3.0; `bmad-code-review` now has `review_levels` with codes
`low`, `medium`, `high`, `review_model`, `extra_review_lenses`, and `medium_lenses` / `high_lenses`; no
`quick_lenses` / `thorough_lenses`). `bmad-build-auto` still has the two lens lists. `bmad.version` pins
only BMAD's installer: modules come from each repository's main branch. Story A2's review configuration
therefore refuses on a fresh install today (it fails closed and names the keys). Evidence run: a
repository set up on BMAD 6 by `main`, upgraded by BMAD's installer, BMAD's setup and v6 clean-up run with
default answers: BMAD's part worked; `init` refused on `bmad-code-review`.

Owner decision: **follow BMAD's latest, with a daily canary.**

| Story | What | State |
|---|---|---|
| A3 | The independent review for BMAD's current review settings (`review_levels`), written so that a skill is configured by what its own `customize.toml` declares, not by a fixed list of keys | next |
| Canary | Nightly CI job: install the latest BMAD into an empty repository, run BMAD's setup with default answers, run `init`, fail if the review is not effective | next, with A3 |
| B2 | `afp project setup` drives BMAD's installer, update and upgrade. Groomed (both passes "not ready"); needs A3 first, plus: v6 leftovers must make a project "not ready" until `bmad setup` has run; "attended" must also check stdout and pass `-d`; the `bmad-method` tooling branch; Node checked only before a tool runs | after A3 |

