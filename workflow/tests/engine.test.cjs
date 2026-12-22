'use strict';
const test=require('node:test'),assert=require('node:assert/strict');
const {spawnSync}=require('node:child_process'),path=require('node:path');
// The parity aggregate runs fourteen sequential fixtures, each already bounded at180s.
// Its outer deadline composes those child budgets plus45s overhead; it is not a performance SLA.
// Keep every behavior assertion and the45s bounds for all other scenarios unchanged.
test('structured workflow scenarios',()=>{for(const scenario of ['claude-defer-clean','claude-defer-effects','claude-defer-unknown','retained-status','api','validation','ownership','cancel','classify','rpc','claude-process','prompt-cancel','qa-cancel','qa-tree','init-tree','init-port','checks-tree','cli-cleanup','acceptance','prompts','flows']){const r=spawnSync(process.execPath,[path.join(__dirname,'engine-flow.cjs'),scenario],{encoding:'utf8',timeout:scenario==='flows'?14*180000+45000:45000});assert.equal(r.error,undefined,scenario+' '+r.error);assert.equal(r.status,0,scenario+'\n'+r.stdout+r.stderr);assert.ok(r.stdout.includes('ENGINE_SCENARIO_PASS '+scenario),scenario+' did not complete');}});
test('native question port preserves complete typed choice metadata',async()=>{const guidance=require('../terminal/guidance.cjs');const task={id:'test-task',stage:'discover'};let prompt;await guidance.native(task,'codex',[{id:'D1',question:'Choose scope',options:[{label:'Small',description:'One feature'}]}],async(text,metadata)=>{prompt=metadata;return '1';},()=>{});assert.equal(prompt?.kind,'decision');assert.equal(prompt.taskId,'test-task');assert.equal(prompt.options[0].description,'One feature');});

test('same-tool approvals have distinct prompt identities and retain permission evidence',async()=>{const providers=require('../terminal/providers.cjs'),prompts=[];const options=providers.claudeOptions({project:'/tmp',tier:'hard',task:{id:'test-task'},ask:async(text,prompt)=>{prompts.push(prompt);return '';}});for(let i=0;i<2;i++)assert.equal((await options.canUseTool('Write',{file_path:'scope.cjs',content:'text'})).behavior,'deny');assert.notEqual(prompts[0].id,prompts[1].id);assert.equal(prompts[0].details.input.file_path,'scope.cjs');assert.equal(prompts[0].kind,'approval');});

for(const kind of ['ask','discover'])for(const legacy of [true,false])test('legacy resume and same-ID '+kind+' build conversion (legacy='+legacy+') preserve storage revisions',()=>{
 const script=`const fs=require('node:fs'),os=require('node:os'),path=require('node:path'),assert=require('node:assert/strict');
 const tmp=fs.realpathSync(fs.mkdtempSync(path.join(os.tmpdir(),'engine-revisions-')));process.env.EXECUTABLE_STATE_DIR=path.join(tmp,'state');
 const store=require('./terminal/store.cjs'),core=require('./terminal/core.cjs'),providers=require('./terminal/providers.cjs'),{createWorkflow}=require('./terminal/engine.cjs');
 providers.classify=async()=> 'hard';providers.routed=async()=>{throw new Error('Provider must not run');};
 (async()=>{try{const kind=process.argv[1],legacy=process.argv[2]==='true';{console.log('COMPAT_CASE '+kind+' legacy='+legacy);const project=path.join(tmp,kind+legacy);fs.mkdirSync(project);const t=core.newTask(project,'Original intent',kind);t.history=[{role:'user',content:'retain history'}];if(kind==='discover')t.discovery={selection:{kind:'role',name:'analyst'},artifacts:{},dependencies:{}};store.save(t);store.save(t);store.save(t);const initial=legacy?0:t.revision;const p=path.join(store.root,'tasks',t.id+'.json');if(legacy){delete t.revision;fs.writeFileSync(p,JSON.stringify(t));}const bytes=fs.readFileSync(p);const w=createWorkflow({project,resume:t.id,ports:{question:async()=> 'no'}});try{assert.equal(w.snapshot().task.revision,initial);assert.deepEqual(fs.readFileSync(p),bytes);await w.dispatch({type:'build',text:'Build bounded feature'});const saved=store.load(t.id);assert.equal(saved.kind,'build');assert.ok(saved.revision>initial);assert.deepEqual(saved.history,t.history);assert.equal((saved.conversationSource||saved.discoverySource).revision,initial);const before=saved.revision;await w.close();const resumed=createWorkflow({project,resume:t.id,ports:{question:async()=> 'no'}});try{await resumed.dispatch({type:'status'});assert.equal(resumed.snapshot().task.revision,before);}finally{await resumed.close();}}finally{await w.close();}}console.log('REVISION_COMPATIBILITY_PASS');}finally{fs.rmSync(tmp,{recursive:true,force:true});}})().catch(e=>{console.error(e);process.exitCode=1;});`;
 const r=spawnSync(process.execPath,['-e',script,kind,String(legacy)],{cwd:path.resolve(__dirname,'..'),encoding:'utf8',timeout:45000});assert.equal(r.error,undefined,r.stdout+r.stderr);assert.equal(r.status,0,r.stdout+r.stderr);assert.match(r.stdout,/REVISION_COMPATIBILITY_PASS/);
});

