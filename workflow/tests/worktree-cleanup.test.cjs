'use strict';
const { test } = require('node:test'), assert = require('node:assert/strict'), fs = require('node:fs'), os = require('node:os'), path = require('node:path'), { execFileSync, spawnSync } = require('node:child_process');
const { sweep } = require('../worktree-cleanup.cjs');
const channelUuid = 'ABCDEF01-2345-6789-ABCD-EF0123456789';
const channelPrefix = 'p123456\ncnode\nfcwd\ntDIR\nn/elsewhere\n';
const channelRecord = name => `f3\ntCHAN\nn${name}\n`;
const channelFlags = ['', 'exclusive', 'user-packet-pool', 'exclusive user-packet-pool'];
for (const monitor of ['monitor-tx', 'monitor-rx', 'monitor-tx-rx'])
    for (const copy of ['', '-no-copy'])
        for (const suffix of ['', ' exclusive', ' user-packet-pool', ' exclusive user-packet-pool'])
            channelFlags.push(monitor + copy + suffix);
const invalidChannels = [
    '', 'channel: Operation not permitted', '(revoked)', `${channelUuid}[1]`,
    `${channelUuid.toLowerCase()}[1] `, 'ABC[1] ', `${channelUuid}[-1] `,
    `${channelUuid}[+1] `, `${channelUuid}[1.0] `, `${channelUuid}[] `,
    `${channelUuid}[1] monitor`, `${channelUuid}[1] no-copy`,
    `${channelUuid}[1] exclusive monitor-tx`, `${channelUuid}[1] user-packet-pool exclusive`,
    `${channelUuid}[1] exclusive exclusive`, `${channelUuid}[1] monitor-tx garbage`,
    `${channelUuid}[1] exclusive `, `${channelUuid}[1]  exclusive`,
];
// The list the cleanup tool may touch is the owner's own file, so each test home gets one (made-up names).
function allow(home) {
    const fs = require('node:fs'), path = require('node:path');
    const extra = [
        ['clients/support-desk', 'example-org/support-desk', 'support-desk', ['worktrees']],
        ['products/frontend', 'ExampleOrg/frontend', 'frontend', []],
        ['products/suite/governance', 'ExampleOrg/governance', 'governance', []],
        ['products/suite/core', 'ExampleOrg/core', 'core', []],
        ['products/suite/platform-architecture', 'ExampleOrg/platform-architecture', 'platform-architecture', []],
        ['products/suite/data', 'ExampleOrg/data', 'data', []],
        ['mobile-app', 'example-user/mobile-app', 'mobile-app', ['mobile-app-worktrees']],
        ['team-runtime', 'example-user/team-runtime', 'team-runtime', ['team-runtime-worktrees']],
        ['clients/globex/infra', 'Globex-Org/infra-core', 'globex-infra', ['clients/globex/worktrees', 'clients/globex/infra/.worktrees']],
    ].map(([repo, github, name, more]) => ({ path: repo, github, roots: [repo + '/.claude/worktrees', '.worktrees/' + name, ...more] }));
    const repositories = [
        { path: 'products/widget', github: 'ExampleOrg/widget', default: true, roots: ['products/widget/.claude/worktrees', 'products/worktrees', 'products/widget-worktrees'] },
        ...[['admin-apps', 'admin'], ['partner-api', 'partner-api'], ['partner-apps', 'partner-apps']].map(([directory, github]) => ({
            path: 'clients/acme/' + directory, github: 'Acme-Platform/' + github, roots: ['clients/acme/worktrees']
        })),
        ...extra
    ];
    const file = path.join(home, '.local/state/executable-workflow/worktree-cleanup-allowlist.json');
    fs.mkdirSync(path.dirname(file), { recursive: true });
    fs.writeFileSync(file, JSON.stringify({ version: 1, repositories }), { mode: 0o600 });
}

