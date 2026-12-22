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
and hooks you made yourself are left alone.

Dependencies are pinned in `requirements.txt` and updated weekly by Orca's Executable
bot as draft PRs.

## Defaults

- Both Claude and Codex can implement.
- Independent code QA uses a fresh, read-only Codex session: the newest astra model, high effort.
- QA falls back to a fresh Claude/Opus high-effort review only when Codex is unavailable.
  Rejections and malformed reviews never trigger provider switching.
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
Generated links target this local shared directory; keep it in place. Changes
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

## License

MIT, copyright Morphe Consulting LLC: see [LICENSE](LICENSE). The BMAD Method copies (MIT, BMad Code, LLC) and the Anthropic plugins (Apache 2.0) keep their own licences: see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

## Names

This workflow is part of agentic-flow. Its environment settings have agentic-flow names
(`AGENTIC_FLOW_HOME`, `AGENTIC_FLOW_STATE_DIR`, `AGENTIC_FLOW_CODE_ROOT`, `AGENTIC_FLOW_CODEX_BIN`,
`AGENTIC_FLOW_CLAUDE_BIN`, `AGENTIC_FLOW_REVIEW_SESSION`, `AGENTIC_FLOW_TERMINAL_ACTIVE`); the
`EXECUTABLE_*` names used elsewhere in this file still work and win when both are set. The full list is
in `names.cjs`. Run it as `afp workflow <command>`.