test('workflow close retries a busy lock release without deleting a successor',()=>{
 const script=`const fs=require('node:fs'),os=require('node:os'),path=require('node:path'),assert=require('node:assert/strict');
 const tmp=fs.realpathSync(fs.mkdtempSync(path.join(os.tmpdir(),'release-retry-')));process.env.EXECUTABLE_STATE_DIR=path.join(tmp,'state');
 const store=require('./terminal/store.cjs'),{createWorkflow}=require('./terminal/engine.cjs');
 (async()=>{try{const w=createWorkflow({project:tmp});const lock=path.join(store.root,'locks',store.hash(tmp)+'.json');const owner=fs.readFileSync(lock);fs.mkdirSync(lock+'.guard');await assert.rejects(w.close(),e=>e.code==='STORE_BUSY');assert.deepEqual(fs.readFileSync(lock),owner);fs.rmdirSync(lock+'.guard');await w.close();assert.equal(fs.existsSync(lock),false,'Successful close retry must release original project lock');const successor=createWorkflow({project:tmp});try{const next=fs.readFileSync(lock);await w.close();assert.deepEqual(fs.readFileSync(lock),next);}finally{await successor.close();}console.log('RELEASE_RETRY_PASS');}finally{fs.rmSync(tmp,{recursive:true,force:true});}})().catch(e=>{console.error(e);process.exitCode=1;});`;
 const r=spawnSync(process.execPath,['-e',script],{cwd:path.resolve(__dirname,'..'),encoding:'utf8',timeout:90000});assert.equal(r.error,undefined,r.stdout+r.stderr);assert.equal(r.status,0,r.stdout+r.stderr);assert.match(r.stdout,/RELEASE_RETRY_PASS/);
});

for(const cleanupFails of [false,true])test('project switch retains release handles after rollback failure (cleanupFails='+cleanupFails+')',()=>{
 const script=`const fs=require('node:fs'),os=require('node:os'),path=require('node:path'),assert=require('node:assert/strict');
 const tmp=fs.realpathSync(fs.mkdtempSync(path.join(os.tmpdir(),'project-release-retry-')));process.env.EXECUTABLE_STATE_DIR=path.join(tmp,'state');
 const store=require('./terminal/store.cjs'),{createWorkflow}=require('./terminal/engine.cjs');
 (async()=>{const original=store.lock;try{const first=path.join(tmp,'first'),next=path.join(tmp,'next');fs.mkdirSync(first);fs.mkdirSync(next);const lock=p=>path.join(store.root,'locks',store.hash(p)+'.json');const w=createWorkflow({project:first});fs.mkdirSync(lock(first)+'.guard');const cleanupFails=process.argv[1]==='true';store.lock=p=>{const release=original(p);if(p===next&&cleanupFails)fs.mkdirSync(lock(p)+'.guard');return release;};await assert.rejects(w.dispatch({type:'project',path:next}),e=>e.code==='STORE_BUSY');assert.equal(w.snapshot().project,first);assert.equal(fs.existsSync(lock(first)),true);assert.equal(fs.existsSync(lock(next)),cleanupFails,'Failed switch must release new ownership or retain its retry handle');store.lock=original;if(cleanupFails){fs.rmdirSync(lock(next)+'.guard');await assert.rejects(w.close(),e=>e.code==='STORE_BUSY');assert.equal(fs.existsSync(lock(next)),false,'Close must release pending ownership even while the original remains busy');assert.ok(fs.existsSync(lock(first)));}fs.rmdirSync(lock(first)+'.guard');await w.close();assert.equal(fs.existsSync(lock(first)),false);assert.equal(fs.existsSync(lock(next)),false,'Close must retry failed rollback cleanup');const a=original(first),b=original(next);try{await w.close();assert.ok(fs.existsSync(lock(first)));assert.ok(fs.existsSync(lock(next)));}finally{a();b();}console.log('PROJECT_RELEASE_RETRY_PASS');}finally{store.lock=original;fs.rmSync(tmp,{recursive:true,force:true});}})().catch(e=>{console.error(e);process.exitCode=1;});`;
 const r=spawnSync(process.execPath,['-e',script,String(cleanupFails)],{cwd:path.resolve(__dirname,'..'),encoding:'utf8',timeout:90000});assert.equal(r.error,undefined,r.stdout+r.stderr);assert.equal(r.status,0,r.stdout+r.stderr);assert.match(r.stdout,/PROJECT_RELEASE_RETRY_PASS/);
});

