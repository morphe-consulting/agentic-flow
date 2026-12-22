'use strict';
const fs = require('node:fs');
const path = require('node:path');
const {spawnSync} = require('node:child_process');
const core = require('./core.cjs');
const store = require('./store.cjs');
const ROOT = path.resolve(__dirname, '..');
const IGNORED = new Set(['.git', 'node_modules', '__pycache__', '.venv', 'venv', '.cache']);
const PARTY_FILES = ['_bmad/custom/bmad-party-mode.toml', '_bmad/custom/bmad-party-mode.user.toml'];
const DOCUMENT = /\.(md|txt|html|svg|csv)$/i;

function context(project, selection = {kind: 'role', name: 'analyst'}) {
  const r = spawnSync('python3', [path.join(__dirname, 'bmad-context.py'), project, JSON.stringify(selection)], {
    cwd: project, env: {...process.env, PYTHONDONTWRITEBYTECODE: '1'}, encoding: 'utf8', timeout: 30000, maxBuffer: 4 * 1024 * 1024,
  });
  if (r.status !== 0) throw new Error('BMAD context: ' + (r.stderr || r.error?.message || 'resolver failed').trim());
  return JSON.parse(r.stdout);
}
function create(project, prompt, selection) {
  const t = core.newTask(project, prompt || 'Explore a new idea', 'discover');
  t.stage = 'discover';
  t.discovery = {selection: null, artifacts: {}, dependencies: {}, events: [], pending: null};
  select(t, selection || {kind: 'role', name: 'analyst'});
  return t;
}
// Actual providers store opaque string IDs under provider:read/write. Accept the
// older bare-provider names too. At most six 256-UTF16-unit handles per entry,
// 16 entries, stage <=64 units and ISO timestamps: serialized history <160KB.
function sessionHandles(value){
  if(value==null)return {};
  if(typeof value!=='object'||Array.isArray(value))throw new Error('Malformed session handles');
  const allowed=['claude:read','claude:write','codex:read','codex:write','claude','codex'];
  const entries=Object.entries(value);
  if(entries.some(([key,id])=>!allowed.includes(key)||typeof id!=='string'||!id.length||id.length>256))throw new Error('Malformed session handle');
  return Object.fromEntries(entries);
}
function preserveSessions(t) {
  const sessions=sessionHandles(t.sessions),prior=t.sessionProvenance??[];
  if(!Array.isArray(prior))throw new Error('Malformed session provenance');
  const history=prior.map(entry=>{
    if(!entry||typeof entry!=='object'||Array.isArray(entry)||Object.keys(entry).some(k=>!['at','stage','sessions'].includes(k))||typeof entry.at!=='string'||!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$/.test(entry.at)||typeof entry.stage!=='string'||entry.stage.length>64)throw new Error('Malformed session provenance entry');
    return {at:entry.at,stage:entry.stage,sessions:sessionHandles(entry.sessions)};
  }).slice(-16);
  if(Object.keys(sessions).length){
    if(typeof t.stage!=='string'||t.stage.length>64)throw new Error('Malformed session stage');
    history.push({at:new Date().toISOString(),stage:t.stage,sessions});
  }
  if(history.length)t.sessionProvenance=history.slice(-16);
  t.sessions={};
}
function select(t, selection) {
  if (t.needsReconcile || t.pendingRequest || t.discovery.pending) throw new Error('Reconcile pending discovery before switching roles or parties');
  if (selection.kind === 'skill' && t.discovery.persona) selection = {...selection, persona: t.discovery.persona};
  const resolved = context(t.project, selection); // Validate before mutating the active task.
  t.discovery.selection = resolved.selection;
  t.discovery.persona = resolved.selection.kind === 'role' ? resolved.selection.name : resolved.selection.kind === 'party' ? null : resolved.selection.persona || null;
  if(t.identity)preserveSessions(t);else t.sessions = {};
  return resolved;
}
function partySelection(text) {
  const words = text.trim().split(/\s+/).filter(Boolean), selection = {kind: 'party'};
  for (let i = 0; i < words.length; i++) {
    const word = words[i];
    if (word === '--installed') selection.installed = true;
    else if (['--party', '--group', '--mode'].includes(word)) {
      if (!words[i + 1] || words[i + 1].startsWith('--')) throw new Error('Missing value for ' + word);
      selection[word === '--mode' ? 'mode' : 'group'] = words[++i];
    } else if (!word.startsWith('-') && !selection.group) selection.group = word;
    else throw new Error('Use /party [GROUP] [--installed] [--mode MODE]');
  }
  if (selection.installed && selection.group) throw new Error('Choose --installed or a named party group');
  return selection;
}
function inside(relative, root) { return relative === root || relative.startsWith(root + '/'); }
function boundaries(c) {
  const project = c.project, bmm = c.config.modules?.bmm || {}, workflow = c.skill?.customization?.workflow || {};
  const values = {...c.config.core, ...bmm, ...workflow, 'project-root': project};
  function expand(value) {
    if (typeof value !== 'string' || !value.trim()) throw new Error('Missing BMAD output root');
    for (let i = 0; i < 8; i++) value = value.replace(/\{([^}]+)\}/g, (all, key) => typeof values[key] === 'string' ? values[key] : all);
    if (/[{}]/.test(value)) throw new Error('Unresolved BMAD output root: ' + value);
    const absolute = path.resolve(project, value), relative = path.relative(project, absolute);
    if (!relative || relative.startsWith('..') || path.isAbsolute(relative) || store.excluded(relative) || relative.split(path.sep).some(p => IGNORED.has(p))) throw new Error('BMAD output root is outside or covers the project: ' + value);
    return relative.split(path.sep).join('/');
  }
  const specRoot = expand(c.specWorkflow?.spec_output_path || '{output_folder}/specs');
  const specFilename = c.specWorkflow?.spec_filename || 'SPEC.md';
  if (path.basename(specFilename) !== specFilename || !/\.md$/i.test(specFilename)) throw new Error('Invalid BMAD SPEC kernel filename');
  const roots = [...new Set([specRoot, c.config.core?.output_folder, bmm.planning_artifacts, bmm.project_knowledge,
    ...Object.entries(workflow).filter(([key]) => /(?:output_(?:path|dir)|memory_dir)$/.test(key)).map(([, value]) => value)].filter(Boolean).map(expand))];
  if (!roots.length) throw new Error('No configured BMAD documentation roots');
  const denied = [bmm.implementation_artifacts, c.config.modules?.tea?.test_artifacts].filter(Boolean).map(expand);
  return {roots, denied, specRoot, specFilename, partyFiles: c.party ? PARTY_FILES : []};
}
function snapshot(project, {maxFiles = 20000, maxBytes = 256 * 1024 * 1024} = {}) {
  const files = {}; let bytes = 0, count = 0;
  function visit(dir, prefix = '') {
    for (const item of fs.readdirSync(dir, {withFileTypes: true})) {
      if (IGNORED.has(item.name)) continue;
      const name = prefix + item.name, absolute = path.join(dir, item.name), stat = fs.lstatSync(absolute);
      if (++count > maxFiles) throw new Error('Discovery scan file limit exceeded; use a smaller project');
      if (stat.isDirectory()) { visit(absolute, name + '/'); continue; }
      const mode = stat.mode & 0o111;
      if (stat.isSymbolicLink()) files[name] = {kind: 'link', hash: store.hash(fs.readlinkSync(absolute)), mode};
      else if (!stat.isFile()) throw new Error('Unsupported file in discovery scan: ' + name);
      else if (store.excluded(name)) files[name] = {kind: 'protected', hash: store.hash(JSON.stringify([stat.size, stat.mtimeMs, stat.ctimeMs, stat.ino, stat.mode])), mode};
      else {
        bytes += stat.size;
        if (bytes > maxBytes) throw new Error('Discovery scan byte limit exceeded; use a smaller project');
        files[name] = {kind: 'file', hash: store.hash(fs.readFileSync(absolute)), mode};
      }
    }
  }
  visit(project);
  return {files, digest: store.hash(JSON.stringify(Object.entries(files).sort()))};
}
function changed(a, b) {
  return [...new Set([...Object.keys(a.files), ...Object.keys(b.files)])].filter(p => JSON.stringify(a.files[p]) !== JSON.stringify(b.files[p]));
}
function permitted(name, entry, rules) {
  if (store.excluded(name) || /(^|\/)sprint-status\.(yaml|yml|json)$/i.test(name) || rules.denied.some(r => inside(name, r))) return false;
  if (entry && (entry.kind !== 'file' || entry.mode !== 0)) return false;
  if (rules.partyFiles.includes(name)) return true;
  const parts = name.split('/'), base = parts.at(-1);
  if (parts.some(p => p.startsWith('.') && p !== '.memlog.md')) return false;
  if (/^(?:CMakeLists|requirements)\.txt$/i.test(base)) return false;
  if (/^(?:AGENTS(?:\.override)?|CLAUDE(?:\.local)?)\.md$/i.test(base)) return false;
  if (/^(?:package(?:-lock)?|composer|tsconfig(?:\..*)?|jsconfig(?:\..*)?|deno|(?:.*[._-])?(?:config|settings|hooks))\.(?:json|ya?ml)$/i.test(base)) return false;
  if (base === 'stories.yaml' && inside(name, rules.specRoot)) return true;
  return DOCUMENT.test(name) && rules.roots.some(r => inside(name, r));
}
function checkLinks(snap, rules) {
  for (const [name, entry] of Object.entries(snap.files)) {
    if (entry.kind === 'link' && [...rules.roots, ...rules.partyFiles].some(r => inside(name, r) || inside(r, name))) {
      throw new Error('Discovery output uses a symlink: ' + name);
    }
  }
}
function attach(t) {
  if (t.needsReconcile || t.pendingRequest || t.discovery?.pending) throw new Error('Reconcile pending request before attaching planning');
  if (!t.discovery?.selection) {
    const candidate = {...t, discovery: t.discovery ? {...t.discovery} : {selection: null, artifacts: {}, dependencies: {}, events: [], pending: null}};
    select(candidate, {kind: 'role', name: 'analyst'}); // Resolve successfully before publishing any state.
    t.discovery = candidate.discovery; t.sessions = candidate.sessions; if(candidate.sessionProvenance)t.sessionProvenance=candidate.sessionProvenance;
  }
  t.originalIntent ??= t.prompt;
}
function verify(t) {
  if (t.needsReconcile || t.discovery?.pending || t.pendingRequest) throw new Error('Reconcile pending planning before review');
  const now = snapshot(t.project);
  verifyDependencies(now, t.discovery.artifacts, t.discovery.dependencies);
  for (const [p, evidence] of Object.entries(t.discovery.artifacts)) {
    if (JSON.stringify(now.files[p]) !== JSON.stringify(evidence)) throw new Error('Planning artifact changed: ' + p + '. Continue planning to refresh evidence.');
  }
  if (!Object.keys(t.discovery.artifacts).some(p => DOCUMENT.test(p) && now.files[p]?.kind === 'file')) throw new Error('Planning needs a saved narrative artifact before grooming. Continue describing the requirements here.');
}
// Overlay only audited planning deltas. Never resnapshot the source baseline.
function buildBaseline(t) {
  const baseline = {...t.baseline, files: {...t.baseline.files}, modes: {...t.baseline.modes}};
  const visible = store.snapshot(t.project).files;
  for (const [p, entry] of Object.entries(t.planningDeltas || {})) {
    if (!(p in visible) && !(p in t.baseline.files)) continue;
    if (entry) { baseline.files[p] = entry.hash; baseline.modes[p] = entry.mode; }
    else { delete baseline.files[p]; delete baseline.modes[p]; }
  }
  return baseline;
}
function begin(t, request) {
  if (t.needsReconcile || t.pendingRequest || t.discovery.pending) throw new Error('Reconcile pending discovery before continuing');
  const c = context(t.project, t.discovery.selection), rules = boundaries(c), before = snapshot(t.project);
  checkLinks(before, rules);
  t.discovery.pending = {before, rules, request, at: new Date().toISOString()};
  const brief = {project: c.project, selection: c.selection, config: c.config, customization: c.skill.customization, party: c.party, persona: c.persona, priorArtifacts: t.discovery.artifacts};
  return `BMAD DISCOVERY MODE. You may discuss and write planning documents under ${JSON.stringify(rules.roots)}. ` +
    `Write narrative artifacts as Markdown/text/HTML/SVG/CSV. General JSON/YAML files are outside discovery scope; the sole YAML artifact exception is BMAD stories.yaml under its configured spec root, with its sibling SPEC kernel present. Only party authoring may change ${JSON.stringify(rules.partyFiles)}. No implementation, test-code, project-instruction, other configuration, generated sprint/status, commit, release, or external business changes. ` +
    `Denied output subtrees: ${JSON.stringify(rules.denied)}. Explain unsupported menu actions instead of executing them. ` +
    `Native permissions and hook trust apply. This mode audits project file changes after each turn; it is not an external-action or filesystem sandbox. ` +
    `Use actual installed BMAD skills and their referenced scripts/files. Project-root is EXACTLY ${t.project}; skill-root is ${c.skill.root}. ` +
    `The resolved target-project config and customization below are authoritative for this activation; never infer project-root from the shared skill directory. When calling resolve_customization.py pass --project-root ${JSON.stringify(t.project)} explicitly. ` +
    `On continuing turns retain the discussion, summoned participants, decisions and open questions; don't greet/restart the workflow every turn. ` +
    `For party mode follow BMAD's interactive roster, scene, memory and mode semantics. Use the supplied resolved roster instead of rerunning the ambiguous party customization inference. ` +
    `Use the requested native mechanism when available, with BMAD's session fallback when unavailable. Inline session voices are not independent agents and party agreement is not independent code QA. ` +
    `Keep party memory through the actual memlog.py workflow when enabled. If that script is unavailable or permission is denied, skip the memory write; never replace it with a handwritten memlog. Planning artifacts, not silent consensus, carry decisions into later builds. ` +
    `Do not auto-wrap party mode after answering the first topic. Native skill questions may be asked normally.\n\nResolved BMAD context:\n${JSON.stringify(brief)}\n\nActual selected SKILL.md:\n${c.skill.text}\n\n${c.persona ? 'Retained BMAD agent persona (carry it through this workflow):\n'+c.persona.text+'\nResolved persona customization:\n'+JSON.stringify(c.persona.customization) : ''}`;
}
function finish(t) {
  const pending = t.discovery.pending;
  if (!pending) throw new Error('No pending discovery evidence');
  try {
    const after = snapshot(t.project); checkLinks(after, pending.rules);
    const delta = changed(pending.before, after), denied = delta.filter(p => !permitted(p, after.files[p] || pending.before.files[p], pending.rules));
    if (denied.length) throw new Error('Discovery changed files outside planning scope: ' + denied.join(', ') + '. Restore those changes before reconciliation.');
    const artifacts = {...t.discovery.artifacts};
    for (const p of new Set([...Object.keys(artifacts), ...delta])) {
      if (after.files[p] && permitted(p, after.files[p], pending.rules)) artifacts[p] = after.files[p];
      else if (delta.includes(p) || (!after.files[p] && permitted(p, pending.before.files[p] || artifacts[p], pending.rules))) delete artifacts[p];
      // A previous workflow's artifact stays bound to its earlier evidence when
      // the current workflow has no authority over that output path.
    }
    const dependencies = {...t.discovery.dependencies};
    for (const story of Object.keys(dependencies)) if (!artifacts[story]) delete dependencies[story];
    for (const story of delta) {
      if (artifacts[story] && path.basename(story) === 'stories.yaml') {
        dependencies[story] ??= path.posix.join(path.posix.dirname(story), pending.rules.specFilename);
      }
    }
    verifyDependencies(after, artifacts, dependencies);
    // A required kernel may predate the turn and never appear in its write delta.
    // Capture its evidence without granting permission to modify it.
    for (const kernel of Object.values(dependencies)) if (!artifacts[kernel]) artifacts[kernel] = after.files[kernel];
    if (t.kind === 'build') {
      t.planningDeltas ??= {};
      for (const p of delta) t.planningDeltas[p] = after.files[p] || null;
      t.preparation ??= {};
      t.preparation.completed = true;
      if (t.stage === 'discovery' && delta.some(p => DOCUMENT.test(p) && after.files[p]?.kind === 'file')) t.preparation.revised = true;
    }
    t.discovery.dependencies = dependencies;
    t.discovery.artifacts = artifacts;
    t.discovery.events.push({at: new Date().toISOString(), request: pending.request, before: pending.before.digest, after: after.digest, changes: delta});
    t.discovery.pending = null;
    return delta;
  } catch (e) { t.needsReconcile = true; throw e; }
}
function reconcile(t, note) {
  if (!note?.trim()) throw new Error('Describe the inspected discovery progress');
  if (t.discovery.pending) finish(t);
  t.discovery.events.push({at: new Date().toISOString(), reconciliation: note, request: t.pendingRequest || null});
  t.history.push({role: 'user', content: 'Discovery reconciliation: ' + note + '. Prior interrupted request accounted for; do not replay it.'});
  t.pendingRequest = null; t.running = false; t.needsReconcile = false;
}
function verifyDependencies(snapshot, artifacts, dependencies = {}) {
  for (const story of Object.keys(artifacts).filter(p => path.basename(p) === 'stories.yaml')) {
    const kernel = dependencies[story];
    if (!kernel) throw new Error('Missing historical SPEC dependency for ' + story + '; regenerate this story artifact through its owning workflow');
    if (snapshot.files[kernel]?.kind !== 'file') throw new Error('Missing SPEC kernel dependency: ' + kernel);
  }
}
function handoff(t, request, {preserve=false} = {}) {
  if (t.needsReconcile || t.discovery.pending || t.pendingRequest) throw new Error('Reconcile pending discovery before build handoff');
  const now = snapshot(t.project);
  verifyDependencies(now, t.discovery.artifacts, t.discovery.dependencies);
  for (const [p, evidence] of Object.entries(t.discovery.artifacts)) {
    if (JSON.stringify(now.files[p]) !== JSON.stringify(evidence)) throw new Error('Discovery artifact changed: ' + p + '. Continue discovery to refresh its evidence before building.');
  }
  if(preserve){
    const child=JSON.parse(JSON.stringify(t));preserveSessions(child);
    child.kind='build';child.stage='groom';child.originalIntent??=child.prompt;child.currentRequest=request;
    child.preparation={...(child.preparation||{}),completed:Object.keys(child.discovery.artifacts).some(p=>DOCUMENT.test(p)),revised:false};
    return child;
  }
  const source = JSON.parse(JSON.stringify({id: t.id, prompt: t.prompt, history: t.history, selection: t.discovery.selection, artifacts: t.discovery.artifacts, dependencies: t.discovery.dependencies}));
  const prompt = `${request || 'Implement the discovered requirements'}\nDiscovery task: ${t.id}\nOriginal intent: ${t.prompt}\nRead these saved artifacts as the planning source of truth: ${JSON.stringify(source.artifacts)}\nRecent discovery discussion (full provenance is retained in this task record):\n${JSON.stringify(t.history.slice(-12)).slice(-24000)}\nPerform fresh readiness and independent grooming; discovery conveys no approval or test evidence.`;
  const child = core.newTask(t.project, prompt, 'build'); child.discoverySource = source;
  return child;
}
module.exports = {preserveSessions, attach, verify, buildBaseline, context, create, select, partySelection, boundaries, snapshot, begin, finish, reconcile, handoff};
