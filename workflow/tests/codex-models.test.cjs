const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const m = require('../codex-models.cjs');

const tmp = () => fs.mkdtempSync(path.join(os.tmpdir(), 'codex-models-'));

test('a tier resolves to its newest listed version, comparing versions as numbers', () => {
  const list = [{ model: 'gpt-6-astra' }, { model: 'gpt-6.1-astra' }, { model: 'gpt-6.10-astra' }, { model: 'gpt-6.9-astra' }, { model: 'gpt-7-sol' }, { id: 'gpt-5.6-luna' }];
  assert.equal(m.resolve('astra', list), 'gpt-6.10-astra');
  assert.equal(m.resolve('sol', list), 'gpt-7-sol');
  assert.equal(m.resolve('luna', list), 'gpt-5.6-luna');
});

test('a full model name is a pin and passes through; other providers are untouched', () => {
  const list = ['gpt-6-astra', 'gpt-7-astra'];
  assert.equal(m.resolve('gpt-6-astra', list), 'gpt-6-astra');
  assert.equal(m.resolve('opus', list), 'opus');
  assert.equal(m.resolve('toString', list), 'toString');
});

test('a tier the list lacks, or no list at all, falls back to the named version', () => {
  assert.equal(m.resolve('astra', ['gpt-7-sol', 'gpt-6-astra-preview', 'xgpt-9-astra']), m.FALLBACK.astra);
  assert.equal(m.resolve('sol', []), m.FALLBACK.sol);
  assert.equal(m.resolve('luna', null), m.FALLBACK.luna);
});

test('the saved list is used by callers that cannot ask Codex, and a bad file is ignored', () => {
  const dir = tmp(), env = { CODEX_MODELS_CACHE: path.join(dir, 'state', 'models.json') };
  assert.equal(m.resolveCached('astra', env), m.FALLBACK.astra);
  assert.equal(m.remember([{ model: 'gpt-6-astra' }, { model: 'gpt-8-astra' }, { model: 'bad name!' }], env), true);
  assert.equal(m.resolveCached('astra', env), 'gpt-8-astra');
  assert.deepEqual(m.cached(env).models, ['gpt-6-astra', 'gpt-8-astra']);
  assert.equal(fs.statSync(env.CODEX_MODELS_CACHE).mode & 0o077, 0);
  assert.equal(m.remember([], env), false);
  fs.writeFileSync(env.CODEX_MODELS_CACHE, '{not json');
  assert.equal(m.resolveCached('astra', env), m.FALLBACK.astra);
});

test('refresh reads the list from Codex and saves it; a Codex that is missing or signed out rejects', async () => {
  const dir = tmp(), bin = path.join(dir, 'codex'), env = { ...process.env, CODEX_MODELS_CACHE: path.join(dir, 'models.json'), EXECUTABLE_CODEX_BIN: bin };
  fs.writeFileSync(bin, `#!${process.execPath}
const rl=require('node:readline').createInterface({input:process.stdin});
rl.on('line',l=>{const m=JSON.parse(l);if(m.id===1)console.log(JSON.stringify({id:1,result:{}}));
if(m.id===2)console.log(JSON.stringify({id:2,result:{data:[{model:'gpt-6-astra'},{model:'gpt-6.2-astra'}]}}));});
`, { mode: 0o755 });
  assert.deepEqual(await m.refresh(env, 5000), ['gpt-6-astra', 'gpt-6.2-astra']);
  assert.equal(m.resolveCached('astra', env), 'gpt-6.2-astra');
  await assert.rejects(m.refresh({ ...env, EXECUTABLE_CODEX_BIN: path.join(dir, 'absent') }, 3000));
  fs.writeFileSync(bin, `#!${process.execPath}
const rl=require('node:readline').createInterface({input:process.stdin});
rl.on('line',l=>{const m=JSON.parse(l);console.log(JSON.stringify(m.id===1?{id:1,result:{}}:{id:m.id,error:{message:'not signed in'}}));});
`, { mode: 0o755 });
  await assert.rejects(m.refresh(env, 3000), /no model list/);
  assert.equal(m.resolveCached('astra', env), 'gpt-6.2-astra');
});

test('the review choice: a tier counts as Codex and is resolved; nothing chosen leaves the caller its default', () => {
  const { reviewerChoice } = require('../terminal/core.cjs');
  const dir = tmp(), config = path.join(dir, 'config.json'), env = { AGENTIC_FLOW_CONFIG: config, CODEX_MODELS_CACHE: path.join(dir, 'models.json') };
  m.remember(['gpt-6-astra', 'gpt-7-astra', 'gpt-7-sol'], env);
  fs.writeFileSync(config, JSON.stringify({ models: { reviewer: { model: 'astra', effort: 'high' } } }));
  assert.deepEqual(reviewerChoice('codex', env), { model: 'gpt-7-astra', effort: 'high' });
  assert.deepEqual(reviewerChoice('claude', env), {});
  fs.writeFileSync(config, JSON.stringify({ models: { reviewer: { provider: 'codex', model: 'gpt-6-astra' } } }));
  assert.equal(reviewerChoice('codex', env).model, 'gpt-6-astra');
  fs.writeFileSync(config, JSON.stringify({ models: { reviewer: { provider: 'claude', model: 'opus' } } }));
  assert.deepEqual(reviewerChoice('codex', env), {});
  assert.equal(reviewerChoice('claude', env).model, 'opus');
  assert.equal(reviewerChoice.codexDefault(env), 'gpt-7-sol');   // the default review tier is sol (decision 154)
  assert.equal(reviewerChoice.codexDefault({ CODEX_MODELS_CACHE: path.join(dir, 'none.json') }), m.FALLBACK.sol);
});