test('project switch fails closed if old ownership was removed before release error',()=>{
 const script=`const fs=require('node:fs'),os=require('node:os'),path=require('node:path'),assert=require('node:assert/strict');const tmp=fs.realpathSync(fs.mkdtempSync(path.join(os.tmpdir(),'switch-lost-owner-')));process.env.EXECUTABLE_STATE_DIR=path.join(tmp,'state');const store=require('./terminal/store.cjs'),{createWorkflow}=require('./terminal/engine.cjs');(async()=>{let w;try{const a=path.join(tmp,'a'),b=path.join(tmp,'b');fs.mkdirSync(a);fs.mkdirSync(b);w=createWorkflow({project:a});const p=path.join(store.root,'locks',store.hash(a)+'.json'),unlink=fs.unlinkSync,sync=fs.fsyncSync;let removed=false;fs.unlinkSync=(name,...args)=>{const r=unlink(name,...args);if(name===p)removed=true;return r;};fs.fsyncSync=fd=>{if(removed&&fs.fstatSync(fd).isDirectory())throw new Error('old deletion sync failed');return sync(fd);};try{await assert.rejects(w.dispatch({type:'project',path:b}),/sync/);}finally{fs.unlinkSync=unlink;fs.fsyncSync=sync;}await assert.rejects(w.dispatch({type:'status'}),/closed|ownership/i);await w.close();assert.equal(fs.existsSync(p),false);const release=store.lock(a);release();console.log('LOST_OWNERSHIP_PASS');}finally{await w?.close();fs.rmSync(tmp,{recursive:true,force:true});}})().catch(e=>{console.error(e);process.exitCode=1;});`;
 const r=spawnSync(process.execPath,['-e',script],{cwd:path.resolve(__dirname,'..'),encoding:'utf8',timeout:90000});assert.equal(r.error,undefined,r.stdout+r.stderr);assert.equal(r.status,0,r.stdout+r.stderr);assert.match(r.stdout,/LOST_OWNERSHIP_PASS/);
});

