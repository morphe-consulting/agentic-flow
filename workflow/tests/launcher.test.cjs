// The npx launcher (bin/cli.js): which branch a new clone follows.
'use strict';
const test = require('node:test');
const assert = require('node:assert');
const { spawnSync } = require('child_process');
const fs = require('fs');
const os = require('os');
const path = require('path');

const CLI = path.join(__dirname, '..', '..', 'bin', 'cli.js');
const git = (cwd, ...args) => {
  const r = spawnSync('git', ['-c', 'user.name=t', '-c', 'user.email=t@t', '-c', 'init.defaultBranch=main', ...args], { cwd, encoding: 'utf8' });
  assert.strictEqual(r.status, 0, r.stderr);
  return r.stdout;
};

// A stand-in repository whose setup/afp.py says which branch it was cloned at.
function source(base, withStable) {
  const src = path.join(base, 'src');
  fs.mkdirSync(path.join(src, 'setup'), { recursive: true });
  git(src, 'init', '-q');
  const write = (word) => fs.writeFileSync(path.join(src, 'setup', 'afp.py'), `import sys\nprint("branch:${word}", *sys.argv[1:])\n`);
  write('main'); git(src, 'add', '-A'); git(src, 'commit', '-q', '-m', 'main');
  if (withStable) {
    git(src, 'checkout', '-q', '-b', 'stable'); write('stable'); git(src, 'commit', '-q', '-am', 'stable'); git(src, 'checkout', '-q', 'main');
  }
  return src;
}

function launch(base, src, ...args) {
  return spawnSync(process.execPath, [CLI, '--repo', src, '--directory', path.join(base, 'clone'), ...args], { encoding: 'utf8', env: { ...process.env, HOME: base } });
}

test('a new clone follows the released branch when the repository has one', () => {
  const base = fs.mkdtempSync(path.join(os.tmpdir(), 'launcher-'));
  const r = launch(base, source(base, true), 'status');
  assert.strictEqual(r.status, 0, r.stderr); assert.match(r.stdout, /branch:stable status/);
  assert.strictEqual(git(path.join(base, 'clone'), 'rev-parse', '--abbrev-ref', 'HEAD').trim(), 'stable');
});

test('without a released branch it follows main, and --ref wins over both', () => {
  let base = fs.mkdtempSync(path.join(os.tmpdir(), 'launcher-'));
  let r = launch(base, source(base, false), 'status');
  assert.strictEqual(r.status, 0, r.stderr); assert.match(r.stdout, /branch:main status/);
  base = fs.mkdtempSync(path.join(os.tmpdir(), 'launcher-'));
  r = launch(base, source(base, true), '--ref', 'main', 'status');
  assert.strictEqual(r.status, 0, r.stderr); assert.match(r.stdout, /branch:main status/);
});

test('an existing clone is used as it is, whatever branch it is on', () => {
  const base = fs.mkdtempSync(path.join(os.tmpdir(), 'launcher-'));
  const src = source(base, true);
  assert.strictEqual(launch(base, src, '--ref', 'main', 'status').status, 0);
  const r = launch(base, src, 'status');
  assert.match(r.stdout, /branch:main status/);
});

test('a repository that cannot be asked for its branches stops the install; it is not taken for one without releases', () => {
  const base = fs.mkdtempSync(path.join(os.tmpdir(), 'launcher-'));
  const r = launch(base, path.join(base, 'no-such-repository'), 'status');
  assert.strictEqual(r.status, 1); assert.match(r.stderr, /Could not ask the repository/); assert.ok(!fs.existsSync(path.join(base, 'clone')));
});

test('--version prints the package version and clones nothing', () => {
  const r = spawnSync(process.execPath, [CLI, '--version'], { encoding: 'utf8' });
  assert.strictEqual(r.stdout.trim(), require('../../package.json').version);
});
