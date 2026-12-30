#!/usr/bin/env node
// npx launcher for agentic-flow.
//
//   npx @morphe-consulting/agentic-flow                  guided set-up (same as: install)
//   npx @morphe-consulting/agentic-flow install --yes    take every default, install missing tools, ask nothing
//   npx @morphe-consulting/agentic-flow status | update | project ... | config ... | uninstall
//
// Launcher options (taken out before the rest goes to afp):
//   --directory <path>   where the process repository lives (default ~/code/agentic-flow; a clone already at
//                        ~/code/agentic-flow-process, the repository's earlier name, is used instead)
//   --ref <tag|branch>   clone this branch or release tag instead of the released one (`stable`); `--ref main`
//                        follows every merge. A tag cannot be updated with `update`
//   --repo <url>         clone from here (default: the team repository)
//
// It clones the repository if it is not there, finds Python 3.9 or later, then runs setup/afp.py with
// every other argument. An existing clone is never switched to another branch or tag: the bots on
// that machine read it live. Use `update` to pull it forward.
'use strict';
const { spawnSync } = require('child_process');
const fs = require('fs');
const os = require('os');
const path = require('path');

const pkg = require('../package.json');
const DEFAULT_REPO = 'https://github.com/morphe-consulting/agentic-flow.git';
const isWin = process.platform === 'win32';

function take(args, flag) {
  const i = args.indexOf(flag);
  if (i === -1) return null;
  const v = args[i + 1];
  args.splice(i, 2);
  return v;
}

function has(cmd) {
  const r = spawnSync(isWin ? 'where' : 'command', isWin ? [cmd] : ['-v', cmd], { shell: !isWin, stdio: 'ignore' });
  return r.status === 0;
}

function run(cmd, args, opts = {}) {
  return spawnSync(cmd, args, { stdio: 'inherit', ...opts }).status;
}

// true or false when the repository answered; null when it could not be asked (that is not "no such branch").
function remoteHasBranch(repo, name) {
  const r = spawnSync('git', ['ls-remote', '--heads', repo, name], { encoding: 'utf8', stdio: ['ignore', 'pipe', 'ignore'] });
  if (r.status === 0) return r.stdout.split('\n').some((line) => line.trim().endsWith(`refs/heads/${name}`));
  if (has('gh') && /github\.com[/:]/.test(repo)) {   // a private repository git cannot read yet, but gh can
    const slug = repo.replace(/^.*github\.com[/:]/, '').replace(/\.git$/, '');
    const g = spawnSync('gh', ['api', `repos/${slug}/branches/${name}`, '--silent'], { encoding: 'utf8', stdio: ['ignore', 'ignore', 'pipe'] });
    if (g.status === 0) return true;
    // 404 is also what GitHub says of a repository this account cannot see: only when the repository
    // itself answers is a missing branch really missing.
    if (/404|Not Found/i.test(g.stderr || '') && spawnSync('gh', ['api', `repos/${slug}`, '--silent'], { stdio: 'ignore' }).status === 0) return false;
  }
  return null;
}

function findPython() {
  const tries = isWin ? [['py', ['-3']], ['python', []], ['python3', []]] : [['python3', []], ['python', []]];
  for (const [cmd, pre] of tries) {
    const r = spawnSync(cmd, [...pre, '-c', 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)'], { stdio: 'ignore' });
    if (r.status === 0) return [cmd, pre];
  }
  return null;
}

function hint(tool) {
  const h = {
    git: { darwin: 'xcode-select --install', linux: 'sudo apt-get install -y git', win32: 'winget install --id Git.Git -e' },
    python: { darwin: 'xcode-select --install   (or: brew install python)', linux: 'sudo apt-get install -y python3',
              win32: 'winget install --id Python.Python.3.12 -e' },
  };
  return (h[tool] || {})[process.platform] || 'see the tool\'s website';
}

function main() {
  const args = process.argv.slice(2);
  if (args[0] === '--version' || args[0] === '-v') {
    console.log(pkg.version);
    return 0;
  }
  // Match the existing launcher option removal on a COPY before any probes.
  const command = [...args];
  for (const flag of ['--directory', '--repo', '--ref']) take(command, flag);
  if (command[0] === 'host-capacity') {
    console.error('agentic-flow: host-capacity does not run through npm; use the installed afp command');
    return 2;
  }
  // A machine set up under the repository's earlier name keeps the clone it has.
  const earlier = path.join(os.homedir(), 'code', 'agentic-flow-process');
  const usual = fs.existsSync(path.join(earlier, '.git')) ? earlier : path.join(os.homedir(), 'code', 'agentic-flow');
  const dir = path.resolve((take(args, '--directory') || usual).replace(/^~/, os.homedir()));
  const repo = take(args, '--repo') || DEFAULT_REPO;
  let ref = take(args, '--ref');
  if (!args.length || args[0].startsWith('-')) args.unshift('install');

  if (!has('git')) {
    console.error(`git is needed first:  ${hint('git')}`);
    return 1;
  }
  const py = findPython();
  if (!py) {
    console.error(`Python 3.9 or later is needed first:  ${hint('python')}`);
    return 1;
  }

  if (!fs.existsSync(path.join(dir, 'setup', 'afp.py'))) {
    if (fs.existsSync(dir) && fs.readdirSync(dir).length) {
      console.error(`${dir} exists but is not the process repository. Choose another place with --directory.`);
      return 1;
    }
    fs.mkdirSync(path.dirname(dir), { recursive: true });
    // A branch, so `afp update` can pull it forward later. `stable` is moved to each release; `main` takes
    // every merge. A repository without `stable` (a fork, an older copy) is cloned at `main`.
    if (!ref) {
      const released = remoteHasBranch(repo, 'stable');
      if (released === null) {
        console.error('Could not ask the repository which branches it has. Check the network, or sign in to GitHub first');
        console.error('(gh auth login, then gh auth setup-git). To choose yourself, add  --ref stable  or  --ref main.');
        return 1;
      }
      ref = released ? 'stable' : 'main';
    }
    console.log(`Cloning the process repository (${ref}) into ${dir}`);
    let code = run('git', ['clone', '--branch', ref, repo, dir]);
    if (code !== 0 && has('gh')) {
      const slug = repo.replace(/^.*github\.com[/:]/, '').replace(/\.git$/, '');
      code = run('gh', ['repo', 'clone', slug, dir, '--', '--branch', ref]);
    }
    if (code !== 0) {
      console.error('Could not clone it. Check the network, or sign in to GitHub first (gh auth login, then gh auth setup-git)');
      console.error('and make sure your GitHub account can read it.');
      return code || 1;
    }
  } else if (ref) {
    console.log(`Using the existing clone at ${dir}; --ref is only used when cloning (the bots read this clone live).`);
  }

  const [cmd, pre] = py;
  return run(cmd, [...pre, path.join(dir, 'setup', 'afp.py'), ...args], { cwd: dir }) ?? 1;
}

process.exit(main());