test('workflow close retains cleanup from failed destination lock acquisition',()=>{
 const script=`const fs=require('node:fs'),os=require('node:os'),path=require('node:path'),assert=require('node:assert/strict');
 const tmp=fs.realpathSync(fs.mkdtempSync(path.join(os.tmpdir(),'destination-acquisition-cleanup-')));process.env.EXECUTABLE_STATE_DIR=path.join(tmp,'state');
 const store=require('./terminal/store.cjs'),{createWorkflow}=require('./terminal/engine.cjs');
 (async()=>{let w;try{const first=path.join(tmp,'first'),destination=path.join(tmp,'destination');fs.mkdirSync(first);fs.mkdirSync(destination);w=createWorkflow({project:first});const lock=p=>path.join(store.root,'locks',store.hash(p)+'.json'),target=lock(destination),rename=fs.renameSync,sync=fs.fsyncSync;let acquired=false,failure,syncFailures=0;
 fs.renameSync=(from,to)=>{const result=rename(from,to);if(to===target){const owner=JSON.parse(fs.readFileSync(target,'utf8'));assert.equal(owner.pid,process.pid);assert.equal(typeof owner.token,'string');acquired=true;}return result;};
 fs.fsyncSync=fd=>{if(acquired&&fs.fstatSync(fd).isDirectory()){syncFailures++;throw new Error('destination acquisition and rollback sync fault');}return sync(fd);};
 try{await assert.rejects(w.dispatch({type:'project',path:destination}),e=>{failure=e;return e.code==='COMMIT_UNCERTAIN';});}finally{fs.renameSync=rename;fs.fsyncSync=sync;}
 assert.ok(acquired,'Fault must follow actual destination ownership replacement');assert.ok(syncFailures>=2,'Acquisition and rollback cleanup must both fail');assert.equal(typeof failure.release,'function');assert.ok(failure.cleanupErrors?.length);assert.ok(fs.existsSync(target+'.guard'));assert.equal(w.snapshot().project,first);await assert.rejects(w.dispatch({type:'status'}),/closed/);
 await w.close();assert.equal(fs.existsSync(target+'.guard'),false,'Close must finish destination acquisition cleanup');assert.equal(fs.existsSync(target),false);assert.equal(fs.existsSync(lock(first)),false);const release=store.lock(destination);release();console.log('DESTINATION_ACQUISITION_CLEANUP_PASS');
 }finally{await w?.close();fs.rmSync(tmp,{recursive:true,force:true});}})().catch(e=>{console.error(e);process.exitCode=1;});`;
 const r=spawnSync(process.execPath,['-e',script],{cwd:path.resolve(__dirname,'..'),encoding:'utf8',timeout:90000});assert.equal(r.error,undefined,r.stdout+r.stderr);assert.equal(r.status,0,r.stdout+r.stderr);assert.match(r.stdout,/DESTINATION_ACQUISITION_CLEANUP_PASS/);
});

for(const syncPhase of ['file','directory'])test('workflow close retries failed guard initialization cleanup ('+syncPhase+')',()=>{
 const script=`const fs=require('node:fs'),os=require('node:os'),path=require('node:path'),assert=require('node:assert/strict');const tmp=fs.realpathSync(fs.mkdtempSync(path.join(os.tmpdir(),'release-init-retry-')));process.env.EXECUTABLE_STATE_DIR=path.join(tmp,'state');const store=require('./terminal/store.cjs'),{createWorkflow}=require('./terminal/engine.cjs');
 (async()=>{let w;const open=fs.openSync,sync=fs.fsyncSync,unlink=fs.unlinkSync;try{w=createWorkflow({project:tmp});const p=path.join(store.root,'locks',store.hash(tmp)+'.json'),guard=p+'.guard',owner=fs.readFileSync(p);let guardFd,error;fs.openSync=(name,...args)=>{const fd=open(name,...args);if(name===guard)guardFd=fd;return fd;};fs.fsyncSync=fd=>{if((process.argv[1]==='file'&&fd===guardFd)||(process.argv[1]==='directory'&&fs.existsSync(guard)&&fs.fstatSync(fd).isDirectory()))throw new Error('initial guard sync fault');return sync(fd);};fs.unlinkSync=(name,...args)=>{if(name===guard)throw new Error('initial guard rollback unlink fault');return unlink(name,...args);};
 try{await assert.rejects(w.close(),e=>{error=e;return /initial guard sync fault/.test(e.message);});}finally{fs.openSync=open;fs.fsyncSync=sync;}assert.equal(typeof error.recoverCleanup,'function');assert.equal(typeof error.release,'function');assert.ok(error.cleanupErrors.some(e=>/rollback unlink/.test(e.message)));assert.ok(fs.existsSync(guard));assert.deepEqual(fs.readFileSync(p),owner);await assert.rejects(w.close(),e=>e.release===error.release&&/rollback unlink/.test(e.message));fs.unlinkSync=unlink;
 await w.close();assert.equal(fs.existsSync(guard),false,'Repeated close must finish retained guard initialization cleanup');assert.equal(fs.existsSync(p),false);const release=store.lock(tmp);release();console.log('RELEASE_INITIALIZATION_RETRY_PASS');
 }finally{fs.openSync=open;fs.fsyncSync=sync;fs.unlinkSync=unlink;await w?.close();fs.rmSync(tmp,{recursive:true,force:true});}})().catch(e=>{console.error(e);process.exitCode=1;});`;
 const r=spawnSync(process.execPath,['-e',script,syncPhase],{cwd:path.resolve(__dirname,'..'),encoding:'utf8',timeout:90000});assert.equal(r.error,undefined,r.stdout+r.stderr);assert.equal(r.status,0,r.stdout+r.stderr);assert.match(r.stdout,/RELEASE_INITIALIZATION_RETRY_PASS/);
});

