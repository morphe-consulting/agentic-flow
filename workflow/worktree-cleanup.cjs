#!/usr/bin/env node
'use strict';
require('./names.cjs');
// One provider-neutral evaluator. Adapters are an internal test seam, never CLI input.
const fs = require('node:fs'), path = require('node:path'), os = require('node:os'), crypto = require('node:crypto'), { spawnSync } = require('node:child_process');
const { codeRoot, execTeamDir, stateHome } = require('./paths.cjs');
const hash = s => crypto.createHash('sha256').update(s).digest('hex');
const inside = (root, p) => p === root || p.startsWith(root + path.sep);
// Regenerable dependency/build caches that Git itself deletes with an ignored checkout.
// Anything else ignored (.env*, local data, notes) retains the checkout.
const CACHE_DIRS = new Set(['node_modules', '__pycache__', '.pytest_cache', '.turbo', '.next', '.parcel-cache', '.cache', 'coverage']);
const ROOT_CACHE_DIRS = new Set(['tmp', 'log']);
function isCachePath(p) {
    const segs = p.split('/');
    if (segs[segs.length - 1] === '.DS_Store')
        return true;
    // A cache segment must name a directory: something (or the trailing '/') follows it.
    for (let i = 0; i < segs.length - 1; i++)
        if (CACHE_DIRS.has(segs[i]) || (i === 0 && ROOT_CACHE_DIRS.has(segs[i])))
            return true;
    return false;
}
function fail(message) {
    throw Error(message);
}
function command(file, args, cwd, allowed = [
    0
]) {
    const r = spawnSync(file, args, {
        cwd, encoding: 'utf8', timeout: 30000, maxBuffer: 4 * 1024 * 1024, env: {
            ...process.env, GIT_OPTIONAL_LOCKS: '0', GIT_TERMINAL_PROMPT: '0'
        }
    });
    if (r.error || r.signal || !allowed.includes(r.status) || r.stderr?.trim())
        fail(`${file} inspection failed or incomplete: ${r.error?.message || r.stderr?.trim() || r.status}`);
    return r.stdout;
}
function git(cwd, args) {
    return command('git', [
        '-c', 'core.fsmonitor=false', '-c', 'core.hooksPath=/dev/null', '-c', 'core.untrackedCache=false', ...args
    ], cwd);
}
function noLinks(p, optional = false) {
    p = path.resolve(p);
    let current = path.parse(p).root;
    for (const part of p.slice(current.length).split(path.sep).filter(Boolean)) {
        current = path.join(current, part);
        let st;
        try {
            st = fs.lstatSync(current);
        }
        catch (e) {
            if (optional && e.code === 'ENOENT')
                return p;
            throw e;
        }
        if (st.isSymbolicLink())
            fail('symlink path retained: ' + current);
    }
    return p;
}
function readJson(p) {
    noLinks(p);
    const st = fs.statSync(p);
    if (!st.isFile() || st.size > 2 * 1024 * 1024)
        fail('invalid or oversized state: ' + p);
    return JSON.parse(fs.readFileSync(p, 'utf8'));
}
function readTaskJson(p) {
    const limit = 8 * 1024 * 1024;
    noLinks(p);
    const same = (a, b) => ['dev', 'ino', 'size', 'mtimeNs', 'ctimeNs'].every(k => a[k] === b[k]);
    const beforePath = fs.lstatSync(p, { bigint: true });
    if (!beforePath.isFile())
        fail('nonregular task state: ' + p);
    const fd = fs.openSync(p, fs.constants.O_RDONLY | fs.constants.O_NOFOLLOW | fs.constants.O_NONBLOCK);
    try {
        const before = fs.fstatSync(fd, { bigint: true });
        if (!before.isFile() || !same(beforePath, before))
            fail('unstable task state: ' + p);
        if (before.size > BigInt(limit))
            fail('oversized task state: ' + p);
        const buffer = Buffer.alloc(limit + 1);
        let total = 0;
        while (total <= limit) {
            const length = Math.min(64 * 1024, limit + 1 - total);
            const count = fs.readSync(fd, buffer, total, length, null);
            if (!count)
                break;
            total += count;
        }
        if (total > limit)
            fail('oversized task state: ' + p);
        const after = fs.fstatSync(fd, { bigint: true });
        noLinks(p);
        const afterPath = fs.lstatSync(p, { bigint: true });
        if (!afterPath.isFile() || !same(before, after) || !same(after, afterPath) || BigInt(total) !== after.size)
            fail('unstable task state: ' + p);
        return JSON.parse(new TextDecoder('utf-8', { fatal: true, ignoreBOM: true }).decode(buffer.subarray(0, total)));
    }
    finally {
        fs.closeSync(fd);
    }
}
function exists(p) {
    try {
        fs.lstatSync(p);
        return true;
    }
    catch (e) {
        if (e.code === 'ENOENT')
            return false;
        throw e;
    }
}
function syncDir(p) {
    const fd = fs.openSync(p, 'r');
    try {
        fs.fsyncSync(fd);
    }
    finally {
        fs.closeSync(fd);
    }
}
function atomic(p, value) {
    noLinks(p, true);
    const temp = p + '.' + crypto.randomUUID() + '.tmp';
    const fd = fs.openSync(temp, 'wx', 0o600);
    try {
        fs.writeFileSync(fd, JSON.stringify(value, null, 2) + '\n');
        fs.fsyncSync(fd);
    }
    finally {
        fs.closeSync(fd);
    }
    fs.renameSync(temp, p);
    syncDir(path.dirname(p));
}
function list(dir) {
    noLinks(dir);
    const out = fs.readdirSync(dir);
    if (out.length > 10000)
        fail('state inventory exceeds bound');
    return out;
}
function registered(repo) {
    const raw = git(repo, [
        'worktree', 'list', '--porcelain', '-z'
    ]);
    if (!raw.endsWith('\0\0'))
        fail('incomplete worktree inventory');
    return raw.slice(0, -2).split('\0\0').map(block => {
        const item = {};
        for (const line of block.split('\0')) {
            const i = line.indexOf(' '), key = i < 0 ? line : line.slice(0, i), val = i < 0 ? '' : line.slice(i + 1);
            if (Object.hasOwn(item, key))
                fail('ambiguous worktree registration');
            item[key] = val;
        }
        if (!item.worktree || !item.HEAD)
            fail('malformed worktree registration');
        return item;
    });
}
function treeState(repo, candidate) {
    noLinks(candidate.worktree);
    const entries = registered(repo.path), matches = entries.filter(e => e.worktree === candidate.worktree);
    if (matches.length !== 1)
        fail('registration changed');
    const entry = matches[0];
    // Detached checkouts (review twins, verification runs) are candidates; they can only
    // qualify through ancestry evidence because no branch or PR identifies them.
    const isDetached = 'detached' in entry && entry.branch === undefined;
    if (entry.worktree === repo.path || (!isDetached && !entry.branch?.startsWith('refs/heads/')) || 'locked' in entry || 'prunable' in entry)
        fail('primary, locked, prunable or unidentified worktree');
    const common = fs.realpathSync(git(repo.path, [
        'rev-parse', '--path-format=absolute', '--git-common-dir'
    ]).trim());
    if (fs.realpathSync(git(entry.worktree, [
        'rev-parse', '--path-format=absolute', '--git-common-dir'
    ]).trim()) !== common)
        fail('repository ownership mismatch');
    const gd = git(entry.worktree, [
        'rev-parse', '--absolute-git-dir'
    ]).trim();
    noLinks(gd);
    if (path.dirname(gd) !== path.join(common, 'worktrees') || fs.readFileSync(path.join(gd, 'gitdir'), 'utf8').trim() !== path.join(entry.worktree, '.git'))
        fail('ambiguous reciprocal registration');
    const head = git(entry.worktree, [
        'rev-parse', 'HEAD'
    ]).trim(), branch = command('git', [
        'symbolic-ref', '-q', 'HEAD'
    ], entry.worktree, [
        0, 1
    ]).trim();
    if (head !== entry.HEAD || branch !== (isDetached ? '' : entry.branch))
        fail('HEAD or branch changed');
    for (const marker of [
        'MERGE_HEAD', 'CHERRY_PICK_HEAD', 'REVERT_HEAD', 'REBASE_HEAD', 'rebase-merge', 'rebase-apply', 'sequencer', 'index.lock', 'HEAD.lock', 'BISECT_LOG'
    ])
        if (exists(path.join(gd, marker)))
            fail('ongoing Git operation: ' + marker);
    const staged = git(entry.worktree, [
        'ls-files', '--stage', '-z'
    ]).split('\0').filter(Boolean);
    if (staged.some(s => s.startsWith('160000 ')))
        fail('submodule checkout retained');
    // Versioned symlinks and directories: a clean status proves they match a commit.
    const trackedLinks = new Set(), trackedDirs = new Set();
    for (const s of staged) {
        const tab = s.indexOf('\t'), p = s.slice(tab + 1);
        if (s.startsWith('120000 '))
            trackedLinks.add(p);
        for (let d = path.posix.dirname(p); d !== '.'; d = path.posix.dirname(d))
            trackedDirs.add(d);
    }
    // A repository-provided filter is executable; refuse it instead of invoking status.
    const filters = command('git', [
        'config', '--get-regexp', '^filter\\.'
    ], entry.worktree, [
        0, 1
    ]);
    if (filters.trim())
        fail('configured Git filters require manual inspection');
    if (git(entry.worktree, [
        'ls-files', '-v', '-z'
    ]).split('\0').some(s => /^[a-zS] /.test(s)))
        fail('assume-unchanged or skip-worktree index state');
    if (git(entry.worktree, [
        'status', '--porcelain=v1', '-z', '--untracked-files=all', '--ignore-submodules=none'
    ]))
        fail('modified or untracked content');
    // --ignored=matching reports each ignored path that matches a pattern (a whole
    // node_modules/ once), so a pnpm store cannot exceed the output bound and parent
    // directories of a cache are not mistaken for ignored content.
    const ignored = git(entry.worktree, [
        'status', '--porcelain=v1', '-z', '--ignored=matching', '--untracked-files=normal', '--ignore-submodules=none'
    ]).split('\0').filter(Boolean).map(s => {
        if (!s.startsWith('!! '))
            fail('modified or untracked content');
        return s.slice(3);
    });
    if (ignored.some(p => !isCachePath(p)))
        fail('ignored content outside authorized dependency/build caches');
    let count = 0;
    const root = entry.worktree;
    function linkAllowed(rel, full) {
        if (trackedLinks.has(rel))
            return true;
        if (!isCachePath(rel))
            return false;
        const target = fs.readlinkSync(full);
        if (path.isAbsolute(target))
            return false;
        const resolved = path.resolve(path.dirname(full), target);
        if (!inside(root, resolved) || resolved === root)
            return false;
        const relTarget = path.relative(root, resolved).split(path.sep).join('/');
        // pnpm links point into the cache itself or at a tracked workspace package directory.
        return isCachePath(relTarget + '/') || trackedDirs.has(relTarget);
    }
    function inspect(dir) {
        for (const n of fs.readdirSync(dir)) {
            if (++count > 2000000)
                fail('checkout inspection exceeds bound');
            const full = path.join(dir, n);
            if (full === path.join(root, '.git'))
                continue;
            const rel = path.relative(root, full).split(path.sep).join('/');
            const st = fs.lstatSync(full);
            if (st.isSymbolicLink()) {
                if (!linkAllowed(rel, full))
                    fail('checkout contains symlink outside versioned content or an in-checkout dependency cache link: ' + rel);
                continue;
            }
            if (n === '.git')
                fail('nested repository');
            if (st.isDirectory()) {
                if (exists(path.join(full, 'HEAD')) && exists(path.join(full, 'objects')) && exists(path.join(full, 'refs')))
                    fail('nested bare repository');
                inspect(full);
            }
            else if (!st.isFile())
                fail('special filesystem entry');
        }
    }
    inspect(root);
    return {
        head, branch: branch.slice(11), gitDir: gd, generation: hash(JSON.stringify([head, branch, ...[entry.worktree, gd].map(p => {
                const st = fs.statSync(p);
                return [st.dev, st.ino, st.birthtimeMs];
            })]))
    };
}
function verifyPr(repo, state, run = command) {
    const rows = JSON.parse(run('gh', [
        'pr', 'list', '--repo', repo.github, '--state', 'merged', '--head', state.branch, '--limit', '100', '--json', 'number,headRefName,headRefOid,baseRefName,mergeCommit,mergedAt,isCrossRepository,headRepository'
    ], repo.path));
    if (!Array.isArray(rows) || rows.length >= 100)
        fail('incomplete PR lookup');
    const matching = rows.filter(p => p.headRefName === state.branch && p.headRefOid === state.head);
    if (matching.length > 1)
        fail('ambiguous merged PR');
    // No merged PR for this exact head: the evaluator falls back to ancestry evidence.
    return matching[0] || null;
}
function openPrs(repo, state, run = command) {
    const rows = JSON.parse(run('gh', [
        'pr', 'list', '--repo', repo.github, '--state', 'open', '--head', state.branch, '--limit', '100', '--json', 'number,headRefName'
    ], repo.path));
    if (!Array.isArray(rows) || rows.length >= 100)
        fail('incomplete open PR lookup');
    return rows.filter(p => p.headRefName === state.branch).length;
}
function validatePr(pr, repo, state, now) {
    if (!pr || !Number.isSafeInteger(pr.number) || pr.number <= 0 || pr.headRefName !== state.branch || pr.headRefOid !== state.head || pr.isCrossRepository !== false || pr.headRepository?.nameWithOwner?.toLowerCase() !== repo.github.toLowerCase() || typeof pr.baseRefName !== 'string' || !/^[0-9a-f]{40,64}$/.test(pr.mergeCommit?.oid || ''))
        fail('PR identity or merge evidence mismatch');
    git(repo.path, [
        'check-ref-format', 'refs/heads/' + pr.baseRefName
    ]);
    const merged = Date.parse(pr.mergedAt);
    if (!Number.isFinite(merged) || now - merged < 86400000)
        fail('24-hour merge grace period not elapsed');
}
function fetchBase(repo, pr, run = command) {
    return fetchRef(repo, pr.baseRefName, run);
}
// Fetches one remote branch into a unique cleanup-owned ref; never touches FETCH_HEAD
// or remote-tracking refs, so stale local refs cannot vouch for a removal.
function fetchRef(repo, branchName, run = command) {
    if (typeof branchName !== 'string' || !branchName || branchName.startsWith('-'))
        fail('invalid fetch branch');
    git(repo.path, ['check-ref-format', 'refs/heads/' + branchName]);
    const remote = run('git', ['remote', 'get-url', 'origin'], repo.path).trim();
    const match = remote.match(/^(?:https:\/\/github\.com\/|git@github\.com:)([^\s]+?)(?:\.git)?$/);
    if (!match || match[1].toLowerCase() !== repo.github.toLowerCase())
        fail('origin does not match configured GitHub repository');
    const ref = 'refs/executable-workflow/cleanup/' + crypto.randomUUID();
    let oid;
    try {
        run('git', ['-c', 'core.hooksPath=/dev/null', 'fetch', '--quiet', '--no-tags', '--no-write-fetch-head', '--refmap=', 'origin', 'refs/heads/' + branchName + ':' + ref], repo.path);
        oid = run('git', ['rev-parse', '--verify', ref], repo.path).trim();
        if (!/^[0-9a-f]{40,64}$/.test(oid))
            fail('invalid fetched destination');
        return oid;
    }
    finally {
        // Only this invocation's UUID ref, with the exact observed value, may be removed.
        if (oid)
            run('git', ['update-ref', '-d', ref, oid], repo.path);
    }
}
function removeWorktree(repo, wt, run = spawnSync) {
    // Deletion is a lifecycle operation, never a timed inspection. Ignore output so
    // a pipe buffer limit cannot kill Git halfway through removing a large cache.
    const r = run('git', ['-c', 'core.hooksPath=/dev/null', 'worktree', 'remove', '--', wt], {
        cwd: repo.path, stdio: 'ignore', env: {
            ...process.env, GIT_TERMINAL_PROMPT: '0'
        }
    });
    if (r.error || r.signal || r.status !== 0)
        fail('Git removal outcome uncertain: ' + (r.error?.message || r.signal || r.status));
}
function activity(config, repo, wt, run = command, host = {
    home: os.homedir(), env: process.env
}) {
    if (config.stateRootsComplete !== true)
        fail('CLI state-root coverage unconfirmed');
    const standard = stateHome(host.home, host.env), override = host.env.EXECUTABLE_STATE_DIR;
    if ((!config.stateRoots.includes(standard) || (override && !config.stateRoots.includes(path.resolve(override)))))
        fail('CLI state-root override coverage incomplete');
    activityState(config, repo, wt);
    // All-process evidence; stderr or partial/unrecognized fields fail closed. No process is killed.
    const output = run('/usr/sbin/lsof', [
        '-nP', '-Fpcftn'
    ], config.auditDir);
    inspectProcesses(output, repo.path, wt);
}
function activityState(config, repo, wt) {
    for (const root of config.stateRoots) {
        noLinks(root, true);
        if (!exists(root))
            continue;
        for (const project of [
            repo.path, wt
        ]) {
            for (const suffix of [
                '.json', '.json.guard'
            ]) {
                const p = path.join(root, 'locks', hash(project) + suffix);
                if (exists(p))
                    fail('CLI project lock or guard retained: ' + p);
            }
        }
        const tasks = path.join(root, 'tasks');
        if (exists(tasks))
            for (const name of list(tasks)) {
                if (name.endsWith('.guard'))
                    fail('CLI task ownership guard present');
                if (!name.endsWith('.json'))
                    continue;
                const t = readTaskJson(path.join(tasks, name));
                if (!t || t.version !== 1 || typeof t.project !== 'string')
                    fail('malformed CLI task evidence');
                if ([
                    repo.path, wt
                ].includes(t.project) && (t.pending || t.pendingTurn || t.inFlight || t.pendingRequest || t.pendingPhase || t.running || t.needsReconcile || t.discovery?.pending))
                    fail('pending CLI task evidence');
            }
    }
    for (const dir of config.jobsDirs) {
        noLinks(dir, true);
        if (!exists(dir))
            continue;
        for (const name of list(dir)) {
            if (!name.endsWith('.json'))
                continue;
            const job = readJson(path.join(dir, name));
            if (typeof job.worktree !== 'string' || ![
                'queued', 'running', 'completed', 'run_finished', 'failed'
            ].includes(job.status))
                fail('malformed developer job');
            if (inside(wt, path.resolve(job.worktree)) && [
                'queued', 'running'
            ].includes(job.status))
                fail('running or queued developer job');
        }
    }
}
function inspectProcesses(output, repo, wt) {
    if (!output.trim() || !output.startsWith('p') || !output.endsWith('\n'))
        fail('process inspection incomplete');
    let pid, fd, type, commandName, name, cwdSeen = false;
    const filesystemTypes = new Set(['REG', 'DIR', 'CHR', 'BLK', 'VREG', 'VDIR', 'LINK', 'FIFO']);
    const otherTypes = new Set(['IPv4', 'IPv6', 'unix', 'PIPE', 'KQUEUE', 'PSXSEM', 'PSXSHM', 'systm', 'NPOLICY', 'NEXUS', 'rte', 'FSEVENTS', 'ATALK', 'SOCK']);
    const anonymousTypes = new Set(['PIPE', 'NPOLICY', 'NEXUS', 'rte']);
    // Apple's pinned Darwin dchannel.c emits uppercase UUID[decimal port],
    // a mandatory space, then these flags in this order (including no flags).
    const channelName = /^[0-9A-F]{8}-[0-9A-F]{4}-[0-9A-F]{4}-[0-9A-F]{4}-[0-9A-F]{12}\[[0-9]+\] (?:monitor-(?:tx-rx|tx|rx)(?:-no-copy)?(?: exclusive)?(?: user-packet-pool)?|exclusive(?: user-packet-pool)?|user-packet-pool)?$/;
    function finishFile() {
        if (fd === undefined)
            return;
        // macOS reports explicit empty n fields for these typed kernel objects.
        // Missing n and empty filesystem names are still incomplete evidence.
        if (!type || name === undefined || (name === '' && !anonymousTypes.has(type)))
            fail('incomplete process filesystem record');
        if (type === 'CHAN' && !channelName.test(name))
            fail('invalid process channel evidence');
        const clean = name.replace(/ \(deleted\)$/, '');
        const resolved = path.isAbsolute(clean) && path.normalize(clean) === clean && !/[\x00-\x1f]/.test(clean);
        if (fd === 'cwd') {
            if (cwdSeen || !['DIR', 'VDIR'].includes(type) || !resolved)
                fail('unresolved process cwd evidence');
            cwdSeen = true;
        }
        if (filesystemTypes.has(type)) {
            if (!resolved)
                fail('unresolved process filesystem evidence');
        }
        else if (type !== 'CHAN' && !otherTypes.has(type))
            fail('unknown process filesystem coverage');
        if (resolved && inside(wt, clean))
            fail('process cwd or open file under checkout');
        if (pid !== process.pid && fd === 'cwd' && clean === repo)
            fail('active process cwd in parent repository');
    }
    function finishProcess() {
        finishFile();
        if (pid !== undefined && (!commandName || !cwdSeen))
            fail('incomplete process cwd/filesystem coverage');
    }
    for (const line of output.split('\n')) {
        if (!line)
            continue;
        const k = line[0], v = line.slice(1);
        if (k === 'p') {
            finishProcess();
            pid = Number(v);
            if (!Number.isSafeInteger(pid) || pid <= 0)
                fail('malformed process evidence');
            fd = undefined;
            commandName = undefined;
            cwdSeen = false;
        }
        else if (k === 'c') {
            if (!pid || !v || commandName !== undefined)
                fail('malformed process command');
            commandName = v;
        }
        else if (k === 'f') {
            finishFile();
            if (!commandName || !v)
                fail('malformed process file');
            fd = v;
            type = undefined;
            name = undefined;
        }
        else if (k === 't') {
            if (!fd || type !== undefined || !v)
                fail('malformed process filesystem type');
            type = v;
        }
        else if (k === 'n') {
            if (!pid || !fd || !commandName || name !== undefined)
                fail('malformed open-file evidence');
            name = v;
        }
        else
            fail('unrecognized process evidence');
    }
    finishProcess();
}
function evaluate(config, repo, candidate, adapters) {
    if (config.stateRootsComplete !== true)
        fail('CLI state-root coverage unconfirmed');
    const state = treeState(repo, candidate), now = (adapters.now || Date.now)();
    const pr = state.branch ? (adapters.verifyPr || verifyPr)(repo, state) : null;
    let evidence;
    if (pr) {
        // Unchanged primary path: a merged PR for this exact head, verified on the fetched destination.
        validatePr(pr, repo, state, now);
        const base = (adapters.fetchBase || fetchBase)(repo, pr);
        if (!OID.test(base))
            fail('malformed fetched destination');
        git(repo.path, [
            'merge-base', '--is-ancestor', pr.mergeCommit.oid, base
        ]);
        evidence = {
            ...state, pr, base
        };
    }
    else
        evidence = fallbackEvidence(repo, state, now, adapters);
    (adapters.activity || activity)(config, repo, candidate.worktree);
    return evidence;
}
const OID = /^[0-9a-f]{40,64}$/;
const ANCESTRY_GRACE_MS = 72 * 3600000;
function isAncestor(repo, a, b) {
    const r = spawnSync('git', ['-c', 'core.hooksPath=/dev/null', 'merge-base', '--is-ancestor', a, b], {
        cwd: repo.path, encoding: 'utf8', timeout: 30000, env: { ...process.env, GIT_OPTIONAL_LOCKS: '0', GIT_TERMINAL_PROMPT: '0' }
    });
    if (r.error || r.signal || ![0, 1].includes(r.status) || r.stderr?.trim())
        fail('ancestry inspection failed: ' + (r.error?.message || r.stderr?.trim() || r.status));
    return r.status === 0;
}
// Registration time comes from the worktree's administrative files, written once by `git worktree add`.
function registeredAt(gitDir) {
    const st = fs.statSync(path.join(gitDir, 'commondir'));
    return st.birthtimeMs > 0 ? Math.min(st.birthtimeMs, st.mtimeMs) : st.mtimeMs;
}
function fallbackEvidence(repo, state, now, adapters) {
    const baseRefName = repo.defaultBranch || 'main';
    const base = (adapters.fetchRef || fetchRef)(repo, baseRefName);
    if (!OID.test(base))
        fail('malformed fetched destination');
    const age = now - registeredAt(state.gitDir);
    if (isAncestor(repo, state.head, base)) {
        // Nothing unique: HEAD is already in the fetched default branch.
        if (age < ANCESTRY_GRACE_MS)
            fail('72-hour registration grace period not elapsed for ancestry retirement');
        return {
            ...state, kind: 'ancestry', baseRefName, base
        };
    }
    const days = repo.retirePushedAfterDays;
    if (!state.branch || days === undefined)
        fail('HEAD not contained in fetched ' + baseRefName + ' and no merged PR for this head');
    // Opt-in: a stale branch whose exact history is on its remote branch and has no open PR.
    // The local branch is kept, so `git worktree add <path> <branch>` restores the checkout.
    const window = days * 86400000;
    const committed = Number(git(repo.path, ['log', '-1', '--format=%ct', state.head]).trim()) * 1000;
    if (!Number.isFinite(committed) || now - committed < window || age < window)
        fail(days + '-day pushed-retirement grace period not elapsed');
    const open = (adapters.openPrs || openPrs)(repo, state);
    if (!Number.isSafeInteger(open) || open !== 0)
        fail('open PR exists for branch');
    const remoteOid = (adapters.fetchRef || fetchRef)(repo, state.branch);
    if (!OID.test(remoteOid))
        fail('malformed fetched branch');
    if (!isAncestor(repo, state.head, remoteOid))
        fail('HEAD not pushed to origin/' + state.branch);
    return {
        ...state, kind: 'pushed', baseRefName, base, remoteOid, retirePushedAfterDays: days
    };
}
function normalize(config) {
    if (!config || !Array.isArray(config.repositories) || !config.repositories.length || config.repositories.length > 20 || !Array.isArray(config.stateRoots) || !config.stateRoots.length || !Array.isArray(config.jobsDirs) || !config.jobsDirs.length)
        fail('explicit repository, state and job configuration required');
    if (!Number.isInteger(config.maxCandidates) || config.maxCandidates < 1 || config.maxCandidates > 25)
        fail('candidate cap must be 1..25');
    noLinks(config.auditDir, true);
    if (!path.isAbsolute(config.auditDir))
        fail('audit path must be absolute');
    for (const repo of config.repositories) {
        noLinks(repo.path);
        if (fs.realpathSync(repo.path) !== repo.path || !Array.isArray(repo.roots) || !repo.roots.length || !/^[-\w.]+\/[-\w.]+$/.test(repo.github))
            fail('invalid repository configuration');
        for (const root of repo.roots) {
            noLinks(root, true);
            if (!path.isAbsolute(root) || root === repo.path || inside(root, repo.path) || inside(root, config.auditDir))
                fail('unsafe root or audit containment');
        }
        if (inside(repo.path, config.auditDir))
            fail('audit must be outside repository');
        if (repo.retirePushedAfterDays !== undefined && (!Number.isInteger(repo.retirePushedAfterDays) || repo.retirePushedAfterDays < 7 || repo.retirePushedAfterDays > 365))
            fail('retirePushedAfterDays must be an integer from 7 to 365');
        if (repo.defaultBranch !== undefined) {
            if (typeof repo.defaultBranch !== 'string' || !repo.defaultBranch || repo.defaultBranch.startsWith('-'))
                fail('invalid defaultBranch');
            git(repo.path, ['check-ref-format', 'refs/heads/' + repo.defaultBranch]);
        }
    }
    return config;
}
// Safety ownership and recovery never depend on public audit/config/environment paths.
function coordinationPaths(repo) {
    const raw = git(repo.path, ['rev-parse', '--path-format=absolute', '--git-common-dir']).trim();
    if (!path.isAbsolute(raw))
        fail('ambiguous Git common directory');
    const common = fs.realpathSync(noLinks(raw));
    const directory = path.join(common, 'executable-workflow-cleanup');
    noLinks(directory, true);
    return {
        repository: repo.path, repo, common, directory, lock: path.join(directory, 'sweep.lock'), receipts: path.join(directory, 'receipts'), cursor: path.join(directory, 'cursor.json')
    };
}
function acquireOwnership(control) {
    fs.mkdirSync(control.receipts, {
        recursive: true, mode: 0o700
    });
    noLinks(control.receipts);
    const token = crypto.randomUUID();
    let fd;
    try {
        fd = fs.openSync(control.lock, 'wx', 0o600);
    }
    catch (e) {
        if (e.code === 'EEXIST')
            return undefined;
        throw e;
    }
    const identity = fs.fstatSync(fd);
    try {
        fs.writeFileSync(fd, JSON.stringify({
            version: 1, pid: process.pid, token, common: control.common
        }));
        fs.fsyncSync(fd);
    }
    finally {
        fs.closeSync(fd);
    }
    syncDir(control.directory);
    return () => {
        const current = fs.lstatSync(control.lock);
        if (current.ino !== identity.ino || current.dev !== identity.dev || readJson(control.lock).token !== token)
            fail('sweep lock ownership changed; retained');
        fs.unlinkSync(control.lock);
        syncDir(control.directory);
    };
}
function validateReceipt(r, control, file) {
    const object = x => x !== null && typeof x === 'object' && !Array.isArray(x);
    const date = x => typeof x === 'string' && Number.isFinite(Date.parse(x));
    const oid = x => typeof x === 'string' && /^[a-f0-9]{40,64}$/.test(x);
    const absolute = x => typeof x === 'string' && path.isAbsolute(x) && path.resolve(x) === x;
    const phases = ['prepared', 'removed', 'cancelled-before-remove', 'reconciled-absent'];
    const e = r?.evidence, pr = e?.pr;
    if (!object(r) || r.version !== 1 || !phases.includes(r.phase) || typeof r.removalStarted !== 'boolean' || !date(r.preparedAt) || r.repository !== control.repository || !absolute(r.worktree) || r.worktree === r.repository || !control.repo.roots.some(root => path.dirname(r.worktree) === root) || !object(e) || !oid(e.head) || !oid(e.base) || typeof e.branch !== 'string' || !absolute(e.gitDir) || path.dirname(e.gitDir) !== path.join(control.common, 'worktrees') || typeof e.generation !== 'string' || !/^[a-f0-9]{64}$/.test(e.generation))
        fail('invalid recovery receipt schema: ' + file);
    const ref = x => typeof x === 'string' && x.length > 0 && !x.startsWith('-');
    if (e.kind === undefined) {
        // Original merged-PR evidence (shape unchanged so earlier receipts stay valid).
        if (!e.branch || !object(pr) || !Number.isSafeInteger(pr.number) || pr.number < 1 || pr.headRefName !== e.branch || pr.headRefOid !== e.head || typeof pr.baseRefName !== 'string' || !pr.baseRefName || !object(pr.mergeCommit) || !oid(pr.mergeCommit.oid) || !date(pr.mergedAt) || pr.isCrossRepository !== false || !object(pr.headRepository) || typeof pr.headRepository.nameWithOwner !== 'string' || pr.headRepository.nameWithOwner.toLowerCase() !== control.repo.github.toLowerCase())
            fail('invalid recovery receipt schema: ' + file);
    }
    else if (e.kind === 'ancestry') {
        if (pr !== undefined || !ref(e.baseRefName))
            fail('invalid recovery receipt schema: ' + file);
    }
    else if (e.kind === 'pushed') {
        if (pr !== undefined || !e.branch || !ref(e.baseRefName) || !oid(e.remoteOid) || !Number.isInteger(e.retirePushedAfterDays) || e.retirePushedAfterDays < 7 || e.retirePushedAfterDays > 365)
            fail('invalid recovery receipt schema: ' + file);
    }
    else
        fail('invalid recovery receipt schema: ' + file);
    if ((r.phase === 'removed' && (!r.removalStarted || !date(r.finishedAt))) || (r.phase === 'cancelled-before-remove' && (r.removalStarted || !date(r.finishedAt) || typeof r.reason !== 'string' || !r.reason)) || (r.phase === 'reconciled-absent' && !date(r.reconciledAt)))
        fail('invalid recovery receipt phase fields: ' + file);
    if (!path.basename(file).startsWith(hash(r.repository + '\n' + r.worktree + '\n' + e.generation) + '-'))
        fail('recovery receipt identity mismatch: ' + file);
    return r;
}
function recoveryReceipts(controls) {
    const out = [];
    for (const control of controls) {
        const names = list(control.receipts);
        if (names.length > 1000)
            fail('receipt inventory exceeds bound; archive reviewed history before next sweep');
        for (const name of names) {
            const file = path.join(control.receipts, name);
            if (!/^[a-f0-9]{64}-[a-f0-9-]{36}\.json$/.test(name))
                fail('unexpected recovery receipt artifact: ' + file);
            try {
                out.push({
                    path: file, record: validateReceipt(readJson(file), control, file), control
                });
            }
            catch (error) {
                fail('recovery receipt refused: ' + file + ': ' + error.message);
            }
        }
    }
    return out;
}
function sweep(config, options = {}, adapters = {}) {
    normalize(config);
    fs.mkdirSync(config.auditDir, {
        recursive: true, mode: 0o700
    });
    const controls = [...new Map(config.repositories.map(repo => {
            const c = coordinationPaths(repo);
            return [c.common, c];
        })).values()].sort((a, b) => a.common < b.common ? -1 : a.common > b.common ? 1 : 0);
    const releases = [];
    const report = {
        status: 'complete', results: []
    };
    try {
        for (const control of controls) {
            const release = acquireOwnership(control);
            if (!release)
                return {
                    status: 'busy', results: [], lock: control.lock
                };
            releases.push(release);
        }
        let prior;
        try {
            prior = recoveryReceipts(controls);
        }
        catch (error) {
            return {
                status: 'complete', results: config.repositories.map(repo => ({
                    repository: repo.path, status: 'retained', reason: error.message
                }))
            };
        }
        const cursorFile = controls[0].cursor;
        let cursor = exists(cursorFile) ? readJson(cursorFile).last : '';
        if (typeof cursor !== 'string')
            fail('invalid sweep cursor');
        let candidates = [];
        for (const repo of config.repositories) {
            try {
                for (const c of registered(repo.path)) {
                    if (c.worktree === repo.path)
                        continue;
                    if (repo.roots.some(root => path.dirname(c.worktree) === root))
                        candidates.push({
                            repo, c, key: repo.path + '\n' + c.worktree
                        });
                }
            }
            catch (e) {
                report.results.push({
                    repository: repo.path, status: 'retained', reason: e.message
                });
            }
        }
        candidates.sort((a, b) => a.key < b.key ? -1 : a.key > b.key ? 1 : 0);
        const after = candidates.filter(c => c.key > cursor), before = candidates.filter(c => c.key <= cursor);
        candidates = [
            ...after, ...before
        ].slice(0, config.maxCandidates);
        const writeReceipt = adapters.writeReceipt || atomic;
        for (const { repo, c, key } of candidates) {
            const result = {
                worktree: c.worktree, status: 'retained'
            };
            let record, attempted = false, removed = false;
            try {
                const state = treeState(repo, c);
                const old = prior.find(x => x.record.worktree === c.worktree && x.record.repository === repo.path &&
                    (!x.record.evidence?.generation || x.record.evidence.generation === state.generation) && ['prepared', 'removed', 'reconciled-absent'].includes(x.record.phase));
                if (old) {
                    result.receipt = old.path;
                    fail('prior removal receipt requires reconciliation; no replay');
                }
                const evidence = evaluate(config, repo, c, adapters);
                result.evidence = evidence;
                if (!options.apply)
                    result.status = 'eligible';
                else {
                    adapters.beforeRevalidate?.();
                    const fresh = evaluate(config, repo, c, adapters);
                    if (JSON.stringify(fresh) !== JSON.stringify(evidence))
                        fail('evidence changed during revalidation');
                    const control = controls.find(x => x.repository === repo.path);
                    result.receipt = path.join(control.receipts, hash(key + '\n' + evidence.generation) + '-' + crypto.randomUUID() + '.json');
                    record = {
                        version: 1, repository: repo.path, worktree: c.worktree, evidence, phase: 'prepared', removalStarted: false, preparedAt: new Date().toISOString()
                    };
                    writeReceipt(result.receipt, record);
                    adapters.beforeRemove?.();
                    const final = treeState(repo, c);
                    if (JSON.stringify(final) !== JSON.stringify({
                        head: fresh.head, branch: fresh.branch, gitDir: fresh.gitDir, generation: fresh.generation
                    }))
                        fail('identity changed immediately before removal');
                    (adapters.activity || activity)(config, repo, c.worktree);
                    record = {
                        ...record, removalStarted: true
                    };
                    writeReceipt(result.receipt, record);
                    attempted = true;
                    (adapters.removeWorktree || removeWorktree)(repo, c.worktree);
                    if (exists(c.worktree) || registered(repo.path).some(x => x.worktree === c.worktree))
                        fail('removal outcome incomplete');
                    removed = true;
                    writeReceipt(result.receipt, {
                        ...record, phase: 'removed', finishedAt: new Date().toISOString()
                    });
                    result.status = 'removed';
                }
            }
            catch (e) {
                result.reason = e.message;
                if (removed)
                    result.status = 'removed-with-error';
                else if (attempted)
                    result.status = 'outcome-unknown';
                else if (record) {
                    try {
                        writeReceipt(result.receipt, {
                            ...record, phase: 'cancelled-before-remove', removalStarted: false, reason: e.message, finishedAt: new Date().toISOString()
                        });
                    }
                    catch (auditError) {
                        result.reason += '; cancellation audit failed: ' + auditError.message;
                    }
                }
            }
            report.results.push(result);
            try {
                atomic(cursorFile, {
                    last: key
                });
            }
            catch (error) {
                report.auditError = 'cursor persistence failed: ' + error.message;
                break;
            }
        }
        // Reconciliation failures must not erase an already observed removal outcome.
        try {
            for (const { path: p, record: r } of recoveryReceipts(controls)) {
                if (r.phase === 'prepared' && !exists(r.worktree)) {
                    const repo = config.repositories.find(x => x.path === r.repository);
                    if (repo && !registered(repo.path).some(x => x.worktree === r.worktree))
                        atomic(p, {
                            ...r, phase: 'reconciled-absent', reconciledAt: new Date().toISOString()
                        });
                }
            }
        }
        catch (error) {
            report.auditError = 'receipt reconciliation failed: ' + error.message;
        }
        try {
            atomic(path.join(config.auditDir, 'latest-report.json'), {
                at: new Date().toISOString(), ...report
            });
        }
        catch (error) {
            report.auditError = 'report persistence failed: ' + error.message;
        }
        return report;
    }
    finally {
        for (const release of releases.reverse())
            release();
    }
}
// The repositories and worktree folders cleanup may ever touch. They are not written into this
// code: the owner lists them in a file only they can write (agentic-flow decision 129). A host
// configuration can select from this list and narrow it, never add to it.
//   { "version": 1, "repositories": [ { "path": "...", "github": "owner/name", "roots": ["..."], "default": true } ] }
// A path is absolute, starts with ~/, or is relative to the code root.
function allowlistFile(home, env = process.env) {
    return env.WORKTREE_CLEANUP_ALLOWLIST ? path.resolve(env.WORKTREE_CLEANUP_ALLOWLIST) : path.join(stateHome(home, env), 'worktree-cleanup-allowlist.json');
}
function allowlist(home, env = process.env) {
    const file = allowlistFile(home, env);
    if (!exists(file))
        return [];
    const st = fs.statSync(noLinks(file));
    if (st.uid !== process.getuid() || (st.mode & 0o022))
        fail('cleanup allowlist must be owner-owned and not group/world writable');
    const value = readJson(file);
    if (!value || value.version !== 1 || !Array.isArray(value.repositories))
        fail('invalid cleanup allowlist');
    const at = p => {
        if (typeof p !== 'string' || !p)
            fail('invalid cleanup allowlist');
        if (p === '~' || p.startsWith('~/'))
            return path.join(home, p.slice(2));
        return path.isAbsolute(p) ? path.normalize(p) : path.join(codeRoot(home, env), p);
    };
    const seen = new Set();
    return value.repositories.map(r => {
        if (!r || typeof r.github !== 'string' || !/^[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+$/.test(r.github) || !Array.isArray(r.roots) || !r.roots.length)
            fail('invalid cleanup allowlist');
        const repo = { path: at(r.path), github: r.github, roots: r.roots.map(at), byDefault: r.default === true };
        if (seen.has(repo.path) || new Set(repo.roots).size !== repo.roots.length)
            fail('invalid cleanup allowlist');
        seen.add(repo.path);
        return repo;
    });
}
function plain(r) {
    return { path: r.path, github: r.github, roots: r.roots };
}
function defaults(home = os.homedir(), env = process.env) {
    const state = stateHome(home, env);
    return {
        repositories: allowlist(home, env).filter(r => r.byDefault).map(plain), auditDir: path.join(state, 'worktree-cleanup'), stateRoots: [
            ...new Set([
                state, ...(env.EXECUTABLE_STATE_DIR ? [
                    path.resolve(env.EXECUTABLE_STATE_DIR)
                ] : [])
            ])
        ], stateRootsComplete: false, jobsDirs: [
            path.join(env.EXEC_TEAM_DATA_DIR || path.join(execTeamDir(home, env), 'data'), 'developer-jobs')
        ], maxCandidates: 5
    };
}
function supportedRepositories(home, fallback, env = process.env) {
    return allowlist(home, env).map(plain);
}
function loadHostConfig(home = os.homedir(), env = process.env) {
    const fallback = defaults(home, env);
    const file = env.WORKTREE_CLEANUP_CONFIG ? path.resolve(env.WORKTREE_CLEANUP_CONFIG) : path.join(stateHome(home, env), 'worktree-cleanup-config.json');
    if (!exists(file))
        return {
            enabled: false, settings: fallback, hostConfig: file
        };
    const st = fs.statSync(noLinks(file));
    if (st.uid !== process.getuid() || (st.mode & 0o022))
        fail('host cleanup config must be owner-owned and not group/world writable');
    const value = readJson(file);
    if (value.version !== 1 || typeof value.enabled !== 'boolean' || !value.settings)
        fail('invalid host cleanup configuration');
    const settings = value.settings;
    const allowed = supportedRepositories(home, fallback, env), selected = new Set();
    if (!Array.isArray(settings.repositories) || !settings.repositories.length || settings.repositories.some(repo => {
        const match = repo && allowed.find(item => item.path === repo.path && item.github === repo.github);
        if (!match || selected.has(match.path) || !Array.isArray(repo.roots) || !repo.roots.length || new Set(repo.roots).size !== repo.roots.length || repo.roots.some(root => !match.roots.includes(root)))
            return true;
        selected.add(match.path);
        return false;
    }))
        fail('host repository/root allowlist expansion requires the owner\'s cleanup allowlist file');
    for (const field of ['stateRoots', 'jobsDirs'])
        if (!Array.isArray(settings[field]) || !settings[field].length || settings[field].some(p => typeof p !== 'string' || !path.isAbsolute(p)))
            fail('invalid host state/job roots');
    if (!settings.stateRoots.includes(stateHome(home, env)) || (env.EXECUTABLE_STATE_DIR && !settings.stateRoots.includes(path.resolve(env.EXECUTABLE_STATE_DIR))))
        fail('host state-root override is not covered');
    if (env.EXEC_TEAM_DATA_DIR && !settings.jobsDirs.includes(path.join(path.resolve(env.EXEC_TEAM_DATA_DIR), 'developer-jobs')))
        fail('host developer-job override is not covered');
    // A relocated exec-team or code root moves the default jobs folder too; queued jobs there
    // have no live process, so cleanup must not run without it.
    if ((env.EXEC_TEAM_DIR || env.EXECUTABLE_CODE_ROOT) && !settings.jobsDirs.includes(fallback.jobsDirs[0]))
        fail('host developer-job folder for the configured exec-team is not covered');
    if (typeof settings.stateRootsComplete !== 'boolean' || typeof settings.auditDir !== 'string' || !path.isAbsolute(settings.auditDir) || !Number.isInteger(settings.maxCandidates) || settings.maxCandidates < 1 || settings.maxCandidates > 25)
        fail('invalid host cleanup settings');
    // An environment switch may disable a host, but never independently enable it.
    return {
        enabled: value.enabled && env.WORKTREE_CLEANUP_ENABLED !== '0', settings, hostConfig: file
    };
}
function main(args = process.argv.slice(2)) {
    let apply = false;
    const host = loadHostConfig();
    let config = host.settings, explicit = false;
    for (let i = 0; i < args.length; i++) {
        if (args[i] === '--apply')
            apply = true;
        else if (args[i] === '--dry-run')
            apply = false;
        else if (args[i] === '--config-stdin') {
            const input = fs.readFileSync(0, 'utf8');
            if (input.length > 65536)
                fail('configuration too large');
            config = JSON.parse(input);
            explicit = true;
        }
        else if (args[i] === '--config' && args[i + 1]) {
            config = readJson(path.resolve(args[++i]));
            explicit = true;
        }
        else
            fail('usage: worktree-cleanup [--dry-run|--apply] [--config FILE]');
    }
    const report = apply && !explicit && !host.enabled ? {
        status: 'disabled', results: [], reason: 'persistent host cleanup disabled'
    } : sweep(config, {
        apply
    });
    process.stdout.write(JSON.stringify(report, null, 2) + '\n');
    return 0;
}
module.exports = {
    sweep, evaluate, activity, activityState, readTaskJson, inspectProcesses, coordinationPaths, registered, defaults, loadHostConfig, verifyPr, openPrs, fetchBase, fetchRef, removeWorktree, isCachePath, main
};
if (require.main === module) {
    try {
        process.exitCode = main();
    }
    catch (e) {
        process.stderr.write('worktree-cleanup: ' + e.message + '\n');
        process.exitCode = 1;
    }
}
