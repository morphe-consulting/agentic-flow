# Releasing

The npm package is only the launcher (`bin/cli.js`). What a machine runs is its clone of this repository,
so a release is a point on `main` that `stable` is moved to.

1. `main` is green: the `tests` workflow passed on Linux and macOS for the commit to release.
2. Set the version in `package.json` and date its section in `CHANGELOG.md`, by pull request.
3. On the owner's go: tag that commit `v<version>`, move `stable` to it (fast-forward only), and push both.
   Machines that follow `stable` get it at their next `afp update`.
4. Publish to npm (`npm publish`) only when `bin/cli.js` or `package.json` changed; the owner does this.

Never move `stable` backwards. To withdraw a release, release a fix.
