# Shared Executable workflow

Configured 2026-09-11 for John Henderson. The pinned baseline is ExecutableOS's
BMAD 6.11.0 skills and the installed bmad-loop 0.11.0 relay.

The repo can live in any folder; nothing in it is tied to one machine's paths.
`agentic-flow globals` links `~/.local/share/agentic-flow` (and the earlier name, `~/.local/share/executable-workflow`) to wherever
this checkout is (installed hook commands, skill links and audit paths use that link;
keep it) and installs the command at `~/.local/bin/agentic-flow`; `executable-workflow` is the same command under its earlier name.

## Setting up on another machine

```sh
git clone <this repo> <any folder>
python3 -m pip install -r requirements.txt   # pinned: PyYAML, tomlkit, pytest, ruamel.yaml, tiktoken
python3 manage.py globals
```

- `EXECUTABLE_CODE_ROOT`: where your checkouts live (default `~/code`). `projects.json`
  lists project paths relative to it; `~/` and absolute paths also work.
- `EXEC_TEAM_DIR`: the exec-team checkout that provides the Claude Agent SDK
  (default `<code root>/exec-team`); without it the SDK is looked up from this repo.
- `EXECUTABLE_STATE_DIR` and `EXEC_TEAM_DATA_DIR` keep their existing meanings.

Moving the checkout later: run `python3 <new folder>/manage.py globals` (the
`agentic-flow` command stops working until you do, and says so), then
`agentic-flow init <project>` for each initialized project. Global and project skill links
and session hooks go through `~/.local/share/agentic-flow`, so this repoints them; links
and hooks you made yourself are left alone. A project that has its own BMAD skills is the
exception: `init` no longer repoints workflow links left in it, so one that went through
`~/.local/share/agentic-flow` keeps working and one that pointed straight at the old folder
dangles until it is removed. `agentic-flow skills check <project>` names them and
`agentic-flow skills own <project>` removes them.

Dependencies are pinned in `requirements.txt` and updated weekly by Orca's Executable
bot as draft PRs.

## Defaults

- Both Claude and Codex can implement.
- Independent code QA is two blind, read-only passes: a fresh Codex session (newest sol model, high effort; `afp workflow models`
  changes it) and a fresh Grok session (`grok-4.7`, high effort; `GROK_MODEL_VERIFY` / `GROK_EFFORT_VERIFY` override). Both must approve.
  The receipt keeps each pass in `passes`. Grok needs the `grok` CLI signed in and, on Linux, bubblewrap.
- Double-blind grooming is the same pair: one Codex and one Grok pass.
- A pass falls back to a fresh Claude/Opus high-effort review only when its own provider is unavailable
  (`codex_unavailable`, `grok_unavailable`). Rejections and malformed reviews never trigger provider switching.
- Native BMAD loops use a separate Codex-first review stage with Claude availability fallback.
- The work tracker is the authority on story status (owner decision, 2026-12-17). Local
  artifacts hold what to build and the evidence. Preserve historical data and each
  project's schema/writer until a deliberate migration; this setup does not rewrite
  external boards or enable adapters.
- Humans retain merge, deployment, and acceptance decisions.

`POLICY.md` is the common policy. Global Claude/Codex instructions point to it.
Each project carries its own BMAD skills; the workflow's copy is the fallback for a
project that has none. Each configured project also has native hook settings, review
customizations, and Codex access to its Claude-specific skills. Existing custom
instructions and integrations are retained.

## Terminal

`agent` provides per-task routing and persisted SDLC gates. See [TERMINAL.md](TERMINAL.md)
for double-blind grooming, TDD, RW-3, QA fallback, reconnecting, and native hook trust.

## Commands

```sh
agentic-flow init /absolute/path/to/project
agentic-flow loop /absolute/path/to/project --dev codex
agentic-flow loop /absolute/path/to/project --dev claude
# Run from the project directory:
agentic-flow qa-file /tmp/review.json /tmp/review-prompt.txt
```