test('Darwin CHAN accepts canonical UUID decimal port and every emitted ordered flag combination', () => {
    const { inspectProcesses } = require('../worktree-cleanup.cjs');
    for (const port of ['0', '1', '1234567890'])
        for (const flags of channelFlags)
            assert.doesNotThrow(() => inspectProcesses(channelPrefix + channelRecord(`${channelUuid}[${port}] ${flags}`), '/repo', '/repo/tree'));
});
test('Darwin CHAN refuses invalid names and preserves complete process traversal', () => {
    const { inspectProcesses } = require('../worktree-cleanup.cjs');
    const valid = channelRecord(`${channelUuid}[1] `);
    for (const output of [
        ...invalidChannels.map(name => channelPrefix + channelRecord(name)),
        channelPrefix + 'f3\ntCHAN\n', channelPrefix + 'f3\nnchannel\n',
        channelPrefix + 'f3\ntUNKNOWN\nnchannel\n', channelPrefix + valid.slice(0, -1),
        'p123456\ncnode\n' + valid,
        channelPrefix + valid + 'f4\ntREG\nn/repo/tree/file\n',
        channelPrefix + valid + 'p789\ncnode\nfcwd\ntDIR\nn/repo\n',
        'p123456\ncnode\nfcwd\ntDIR\nn/repo/tree\n' + valid,
    ]) assert.throws(() => inspectProcesses(output, '/repo', '/repo/tree'));
});
test('actual channel activity permits compatibility and apply refuses invalid or later active evidence without changing task or checkout bytes', t => {
    const { activity } = require('../worktree-cleanup.cjs');
    for (const name of [null, ...invalidChannels, 'later-active-file']) {
        const f = fixture(t), home = path.join(f.dir, 'host'), state = path.join(home, '.local/state/executable-workflow');
        fs.mkdirSync(path.join(state, 'tasks'), { recursive: true });
        const task = path.join(state, 'tasks', 'task.json'), taskBody = Buffer.from('{"version":1,"project":"/unrelated"}');
        fs.writeFileSync(task, taskBody);
        const file = path.join(f.wt, 'file'), fileBody = fs.readFileSync(file);
        f.config.stateRoots = [state];
        const output = channelPrefix + channelRecord(name === null || name === 'later-active-file' ? `${channelUuid}[1] ` : name)
            + (name === 'later-active-file' ? `f4\ntREG\nn${file}\n` : '');
        f.adapters.activity = (c, r, w) => activity(c, r, w, () => output, { home, env: {} });
        const result = sweep(f.config, { apply: name !== null }, f.adapters).results[0];
        assert.equal(result.status, name === null ? 'eligible' : 'retained');
        assert.ok(fs.existsSync(f.wt));
        assert.deepEqual(fs.readFileSync(file), fileBody);
        assert.deepEqual(fs.readFileSync(task), taskBody);
    }
});
const taskLimit = 8 * 1024 * 1024;
function taskBytes(size, fields = {}) {
    const value = JSON.stringify({ version: 1, project: '/unrelated', ...fields, snapshot: '' });
    return Buffer.from(value.replace('"snapshot":""', '"snapshot":"' + 'x'.repeat(size - Buffer.byteLength(value)) + '"'));
}
test('task reader accepts complete UTF-8 records through exactly 8MiB and keeps bytes', t => {
    const { readTaskJson } = require('../worktree-cleanup.cjs');
    const dir = fs.mkdtempSync(path.join(fs.realpathSync(os.tmpdir()), 'task-reader-'));
    t.after(() => fs.rmSync(dir, { recursive: true, force: true }));
    for (const size of [2178321, taskLimit]) {
        const p = path.join(dir, 'task.json'), bytes = taskBytes(size, { label: 'é' });
        fs.writeFileSync(p, bytes);
        assert.equal(readTaskJson(p).label, 'é');
        assert.deepEqual(fs.readFileSync(p), bytes);
    }
});
test('large unrelated tasks continue to process inspection and all matching flags retain unchanged', t => {
    const { activity, activityState } = require('../worktree-cleanup.cjs');
    for (const flag of [null, 'pending', 'pendingTurn', 'inFlight', 'pendingRequest', 'pendingPhase', 'running', 'needsReconcile', 'discovery']) {
        const f = fixture(t), tasks = path.join(f.config.stateRoots[0], 'tasks');
        fs.mkdirSync(tasks);
        const p = path.join(tasks, 'task.json'), bytes = taskBytes(2178321, flag ? { project: f.repo, [flag]: flag === 'discovery' ? { pending: true } : true } : {});
        fs.writeFileSync(p, bytes);
        if (!flag) {
            let inspected = false;
            f.config.stateRoots.push(path.join(f.dir, '.local/state/executable-workflow'));
            activity(f.config, f.config.repositories[0], f.wt, () => { inspected = true; return 'p123456\ncnode\nfcwd\ntDIR\nn/elsewhere\n'; }, { home: f.dir, env: {} });
            assert.ok(inspected);
        } else {
            f.adapters.activity = activityState;
            for (const project of [f.repo, f.wt]) {
                const matchingBytes = taskBytes(2178321, { project, [flag]: flag === 'discovery' ? { pending: true } : true });
                fs.writeFileSync(p, matchingBytes);
                const result = sweep(f.config, { apply: true }, f.adapters).results[0];
                assert.match(result.reason, /pending CLI task/);
                assert.ok(fs.existsSync(f.wt));
                assert.deepEqual(fs.readFileSync(p), matchingBytes);
            }
        }
        if (!flag) assert.deepEqual(fs.readFileSync(p), bytes);
    }
});
test('malformed UTF-8 task bytes retain checkout and evidence with descriptor closed', t => {
    const { activityState, readTaskJson } = require('../worktree-cleanup.cjs'), f = fixture(t);
    const tasks = path.join(f.config.stateRoots[0], 'tasks'); fs.mkdirSync(tasks);
    const p = path.join(tasks, 'task.json');
    const bytes = Buffer.concat([Buffer.from('{"version":1,"project":"/unrelated","snapshot":"'), Buffer.from([0xc3, 0x28]), Buffer.from('"}')]);
    fs.writeFileSync(p, bytes);
    const close = fs.closeSync;
    let closed = 0;
    fs.closeSync = (...args) => { closed++; return close(...args); };
    try { assert.throws(() => readTaskJson(p), /encoded data|UTF-8/i); }
    finally { fs.closeSync = close; }
    assert.equal(closed, 1);
    f.adapters.activity = activityState;
    assert.equal(sweep(f.config, { apply: true }, f.adapters).results[0].status, 'retained');
    assert.ok(fs.existsSync(f.wt));
    assert.deepEqual(fs.readFileSync(p), bytes);
});
test('regular-to-FIFO open race refuses promptly and closes descriptor; no-NONBLOCK mutation times out', t => {
    const dir = fs.mkdtempSync(path.join(fs.realpathSync(os.tmpdir()), 'task-fifo-race-'));
    t.after(() => fs.rmSync(dir, { recursive: true, force: true }));
    const source = require.resolve('../worktree-cleanup.cjs');
    const child = `
        const fs = require('node:fs'), path = require('node:path'), assert = require('node:assert/strict');
        const { execFileSync } = require('node:child_process'), Module = require('node:module');
        const source = process.argv[1], p = process.argv[2], mutant = process.argv[3] === 'mutant';
        const moduleCopy = new Module(source); moduleCopy.filename = source;
        moduleCopy.paths = Module._nodeModulePaths(path.dirname(source));
        let code = fs.readFileSync(source, 'utf8');
        if (mutant) {
            assert.ok(code.includes(' | fs.constants.O_NONBLOCK'));
            code = code.replace(' | fs.constants.O_NONBLOCK', '');
        }
        moduleCopy._compile(code, source);
        fs.writeFileSync(p, '{"version":1,"project":"/unrelated"}');
        const open = fs.openSync, close = fs.closeSync;
        let readerFd, closed = 0, replaced = false;
        fs.openSync = (file, ...args) => {
            if (file === p && !replaced) {
                replaced = true; fs.unlinkSync(p); execFileSync('mkfifo', [p]);
                readerFd = open(file, ...args); return readerFd;
            }
            return open(file, ...args);
        };
        fs.closeSync = (fd) => { if (fd === readerFd) closed++; return close(fd); };
        assert.throws(() => moduleCopy.exports.readTaskJson(p), /unstable|nonregular/);
        assert.ok(replaced); assert.equal(closed, 1);
    `;
    const normal = spawnSync(process.execPath, ['-e', child, source, path.join(dir, 'normal.json'), 'normal'], { timeout: 5000, encoding: 'utf8' });
    assert.ifError(normal.error);
    assert.equal(normal.status, 0, normal.stderr);
    const mutant = spawnSync(process.execPath, ['-e', child, source, path.join(dir, 'mutant.json'), 'mutant'], { timeout: 5000, killSignal: 'SIGTERM', encoding: 'utf8' });
    assert.equal(mutant.error?.code, 'ETIMEDOUT');
});
test('invalid and oversized unrelated task evidence retains checkout and exact record in apply mode', t => {
    const { activityState } = require('../worktree-cleanup.cjs');
    for (const bytes of [taskBytes(taskLimit + 1), Buffer.concat([taskBytes(2178321), Buffer.from('garbage')]), Buffer.concat([Buffer.from([0xef, 0xbb, 0xbf]), taskBytes(2178321)]), Buffer.from('{'), taskBytes(2178321, { version: 2 })]) {
        const f = fixture(t), tasks = path.join(f.config.stateRoots[0], 'tasks');
        fs.mkdirSync(tasks);
        const p = path.join(tasks, 'task.json'); fs.writeFileSync(p, bytes);
        f.adapters.activity = activityState;
        assert.equal(sweep(f.config, { apply: true }, f.adapters).results[0].status, 'retained');
        assert.ok(fs.existsSync(f.wt));
        assert.deepEqual(fs.readFileSync(p), bytes);
    }
});
function fixture(t) {
    const dir = fs.mkdtempSync(path.join(fs.realpathSync(os.tmpdir()), 'cleanup-fixture-'));
    t.after(() => fs.rmSync(dir, {
        recursive: true, force: true
    }));
    const repo = path.join(dir, 'repo'), roots = path.join(dir, 'trees'), wt = path.join(roots, 'feature');
    fs.mkdirSync(repo);
    fs.mkdirSync(roots);
    const git = (p, ...a) => execFileSync('git', [
        '-c', 'user.name=Test', '-c', 'user.email=test@example.invalid', ...a
    ], {
        cwd: p, encoding: 'utf8', stdio: [
            'ignore', 'pipe', 'pipe'
        ]
    }).trim();
    git(repo, 'init', '-b', 'main');
    fs.writeFileSync(path.join(repo, 'file'), 'base');
    git(repo, 'add', '.');
    git(repo, 'commit', '-m', 'base');
    git(repo, 'worktree', 'add', '-b', 'feature', wt);
    fs.writeFileSync(path.join(wt, 'file'), 'feature');
    git(wt, 'commit', '-am', 'feature');
    const head = git(wt, 'rev-parse', 'HEAD');
    git(repo, 'merge', '--no-ff', 'feature', '-m', 'merge');
    const merge = git(repo, 'rev-parse', 'HEAD');
    const config = {
        repositories: [
            {
                path: repo, github: 'Example/repo', roots: [
                    roots
                ]
            }
        ], auditDir: path.join(dir, 'audit'), stateRoots: [
            path.join(dir, 'state')
        ], jobsDirs: [
            path.join(dir, 'jobs')
        ], stateRootsComplete: true, maxCandidates: 10
    };
    fs.mkdirSync(config.stateRoots[0]);
    fs.mkdirSync(config.jobsDirs[0]);
    const adapters = {
        verifyPr: () => ({
            number: 1, headRefName: 'feature', headRefOid: head, baseRefName: 'main', mergeCommit: {
                oid: merge
            }, mergedAt: '2020-01-01T00:00:00Z', isCrossRepository: false, headRepository: {
                nameWithOwner: 'Example/repo'
            }
        }), fetchBase: () => merge, activity: () => {
        }, now: () => Date.now()
    };
    return {
        dir, repo, wt, git, head, config, adapters
    };
}
test('task reader rejects symlinks, directories and FIFO without blocking', t => {
    const { readTaskJson } = require('../worktree-cleanup.cjs'), f = fixture(t);
    const p = path.join(f.dir, 'task.json');
    fs.symlinkSync(path.join(f.repo, 'file'), p);
    assert.throws(() => readTaskJson(p), /symlink/);
    fs.unlinkSync(p); fs.mkdirSync(p);
    assert.throws(() => readTaskJson(p), /nonregular/);
    fs.rmdirSync(p); execFileSync('mkfifo', [p]);
    assert.throws(() => readTaskJson(p), /nonregular/);
});
test('task descriptor reads are bounded, handle short reads and close on every failure', t => {
    const { readTaskJson } = require('../worktree-cleanup.cjs'), f = fixture(t), p = path.join(f.dir, 'task.json');
    for (const mode of ['short', 'replace', 'modify', 'grow', 'error', 'parent-link']) {
        const parent = path.join(f.dir, 'parent');
        if (!fs.existsSync(parent)) fs.mkdirSync(parent);
        const target = mode === 'parent-link' ? path.join(parent, 'task.json') : p;
        fs.writeFileSync(target, taskBytes(2178321));
        const read = fs.readSync, close = fs.closeSync;
        let consumed = 0, calls = 0, closed = 0, readerFd;
        fs.closeSync = (...args) => { if (args[0] === readerFd) closed++; return close(...args); };
        fs.readSync = (fd, buffer, offset, length, position) => {
            readerFd = fd;
            assert.ok(length <= 64 * 1024);
            assert.ok(length <= taskLimit + 1 - consumed);
            if (++calls === 1) {
                if (mode === 'replace') { fs.renameSync(target, target + '.old'); fs.writeFileSync(target, taskBytes(2178321)); }
                if (mode === 'modify') fs.writeFileSync(target, taskBytes(2178321, { changed: true }));
                if (mode === 'grow') fs.appendFileSync(target, 'x'.repeat(taskLimit));
                if (mode === 'error') throw Error('unreadable task');
                if (mode === 'parent-link') { fs.renameSync(parent, parent + '.old'); fs.symlinkSync(parent + '.old', parent); }
            }
            const count = read(fd, buffer, offset, mode === 'short' ? Math.min(length, 11111) : length, position);
            consumed += count;
            return count;
        };
        try {
            if (mode === 'short') assert.equal(readTaskJson(target).version, 1);
            else assert.throws(() => readTaskJson(target), /unstable|oversized|unreadable|symlink/);
            assert.ok(consumed <= taskLimit + 1);
            assert.equal(closed, 1);
        } finally { fs.readSync = read; fs.closeSync = close; }
    }
});
test('one-byte short task reads have bounded allocation and retained backing capacity', t => {
    const { readTaskJson } = require('../worktree-cleanup.cjs');
    const dir = fs.mkdtempSync(path.join(fs.realpathSync(os.tmpdir()), 'task-memory-'));
    t.after(() => fs.rmSync(dir, { recursive: true, force: true }));
    const p = path.join(dir, 'task.json'); fs.writeFileSync(p, taskBytes(1024));
    const read = fs.readSync, alloc = Buffer.alloc;
    let allocated = 0, calls = 0;
    const backingBuffers = new Set();
    Buffer.alloc = (size, ...args) => { allocated += size; return alloc(size, ...args); };
    fs.readSync = (fd, buffer, offset, length, position) => {
        assert.ok(length <= 64 * 1024);
        backingBuffers.add(buffer.buffer);
        calls++;
        return read(fd, buffer, offset, Math.min(length, 1), position);
    };
    try { assert.equal(readTaskJson(p).version, 1); }
    finally { fs.readSync = read; Buffer.alloc = alloc; }
    const retained = [...backingBuffers].reduce((total, backing) => total + backing.byteLength, 0);
    assert.equal(calls, 1025);
    assert.ok(allocated <= taskLimit + 1, 'allocated ' + allocated + ' bytes for 1024-byte task');
    assert.ok(retained <= taskLimit + 1, 'retained backing capacity ' + retained);
});
test('generic developer job JSON keeps its 2MiB ceiling', t => {
    const { activityState } = require('../worktree-cleanup.cjs'), f = fixture(t);
    fs.writeFileSync(path.join(f.config.jobsDirs[0], 'job.json'), taskBytes(2178321, { worktree: '/unrelated', status: 'completed' }));
    assert.throws(() => activityState(f.config, f.config.repositories[0], f.wt), /oversized state/);
});
test('eligible apply removes only checkout, preserves branch and durable before/after receipt', t => {
    const f = fixture(t), r = sweep(f.config, {
        apply: true
    }, f.adapters);
    assert.equal(r.results[0].status, 'removed');
    assert.equal(fs.existsSync(f.wt), false);
    assert.equal(f.git(f.repo, 'rev-parse', 'feature'), f.head);
    const receipt = JSON.parse(fs.readFileSync(r.results[0].receipt));
    assert.equal(receipt.phase, 'removed');
    assert.equal(receipt.evidence.head, f.head);
    assert.equal(sweep(f.config, {
        apply: true
    }, f.adapters).results.length, 0);
});
test('dry run uses evaluator without removing', t => {
    const f = fixture(t);
    assert.equal(sweep(f.config, {}, f.adapters).results[0].status, 'eligible');
    assert.ok(fs.existsSync(f.wt));
});
for (const [name, change] of Object.entries({
    tracked: f => fs.writeFileSync(path.join(f.wt, 'file'), 'dirty'), untracked: f => fs.writeFileSync(path.join(f.wt, 'draft.md'), 'draft'), ignored: f => {
        fs.writeFileSync(path.join(f.repo, '.git/info/exclude'), 'secret\n');
        fs.writeFileSync(path.join(f.wt, 'secret'), 'retain');
    }, locked: f => f.git(f.repo, 'worktree', 'lock', f.wt), operation: f => fs.writeFileSync(f.git(f.wt, 'rev-parse', '--git-path', 'MERGE_HEAD'), f.head), newCommit: f => {
        fs.writeFileSync(path.join(f.wt, 'file'), 'new');
        f.git(f.wt, 'commit', '-am', 'new');
    }, activity: f => {
        f.adapters.activity = () => {
            throw Error('process evidence unavailable');
        };
    }, grace: f => {
        const orig = f.adapters.verifyPr;
        f.adapters.verifyPr = () => ({
            ...orig(), mergedAt: new Date().toISOString()
        });
    }, fork: f => {
        const orig = f.adapters.verifyPr;
        f.adapters.verifyPr = () => ({
            ...orig(), isCrossRepository: true
        });
    }, github: f => {
        f.adapters.verifyPr = () => {
            throw Error('GitHub unavailable');
        };
    }, unknownState: f => {
        f.config.stateRootsComplete = false;
    }, symlink: f => fs.symlinkSync('file', path.join(f.wt, 'link')), nested: f => {
        fs.mkdirSync(path.join(f.wt, 'nested'));
        f.git(path.join(f.wt, 'nested'), 'init');
    }
}))
    test(`retains ${name}`, t => {
        const f = fixture(t);
        change(f);
        assert.equal(sweep(f.config, {
            apply: true
        }, f.adapters).results[0].status, 'retained');
        assert.ok(fs.existsSync(f.wt));
    });