for(const guardRemoved of [false,true])test('workflow close initialization cleanup protects successor guards (guardRemoved='+guardRemoved+')',()=>{
 const script=`const fs=require('node:fs'),os=require('node:os'),path=require('node:path'),assert=require('node:assert/strict');const tmp=fs.realpathSync(fs.mkdtempSync(path.join(os.tmpdir(),'release-init-successor-')));process.env.EXECUTABLE_STATE_DIR=path.join(tmp,'state');const store=require('./terminal/store.cjs'),{createWorkflow}=require('./terminal/engine.cjs');
 (async()=>{let w;const sync=fs.fsyncSync,unlink=fs.unlinkSync;try{w=createWorkflow({project:tmp});const p=path.join(store.root,'locks',store.hash(tmp)+'.json'),guard=p+'.guard',retained=guard+'.retained',guardRemoved=process.argv[1]==='true';let error;fs.fsyncSync=fd=>{if(fs.fstatSync(fd).isDirectory())throw new Error('guard initialization parent sync fault');return sync(fd);};fs.unlinkSync=(name,...args)=>{if(name===guard&&!guardRemoved)throw new Error('guard initialization unlink fault');return unlink(name,...args);};try{await assert.rejects(w.close(),e=>{error=e;return /parent sync fault/.test(e.message);});}finally{fs.fsyncSync=sync;fs.unlinkSync=unlink;}assert.equal(typeof error.recoverCleanup,'function');assert.equal(fs.existsSync(guard),!guardRemoved);if(!guardRemoved)fs.renameSync(guard,retained);const successor=JSON.stringify({pid:process.pid,token:'successor',resource:p});fs.writeFileSync(guard,successor,{flag:'wx',mode:0o600});
 let retrySyncs=0;fs.fsyncSync=fd=>{if(fs.fstatSync(fd).isDirectory())retrySyncs++;return sync(fd);};try{await assert.rejects(w.close(),guardRemoved?e=>e.code==='STORE_BUSY':e=>/Guard ownership changed|Guard token changed/.test(e.message));}finally{fs.fsyncSync=sync;}if(guardRemoved)assert.ok(retrySyncs>0,'Retry must finish pending parent sync before encountering successor');assert.equal(fs.readFileSync(guard,'utf8'),successor);assert.ok(fs.existsSync(p));fs.unlinkSync(guard);if(!guardRemoved)fs.renameSync(retained,guard);await w.close();assert.equal(fs.existsSync(guard),false);assert.equal(fs.existsSync(p),false);const release=store.lock(tmp);release();console.log('RELEASE_INITIALIZATION_SUCCESSOR_PASS');
 }finally{fs.fsyncSync=sync;fs.unlinkSync=unlink;await w?.close();fs.rmSync(tmp,{recursive:true,force:true});}})().catch(e=>{console.error(e);process.exitCode=1;});`;
 const r=spawnSync(process.execPath,['-e',script,String(guardRemoved)],{cwd:path.resolve(__dirname,'..'),encoding:'utf8',timeout:90000});assert.equal(r.error,undefined,r.stdout+r.stderr);assert.equal(r.status,0,r.stdout+r.stderr);assert.match(r.stdout,/RELEASE_INITIALIZATION_SUCCESSOR_PASS/);
});

