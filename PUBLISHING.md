# Releasing the installer to npm

The npm package is only the launcher (`bin/cli.js`). It clones this repository's `main` branch, so a
change to the process or the installer reaches new machines when it is merged, and existing ones on
`afp update`. Publish a new npm version only when `bin/cli.js` or `package.json` changes.

1. Bump `version` in `package.json` on `main` (e.g. 1.0.2) and tag that commit:
   `git tag v1.0.2 && git push origin v1.0.2`.
2. Publish from a clean clone of `main`, not the live clone on the mini:
   ```
   cd /tmp && rm -rf afp-release && gh repo clone morphe-consulting/agentic-flow afp-release && cd afp-release
   npm login        # as morphe-consulting; npm asks for the 2FA code
   npm publish
   ```
3. Wait for npm's automated review. The version shows **Validating** on the package's Versions tab
   and cannot be installed until it shows **Published** (usually a few minutes).
4. Check: `npx @morphe-consulting/agentic-flow@<version> --version`.

The scope is the npm account `morphe-consulting` (formerly `morphe_os`, which still publishes
`@morphe_os/adapter-sdk`). The package is public: anyone can run the launcher, but cloning still
needs a GitHub sign-in that can clone this repository.

Package settings on npmjs.com: publishing access is set to require two-factor authentication and
disallow bypass tokens, since releases are published by hand. A trusted publisher (GitHub Actions)
is not set up; add one only if releases move to CI.

## Going public (once)

The code is ready when `afp status` is clean on the runner machine and the workflow's tests pass
there (`node --test tests/*.test.cjs` and `python3 -m unittest discover -s tests -p 'test_*.py'` in
`workflow/`). The steps below are the owner's; none is done by a bot.

1. **Fresh history.** The private history names clients in three early commits, so the public
   repository starts from one commit. Without rewriting any branch: rename the private repository
   (for example `agentic-flow-private`) and keep it private as the archive; create a new empty
   `morphe-consulting/agentic-flow`; then, from a clean clone of the archive's `main`:
   ```
   git checkout --orphan public && git commit -m "agentic-flow 2.0.0" && git branch -M main
   git remote set-url origin https://github.com/morphe-consulting/agentic-flow.git && git push -u origin main
   ```
   On the runner machine, point the live clone at the new history. The files are identical, so the
   bots are not affected: `git fetch origin && git reset --hard origin/main` (after checking
   `git status` is clean).
2. **Check the tree once more** for names and identifiers before the push:
   `git grep -nIiE "<client names>|/Users/|[0-9]{11}"` should show nothing that is yours alone.
3. **Visibility:** Settings > General > Change visibility > Public.
4. **Protect `main`:** Settings > Rules > Rulesets > New branch ruleset on `main`: restrict
   deletions, block force pushes, require a pull request (0 approvals), bypass for administrators.
5. **Repository details:** description and topics again (a new repository has none), turn off commit
   comments, enable private vulnerability reporting.
6. **npm 2.0.0:** set `version` to `2.0.0` in `package.json` through a pull request, then publish as
   above. From then on cloning needs no GitHub sign-in; remove that line from the README.
7. **Claude plugin:** in claude.ai, add the marketplace `morphe-consulting/agentic-flow`, enable
   `agentic-flow`, disable the old `executable-workflow` plugin, and confirm a new cloud session
   starts with the workflow's defaults.
8. **Archive `morphe-consulting/executable-workflow`** with a README line pointing here.
9. **Release:** tag `v2.0.0` and publish a GitHub release with the notes.