test('race revalidation retains changed HEAD', t => {
    const f = fixture(t);
    f.adapters.beforeRevalidate = () => {
        fs.writeFileSync(path.join(f.wt, 'file'), 'race');
        f.git(f.wt, 'commit', '-am', 'race');
    };
    assert.equal(sweep(f.config, {
        apply: true
    }, f.adapters).results[0].status, 'retained');
    assert.ok(fs.existsSync(f.wt));
});
test('existing sweep lock is never stolen', t => {
    const f = fixture(t);
    const control = require('../worktree-cleanup.cjs').coordinationPaths(f.config.repositories[0]);
    fs.mkdirSync(control.directory, {
        recursive: true
    });
    fs.writeFileSync(control.lock, 'unknown');
    assert.equal(sweep(f.config, {
        apply: true
    }, f.adapters).status, 'busy');
    assert.ok(fs.existsSync(f.wt));
});
test('interrupted prepared receipt retains extant checkout without replay', t => {
    const f = fixture(t);
    f.adapters.removeWorktree = () => {
        throw Error('interruption after removal invocation');
    };
    sweep(f.config, {
        apply: true
    }, f.adapters);
    delete f.adapters.removeWorktree;
    assert.equal(sweep(f.config, {
        apply: true
    }, f.adapters).results[0].status, 'retained');
    assert.ok(fs.existsSync(f.wt));
});
test('authorized ignored root dependency cache is removable', t => {
    const f = fixture(t);
    fs.writeFileSync(path.join(f.repo, '.git/info/exclude'), 'node_modules/\n');
    fs.mkdirSync(path.join(f.wt, 'node_modules'));
    fs.writeFileSync(path.join(f.wt, 'node_modules', 'cache'), 'dependency');
    assert.equal(sweep(f.config, {
        apply: true
    }, f.adapters).results[0].status, 'removed');
});
test('squash merge uses original head and verified destination merge commit', t => {
    const f = fixture(t);
    f.git(f.repo, 'reset', '--hard', 'HEAD^1');
    f.git(f.repo, 'merge', '--squash', 'feature');
    f.git(f.repo, 'commit', '-m', 'squash');
    const merge = f.git(f.repo, 'rev-parse', 'HEAD'), original = f.adapters.verifyPr;
    f.adapters.verifyPr = () => ({
        ...original(), mergeCommit: {
            oid: merge
        }
    });
    f.adapters.fetchBase = () => merge;
    assert.equal(sweep(f.config, {
        apply: true
    }, f.adapters).results[0].status, 'removed');
});
test('merge removed from actual destination is retained', t => {
    const f = fixture(t);
    f.adapters.fetchBase = () => f.git(f.repo, 'rev-parse', 'HEAD^1');
    assert.equal(sweep(f.config, {
        apply: true
    }, f.adapters).results[0].status, 'retained');
});
test('ignored symlink and ignored nested repository are retained', t => {
    for (const type of [
        'symlink', 'nested'
    ]) {
        const f = fixture(t);
        fs.writeFileSync(path.join(f.repo, '.git/info/exclude'), 'node_modules/\n');
        fs.mkdirSync(path.join(f.wt, 'node_modules'));
        if (type === 'symlink')
            fs.symlinkSync('../file', path.join(f.wt, 'node_modules', 'link'));
        else {
            fs.mkdirSync(path.join(f.wt, 'node_modules', 'nested'));
            f.git(path.join(f.wt, 'node_modules', 'nested'), 'init');
        }
        assert.equal(sweep(f.config, {
            apply: true
        }, f.adapters).results[0].status, 'retained');
    }
});
test('CLI checkout and parent locks/guards retain without reclaim', t => {
    const { activityState: activity } = require('../worktree-cleanup.cjs');
    for (const parent of [
        true, false
    ])
        for (const suffix of [
            '.json', '.json.guard'
        ]) {
            const f = fixture(t);
            const locks = path.join(f.config.stateRoots[0], 'locks');
            fs.mkdirSync(locks);
            const name = require('node:crypto').createHash('sha256').update(parent ? f.repo : f.wt).digest('hex') + suffix;
            fs.writeFileSync(path.join(locks, name), 'malformed');
            f.adapters.activity = activity;
            const r = sweep(f.config, {
                apply: true
            }, f.adapters);
            assert.match(r.results[0].reason, /lock or guard/);
            assert.ok(fs.existsSync(path.join(locks, name)));
        }
});
test('running and queued original job files remain unchanged', t => {
    const { activityState: activity } = require('../worktree-cleanup.cjs');
    for (const status of [
        'queued', 'running'
    ]) {
        const f = fixture(t);
        const job = path.join(f.config.jobsDirs[0], 'job.json'), text = JSON.stringify({
            worktree: f.wt, status
        });
        fs.writeFileSync(job, text);
        f.adapters.activity = activity;
        const r = sweep(f.config, {
            apply: true
        }, f.adapters);
        assert.match(r.results[0].reason, /running or queued/);
        assert.equal(fs.readFileSync(job, 'utf8'), text);
    }
});
test('malformed job state fails closed', t => {
    const { activityState: activity } = require('../worktree-cleanup.cjs'), f = fixture(t);
    fs.writeFileSync(path.join(f.config.jobsDirs[0], 'job.json'), '{');
    f.adapters.activity = activity;
    assert.equal(sweep(f.config, {
        apply: true
    }, f.adapters).results[0].status, 'retained');
});
test('rotating bounded sweep does not starve later candidates', t => {
    const f = fixture(t);
    f.config.maxCandidates = 1;
    const second = path.join(path.dirname(f.wt), 'z-other');
    f.git(f.repo, 'worktree', 'add', '-b', 'other', second);
    const one = sweep(f.config, {}, f.adapters), two = sweep(f.config, {}, f.adapters);
    assert.notEqual(one.results[0].worktree, two.results[0].worktree);
    assert.equal(one.results.length, 1);
    assert.equal(two.results.length, 1);
});
test('both provider delivery policies invoke the single command', () => {
    const policy = fs.readFileSync(path.join(__dirname, '../POLICY.md'), 'utf8'), terminal = fs.readFileSync(path.join(__dirname, '../TERMINAL.md'), 'utf8');
    for (const body of [
        policy, terminal
    ]) {
        assert.match(body, /Claude and Codex/);
        assert.match(body, /agentic-flow worktree-cleanup/);
    }
    assert.match(fs.readFileSync(path.join(__dirname, '../manage.py'), 'utf8'), /ROOT\/'worktree-cleanup.cjs'/);
});
test('process snapshots reject active candidate/parent, truncation and inaccessible evidence', () => {
    const { inspectProcesses } = require('../worktree-cleanup.cjs');
    for (const text of [
        'p123456\ncnode\nfcwd\nn/repo/trees/feature\n', 'p123456\ncnode\nf3\nn/repo/trees/feature/file\n', 'p123456\ncnode\nfcwd\nn/repo\n', 'p123456\ncnode\nfcwd\nn/elsewhere', ''
    ])
        assert.throws(() => inspectProcesses(text, '/repo', '/repo/trees/feature'));
    assert.doesNotThrow(() => inspectProcesses('p123456\ncnode\nfcwd\ntDIR\nn/elsewhere\n', '/repo', '/repo/trees/feature'));
});
test('submodule index entries retain even with no initialized checkout', t => {
    const f = fixture(t);
    f.git(f.wt, 'update-index', '--add', '--cacheinfo', '160000,' + f.head + ',module');
    assert.equal(sweep(f.config, {
        apply: true
    }, f.adapters).results[0].status, 'retained');
});
test('assume-unchanged tracked modifications retain', t => {
    const f = fixture(t);
    f.git(f.wt, 'update-index', '--assume-unchanged', 'file');
    fs.writeFileSync(path.join(f.wt, 'file'), 'hidden edit');
    assert.equal(sweep(f.config, {
        apply: true
    }, f.adapters).results[0].status, 'retained');
});
test('actual CLI pending phase/request/discovery fields retain', t => {
    const { activityState } = require('../worktree-cleanup.cjs');
    for (const fields of [{
            pendingRequest: {
                request: 'work'
            }
        }, {
            pendingPhase: 'implement'
        }, {
            running: true
        }, {
            needsReconcile: true
        }, {
            discovery: {
                pending: {}
            }
        }]) {
        const f = fixture(t), tasks = path.join(f.config.stateRoots[0], 'tasks');
        fs.mkdirSync(tasks);
        fs.writeFileSync(path.join(tasks, 'task.json'), JSON.stringify({
            version: 1, project: f.repo, ...fields
        }));
        f.adapters.activity = activityState;
        assert.match(sweep(f.config, {
            apply: true
        }, f.adapters).results[0].reason, /pending CLI task/);
    }
});
test('mixed-case cursor visits every candidate', t => {
    const f = fixture(t);
    f.config.maxCandidates = 1;
    for (const n of ['A1', 'B2', 'a3', 'b4'])
        f.git(f.repo, 'worktree', 'add', '-b', 'branch-' + n, path.join(path.dirname(f.wt), n));
    const seen = new Set();
    for (let i = 0; i < 5; i++)
        seen.add(sweep(f.config, {}, f.adapters).results[0].worktree);
    assert.equal(seen.size, 5);
});
test('process parser rejects incomplete process or file records', () => {
    const { inspectProcesses } = require('../worktree-cleanup.cjs');
    for (const s of ['p123\n', 'p123\ncnode\n', 'p123\ncnode\nfcwd\n', 'p123\ncnode\nfcwd\nn/tmp\np456\n'])
        assert.throws(() => inspectProcesses(s, '/repo', '/repo/tree'));
});
test('final ignored-file race cancels prepared attempt and permits later cleanup', t => {
    const f = fixture(t);
    fs.writeFileSync(path.join(f.repo, '.git/info/exclude'), 'custom\n');
    f.adapters.beforeRemove = () => fs.writeFileSync(path.join(f.wt, 'custom'), 'new');
    const first = sweep(f.config, {
        apply: true
    }, f.adapters).results[0];
    assert.equal(first.status, 'retained');
    assert.equal(JSON.parse(fs.readFileSync(first.receipt)).phase, 'cancelled-before-remove');
    assert.equal(fs.readFileSync(path.join(f.wt, 'custom'), 'utf8'), 'new');
    fs.unlinkSync(path.join(f.wt, 'custom'));
    delete f.adapters.beforeRemove;
    assert.equal(sweep(f.config, {
        apply: true
    }, f.adapters).results[0].status, 'removed');
});
test('reused path gets new receipt and preserves earlier receipt', t => {
    const f = fixture(t), first = sweep(f.config, {
        apply: true
    }, f.adapters).results[0];
    f.git(f.repo, 'worktree', 'add', f.wt, 'feature');
    const second = sweep(f.config, {
        apply: true
    }, f.adapters).results[0];
    assert.equal(second.status, 'removed');
    assert.notEqual(first.receipt, second.receipt);
    assert.equal(JSON.parse(fs.readFileSync(first.receipt)).phase, 'removed');
});
test('failed final receipt reports removed-with-error', t => {
    const f = fixture(t);
    f.adapters.writeReceipt = (p, v) => {
        if (v.phase === 'removed')
            throw Error('disk failure');
        fs.writeFileSync(p, JSON.stringify(v));
    };
    const r = sweep(f.config, {
        apply: true
    }, f.adapters).results[0];
    assert.equal(r.status, 'removed-with-error');
    assert.equal(fs.existsSync(f.wt), false);
});
test('actual PR lookup rejects ambiguity and capped results', t => {
    const { verifyPr } = require('../worktree-cleanup.cjs'), f = fixture(t), p = f.adapters.verifyPr();
    for (const rows of [[p, p], Array(100).fill(p)])
        assert.throws(() => verifyPr(f.config.repositories[0], {
            head: f.head, branch: 'feature'
        }, () => JSON.stringify(rows)));
    assert.equal(verifyPr(f.config.repositories[0], {
        head: f.head, branch: 'feature'
    }, () => JSON.stringify([p])).number, 1);
});
test('production activity boundary validates controlled lsof records', t => {
    const { activity } = require('../worktree-cleanup.cjs'), f = fixture(t);
    const home = path.join(f.dir, 'host'), state = path.join(home, '.local/state/executable-workflow');
    fs.mkdirSync(state, {
        recursive: true
    });
    f.config.stateRoots = [state];
    assert.throws(() => activity(f.config, f.config.repositories[0], f.wt, () => 'p123\n', {
        home, env: {}
    }), /incomplete|malformed/);
});
test('shared persisted host config has disabled fallback and validated roots', t => {
    const { loadHostConfig, defaults } = require('../worktree-cleanup.cjs'), f = fixture(t), home = path.join(f.dir, 'home');
    fs.mkdirSync(home);
    assert.equal(loadHostConfig(home, {}).enabled, false);
    allow(home);
    assert.equal(loadHostConfig(home, {}).enabled, false);
    const file = path.join(home, '.local/state/executable-workflow/worktree-cleanup-config.json');
    fs.mkdirSync(path.dirname(file), {
        recursive: true
    });
    const settings = defaults(home, {});
    settings.stateRootsComplete = true;
    fs.writeFileSync(file, JSON.stringify({
        version: 1, enabled: true, settings
    }));
    assert.deepEqual(loadHostConfig(home, {}).settings, settings);
    const invalid = {
        ...settings, repositories: [{
                ...settings.repositories[0], roots: ['/arbitrary']
            }]
    };
    fs.writeFileSync(file, JSON.stringify({
        version: 1, enabled: true, settings: invalid
    }));
    assert.throws(() => loadHostConfig(home, {}), /allowlist/);
});
function hostSelection(t) {
    const { defaults, loadHostConfig } = require('../worktree-cleanup.cjs'), f = fixture(t), home = path.join(f.dir, 'home');
    const file = path.join(home, '.local/state/executable-workflow/worktree-cleanup-config.json');
    fs.mkdirSync(path.dirname(file), { recursive: true });
    allow(home);
    const settings = { ...defaults(home, {}), stateRootsComplete: true };
    const root = path.join(home, 'code/clients/acme/worktrees');
    const repositories = [['admin-apps', 'admin'], ['partner-api', 'partner-api'], ['partner-apps', 'partner-apps']].map(([directory, github]) => ({
        path: path.join(home, 'code/clients/acme', directory), github: 'Acme-Platform/' + github, roots: [root]
    }));
    const load = selected => {
        fs.writeFileSync(file, JSON.stringify({ version: 1, enabled: true, settings: { ...settings, repositories: selected } }), { mode: 0o600 });
        return loadHostConfig(home, {});
    };
    return { f, home, settings, repositories, root, load };
}
test('owner host configuration accepts exact Acme and mixed unique selections', t => {
    const h = hostSelection(t);
    for (const selected of [...h.repositories.map(r => [r]), h.repositories, [h.settings.repositories[0], ...h.repositories]]) {
        const loaded = h.load(selected);
        assert.equal(loaded.enabled, true);
        assert.deepEqual(loaded.settings.repositories, selected);
    }
    assert.deepEqual(h.load([{ ...h.settings.repositories[0], roots: h.settings.repositories[0].roots.slice(0, 1) }]).settings.repositories[0].roots, h.settings.repositories[0].roots.slice(0, 1));
});
test('owner host configuration rejects crossed identities, unsupported paths and roots, and ambiguous selections', t => {
    const h = hostSelection(t), admin = h.repositories[0];
    for (const selected of [[], [admin, admin], null, [null], [{ ...admin, github: h.repositories[1].github }],
        [{ ...admin, path: path.join(h.home, 'alternate-admin') }], [{ ...admin, github: 'Other/admin' }],
        [{ ...admin, roots: [path.dirname(h.root)] }], [{ ...admin, roots: [path.join(h.root, 'child')] }],
        [{ ...admin, roots: h.settings.repositories[0].roots }], [{ ...admin, roots: [] }], [{ ...admin, roots: undefined }],
        [{ ...admin, roots: [h.root, h.root] }]])
        assert.throws(() => h.load(selected), /allowlist/);
});
test('Acme-only selection sweeps only selected registered direct children and preserves branches', t => {
    const h = hostSelection(t), selected = h.repositories[0], f = h.f;
    fs.mkdirSync(path.dirname(selected.path), { recursive: true });
    fs.mkdirSync(h.root, { recursive: true });
    f.git(f.repo, 'clone', '--quiet', '--no-local', f.repo, selected.path);
    const wt = path.join(h.root, 'selected');
    f.git(selected.path, 'worktree', 'add', '-b', 'selected', wt);
    const head = f.git(wt, 'rev-parse', 'HEAD');
    const loaded = h.load([selected]);
    // The unselected default repository does not exist: traversing it would fail.
    assert.equal(fs.existsSync(h.settings.repositories[0].path), false);
    let evaluated = 0;
    const adapters = { ...f.adapters, verifyPr: (repo, state) => {
        evaluated++;
        assert.equal(repo.path, selected.path);
        return { ...f.adapters.verifyPr(), headRefName: state.branch, headRefOid: state.head, headRepository: { nameWithOwner: selected.github } };
    }};
    const report = sweep(loaded.settings, {}, adapters);
    assert.equal(report.results.length, 1);
    assert.equal(report.results[0].status, 'eligible');
    assert.equal(evaluated, 1);
    assert.ok(fs.existsSync(wt));
    assert.equal(f.git(selected.path, 'rev-parse', 'selected'), head);
    assert.ok(fs.existsSync(f.wt));
});
test('fetch owns unique ref and ignores interleaved FETCH_HEAD without touching unrelated refs', t => {
    const { fetchBase } = require('../worktree-cleanup.cjs');
    for (const interleaved of [false, true]) {
        const f = fixture(t), remote = path.join(f.dir, 'remote.git');
        f.git(f.repo, 'clone', '--bare', '--quiet', f.repo, remote);
        f.git(f.repo, 'remote', 'add', 'origin', 'https://github.com/Example/repo.git');
        f.git(f.repo, 'update-ref', 'refs/remotes/origin/main', f.head);
        const fetchHead = path.join(f.repo, '.git/FETCH_HEAD');
        fs.writeFileSync(fetchHead, 'prior fetch evidence\n');
        const expected = f.git(f.repo, 'rev-parse', 'main');
        let calls = 0;
        const run = (file, args, cwd) => {
            if (args.includes('fetch')) {
                calls++;
                assert.ok(args.includes('--no-write-fetch-head'));
                assert.ok(args.includes('--refmap='));
                assert.match(args.at(-1), /^refs\/heads\/main:refs\/executable-workflow\/cleanup\//);
                const actual = [...args];
                actual[actual.indexOf('origin')] = remote;
                const value = execFileSync(file, actual, {
                    cwd, encoding: 'utf8'
                });
                if (interleaved)
                    f.git(f.repo, 'fetch', '--quiet', remote, 'refs/heads/feature');
                return value;
            }
            return execFileSync(file, args, {
                cwd, encoding: 'utf8'
            });
        };
        assert.equal(fetchBase(f.config.repositories[0], f.adapters.verifyPr(), run), expected);
        assert.equal(calls, 1);
        assert.equal(f.git(f.repo, 'rev-parse', 'refs/remotes/origin/main'), f.head);
        assert.equal(f.git(f.repo, 'for-each-ref', '--format=%(refname)', 'refs/executable-workflow/cleanup'), '');
        if (interleaved)
            assert.match(fs.readFileSync(fetchHead, 'utf8'), new RegExp(f.head));
        else
            assert.equal(fs.readFileSync(fetchHead, 'utf8'), 'prior fetch evidence\n');
    }
});
test('removal child has no inspection timeout or buffered pipe termination', t => {
    const { removeWorktree } = require('../worktree-cleanup.cjs'), f = fixture(t);
    let checked = false;
    removeWorktree(f.config.repositories[0], f.wt, (file, args, opts) => {
        assert.equal(opts.timeout, undefined);
        assert.equal(opts.maxBuffer, undefined);
        assert.equal(opts.stdio, 'ignore');
        checked = true;
        return {
            status: 0
        };
    });
    assert.ok(checked);
});
test('final CLI lock race cancels before removal and preserves checkout', t => {
    const { activityState } = require('../worktree-cleanup.cjs'), f = fixture(t);
    f.adapters.activity = activityState;
    const dir = path.join(f.config.stateRoots[0], 'locks');
    fs.mkdirSync(dir);
    const lock = path.join(dir, require('node:crypto').createHash('sha256').update(f.wt).digest('hex') + '.json');
    f.adapters.beforeRemove = () => fs.writeFileSync(lock, 'new session');
    const first = sweep(f.config, {
        apply: true
    }, f.adapters).results[0];
    assert.equal(first.status, 'retained');
    assert.equal(JSON.parse(fs.readFileSync(first.receipt)).phase, 'cancelled-before-remove');
    assert.ok(fs.existsSync(f.wt));
    fs.unlinkSync(lock);
    delete f.adapters.beforeRemove;
    assert.equal(sweep(f.config, {
        apply: true
    }, f.adapters).results[0].status, 'removed');
});
test('QA1 unresolved cwd and socket-only process records refuse actual activity through sweep', t => {
    const { activity } = require('../worktree-cleanup.cjs');
    for (const output of ['p123\ncnode\nfcwd\nnunknown\n', 'p123\ncnode\nf3\nn127.0.0.1:443\n', 'p123\ncnode\nfcwd\ntDIR\nn/elsewhere\nf3\ntREG\nnunknown\n']) {
        const f = fixture(t), home = path.join(f.dir, 'host'), state = path.join(home, '.local/state/executable-workflow');
        fs.mkdirSync(state, {
            recursive: true
        });
        f.config.stateRoots = [state];
        f.adapters.activity = (c, r, w) => activity(c, r, w, () => output, {
            home, env: {}
        });
        const report = sweep(f.config, {
            apply: true
        }, f.adapters);
        assert.equal(report.results[0].status, 'retained');
        assert.ok(fs.existsSync(f.wt));
        assert.match(report.results[0].reason, /process|filesystem|cwd/);
    }
});
test('QA1 typed socket-only and unresolved filesystem records are never complete snapshots', () => {
    const { inspectProcesses } = require('../worktree-cleanup.cjs');
    for (const output of ['p123\ncnode\nf3\ntIPv4\nn127.0.0.1:443\n', 'p123\ncnode\nfcwd\ntDIR\nnunknown\n', 'p123\ncnode\nfcwd\ntDIR\nn/elsewhere\nf4\ntREG\nnunknown\n'])
        assert.throws(() => inspectProcesses(output, '/repo', '/repo/tree'));
    assert.doesNotThrow(() => inspectProcesses('p123\ncnode\nfcwd\ntDIR\nn/elsewhere\nf4\ntREG\nn/elsewhere/file\nf5\ntIPv4\nn127.0.0.1:443\n', '/repo', '/repo/tree'));
});
test('QA2 same repository with different report directories has one canonical owner', t => {
    const f = fixture(t), other = {
        ...f.config, auditDir: path.join(f.dir, 'other-report')
    };
    let observed;
    f.adapters.beforeRevalidate = () => {
        observed = sweep(other, {
            apply: true
        }, f.adapters);
    };
    const result = sweep(f.config, {
        apply: true
    }, f.adapters);
    assert.equal(observed.status, 'busy');
    assert.equal(result.results[0].status, 'removed');
});
test('QA2 interrupted removal receipt is authoritative across report directories', t => {
    const f = fixture(t);
    f.adapters.removeWorktree = () => {
        throw Error('uncertain after invocation');
    };
    const first = sweep(f.config, {
        apply: true
    }, f.adapters).results[0];
    delete f.adapters.removeWorktree;
    const other = {
        ...f.config, auditDir: path.join(f.dir, 'other-report')
    };
    const second = sweep(other, {
        apply: true
    }, f.adapters).results[0];
    assert.equal(second.status, 'retained');
    assert.equal(second.receipt, first.receipt);
    assert.ok(fs.existsSync(f.wt));
});
test('QA3 malformed recovery receipts retain before candidate evaluation and remain unchanged', t => {
    for (const bad of [{}, {
            version: 1
        }, {
            version: 99, phase: 'prepared'
        }, {
            version: 1, phase: 'unknown'
        }, [], null]) {
        const f = fixture(t), { coordinationPaths } = require('../worktree-cleanup.cjs'), control = coordinationPaths(f.config.repositories[0]);
        fs.mkdirSync(control.receipts, {
            recursive: true
        });
        const file = path.join(control.receipts, 'a'.repeat(64) + '-00000000-0000-0000-0000-000000000000.json'), text = JSON.stringify(bad);
        fs.writeFileSync(file, text);
        let evaluations = 0;
        f.adapters.verifyPr = () => {
            evaluations++;
            throw Error('must not evaluate');
        };
        const r = sweep(f.config, {
            apply: true
        }, f.adapters);
        assert.equal(r.results[0].status, 'retained');
        assert.match(r.results[0].reason, /receipt/);
        assert.equal(evaluations, 0);
        assert.equal(fs.readFileSync(file, 'utf8'), text);
        assert.ok(fs.existsSync(f.wt));
    }
});
test('QA3 corrupt fields in otherwise valid recovery receipts cannot bypass retention', t => {
    const mutations = [r => {
            r.version = 2;
        }, r => {
            r.phase = 'unknown';
        }, r => {
            r.removalStarted = 'true';
        }, r => {
            delete r.evidence;
        }, r => {
            r.evidence.pr.mergeCommit = null;
        }, r => {
            r.evidence.head = 123;
        }, r => {
            r.worktree = null;
        }, r => {
            r.phase = 'removed';
            delete r.finishedAt;
        }];
    for (const mutate of mutations) {
        const f = fixture(t);
        f.adapters.removeWorktree = () => {
            throw Error('interrupted invocation');
        };
        const first = sweep(f.config, {
            apply: true
        }, f.adapters).results[0];
        delete f.adapters.removeWorktree;
        const r = JSON.parse(fs.readFileSync(first.receipt));
        mutate(r);
        const bytes = JSON.stringify(r);
        fs.writeFileSync(first.receipt, bytes);
        let calls = 0;
        f.adapters.verifyPr = () => {
            calls++;
            throw Error('must not evaluate');
        };
        const result = sweep({
            ...f.config, auditDir: path.join(f.dir, 'other')
        }, {
            apply: true
        }, f.adapters);
        assert.equal(result.results[0].status, 'retained');
        assert.match(result.results[0].reason, /receipt/);
        assert.equal(calls, 0);
        assert.equal(fs.readFileSync(first.receipt, 'utf8'), bytes);
        assert.ok(fs.existsSync(f.wt));
    }
});
test('Mini anonymous PIPE with explicit empty name is valid only alongside resolved cwd', t => {
    const { inspectProcesses, activity } = require('../worktree-cleanup.cjs');
    const valid = 'p123\ncnode\nfcwd\ntDIR\nn/elsewhere\nf3\ntPIPE\nn\n';
    assert.doesNotThrow(() => inspectProcesses(valid, '/repo', '/repo/tree'));
    for (const invalid of ['p123\ncnode\nf3\ntPIPE\nn\n', 'p123\ncnode\nfcwd\ntDIR\nn\nf3\ntPIPE\nn\n', 'p123\ncnode\nfcwd\ntDIR\nn/elsewhere\nf3\ntREG\nn\n', 'p123\ncnode\nfcwd\ntDIR\nn/elsewhere\nf3\ntPIPE\n'])
        assert.throws(() => inspectProcesses(invalid, '/repo', '/repo/tree'));
    const f = fixture(t), home = path.join(f.dir, 'host'), state = path.join(home, '.local/state/executable-workflow');
    fs.mkdirSync(state, {
        recursive: true
    });
    f.config.stateRoots = [state];
    f.adapters.activity = (c, r, w) => activity(c, r, w, () => valid, {
        home, env: {}
    });
    assert.equal(sweep(f.config, {}, f.adapters).results[0].status, 'eligible');
});
test('Mini typed anonymous networking descriptors preserve fail-closed filesystem coverage', t => {
    const { inspectProcesses, activity } = require('../worktree-cleanup.cjs');
    const prefix = 'p123\ncnode\nfcwd\ntDIR\nn/elsewhere\n';
    const valid = prefix + ['NPOLICY', 'NEXUS', 'rte'].map((type, i) => `f${i + 3}\nt${type}\nn\n`).join('');
    assert.doesNotThrow(() => inspectProcesses(valid, '/repo', '/repo/tree'));
    const invalid = [
        ...['NPOLICY', 'NEXUS', 'rte'].map(type => prefix + `f3\nt${type}\n`),
        ...['REG', 'FIFO', 'UNKNOWN'].map(type => prefix + `f3\nt${type}\nn\n`),
        prefix + 'f3\nn(revoked)\n',
        prefix + 'f3\nnvnode: FD unavailable\n',
        prefix + 'ferr\nnFD info error: Operation failed\n',
        'p123\ncnode\nfcwd\ntDIR\nn(revoked)\nf3\ntNPOLICY\nn\n',
    ];
    const f = fixture(t), home = path.join(f.dir, 'host'), state = path.join(home, '.local/state/executable-workflow');
    fs.mkdirSync(state, {
        recursive: true
    });
    f.config.stateRoots = [state];
    for (const output of [valid, ...invalid]) {
        f.adapters.activity = (c, r, w) => activity(c, r, w, () => output, {
            home, env: {}
        });
        if (output !== valid)
            assert.throws(() => inspectProcesses(output, '/repo', '/repo/tree'));
        assert.equal(sweep(f.config, {}, f.adapters).results[0].status, output === valid ? 'eligible' : 'retained');
        assert.ok(fs.existsSync(f.wt));
    }
});

// ---- Coverage expansion (2026-11-07): caches, detached/ancestry, opt-in pushed retirement, allowlist ----
const DAY = 86400000;
const later = days => () => Date.now() + days * DAY;
function excludeCaches(f) {
    fs.writeFileSync(path.join(f.repo, '.git/info/exclude'), 'node_modules/\n__pycache__/\n.env.local\n');
}
function detached(f, name, rev) {
    const wt = path.join(path.dirname(f.wt), name);
    f.git(f.repo, 'worktree', 'add', '--detach', wt, rev);
    return wt;
}
test('COV1 nested pnpm caches with in-checkout links to cache and tracked package are removable', t => {
    const f = fixture(t);
    excludeCaches(f);
    fs.mkdirSync(path.join(f.wt, 'packages/contracts'), { recursive: true });
    fs.writeFileSync(path.join(f.wt, 'packages/contracts/index.ts'), 'export {}');
    f.git(f.wt, 'add', '.');
    f.git(f.wt, 'commit', '-m', 'package');
    f.git(f.repo, 'merge', '--no-ff', 'feature', '-m', 'merge2');
    const merge = f.git(f.repo, 'rev-parse', 'HEAD'), head = f.git(f.wt, 'rev-parse', 'HEAD'), original = f.adapters.verifyPr;
    f.adapters.verifyPr = () => ({ ...original(), headRefOid: head, mergeCommit: { oid: merge } });
    f.adapters.fetchBase = () => merge;
    const nm = path.join(f.wt, 'apps/web/node_modules');
    fs.mkdirSync(path.join(nm, '.pnpm/dep@1/node_modules/dep'), { recursive: true });
    fs.writeFileSync(path.join(nm, '.pnpm/dep@1/node_modules/dep/index.js'), '');
    fs.symlinkSync('.pnpm/dep@1/node_modules/dep', path.join(nm, 'dep'));
    fs.mkdirSync(path.join(nm, '@x'));
    fs.symlinkSync('../../../../packages/contracts', path.join(nm, '@x', 'contracts'));
    fs.mkdirSync(path.join(f.wt, 'tools/__pycache__'), { recursive: true });
    fs.writeFileSync(path.join(f.wt, 'tools/__pycache__/x.pyc'), '');
    const r = sweep(f.config, { apply: true }, f.adapters).results[0];
    assert.equal(r.status, 'removed', r.reason);
    assert.equal(fs.existsSync(f.wt), false);
    assert.ok(fs.existsSync(path.join(f.repo, 'file')));
});
test('COV2 cache symlinks that are absolute, escape the checkout or target tracked files are retained', t => {
    for (const target of ['/etc', '../../../../outside', '../file']) {
        const f = fixture(t);
        excludeCaches(f);
        fs.mkdirSync(path.join(f.wt, 'node_modules'));
        fs.symlinkSync(target, path.join(f.wt, 'node_modules', 'link'));
        const r = sweep(f.config, { apply: true }, f.adapters).results[0];
        assert.equal(r.status, 'retained', target);
        assert.match(r.reason, /symlink/);
        assert.ok(fs.existsSync(f.wt));
    }
});
test('COV3 ignored non-cache content such as local env files is retained', t => {
    const f = fixture(t);
    excludeCaches(f);
    fs.writeFileSync(path.join(f.wt, '.env.local'), 'SECRET=1');
    const r = sweep(f.config, { apply: true }, f.adapters).results[0];
    assert.equal(r.status, 'retained');
    assert.match(r.reason, /ignored content/);
    assert.ok(fs.existsSync(path.join(f.wt, '.env.local')));
});
test('COV4 tracked symlinks are versioned content and do not block removal', t => {
    const f = fixture(t);
    fs.symlinkSync('file', path.join(f.wt, 'alias'));
    f.git(f.wt, 'add', 'alias');
    f.git(f.wt, 'commit', '-m', 'alias');
    f.git(f.repo, 'merge', '--no-ff', 'feature', '-m', 'merge2');
    const merge = f.git(f.repo, 'rev-parse', 'HEAD'), head = f.git(f.wt, 'rev-parse', 'HEAD'), original = f.adapters.verifyPr;
    f.adapters.verifyPr = () => ({ ...original(), headRefOid: head, mergeCommit: { oid: merge } });
    f.adapters.fetchBase = () => merge;
    assert.equal(sweep(f.config, { apply: true }, f.adapters).results[0].status, 'removed');
});
test('COV5 detached review checkout already contained in the fetched default branch is removed with ancestry receipt', t => {
    const f = fixture(t), merge = f.git(f.repo, 'rev-parse', 'HEAD');
    f.git(f.repo, 'worktree', 'remove', f.wt);
    const wt = detached(f, 'review', f.head);
    let fetched;
    Object.assign(f.adapters, { fetchRef: (repo, ref) => { fetched = ref; return merge; }, now: later(5) });
    const r = sweep(f.config, { apply: true }, f.adapters).results[0];
    assert.equal(r.status, 'removed', r.reason);
    assert.equal(fetched, 'main');
    assert.equal(fs.existsSync(wt), false);
    const receipt = JSON.parse(fs.readFileSync(r.receipt));
    assert.equal(receipt.evidence.kind, 'ancestry');
    assert.equal(receipt.evidence.branch, '');
    assert.equal(receipt.evidence.base, merge);
    // A later sweep validates the ancestry receipt instead of refusing it.
    const again = sweep(f.config, { apply: true }, f.adapters);
    assert.equal(again.results.length, 0);
    assert.equal(again.auditError, undefined);
});
test('COV6 detached checkout not contained in the default branch, or registered recently, is retained', t => {
    const f = fixture(t), merge = f.git(f.repo, 'rev-parse', 'HEAD');
    f.git(f.repo, 'worktree', 'remove', f.wt);
    const wt = detached(f, 'review', f.head);
    fs.writeFileSync(path.join(wt, 'file'), 'review fix');
    f.git(wt, 'commit', '-am', 'local only review fix');
    Object.assign(f.adapters, { fetchRef: () => merge, now: later(5) });
    let r = sweep(f.config, { apply: true }, f.adapters).results[0];
    assert.equal(r.status, 'retained');
    assert.match(r.reason, /not contained/);
    const g = fixture(t), base = g.git(g.repo, 'rev-parse', 'HEAD');
    g.git(g.repo, 'worktree', 'remove', g.wt);
    detached(g, 'fresh', g.head);
    Object.assign(g.adapters, { fetchRef: () => base, now: () => Date.now() });
    r = sweep(g.config, { apply: true }, g.adapters).results[0];
    assert.equal(r.status, 'retained');
    assert.match(r.reason, /grace/);
    assert.ok(fs.existsSync(wt));
});
test('COV7 branch without a merged PR but merged by ancestry is removed and keeps its branch', t => {
    const f = fixture(t), merge = f.git(f.repo, 'rev-parse', 'HEAD');
    Object.assign(f.adapters, { verifyPr: () => null, fetchRef: () => merge, now: later(5) });
    const r = sweep(f.config, { apply: true }, f.adapters).results[0];
    assert.equal(r.status, 'removed', r.reason);
    assert.equal(f.git(f.repo, 'rev-parse', 'feature'), f.head);
    assert.equal(JSON.parse(fs.readFileSync(r.receipt)).evidence.kind, 'ancestry');
});
test('COV8 PR lookup: zero merged matches falls through, ambiguity still fails', t => {
    const { verifyPr } = require('../worktree-cleanup.cjs'), f = fixture(t), p = f.adapters.verifyPr();
    assert.equal(verifyPr(f.config.repositories[0], { head: f.head, branch: 'feature' }, () => '[]'), null);
    assert.equal(verifyPr(f.config.repositories[0], { head: f.head, branch: 'feature' }, () => JSON.stringify([{ ...p, headRefOid: 'f'.repeat(40) }])), null);
    assert.throws(() => verifyPr(f.config.repositories[0], { head: f.head, branch: 'feature' }, () => JSON.stringify([p, p])), /ambiguous/);
});
function unmerged(t) {
    const f = fixture(t);
    f.git(f.repo, 'reset', '--hard', 'HEAD^1');
    const main = f.git(f.repo, 'rev-parse', 'HEAD');
    Object.assign(f.adapters, { verifyPr: () => null, fetchRef: (repo, ref) => ref === 'main' ? main : f.head, openPrs: () => 0, now: later(30) });
    return f;
}
test('COV9 pushed-but-unmerged branches are retained unless the repository opts in', t => {
    const f = unmerged(t);
    const r = sweep(f.config, { apply: true }, f.adapters).results[0];
    assert.equal(r.status, 'retained');
    assert.match(r.reason, /not contained/);
    assert.ok(fs.existsSync(f.wt));
});
test('COV10 opt-in pushed retirement removes a stale, fully pushed branch without an open PR and keeps the branch', t => {
    const f = unmerged(t);
    f.config.repositories[0].retirePushedAfterDays = 14;
    const r = sweep(f.config, { apply: true }, f.adapters).results[0];
    assert.equal(r.status, 'removed', r.reason);
    assert.equal(f.git(f.repo, 'rev-parse', 'feature'), f.head);
    const e = JSON.parse(fs.readFileSync(r.receipt)).evidence;
    assert.equal(e.kind, 'pushed');
    assert.equal(e.remoteOid, f.head);
    assert.equal(sweep(f.config, { apply: true }, f.adapters).auditError, undefined);
});
test('COV11 opt-in pushed retirement retains open PRs, unpushed heads and recent work', t => {
    const cases = {
        'open PR': f => { f.adapters.openPrs = () => 1; },
        'not pushed': f => { f.adapters.fetchRef = (repo, ref) => ref === 'main' ? f.git(f.repo, 'rev-parse', 'main') : f.git(f.repo, 'rev-parse', 'main'); },
        'recent': f => { f.adapters.now = later(3); },
        'missing remote branch': f => { f.adapters.fetchRef = (repo, ref) => { if (ref === 'main') return f.git(f.repo, 'rev-parse', 'main'); throw Error('fetch failed: no such ref'); }; },
    };
    for (const [name, change] of Object.entries(cases)) {
        const f = unmerged(t);
        f.config.repositories[0].retirePushedAfterDays = 14;
        change(f);
        const r = sweep(f.config, { apply: true }, f.adapters).results[0];
        assert.equal(r.status, 'retained', name);
        assert.ok(fs.existsSync(f.wt), name);
    }
});
test('COV12 configuration validates retirement window and default branch, and accepts more than ten repositories', t => {
    const { sweep: s } = require('../worktree-cleanup.cjs');
    for (const bad of [0, 6, 366, 1.5, '14']) {
        const f = fixture(t);
        f.config.repositories[0].retirePushedAfterDays = bad;
        assert.throws(() => s(f.config, {}, f.adapters), /retirePushedAfterDays/);
    }
    const f = fixture(t);
    f.config.repositories[0].defaultBranch = 'bad..ref';
    assert.throws(() => s(f.config, {}, f.adapters), /defaultBranch|check-ref-format|inspection/);
    const g = fixture(t);
    const extra = [];
    for (let i = 0; i < 12; i++) {
        const repo = path.join(g.dir, 'r' + i);
        g.git(g.dir, 'init', '-q', '-b', 'main', repo);
        extra.push({ path: repo, github: 'Example/r' + i, roots: [path.join(g.dir, 'roots' + i)] });
    }
    g.config.repositories.push(...extra);
    assert.equal(s(g.config, {}, g.adapters).results[0].status, 'eligible');
});
test('COV13 host allowlist accepts the expanded repository identities and rejects crossed ones', t => {
    const { defaults, loadHostConfig } = require('../worktree-cleanup.cjs'), f = fixture(t), home = path.join(f.dir, 'home');
    const file = path.join(home, '.local/state/executable-workflow/worktree-cleanup-config.json');
    fs.mkdirSync(path.dirname(file), { recursive: true });
    allow(home);
    const settings = { ...defaults(home, {}), stateRootsComplete: true };
    const c = p => path.join(home, 'code', p);
    const expanded = [
        { path: c('clients/support-desk'), github: 'example-org/support-desk', roots: [c('worktrees'), c('.worktrees/support-desk')] },
        { path: c('products/frontend'), github: 'ExampleOrg/frontend', roots: [c('.worktrees/frontend')] },
        { path: c('products/suite/governance'), github: 'ExampleOrg/governance', roots: [c('.worktrees/governance')] },
        { path: c('mobile-app'), github: 'example-user/mobile-app', roots: [c('mobile-app-worktrees')] },
        { path: c('team-runtime'), github: 'example-user/team-runtime', roots: [c('team-runtime-worktrees')] },
        { path: c('clients/globex/infra'), github: 'Globex-Org/infra-core', roots: [c('clients/globex/worktrees'), c('clients/globex/infra/.worktrees')] },
    ];
    const load = repositories => {
        fs.writeFileSync(file, JSON.stringify({ version: 1, enabled: true, settings: { ...settings, repositories } }), { mode: 0o600 });
        return loadHostConfig(home, {});
    };
    assert.deepEqual(load(expanded).settings.repositories, expanded);
    assert.deepEqual(load([{ ...expanded[0], retirePushedAfterDays: 21 }]).settings.repositories[0].retirePushedAfterDays, 21);
    assert.throws(() => load([{ ...expanded[1], github: 'ExampleOrg/governance' }]), /allowlist/);
    assert.throws(() => load([{ ...expanded[0], roots: [c('clients')] }]), /allowlist/);
});

test('the cleanup list comes only from the owner-only allowlist file', t => {
    const { defaults, loadHostConfig } = require('../worktree-cleanup.cjs'), f = fixture(t), home = path.join(f.dir, 'home');
    fs.mkdirSync(home);
    assert.deepEqual(defaults(home, {}).repositories, []);
    allow(home);
    const settings = { ...defaults(home, {}), stateRootsComplete: true };
    assert.equal(settings.repositories.length, 1);
    assert.equal(settings.repositories[0].github, 'ExampleOrg/widget');
    const list = path.join(home, '.local/state/executable-workflow/worktree-cleanup-allowlist.json');
    const config = path.join(home, '.local/state/executable-workflow/worktree-cleanup-config.json');
    fs.writeFileSync(config, JSON.stringify({ version: 1, enabled: true, settings }), { mode: 0o600 });
    assert.equal(loadHostConfig(home, {}).enabled, true);
    // a repository that is not on the list is refused, whatever the host configuration says
    const outside = { path: path.join(home, 'code/elsewhere'), github: 'Other/elsewhere', roots: [path.join(home, 'code/elsewhere/.claude/worktrees')] };
    fs.writeFileSync(config, JSON.stringify({ version: 1, enabled: true, settings: { ...settings, repositories: [outside] } }), { mode: 0o600 });
    assert.throws(() => loadHostConfig(home, {}), /allowlist/);
    // a list others can write is refused
    fs.chmodSync(list, 0o666);
    assert.throws(() => defaults(home, {}), /owner-owned/);
    fs.chmodSync(list, 0o600);
    // a malformed list is refused, not ignored
    fs.writeFileSync(list, JSON.stringify({ version: 1, repositories: [{ path: 'x', github: 'not a repo', roots: ['y'] }] }), { mode: 0o600 });
    assert.throws(() => defaults(home, {}), /invalid cleanup allowlist/);
});