for(const scenario of ['constructor-release-ok','constructor-release-fails','constructor-successor-held','constructor-successor-removed','switch','finally','discovery','deferral','cancel'])test('cleanup composition '+scenario,()=>{
 const script=`const fs=require('node:fs'),os=require('node:os'),path=require('node:path'),assert=require('node:assert/strict');
 const tmp=fs.realpathSync(fs.mkdtempSync(path.join(os.tmpdir(),'composition-')));process.env.EXECUTABLE_STATE_DIR=path.join(tmp,'state');
 const store=require('./terminal/store.cjs'),core=require('./terminal/core.cjs'),providers=require('./terminal/providers.cjs'),discovery=require('./terminal/discovery.cjs'),{createWorkflow}=require('./terminal/engine.cjs');
 const scenario=process.argv[1],save=store.save,lock=store.lock,sync=fs.fsyncSync,unlink=fs.unlinkSync,rename=fs.renameSync;
 let w,fault=true,taskAttempts=0,projectAttempts=0;const primary=Object.assign(new Error('primary operation'),{code:scenario==='deferral'?'QUESTION_DEFERRED':'PRIMARY'}),secondary=Object.assign(new Error('secondary committed'),{code:'COMMIT_UNCERTAIN',committed:true,cause:new Error('sync cause'),recoverCleanup:()=>{taskAttempts++;if(fault)throw new Error('task cleanup fault');}});
 const errors=(e,seen=new Set())=>{if(seen.has(e))return [];seen.add(e);return [e,...(e.cleanupErrors||[]).flatMap(x=>errors(x,seen))];};
 (async()=>{try{
 const t=core.newTask(tmp,'preserve intent');save(t);
 if(scenario.startsWith('constructor')){
  t.running=true;save(t);const p=path.join(store.root,'tasks',t.id+'.json'),guard=p+'.guard';let replaced=false,caught,uncertainTask,originalError;store.save=task=>{uncertainTask=task;try{return save(task);}catch(e){originalError=e;throw e;}};
  fs.renameSync=(a,b)=>{const r=rename(a,b);if(b===p)replaced=true;return r;};
  fs.fsyncSync=fd=>{if(replaced&&fault&&fs.fstatSync(fd).isDirectory()&&fs.fstatSync(fd).ino===fs.statSync(path.dirname(p)).ino)throw new Error('recovery sync fault');return sync(fd);};
  fs.unlinkSync=(p,...args)=>{if(p===guard&&fault&&!scenario.endsWith('removed'))throw new Error('task unlink fault');return unlink(p,...args);};
  store.lock=p=>{const release=lock(p);return ()=>{projectAttempts++;if(scenario.endsWith('fails')&&fault)throw new Error('project release fault');return release();};};
  try{createWorkflow({project:tmp,resume:t.id});assert.fail('constructor should fail');}catch(e){caught=e;}
  assert.equal(caught,originalError,'constructor must retain original exception identity');assert.equal(caught.code,'COMMIT_UNCERTAIN');assert.equal(caught.committed,true);assert.match(caught.cause.message,/recovery sync/);if(!scenario.endsWith('removed'))assert.ok(errors(caught).some(e=>/task unlink/.test(e.message)));if(scenario.endsWith('fails'))assert.ok(errors(caught).some(e=>/project release/.test(e.message)));
  assert.equal(typeof caught.recoverCleanup,'function');assert.throws(()=>caught.recoverCleanup());if(scenario.endsWith('fails'))assert.ok(projectAttempts>=2);fault=false;
  if(scenario.includes('successor')){
   const held=fs.existsSync(guard);if(held)fs.renameSync(guard,guard+'.retained');
   const next=JSON.stringify({pid:process.pid,token:'successor',resource:p});fs.writeFileSync(guard,next,{flag:'wx'});
   if(held)assert.throws(()=>caught.recoverCleanup(),/ownership changed|token changed/);else caught.recoverCleanup();
   assert.equal(fs.readFileSync(guard,'utf8'),next);fs.unlinkSync(guard);if(held)fs.renameSync(guard+'.retained',guard);
  }
  caught.recoverCleanup();caught.recoverCleanup();
  assert.equal(fs.existsSync(guard),false);assert.equal(fs.existsSync(path.join(store.root,'locks',store.hash(tmp)+'.json')),false);const loaded=store.load(t.id);save(loaded);assert.throws(()=>save(uncertainTask),e=>e.code==='COMMIT_UNCERTAIN');assert.throws(()=>save(t),e=>['COMMIT_UNCERTAIN','STALE_TASK_REVISION'].includes(e.code));
 }else if(scenario==='switch'){
  const next=path.join(tmp,'next');fs.mkdirSync(next);let nextAttempts=0;store.lock=p=>{const release=lock(p);return ()=>{if(p===tmp){projectAttempts++;if(fault)throw primary;}else{nextAttempts++;if(fault)throw secondary;}return release();};};
  w=createWorkflow({project:tmp});await assert.rejects(w.dispatch({type:'project',path:next}),e=>e===primary&&errors(e).includes(secondary));assert.equal(w.snapshot().closed,true);
  await assert.rejects(w.close(),e=>errors(e).includes(primary)&&errors(e).includes(secondary));assert.ok(projectAttempts>=2&&nextAttempts>=2);fault=false;await w.close();await w.close();assert.equal(fs.existsSync(path.join(store.root,'locks',store.hash(next)+'.json')),false);
 }else{
  if(scenario==='discovery'){t.kind='discover';t.stage='discover';t.discovery={selection:{},artifacts:{},dependencies:{}};save(t);discovery.begin=task=>{task.discovery.pending={before:{digest:'unchanged'}};return '';};discovery.snapshot=()=>({digest:'unchanged'});}
  w=createWorkflow({project:tmp,resume:t.id});providers.classify=async()=> 'hard';
  let triggered=false,entered;const started=new Promise(r=>entered=r);
  providers.routed=async({abort})=>{triggered=true;if(scenario==='cancel'){entered();await new Promise(r=>abort.signal.addEventListener('abort',r,{once:true}));}throw primary;};
  store.save=task=>{if(triggered)throw secondary;return save(task);};
  const operation=w.dispatch({type:'submit',text:'hello'});if(scenario==='cancel'){await started;await w.cancel();}
  await assert.rejects(operation,e=>e===primary&&errors(e).includes(secondary));assert.equal(secondary.committed,true);assert.match(secondary.cause.message,/sync cause/);
  await assert.rejects(w.close(),/task cleanup fault/);assert.ok(taskAttempts>0);fault=false;store.save=save;await w.close();await w.close();const loaded=store.load(t.id);save(loaded);
 }
 console.log('COMPOSITION_PASS '+scenario);
 }finally{fault=false;store.save=save;store.lock=lock;fs.fsyncSync=sync;fs.unlinkSync=unlink;fs.renameSync=rename;await w?.close();fs.rmSync(tmp,{recursive:true,force:true});}})().catch(e=>{console.error(e);process.exitCode=1;});`;
 const r=spawnSync(process.execPath,['-e',script,scenario],{cwd:path.resolve(__dirname,'..'),encoding:'utf8',timeout:45000});assert.equal(r.error,undefined,r.stdout+r.stderr);assert.equal(r.status,0,r.stdout+r.stderr);assert.ok(r.stdout.includes('COMPOSITION_PASS '+scenario));
});

