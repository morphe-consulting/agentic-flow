'use strict';
// Codex model names carry a version (gpt-6-astra), and Codex has no name that means "the newest".
// The workflow's settings therefore name a tier (astra, sol, luna) and this file turns a tier into the
// newest version of it that the signed-in Codex account lists. A full model name passes through
// unchanged, so a version can still be pinned.
//
// The list comes from Codex itself (app-server `model/list`). Each read is saved under the state
// folder, so the review, which starts Codex as a plain command, can resolve a tier without asking again.
// With no saved list, a tier resolves to the version named in FALLBACK.
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');

const FALLBACK = { astra: 'gpt-6.3-astra', sol: 'gpt-6.2-sol', luna: 'gpt-6-luna' };
const isTier = name => typeof name === 'string' && Object.hasOwn(FALLBACK, name);

function version(id, tier) {
  const m = new RegExp('^gpt-(\\d+(?:\\.\\d+)*)-' + tier + '$').exec(String(id));
  return m ? m[1].split('.').map(Number) : null;
}
function newer(a, b) {
  for (let i = 0; i < Math.max(a.length, b.length); i++) {
    const d = (a[i] || 0) - (b[i] || 0);
    if (d) return d > 0;
  }
  return false;
}
function ids(models) {
  return (Array.isArray(models) ? models : []).map(m => (typeof m === 'string' ? m : m && (m.model || m.id))).filter(x => typeof x === 'string');
}
// The newest listed version of a tier, or null when the list has none of it.
function pick(tier, models) {
  let best = null, bestV = null;
  for (const id of ids(models)) {
    const v = version(id, tier);
    if (v && (!bestV || newer(v, bestV))) { best = id; bestV = v; }
  }
  return best;
}
// A tier becomes its newest listed version, else its fallback; any other name is returned as given.
function resolve(name, models) {
  if (!isTier(name)) return name;
  return pick(name, models) || FALLBACK[name];
}

function cacheFile(env = process.env) {
  if (env.CODEX_MODELS_CACHE) return path.resolve(env.CODEX_MODELS_CACHE);
  return path.join(env.EXECUTABLE_STATE_DIR || require('./paths.cjs').stateHome(os.homedir(), env), 'codex-models.json');
}
function remember(models, env = process.env) {
  const list = [...new Set(ids(models))].filter(id => /^[A-Za-z0-9._:-]{1,64}$/.test(id));
  if (!list.length) return false;
  try {
    const file = cacheFile(env), tmp = file + '.' + process.pid + '.new';
    fs.mkdirSync(path.dirname(file), { recursive: true });
    fs.writeFileSync(tmp, JSON.stringify({ version: 1, at: new Date().toISOString(), models: list }, null, 2) + '\n', { mode: 0o600 });
    fs.renameSync(tmp, file);
    return true;
  } catch { return false; }
}
function cached(env = process.env) {
  try {
    const v = JSON.parse(fs.readFileSync(cacheFile(env), 'utf8'));
    return v && v.version === 1 && Array.isArray(v.models) ? { at: v.at, models: ids(v.models) } : null;
  } catch { return null; }
}
// For callers that cannot ask Codex: resolve against the saved list.
function resolveCached(name, env = process.env) {
  if (!isTier(name)) return name;
  const c = cached(env);
  return resolve(name, c ? c.models : []);
}

// Ask Codex for its model list and save it. Resolves to the list of ids; rejects when Codex is not
// installed, not signed in or does not answer in time.
function refresh(env = process.env, timeoutMs = 20000) {
  const { spawn } = require('node:child_process');
  return new Promise((resolvePromise, reject) => {
    let child, done = false, buffer = '';
    const finish = (err, value) => {
      if (done) return;
      done = true; clearTimeout(timer);
      try { child && child.kill(); } catch { /* already gone */ }
      err ? reject(err) : resolvePromise(value);
    };
    const timer = setTimeout(() => finish(new Error('Codex did not answer in time')), timeoutMs);
    try { child = spawn(env.EXECUTABLE_CODEX_BIN || 'codex', ['app-server', '--stdio'], { env, stdio: ['pipe', 'pipe', 'ignore'] }); }
    catch (e) { return finish(e); }
    const send = v => child.stdin.write(JSON.stringify(v) + '\n');
    child.on('error', e => finish(e));
    child.on('exit', c => finish(new Error('Codex stopped (' + c + ')')));
    child.stdin.on('error', () => {});
    child.stdout.on('data', chunk => {
      buffer += chunk;
      let at;
      while ((at = buffer.indexOf('\n')) >= 0) {
        const line = buffer.slice(0, at); buffer = buffer.slice(at + 1);
        let m; try { m = JSON.parse(line); } catch { continue; }
        if (m.id === 1 && m.error) return finish(new Error('Codex refused to start'));
        if (m.id === 1) { send({ method: 'initialized', params: {} }); send({ id: 2, method: 'model/list', params: { limit: 100 } }); }
        if (m.id === 2) {
          if (m.error || !m.result || !Array.isArray(m.result.data)) return finish(new Error('Codex gave no model list (signed in?)'));
          const list = ids(m.result.data);
          remember(list, env);
          return finish(null, list);
        }
      }
    });
    send({ id: 1, method: 'initialize', params: { clientInfo: { name: 'agentic_flow_models', version: '1.0.0' }, capabilities: { experimentalApi: true } } });
  });
}

module.exports = { FALLBACK, isTier, pick, resolve, resolveCached, remember, cached, cacheFile, refresh };

// node codex-models.cjs [--refresh] [name ...]   prints {"at","source","resolved":{name:model}} as JSON.
if (require.main === module) {
  const args = process.argv.slice(2), want = args.filter(a => !a.startsWith('--'));
  const names = want.length ? want : Object.keys(FALLBACK);
  const print = error => {
    const c = cached();
    process.stdout.write(JSON.stringify({
      at: c ? c.at : null, source: c ? 'codex' : 'fallback', ...(error ? { error } : {}),
      resolved: Object.fromEntries(names.map(n => [n, resolveCached(n)])),
    }) + '\n');
  };
  if (args.includes('--refresh')) refresh().then(() => print(), e => print(e.message));
  else print();
}
