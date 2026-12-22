'use strict';
const test = require('node:test'), assert = require('node:assert/strict');
const fs = require('node:fs'), os = require('node:os'), path = require('node:path');
const { adopt, PAIRS, projectFile } = require('../names.cjs');

test('a new name is copied to the old one only when the old one is unset', () => {
    for (const [name, old] of PAIRS) {
        assert.equal(adopt({ [name]: 'new' })[old], 'new', name);
        assert.equal(adopt({ [name]: 'new', [old]: 'kept' })[old], 'kept', name);
        assert.equal(adopt({ [name]: '' })[old], undefined, name);
        assert.equal(adopt({})[old], undefined, name);
    }
});
test('every setting the workflow reads has a new name', () => {
    const files = fs.readdirSync(path.join(__dirname, '..')).filter(f => /\.(cjs|py)$/.test(f)).map(f => path.join(__dirname, '..', f))
        .concat(fs.readdirSync(path.join(__dirname, '../terminal')).map(f => path.join(__dirname, '../terminal', f)));
    const read = new Set();
    for (const f of files)
        for (const m of fs.readFileSync(f, 'utf8').matchAll(/EXECUTABLE_[A-Z]+(?:_[A-Z]+)*/g))
            read.add(m[0]);
    const olds = new Set(PAIRS.map(p => p[1]));
    // names built from a prefix and a tier at run time appear in the source as the prefix alone
    const missing = [...read].filter(n => !olds.has(n) && !['EXECUTABLE_CODEX', 'EXECUTABLE_CLAUDE', 'EXECUTABLE'].includes(n));
    assert.deepEqual(missing, []);
});
test('a repository is set up when it carries either settings file, the new name first', () => {
    const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'names-'));
    assert.equal(projectFile(dir), null);
    fs.writeFileSync(path.join(dir, '.executable-workflow.json'), '{}');
    assert.equal(projectFile(dir), path.join(dir, '.executable-workflow.json'));
    fs.writeFileSync(path.join(dir, '.agentic-flow.json'), '{}');
    assert.equal(projectFile(dir), path.join(dir, '.agentic-flow.json'));
});
