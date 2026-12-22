const test=require('node:test');
const assert=require('node:assert/strict');
const {newTask,transition,recordReview,regroom,routeOrder,availability,parseArtifact}=require('../terminal/core.cjs');
test('implementation cannot skip grooming or failing acceptance tests',()=>{
 const t=newTask('/tmp/project','fix login','build');
 assert.throws(()=>transition(t,'implement'),/gate/);
 t.groom={ready:true,passes:[{id:'a'},{id:'b'}],resolution:'agreed'};
 transition(t,'tests');
 assert.throws(()=>transition(t,'implement'),/gate/);
 t.red={exit:1,testHashes:{'test/login.test.js':'abc'},evidence:'assertion failed'};
 transition(t,'implement');assert.equal(t.stage,'implement');
});
test('three rejected reviews return to discovery, availability failures do not count',()=>{
 const t=newTask('/tmp/project','fix login','build');
 recordReview(t,{is_error:true});assert.equal(t.rework,0);
 for(let i=0;i<3;i++)recordReview(t,{is_error:false,verdict:'REQUEST_CHANGES',result:'wrong'});
 assert.equal(t.stage,'discovery');assert.equal(t.rework,3);
 assert.throws(()=>transition(t,'implement'),/gate/);
 assert.throws(()=>regroom(t,''),/root.cause/);
 regroom(t,'Split the validation from navigation; discover missing redirect contract');
 assert.equal(t.rework,3);assert.equal(t.cycleRework,0);assert.equal(t.stage,'groom');
 assert.equal(t.regrooms.length,1);
});
test('QA approval requires current checks; done requires acceptance evidence',()=>{
 const t=newTask('/tmp/project','fix','build');
 assert.throws(()=>transition(t,'qa'),/gate/);
 t.green={exit:0,snapshot:'one'};t.stage='checks';transition(t,'qa');
 recordReview(t,{is_error:false,verdict:'APPROVE',result:'fine'});
 assert.equal(t.stage,'dev_complete');
 assert.throws(()=>transition(t,'accepted'),/gate/);
 t.acceptance={deployment:'release 1',verification:'login verified',owner:'John'};
 transition(t,'accepted');
});
test('fallback order respects cooldown and side effects',()=>{
 assert.deepEqual(routeOrder('auto',{},0),['claude','codex']);
 assert.deepEqual(routeOrder('auto',{claude:100},0),['codex']);
 assert.equal(availability('authentication_failed'),true);
 assert.equal(availability('test assertion failed'),false);
});
test('artifacts require one exact terminal JSON block',()=>{
 assert.deepEqual(parseArtifact('notes\n@@ARTIFACT@@ {"ready":true}'),{ready:true});
 assert.throws(()=>parseArtifact('@@ARTIFACT@@ {}\nextra'));
 assert.throws(()=>parseArtifact('@@ARTIFACT@@ {}\n@@ARTIFACT@@ {}'));
});
const {validatePlan,unchangedTests}=require('../terminal/agent.cjs');
test('groom refuses unsafe scope, missing tests and oversized work',()=>{
 const p={ready:true,reason:'bounded',size:2,acceptance:['AC1'],files:['test.js'],testFiles:['test.js'],testCommand:['node','--test','test.js'],checkCommand:['node','--test']};
 validatePlan(p);assert.throws(()=>validatePlan({...p,testFiles:['outside.js']}));assert.throws(()=>validatePlan({...p,files:['../test.js']}));assert.throws(()=>validatePlan({...p,size:6}));
});
test('acceptance test content cannot change after red evidence',()=>{
 assert.equal(unchangedTests({red:{testHashes:{'test.js':'red'}}},{files:{'test.js':'green'}}),false);
});
const {routed,claudeOptions}=require('../terminal/providers.cjs');
const store=require('../terminal/store.cjs');
test('read-only Claude phases retain settings but restrict tools',()=>{
 const o=claudeOptions({project:'/tmp',tier:'hard',readOnly:true,instructions:'rules',abort:new AbortController()});
 assert.deepEqual(o.settingSources,['user','project','local']);assert.deepEqual(o.tools,['Read','Glob','Grep']);assert.equal(o.permissionMode,undefined);
});
test('post-action provider failure prevents a second provider attempt',async()=>{
 const save=store.save,read=store.coolRead,set=store.coolSet;let fallback=false;
 store.save=()=>{};store.coolRead=()=>({});store.coolSet=()=>{};
 try{const t=newTask('/tmp','x');await assert.rejects(routed({task:t,tier:'hard',output:()=>{},abort:new AbortController()},
  {claude:async o=>{o.sideEffect('Bash');throw new Error('rate limit');},codex:async()=>{fallback=true;}}),/Reconcile|reconcile/);
 assert.equal(fallback,false);assert.equal(t.needsReconcile,true);
 }finally{store.save=save;store.coolRead=read;store.coolSet=set;}
});
test('pre-action availability failure falls back with the same task context',async()=>{
 const save=store.save,read=store.coolRead,set=store.coolSet;store.save=()=>{};store.coolRead=()=>({});store.coolSet=()=>{};
 try{const t=newTask('/tmp','x');const r=await routed({task:t,tier:'hard',prompt:'follow-up context',output:()=>{},abort:new AbortController()},
  {claude:async()=>{throw new Error('not logged in');},codex:async o=>{assert.equal(o.prompt,'follow-up context');return {text:'ok'};}});
 assert.equal(r.text,'ok');assert.equal(t.attempts.length,2);
 }finally{store.save=save;store.coolRead=read;store.coolSet=set;}
});
test('symlinked acceptance files are rejected even when link names are unchanged',()=>{
 const fs=require('node:fs'),os=require('node:os'),path=require('node:path');const root=fs.mkdtempSync(path.join(os.tmpdir(),'test-hash-'));
 try{fs.writeFileSync(path.join(root,'real.test.cjs'),'assertion');fs.symlinkSync('real.test.cjs',path.join(root,'alias.test.cjs'));
  assert.throws(()=>require('../terminal/agent.cjs').testHashes(root,['alias.test.cjs']),/symlinks/);
  const before=require('../terminal/agent.cjs').testHashes(root,['real.test.cjs']);fs.writeFileSync(path.join(root,'real.test.cjs'),'weakened');assert.notDeepEqual(before,require('../terminal/agent.cjs').testHashes(root,['real.test.cjs']));
 }finally{fs.rmSync(root,{recursive:true,force:true});}
});
test('task discovery ignores truncated auxiliary QA output',()=>{
 const {spawnSync}=require('node:child_process'),fs=require('node:fs'),os=require('node:os'),path=require('node:path');const root=fs.mkdtempSync(path.join(os.tmpdir(),'task-list-'));
 try{const source=`const fs=require('fs'),s=require(${JSON.stringify(require.resolve('../terminal/store.cjs'))}),c=require(${JSON.stringify(require.resolve('../terminal/core.cjs'))});const t=c.newTask('/project','x');s.save(t);fs.writeFileSync(s.root+'/tasks/'+t.id+'-qa-broken.json','{');if(s.list('/project').length!==1)process.exit(2);`;
 assert.equal(spawnSync(process.execPath,['-e',source],{env:{...process.env,EXECUTABLE_STATE_DIR:root}}).status,0);
 }finally{fs.rmSync(root,{recursive:true,force:true});}
});
test('red evidence binds original inputs, command, and snapshot',()=>{
 const {redEvidenceMatches}=require('../terminal/agent.cjs');
 const e={testModes:{'test.cjs':0},testHashes:{'test.cjs':'before'},inputSnapshot:'snapshot',argv:['node','test.cjs']};
 assert.equal(redEvidenceMatches(e,{'test.cjs':'before'},'snapshot',['node','test.cjs'],{'test.cjs':0}),true);
 assert.equal(redEvidenceMatches({...e,testModes:undefined},{'test.cjs':'before'},'snapshot',['node','test.cjs'],{'test.cjs':0}),false);
 assert.equal(redEvidenceMatches(e,{'test.cjs':'before'},'snapshot',['node','test.cjs'],{'test.cjs':0o111}),false);
 assert.equal(redEvidenceMatches(e,{'test.cjs':'after'},'snapshot',['node','test.cjs'],{'test.cjs':0}),false);
 assert.equal(redEvidenceMatches(e,{'test.cjs':'before'},'different',['node','test.cjs'],{'test.cjs':0}),false);
 assert.equal(redEvidenceMatches(e,{'test.cjs':'before'},'snapshot',['node','other.cjs'],{'test.cjs':0}),false);
 assert.equal(redEvidenceMatches({snapshot:'snapshot'},{'test.cjs':'before'},'snapshot',['node','test.cjs'],{'test.cjs':0}),false);
});
test('execute-only changes affect snapshot identity and scope without changing byte hashes',()=>{
 const fs=require('node:fs'),os=require('node:os'),path=require('node:path'),{spawnSync}=require('node:child_process');const root=fs.mkdtempSync(path.join(os.tmpdir(),'snapshot-mode-'));
 try{
  for(const args of [['init','-q'],['config','user.name','Fixture'],['config','user.email','fixture@example.invalid']])assert.equal(spawnSync('git',args,{cwd:root}).status,0);
  fs.writeFileSync(path.join(root,'script.sh'),'#!/bin/sh\nexit 0\n');fs.chmodSync(path.join(root,'script.sh'),0o755);
  assert.equal(spawnSync('git',['add','.'],{cwd:root}).status,0);assert.equal(spawnSync('git',['commit','-qm','fixture'],{cwd:root}).status,0);
  const before=store.snapshot(root);fs.chmodSync(path.join(root,'script.sh'),0o644);const after=store.snapshot(root);
  assert.equal(before.files['script.sh'],after.files['script.sh']);
  assert.equal(unchangedTests({project:root,red:{testHashes:before.files,testModes:before.modes}},after),false);
  assert.notEqual(before.digest,after.digest);assert.deepEqual(store.changed(before,after),['script.sh']);assert.deepEqual(store.changed(before,JSON.parse(JSON.stringify(before))),[]);
  assert.throws(()=>store.changed({files:before.files},after),/metadata/);
 }finally{fs.rmSync(root,{recursive:true,force:true});}
});
