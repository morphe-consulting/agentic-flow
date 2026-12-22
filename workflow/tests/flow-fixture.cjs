const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const assert = require('node:assert/strict');
const {spawnSync} = require('node:child_process');
const root = fs.mkdtempSync(path.join(os.tmpdir(), 'executable-flow-'));
process.env.EXECUTABLE_STATE_DIR = path.join(root, 'state');
const project = path.join(root, 'project');
fs.mkdirSync(project);
function git(...args) {
  const r = spawnSync('git', args, {cwd: project, encoding: 'utf8'});
  assert.equal(r.status, 0, r.stderr);
}
git('init', '-q');
git('config', 'user.name', 'Fixture');
git('config', 'user.email', 'fixture@example.invalid');
git('switch', '-c', 'fixture');
fs.writeFileSync(path.join(project, 'value.cjs'), 'module.exports=0;\n');
fs.writeFileSync(path.join(project, 'script.sh'), '#!/bin/sh\nexit 0\n');
fs.chmodSync(path.join(project, 'script.sh'), 0o644);
fs.writeFileSync(path.join(project, '.executable-workflow.json'), '{}');
fs.cpSync(path.join(__dirname, '../baseline/_bmad'), path.join(project, '_bmad'), {recursive:true});
git('add', '.');
git('commit', '-qm', 'fixture');
// Deliberately dirty before grooming: QA must capture this mode, not HEAD's mode.
fs.chmodSync(path.join(project, 'script.sh'), 0o755);
const providers = require('../terminal/providers.cjs');
const store = require('../terminal/store.cjs');
const {main} = require('../terminal/agent.cjs');
const scenario = process.env.FLOW_CASE || process.argv[2] || 'success';
const counter = path.join(root, 'acceptance-invocations');
const plan = {
  ready: true, reason: 'bounded change', size: 1,
  acceptance: ['value is one'], files: ['value.cjs', 'value.test.cjs'],
  testFiles: ['value.test.cjs'],
  testCommand: ['node', '-e', `require('fs').appendFileSync(${JSON.stringify(counter)},'x');require('./value.test.cjs');`],
  checkCommand: ['node', '--test', 'value.test.cjs'],
};
const modeChange = ['node', '-e', "require('fs').chmodSync('script.sh',0o644)"];
if (scenario.startsWith('mode-') && scenario !== 'mode-outside') plan.files.push('script.sh');
if (scenario === 'mode-checks') plan.checkCommand = modeChange;
if (scenario === 'red-rewrite') plan.testCommand = ['node', '-e', "require('fs').appendFileSync('value.test.cjs'," + JSON.stringify('// rewritten input\n') + ");process.exit(1)"];
if (scenario === 'mutating') plan.checkCommand = ['node', '-e', "require('fs').writeFileSync('value.cjs','module.exports=0;')"];
if (scenario === 'scope') plan.checkCommand = ['node', '-e', "require('fs').writeFileSync('outside.cjs','out of scope')"];
if (scenario === 'acceptance') plan.checkCommand = ['node', '-e', 'process.exit(0)'];
let calls = 0, qa = 0, writes = 0, interrupted = false, modeChanged = false;
providers.classify = async () => 'standard';
providers.routed = async o => {
  let text = 'done';
  if (o.task.discovery?.pending) {const name=path.join(project,'_bmad-output/specs/requirements.md');fs.mkdirSync(path.dirname(name),{recursive:true});fs.writeFileSync(name,'Make value one.');}
  if (o.task.discovery?.pending) text='@@GUIDANCE@@ '+JSON.stringify({status:'ready',summary:'Saved requirements ready',questions:[]});
  else if (o.task.stage === 'groom') text = '@@ARTIFACT@@ ' + JSON.stringify(plan);
  if (o.task.stage === 'tests') {
    writes++;
    fs.writeFileSync(path.join(project, 'value.test.cjs'), "const assert=require('node:assert/strict');assert.equal(require('./value.cjs'),1);\n");
  }
  if (o.task.stage === 'ask' && scenario === 'followup') throw new Error('fixture interruption');
  if (o.task.stage === 'implement') {
    if (scenario !== 'acceptance') fs.writeFileSync(path.join(project, 'value.cjs'), 'module.exports=1;\n');
    if (['mode-qa', 'mode-outside'].includes(scenario)) fs.chmodSync(path.join(project, 'script.sh'), 0o644);
  }
  return {text, session: 'session-' + (++calls), provider: 'fixture'};
};
const singleStages = ['acceptance', 'mutating', 'red-rewrite', 'red-confirm', 'red-delete', 'red-symlink', 'mode-after-checks'];
let commands = scenario === 'legacy' ? ['/build make value one', '/next', '/exit'] : scenario === 'followup' ? ['/new retain this followup', '/exit']
  : scenario === 'mode-after-checks' ? ['/build make value one', '/next', '/next', '/next', '/next', '/exit']
  : singleStages.includes(scenario) ? ['/build make value one', '/next', '/next', '/next', '/exit']
  : ['/build make value one', '/loop', '/exit'];