`agentic-flow skills check <project>` (also `afp workflow skills check <project>`) says whether a
project carries its skills itself, so that every worktree and clone has them for Claude and Codex.
It changes nothing. It lists each entry of `.claude/skills` and `.agents/skills` by kind and ends
with exit 0, exit 1 or exit 3:

- exit 0: the project has BMAD skills of its own; every skill is real files in one of the two
  folders and real files or a relative link (`../../.agents/skills/<name>`) in the other; and all
  of it, with at least one file under `_bmad`, is in the current commit exactly as it is on disk.
  The comparison is of raw bytes, executable bits and link texts, and does not use git's index.
- exit 1: something is not so. The last line names the reasons, for example `installer-link` (a
  link into this workflow), `unpaired`, `uncommitted`, `ignored`, `changed`, `nested-outside-link`.
- exit 3: the folder cannot be judged: it is not a folder, it is the home folder or this workflow,
  or one of `.claude`, `.claude/skills`, `.agents`, `.agents/skills` is a symlink or not a folder.

`agentic-flow skills own <project> [--dry-run] [--drop-workflow-links] [--set-aside-temporaries]`
(also through `afp workflow`) makes a project's skills its own, so they can be committed. What it does
depends on the project.

**A project with no BMAD skills of its own gets a copy of the workflow's.** Every `bmad-*` skill under
this workflow's `skills/` is copied to `.agents/skills/<name>` as real files, with a relative link at
`.claude/skills/<name>`; every other link into this workflow is removed; the project's other skills are
paired as below; and the BMAD licence notice is written to `.agents/skills/BMAD-NOTICE.md` (taken from
`THIRD_PARTY_NOTICES.md` beside the workflow folder, which the copy needs). The copy is all or nothing:
if any skill cannot be copied (a link or special file in it, its name taken in the project by
something else, the notice's place taken), the command refuses, changes nothing and names everything
that is in the way. The copied skills are the workflow's as of that day; updating them later is a
change in the project's repository.

- While it copies, the command keeps the list of skills in `.agents/skills/.own-in-progress`. If a run
  is interrupted, run the command again: it finishes that list, with no flag. To abandon an interrupted
  copy instead, delete that file.
- A folder named `.agents/skills/.own-tmp-<skill>` is where one skill is copied before it is put in
  place. If one exists with no interrupted copy on record, the command refuses and names it;
  `--set-aside-temporaries` moves it, as it is, into this run's folder under `backups/` and goes on. Any
  other `.own-tmp-*` folder is left alone and mentioned.

**A project that has BMAD skills of its own gets nothing copied**, only links made committable:

- Every skill that is real files in one folder gets `../../<that folder>/<name>` in the other:
  created where the name is free, and put in place of a link into this workflow or an absolute link
  into the project. A name that is taken by anything else is reported and left.
- Every other link into this workflow is removed and listed: its own two skills (`agentic-flow`,
  `executable-workflow`) and any link to a skill the project does not have. Where such a link is to
  a `bmad-*` skill, nothing at all is changed until the command is run with `--drop-workflow-links`.

In both cases:

- Real files the project already has, links that lead elsewhere, plain files and everything outside
  the two skill folders are never touched. Each change is recorded in a manifest under `backups/`: the manifest is opened
  in a new folder before the first link is touched and brought up to date after every change, and
  if it cannot be opened nothing is changed.
- The plan is printed first and names every skill it will copy and every link it will create,
  replace or remove. `--dry-run` prints the same plan and writes nothing. Flags must be written out
  in full.
- exit 0: done, nothing left to do here. exit 1: something is left that it does not fix (a blocked
  name, a link that leads outside, copies that differ, a held link) or a step failed; run it again
  after a failure. exit 3: refused, as `skills check` refuses, and also when either folder cannot be
  read, `.agents/skills/.own-in-progress` is not a list this command wrote, git has `core.symlinks`
  set to false, this workflow's `backups` folder is a symlink or not a folder or the record cannot be
  started there, or a copy cannot be made whole.

It does not commit. It ends with the `git add` to run; commit, then `skills check` should exit 0.

`agentic-flow bmad-generation <project>` prints `7` for a BMAD 7 project (its `skills-lock.json` names
BMAD's own repository for the `bmad` skill) and `6` otherwise, and exits 3 with the reason when the
lock is damaged. It changes nothing; `afp project setup` asks it before and after BMAD's installer.

`agentic-flow skills machine check|retire|restore` (also through `afp workflow`) deals with the BMAD
skills that machine set-up links into `~/.claude/skills` and `~/.agents/skills`. Claude Code prefers
those over a project's own skill of the same name, so they are removed once every project carries its
own: the step after each project has been converted with `skills own` and committed.

- It reads the recorded projects itself, from afp's settings file, and every recorded project is
  checked whatever else is given; `--project PATH` adds one that is not recorded. A project is ready
  when `skills check` passes there.
- `skills machine check` changes nothing. It lists the machine's BMAD links, says of each project
  whether it is ready and why not, and lists for each ready project the skills whose own copy differs
  from this workflow's (the project's copy is the one in use). exit 0 when every project is ready.
- `skills machine retire [--except NAME-OR-PATH] [--dry-run]` refuses unless every project is ready or
  named with `--except` (a recorded project by its name, any project by its path). It then removes
  every BMAD link this installer made, and only those: a real folder, a file or a link that leads
  elsewhere is left alone. It records each removal under `backups/` and marks the machine retired in
  `machine-skills.json` in the state folder; from then on `globals` makes no BMAD links (the workflow's
  own two skills and the imported skills are still linked). An excepted project, and any folder never
  set up with the workflow, has no machine-provided `/bmad-*` skills afterwards; skills of its own are
  untouched.
- `skills machine restore` puts the links back where their paths are free and removes the retired
  state. It needs `globals` to have been run from this checkout.
- The links can come back on a retired machine in two ways: `globals` run from an earlier checkout that
  predates this command, and `init` run on the home folder. `check` then shows them beside "retired",
  and `retire` removes them again.
- exit 0: done. exit 1: a step failed; run it again. exit 3: refused, with every reason named.

`init` adds no workflow skill to a project that has its own BMAD skills (one real `bmad-*` skill is
enough): it leaves that project's skill folders as they are, and only gives a real `.claude/skills`
skill a relative link in `.agents/skills` when the name is free there. `init` links no skills where
a skill folder is a symlink or is blocked by a file, and says so.

`init` recognises a BMAD 7 project by `skills-lock.json` in its root: a JSON object whose
`skills.bmad.source` is `bmad-code-org/BMAD-METHOD` (optionally with `https://github.com/` or
`git@github.com:` in front and `.git` behind, in any case). There it writes none of BMAD 6's files:
no scaffold under `_bmad`, no migration of legacy settings, no `review_layers` customization (BMAD 7
halts a skill on a key it does not declare), and it makes, repoints and mirrors no link to this
workflow's `bmad-*` skills. Everything else is as for any project, and the settings file's `baseline`
says BMAD 7.

In a BMAD 7 project that is ready (`bmad-code-review` and at least one building skill, `bmad-build`,
`bmad-build-auto` or `bmad-agent-dev`, installed as real files; `_bmad/scripts/resolve_customization.py` and
`_bmad/config.toml` present, which BMAD's own setup creates; no BMAD 6 manifest left from an upgrade),
`init` configures the mandatory independent review before it writes anything else, in every one of those
skills the project has. It adds one block to each skill's team file `_bmad/custom/<skill>.toml`, between
`# agentic-flow:review:start` and `# agentic-flow:review:end` as the file's last lines.

BMAD has changed how a skill takes a review between releases, so `init` reads the shape from the skill's
own `customize.toml` and never assumes it:

- **Review levels** (`workflow.review_levels`, `bmad-code-review` and `bmad-agent-dev` since BMAD 7.3):
  every review level BMAD ships is restated with the review as its prompt, including a level that skipped
  review, so no choice of level at run time goes round it. `workflow.review` is left as it is.
- **Two lens lists** (`workflow.quick_lenses` and `workflow.thorough_lenses`): the review is added as a
  lens in both and the built-in lenses of each are blanked.
- A level that names a model, or a `workflow.review_model`, stops the run: the review runs its own reviewer.
- **Anything else** is a BMAD this version does not know: nothing is written and `init` says to update
  agentic-flow. If another installed BMAD skill has review settings and is not one of the three above,
  `init` prints a `NOT COVERED` line naming it.

Then it runs BMAD's resolver for each skill and accepts the result only if, in BMAD's own merge of
every layer (rules files, team files, personal files, an outer workspace), every active review level
runs the review and `workflow.review` names an active level (levels), or the review lens is there
once with its instruction and no `when`, the built-in lenses are off and `workflow.review` is not `none`
(lenses), and BMAD's check of the files passes. If not, every file is put back exactly as it was, nothing
else is written in the project, and `init` stops with what was wrong and which files to look at. It
will never edit what a team or a person wrote: a team file with its own entry for one of those lenses,
lists written inline, content after the block, or a personal or rules file that switches the review
off each stop the run until the owner of that file changes it. A project that is not ready is left as
described above and `init` says what is missing and that the review is not yet configured;
`POLICY.md` requires the review either way.

**What settings cannot enforce.** This makes the review what a BMAD skill runs when it reviews. It does
not make every path review: someone who starts a skill with an explicit override for that one run
(`workflow.review=none` on `bmad-build-auto`, or a level of their own) gets what they asked for, and
`bmad-agent-dev`'s TEST and SIMPLIFY actions can commit without reaching its review step at all. The
workflow's own gates (the Stop hook, the pull request rules in `POLICY.md`) are what hold in those cases. `init` runs the project's own copy of BMAD's resolver, as
every BMAD 7 skill does: run it only on a repository you trust. A
`skills-lock.json` that is a link, is not a regular file, or is not a JSON object stops `init` before
it writes anything, because the project's BMAD version is then unknown. Without a lock, or with a
lock naming anything else, the project is BMAD 6 and `init` behaves as before.

`init` and `loop` configure only; they do not start unattended work. New coding
sessions are instructed to initialize missing project configuration before
implementation. Merely opening a directory does not write project files.
The CLI uses Python 3.11+, tomlkit, PyYAML, Node, and the installed Codex CLI.

## Activation and readiness

Restart/open new Claude and Codex sessions to pick up the defaults. In Codex,
use `/hooks` to review and trust the installed hooks; native trust is intentionally
not bypassed. Accept workspace trust when prompted. PostHog MCP is configured in
Codex but its authentication may require a separate sign-in.

Run `bmad-loop validate --project /path` before launching a loop. Existing dirty
checkouts must be resolved by their owner; new projects need Git and a real sprint
plan. The setup creates neither fake stories nor commits. Language-server plugins
and voice/UI preferences are not converted into equivalent Codex features.

## Audit

`projects.json` lists the 126 primary roots configured by this rollout, relative to the code root. Archived
and duplicate worktree copies were not mass-edited; global defaults also apply
when those are opened. All replaced files are backed up under `backups/`; each
run's `manifest.json` records original files and newly created files/symlinks.
Generated links target this local shared directory; keep it in place (a project's own committed
skills do not: see `skills check` above). Changes
are local and uncommitted, and should be reviewed before adding them to Git.

Tests: `python3 -m unittest discover -s tests` and `node --test tests/qa.test.cjs`.

Legacy compatibility: 13 existing YAML-only installations were bridged into the
TOML team-override layer, preserving their settings and artifact paths. The
original YAML and story files remain intact; see legacy-migration.json.

## Test tiers

`agentic-flow test-tier [show|run|init|check|report|pr]` decides how much testing a change needs (tier 0
to 3), runs only that from a lefthook pre-push step, limits heavy runs to one per machine, and keeps a
receipt per commit under the repository's git directory. See "Test tiers" in `POLICY.md`; the tool is
`test_tiers.py`, its tests `tests/test_test_tiers.py`.

Things a project's `.test-tiers.json` can use:

- A pattern starting with `/` matches from the repository root only (`/package.json`, `/tools/**`);
  without it, a pattern with no slash matches that file name at any depth.
- `{related_tests}` finds Rails tests (also for an app in a subdirectory), JS/TS tests beside the file or
  in `__tests__`, and Python `test_NAME.py` / `NAME_test.py` anywhere in the repo. `{related_tests:web/}`
  keeps the ones under `web/` and gives paths relative to it, for commands that start with `cd web`.
- `"base": "staging"` when pull requests target a branch other than the default one, so the change is sized against that branch.
- `"base_compare": "report" | "allow"` and `"worktree_setup": [...]`; a command can be
  `{"run": "...", "at_base": "..."}` when the base run needs another form (`{head}` and `{base}` expand
  in both), for example a changed-packages filter that would select nothing at the base.
- `test-tier pr --pr N` tests a pull request head made on GitHub and posts its status.
- The status is posted to whatever GitHub host `origin` points at, including GitHub Enterprise.

## The BMAD canary

BMAD's installer takes each module from the module repository's main branch, so the skills a project gets
change from day to day, and a change to their review settings can break the mandatory independent review.
`tests/canary_bmad7.py` finds that out within a day. Every night (`.github/workflows/canary.yml`), and on
pull requests that change `manage.py` or the canary itself, it runs the real thing in a temporary folder
with its own `HOME`:

- **fresh**: an empty repository, BMAD's installer (`npx bmad-method@latest install`), BMAD's own setup
  with its default answers, then `agentic-flow init`.
- **upgrade**: a repository set up on the BMAD 6 baseline, the same installer over it, `init` (which must
  say the review is not yet configured and leave `_bmad/custom` alone), BMAD's setup and its BMAD 6
  clean-up, then `init` again.

Both end the same way: `init` must say the review is checked by BMAD's resolver, with no "NOT COVERED" and
no "not yet configured", and BMAD's own renderer must put the review's instruction into each skill `init`
configured. A green run prints the BMAD commit it installed.

Run it locally (needs the network, Node, uv and git; about a minute):

    python3 workflow/tests/canary_bmad7.py --keep

`--keep` leaves the temporary folder and prints its path; `--only fresh|upgrade` runs one scenario;
`--package <spec>` runs another release of the installer (the default is `bmad-method@latest`).

A red run means the latest BMAD and this version of agentic-flow no longer fit. It is not flaky by design,
so read the failing step: the output names it, with the command, its exit code and the end of its output.

- The installer or BMAD's setup failed: BMAD changed how it installs, or is broken today. Run the command
  by hand; if it is BMAD's fault it usually clears within a day, otherwise the canary's steps need the change.
- `init` refused, or said "NOT COVERED" or "not yet configured": BMAD changed its review settings or added
  a skill that reviews, and agentic-flow needs a change (`bmad7_shape` and the skill lists beside it in
  `manage.py`). Until it is released, new BMAD 7 projects are not protected by the mandatory review.
- The renderer step failed: `init` wrote the review but BMAD no longer puts it in what the agent reads.
  Treat it as the case above.

## License

MIT, copyright Morphe Consulting LLC: see [LICENSE](LICENSE). The BMAD Method copies (MIT, BMad Code, LLC) and the Anthropic plugins (Apache 2.0) keep their own licences: see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

## Names

This workflow is part of agentic-flow. Its environment settings have agentic-flow names
(`AGENTIC_FLOW_HOME`, `AGENTIC_FLOW_STATE_DIR`, `AGENTIC_FLOW_CODE_ROOT`, `AGENTIC_FLOW_CODEX_BIN`, `AGENTIC_FLOW_GROK_BIN`,
`AGENTIC_FLOW_CLAUDE_BIN`, `AGENTIC_FLOW_REVIEW_SESSION`, `AGENTIC_FLOW_TERMINAL_ACTIVE`); the
`EXECUTABLE_*` names used elsewhere in this file still work and win when both are set. The full list is
in `names.cjs`. Run it as `afp workflow <command>`.
