'use strict';
const test = require('node:test'), assert = require('node:assert'), path = require('node:path');
const { codeRoot, execTeamDir } = require('../paths.cjs');

test('code root defaults to ~/code and follows EXECUTABLE_CODE_ROOT', () => {
    assert.strictEqual(codeRoot('/h', {}), path.join('/h', 'code'));
    assert.strictEqual(codeRoot('/h', { EXECUTABLE_CODE_ROOT: '/src' }), '/src');
});

test('exec-team dir follows EXEC_TEAM_DIR, else sits in the code root', () => {
    assert.strictEqual(execTeamDir('/h', {}), path.join('/h', 'code', 'exec-team'));
    assert.strictEqual(execTeamDir('/h', { EXECUTABLE_CODE_ROOT: '/src' }), path.join('/src', 'exec-team'));
    assert.strictEqual(execTeamDir('/h', { EXEC_TEAM_DIR: '/x/team' }), '/x/team');
});

test('a leading ~ in either setting means the home folder', () => {
    assert.strictEqual(codeRoot('/h', { EXECUTABLE_CODE_ROOT: '~/src' }), path.join('/h', 'src'));
    assert.strictEqual(execTeamDir('/h', { EXEC_TEAM_DIR: '~/team' }), path.join('/h', 'team'));
});

test('cleanup refuses a host config that misses a relocated jobs folder', () => {
    const fs = require('node:fs'), os = require('node:os');
    const { loadHostConfig, defaults } = require('../worktree-cleanup.cjs');
    const home = fs.realpathSync(fs.mkdtempSync(path.join(os.tmpdir(), 'wc-home-')));
    const env = { EXEC_TEAM_DIR: path.join(home, 'elsewhere/exec-team') };
    const state = path.join(home, '.local/state/executable-workflow');
    fs.mkdirSync(state, { recursive: true });
    fs.writeFileSync(path.join(state, 'worktree-cleanup-allowlist.json'), JSON.stringify({ version: 1, repositories: [{ path: 'products/widget', github: 'ExampleOrg/widget', default: true, roots: ['products/worktrees'] }] }), { mode: 0o600 });
    const settings = { ...defaults(home, {}), stateRootsComplete: false };
    fs.writeFileSync(path.join(state, 'worktree-cleanup-config.json'), JSON.stringify({ version: 1, enabled: true, settings }), { mode: 0o600 });
    assert.throws(() => loadHostConfig(home, env), /not covered/);
});

test('cleanup defaults follow the code root', () => {
    const { defaults } = require('../worktree-cleanup.cjs');
    const fs = require('node:fs'), os = require('node:os');
    const tmp = fs.realpathSync(fs.mkdtempSync(path.join(os.tmpdir(), 'wc-list-'))), list = path.join(tmp, 'list.json');
    fs.writeFileSync(list, JSON.stringify({ version: 1, repositories: [{ path: 'products/widget', github: 'ExampleOrg/widget', default: true, roots: ['products/worktrees'] }] }), { mode: 0o600 });
    const settings = defaults('/h', { EXECUTABLE_CODE_ROOT: '/src', WORKTREE_CLEANUP_ALLOWLIST: list });
    assert.strictEqual(settings.repositories[0].path, path.join('/src', 'products', 'widget'));
    assert.strictEqual(settings.jobsDirs[0], path.join('/src', 'exec-team', 'data', 'developer-jobs'));
});

test('a symlinked code root is still refused as a project', () => {
    const fs = require('node:fs'), os = require('node:os');
    const tmp = fs.realpathSync(fs.mkdtempSync(path.join(os.tmpdir(), 'code-root-link-')));
    const real = path.join(tmp, 'real-code'), link = path.join(tmp, 'code-link');
    fs.mkdirSync(real); fs.symlinkSync(real, link);
    const before = process.env.EXECUTABLE_CODE_ROOT;
    process.env.EXECUTABLE_CODE_ROOT = link;
    try {
        const { explicitProject } = require('../terminal/engine.cjs');
        assert.throws(() => explicitProject(link), /isolated project/);
        assert.throws(() => explicitProject(real), /isolated project/);
        const project = path.join(real, 'app'); fs.mkdirSync(project);
        assert.strictEqual(explicitProject(path.join(link, 'app')), project);
    } finally {
        if (before === undefined) delete process.env.EXECUTABLE_CODE_ROOT; else process.env.EXECUTABLE_CODE_ROOT = before;
        fs.rmSync(tmp, { recursive: true, force: true });
    }
});