if(scenario!=='followup')commands.splice(1,0,'/groom');
const resumeCases = ['restart', 'cache-argv', 'cache-hash', 'cache-legacy', 'cache-modes', 'cache-workspace'];
async function ask(q) {
  if (q.includes('Does this failure')) {
    if (['red-delete','red-symlink'].includes(scenario)) { fs.unlinkSync(path.join(project,'value.test.cjs')); if(scenario==='red-symlink')fs.symlinkSync('value.cjs',path.join(project,'value.test.cjs')); }
    if (scenario === 'red-confirm') fs.appendFileSync(path.join(project, 'value.test.cjs'), '// changed during confirmation\n');
    if (resumeCases.includes(scenario) && !interrupted) {
      interrupted = true;
      throw new Error('simulated disconnect at red gate');
    }
  }
  if (q.includes('[qa]') && scenario === 'mode-after-checks' && !modeChanged) {
    modeChanged = true;
    fs.chmodSync(path.join(project, 'script.sh'), 0o644);
  }
  return q.includes('> ') ? commands.shift() : 'yes';
}
async function qaCommand(argv) {
  qa++;
  assert.equal(JSON.parse(fs.readFileSync(argv[2])).is_error, true);
  if (scenario === 'mode-qa') {
    const prompt = fs.readFileSync(argv[4], 'utf8');
    assert.match(prompt, /FILE: script\.sh[^]*Execute bits: 0111 -> 0000/);
  }
  fs.writeFileSync(argv[2], JSON.stringify({is_error: false, verdict: 'APPROVE', result: 'independent fixture review', provider: 'fixture'}));
  if (scenario === 'mode-during-qa') fs.chmodSync(path.join(project, 'script.sh'), 0o644);
  return {exit: scenario === 'stale' ? 1 : 0};
}
(async () => {
  await main(['--project', project], {ask, qaCommand});
  if (resumeCases.includes(scenario)) {
    const [t] = store.list(fs.realpathSync(project));
    assert.equal(t.testWrite.completed, true);
    assert.ok(t.pendingRed);
    if (scenario === 'cache-argv') t.groom.testCommand = ['node', '-e', 'process.exit(0)'];
    if (scenario === 'cache-hash') fs.appendFileSync(path.join(project, 'value.test.cjs'), '// changed while disconnected\n');
    if (scenario === 'cache-legacy') delete t.pendingRed.testHashes;
    if (scenario === 'cache-modes') delete t.pendingRed.testModes;
    if (scenario === 'cache-workspace')fs.writeFileSync(path.join(project,'value.cjs'),'module.exports=99;\n');
    store.save(t);
    commands = ['/reconcile inspected completed tests', '/loop', '/exit'];
    await main(['--project', project, '--resume', t.id], {ask, qaCommand});
    assert.equal(writes, 1);
    if(scenario==='cache-workspace'){const [invalid]=store.list(fs.realpathSync(project));assert.equal(invalid.stage,'discovery');assert.equal(invalid.pendingRed,null);fs.writeFileSync(path.join(project,'value.cjs'),'module.exports=0;\n');commands=['/reconcile inspected restored production file','/next','/exit'];await main(['--project',project,'--resume',t.id],{ask,qaCommand});assert.equal(fs.readFileSync(counter,'utf8').length,1);}
    if (scenario === 'restart') assert.equal(fs.readFileSync(counter, 'utf8').length, 2, 'one red invocation and one final acceptance invocation');
  }
  if(scenario === 'legacy') {
    const [legacy] = store.list(fs.realpathSync(project));delete legacy.baseline.modes;delete legacy.scopeModes;store.save(legacy);commands=['/reconcile inspected legacy evidence','/next','/exit'];await main(['--project',project,'--resume',legacy.id],{ask,qaCommand});
  }
  const [t] = store.list(fs.realpathSync(project));
  if(scenario === 'cache-modes'){assert.equal(t.legacyEvidence,true);assert.equal(t.stage,'tests');assert.equal(qa,0);assert.equal(fs.readFileSync(counter,'utf8').length,1);}
  else if(scenario === 'legacy'){assert.equal(t.legacyEvidence,true);assert.equal(t.stage,'implement');assert.equal(qa,0);assert.equal(fs.readFileSync(path.join(project,'value.cjs'),'utf8'),'module.exports=0;\n');}
  else if (['red-rewrite', 'red-confirm', 'red-delete', 'red-symlink', 'scope', 'mode-outside', 'cache-argv', 'cache-hash', 'cache-legacy', 'cache-workspace'].includes(scenario)) {
    assert.equal(t.stage, 'discovery'); assert.equal(qa, 0); if(scenario.startsWith('red-'))assert.equal(t.pendingRed,null);
  } else if (['acceptance', 'mutating'].includes(scenario)) {
    assert.equal(t.stage, 'implement'); assert.equal(qa, 0);
  } else if (['mode-checks', 'mode-after-checks'].includes(scenario)) {
    assert.equal(t.stage, 'checks'); assert.equal(qa, 0);
  } else if (['stale', 'mode-during-qa'].includes(scenario)) {
    assert.equal(t.stage, 'qa'); assert.equal(t.rework, 0);
  } else if (scenario === 'followup') {
    assert.equal(t.pendingRequest.request, 'retain this followup');
    assert.ok(t.history.some(h => h.content === 'retain this followup'));
  } else {
    assert.equal(t.stage, 'dev_complete');
    assert.equal(t.groom.passes.length, 2);
    assert.notEqual(t.groom.passes[0].id, t.groom.passes[1].id);
    assert.equal(t.red.exit, 1); assert.equal(t.green.exit, 0); assert.equal(qa, 1);
    assert.equal(t.scopeBefore['value.cjs'], 'module.exports=0;\n');
    assert.ok(t.red.inputSnapshot);
  }
  console.log('END_TO_END_PASS ' + scenario);
})().catch(e => {console.error(e); process.exitCode = 1;}).finally(() => fs.rmSync(root, {recursive: true, force: true}));