for(const scenario of ['checks-command','qa-command','output-flush','discovery-snapshot','discovery-finish','nested-distinct','close-active','close-active-no-callback','direct-recovery'])test('review cleanup boundary '+scenario,()=>{
 const script=`const fs=require('node:fs'),os=require('node:os'),path=require('node:path'),assert=require('node:assert/strict');
 const tmp=fs.realpathSync(fs.mkdtempSync(path.join(os.tmpdir(),'review-cleanup-')));process.env.EXECUTABLE_STATE_DIR=path.join(tmp,'state');
 const store=require('./terminal/store.cjs'),core=require('./terminal/core.cjs'),providers=require('./terminal/providers.cjs'),discovery=require('./terminal/discovery.cjs'),{createWorkflow}=require('./terminal/engine.cjs');
 const scenario=process.argv[1],save=store.save;let w,fault=true,triggered=false,saves=0,cleanup1=0,cleanup2=0,entered,successor;
 const primary=Object.assign(new Error('original operation'),{code:scenario.includes('discovery')||scenario==='nested-distinct'?'QUESTION_DEFERRED':'PRIMARY'}),portError=new Error('output flush failed'),auditError=new Error('discovery audit failed');
 const first=Object.assign(new Error('first uncertainty'),{code:'COMMIT_UNCERTAIN',committed:true,cause:new Error('first sync cause'),recoverCleanup:()=>{cleanup1++;if(fault)throw new Error('first resource busy');}});
 const second=Object.assign(new Error('second uncertainty'),{code:'COMMIT_UNCERTAIN',committed:true,cause:new Error('second sync cause'),recoverCleanup:()=>{cleanup2++;if(fault)throw new Error('second resource busy');}});
 if(scenario==='close-active-no-callback')delete first.recoverCleanup;
 const errors=(e,seen=new Set())=>{if(!e||seen.has(e))return [];seen.add(e);return [e,...(e.cleanupErrors||[]).flatMap(x=>errors(x,seen))];};
 (async()=>{try{
 const t=core.newTask(tmp,'preserve intent',scenario.endsWith('command')?'build':'ask');
 if(scenario.endsWith('command')){t.stage=scenario==='qa-command'?'qa':'checks';t.baseline={head:'baseline',files:{},modes:{},digest:'stable'};t.groom={files:[],checkCommand:['unused-check'],testCommand:['unused-test']};t.green={snapshot:'stable'};store.snapshot=()=>t.baseline;}
 if(scenario.includes('discovery')||scenario==='nested-distinct'){
  t.kind='discover';t.stage='discover';t.discovery={selection:{},artifacts:{},dependencies:{}};
  discovery.begin=task=>{task.discovery.pending={before:{digest:'stable'}};return '';};
  discovery.snapshot=()=>{if(triggered&&scenario!=='discovery-finish')throw auditError;return {digest:'stable'};};
  discovery.finish=()=>{throw auditError;};
 }
 save(t);providers.classify=async()=> 'hard';const started=new Promise(r=>entered=r);
 const perform=async({output,abort}={})=>{if(output&&scenario==='output-flush')output('buffered partial line');triggered=true;
  if(scenario.startsWith('close-active')){entered();await new Promise(r=>abort.signal.addEventListener('abort',r,{once:true}));}throw primary;};
 providers.routed=perform;
 w=createWorkflow({project:tmp,resume:t.id,ports:{command:async()=>perform(),qaCommand:async()=>perform(),output:()=>{throw portError;}}});
 if(scenario==='direct-recovery'){const resource=path.join(tmp,'resource');fs.mkdirSync(resource);first.recoverCleanup=store.lock(resource);}
 store.save=task=>{if(!triggered)return save(task);saves++;
  if(scenario==='output-flush'){assert.equal(task.running,false);return save(task);}
  if(scenario.includes('discovery')){if(saves===1)return save(task);assert.equal(task.needsReconcile,true);throw first;}
  if(scenario==='nested-distinct'){if(saves===1)throw first;assert.equal(task.needsReconcile,true);throw second;}
  throw first;
 };
 const operation=w.dispatch(scenario.endsWith('command')?{type:'advance'}:{type:'submit',text:'hello'}).catch(e=>e);
 let closeError;if(scenario.startsWith('close-active')){await started;try{await w.close();assert.fail('close must expose uncertainty');}catch(e){closeError=e;assert.ok(errors(e).includes(first));}}
 const caught=await operation;assert.equal(caught,primary,'primary identity');const all=errors(caught);
 if(scenario==='output-flush'){assert.ok(all.includes(portError));assert.equal(saves,1);assert.equal(store.load(t.id).running,false);}
 else {assert.ok(all.includes(first));assert.equal(first.code,'COMMIT_UNCERTAIN');assert.equal(first.committed,true);assert.equal(first.cause.message,'first sync cause');}
 if(scenario.includes('discovery')||scenario==='nested-distinct'){assert.ok(all.includes(auditError));assert.ok(saves>=2);}
 if(scenario==='nested-distinct')assert.ok(all.includes(second));
 if(scenario==='direct-recovery'){
  caught.recoverCleanup();const resource=path.join(tmp,'resource'),p=path.join(store.root,'locks',store.hash(resource)+'.json');successor=store.lock(resource);const bytes=fs.readFileSync(p);
  await w.close();assert.deepEqual(fs.readFileSync(p),bytes);caught.recoverCleanup();await w.close();assert.deepEqual(fs.readFileSync(p),bytes);
 }else if(!['output-flush','close-active-no-callback'].includes(scenario)){
  await assert.rejects(w.close(),/resource busy/);assert.ok(cleanup1>0);if(scenario==='nested-distinct')assert.ok(cleanup2>0);
 }
 fault=false;store.save=save;await w.close();await w.close();
 console.log('REVIEW_BOUNDARY_PASS '+scenario);
 }finally{fault=false;store.save=save;await w?.close();successor?.();fs.rmSync(tmp,{recursive:true,force:true});}})().catch(e=>{console.error(e);process.exitCode=1;});`;
 const r=spawnSync(process.execPath,['-e',script,scenario],{cwd:path.resolve(__dirname,'..'),encoding:'utf8',timeout:45000});assert.equal(r.error,undefined,r.stdout+r.stderr);assert.equal(r.status,0,r.stdout+r.stderr);assert.ok(r.stdout.includes('REVIEW_BOUNDARY_PASS '+scenario));
});
