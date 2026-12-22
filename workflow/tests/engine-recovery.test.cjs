'use strict';
const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),os=require('node:os'),path=require('node:path'),crypto=require('node:crypto');
const tmp=fs.realpathSync(fs.mkdtempSync(path.join(os.tmpdir(),'recovery-tests-')));
process.env.EXECUTABLE_STATE_DIR=path.join(tmp,'state');
const store=require('../terminal/store.cjs'),core=require('../terminal/core.cjs'),providers=require('../terminal/providers.cjs'),discovery=require('../terminal/discovery.cjs'),guidance=require('../terminal/guidance.cjs'),engine=require('../terminal/engine.cjs');
test.after(()=>fs.rmSync(tmp,{recursive:true,force:true}));
function fixture(patch={}){const project=fs.mkdtempSync(path.join(tmp,'project-')),t=engine.createTask({project,taskId:crypto.randomUUID(),creationKey:'recovery',request:'Original intent'});Object.assign(t,patch);store.save(t);return t;}
function open(t,ports={}){return engine.createWorkflow({project:t.project,resume:t.id,ports:{question:async()=> 'no',...ports}});}
function args(w,extra={}){const t=w.snapshot().task;return {taskId:t.id,expectedRevision:t.revision,...extra};}
const q={id:'D1',question:'Which scope?',options:[{label:'Small',description:'One item'},{label:'Large',description:'Two items'}],multiSelect:false};
function planning(){return {stage:'discover',kind:'discover',guidance:{status:'decisions',summary:'Choose scope',questions:[structuredClone(q)],answers:{},at:'generation-1',audited:true,applied:false}};}
test('semantic red: CLI reconciliation does not reassert an accounted running attempt after reopen',async()=>{
 const t=fixture({pendingPhase:'implement',running:true,attempts:[{status:'running',sideEffects:true}],stage:'implement',kind:'build'}),w=open(t);
 try{await w.dispatch({type:'reconcile',note:'Inspected interruption; no completion claimed'});}finally{await w.close();}
 const r=open(t);try{assert.equal(r.snapshot().task.needsReconcile,false);assert.equal(r.snapshot().task.attempts[0].status,'running');assert.deepEqual(r.snapshot().task.reconciledAttemptIndexes,[0]);}finally{await r.close();}
});
test('semantic red: recovery retires unanswered native work instead of resurfacing stale question',async()=>{
 const t=fixture({...planning(),nativeGeneration:'old',nativeQuestions:[{generation:'old',provider:'codex',question:{...q,id:'native'}}]}),w=open(t);
 try{const s=w.snapshot();assert.equal(guidance.pending(s.task).id,'D1');assert.ok(s.task.nativeQuestions[0].retiredAt);assert.equal(store.load(t.id).nativeQuestions[0].retiredAt,s.task.nativeQuestions[0].retiredAt);}finally{await w.close();}
});
test('semantic red: engine prompts carry immutable typed authority',async()=>{
 const t=fixture({kind:'build',stage:'groom'});let seen;
 const w=open(t,{question:async p=>{seen=p;return 'no';}});try{await w.dispatch({type:'advance'});assert.equal(seen.authority.purpose,'trust_build');assert.ok(Object.isFrozen(seen.authority.binding));assert.deepEqual(seen.authority.capabilities,['project_hooks_commands','initialize_if_missing','create_story_branch_if_needed']);}finally{await w.close();}
});
test('command recovery marks unknown work and resolves idempotently with authoritative revisions',async()=>{
 const t=fixture(),w=open(t),commandId=crypto.randomUUID();try{
 const a=args(w,{commandId,reason:'Response lost'}),m=await w.markReconciliation(a);assert.equal(m.duplicate,false);assert.equal(m.task.needsReconcile,true);assert.equal(m.task.serviceRecovery.commands[0].markedRevision,m.task.revision);
 assert.equal((await w.markReconciliation(a)).duplicate,true);
 const r=args(w,{commandId,note:'Inspected; no action replayed'}),done=await w.reconcileCommand(r);assert.equal(done.task.needsReconcile,false);assert.equal(done.task.serviceRecovery.commands[0].resolvedRevision,done.task.revision);assert.equal(done.task.reconciliations.at(-1).commandId,commandId);
 assert.equal((await w.reconcileCommand(r)).duplicate,true);done.task.history.length=0;assert.ok(w.snapshot().task.history.length);
 }finally{await w.close();}
 const reopened=open(t);try{assert.equal(reopened.snapshot().task.needsReconcile,false);}finally{await reopened.close();}
});
test('planning answer binds complete source and saves exactly once without providers',async()=>{
 const t=fixture(planning()),w=open(t),routed=providers.routed;providers.routed=()=>assert.fail('provider');try{const s=w.snapshot(),a=args(w,{questionId:s.planningQuestion.question.id,questionDigest:s.planningQuestion.digest,answer:'1'});const r=await w.answerPlanning(a);assert.equal(r.duplicate,false);assert.deepEqual(r.task.guidance.answers.D1.labels,['Small']);assert.equal(r.task.revision,s.task.revision+1);await assert.rejects(w.answerPlanning({...a,expectedRevision:r.task.revision}),e=>e.code==='STALE_QUESTION');}finally{providers.routed=routed;await w.close();}
});


const bytes=t=>fs.readFileSync(path.join(store.root,'tasks',t.id+'.json'),'utf8');
async function withProviders(run,fn){const old={classify:providers.classify,routed:providers.routed};providers.classify=async()=> 'hard';providers.routed=run;try{return await fn();}finally{Object.assign(providers,old);}}
test('multiple command gates survive legacy reconciliation and no marker is required',async()=>{
 const t=fixture({kind:'build',stage:'qa',rework:2,cycleRework:2,reviews:[{verdict:'REQUEST_CHANGES'},{verdict:'REQUEST_CHANGES'}],red:{exit:1},green:{exit:0}}),w=open(t),a=crypto.randomUUID(),b=crypto.randomUUID();
 try{await w.markReconciliation(args(w,{commandId:a,reason:'unknown a'}));await w.markReconciliation(args(w,{commandId:b,reason:'unknown b'}));await w.dispatch({type:'reconcile',note:'Legacy inspection'});assert.equal(w.snapshot().task.needsReconcile,true);
 await w.reconcileCommand(args(w,{commandId:a,note:'Inspected a'}));assert.equal(w.snapshot().task.needsReconcile,true);
 await w.reconcileCommand(args(w,{commandId:b,note:'Inspected b'}));const s=w.snapshot().task;assert.equal(s.needsReconcile,false);for(const k of ['stage','rework','cycleRework','reviews','red','green'])assert.deepEqual(s[k],t[k]);assert.equal(s.acceptance,undefined);
 }finally{await w.close();}
});
test('duplicate precedes stale revision but conflicts never mutate',async()=>{
 const t=fixture(),w=open(t),a=args(w,{commandId:crypto.randomUUID(),reason:'exact reason'});try{
 await w.markReconciliation(a);const before=bytes(t);assert.equal((await w.markReconciliation(a)).duplicate,true);
 for(const request of [{...a,reason:'different'},{...a,commandId:crypto.randomUUID()}])await assert.rejects(w.markReconciliation(request),e=>['RECOVERY_CONFLICT','STALE_TASK_REVISION'].includes(e.code));assert.equal(bytes(t),before);
 await assert.rejects(w.reconcileCommand(args(w,{commandId:crypto.randomUUID(),note:'Unknown'})),e=>e.code==='RECOVERY_CONFLICT');
 const note=args(w,{commandId:a.commandId,note:'done'});await w.reconcileCommand(note);const complete=bytes(t);assert.equal((await w.markReconciliation(a)).duplicate,true);const result=await w.reconcileCommand(note);result.task.serviceRecovery.commands.length=0;assert.equal(w.snapshot().task.serviceRecovery.commands.length,1);
 await assert.rejects(w.reconcileCommand({...note,note:'different'}),e=>e.code==='RECOVERY_CONFLICT');assert.equal(bytes(t),complete);
 }finally{await w.close();}
});
for(const [field,value] of [['extra',true],['taskId','bad'],['expectedRevision',-1],['expectedRevision',1.1],['expectedRevision',Number.MAX_SAFE_INTEGER+1],['commandId','AAAAAAAA-AAAA-4AAA-8AAA-AAAAAAAAAAAA'],['reason',''],['reason','x'.repeat(100001)],['reason','bad\rtext'],['reason','bad\u0000text']])test('recovery validation rejects '+field+' '+String(value).slice(0,20),async()=>{
 const t=fixture(),w=open(t);try{const before=bytes(t);await assert.rejects(w.markReconciliation({...args(w,{commandId:crypto.randomUUID(),reason:'inspection'}),[field]:value}),e=>e.code==='INVALID_ARGUMENT');assert.equal(bytes(t),before);}finally{await w.close();}
});
test('identity mismatch and legacy recovery rejection leave CLI available',async()=>{
 const t=fixture(),w=open(t);try{await assert.rejects(w.markReconciliation(args(w,{taskId:crypto.randomUUID(),commandId:crypto.randomUUID(),reason:'reason'})),e=>e.code==='TASK_MISMATCH');}finally{await w.close();}
 const legacy=core.newTask(t.project,'legacy');store.save(legacy);const l=open(legacy);try{await assert.rejects(l.markReconciliation(args(l,{commandId:crypto.randomUUID(),reason:'reason'})),e=>e.code==='TASK_MISMATCH');await l.dispatch({type:'reconcile',note:'legacy inspection'});assert.equal(l.snapshot().task.identity,undefined);}finally{await l.close();}
});
for(const malformed of [null,{version:2,commands:[]},{version:1,commands:{}},{version:1,commands:[{commandId:'bad'}]},{version:1,commands:[],extra:1}])test('malformed persisted recovery fails closed '+JSON.stringify(malformed),()=>{
 const t=fixture({serviceRecovery:malformed}),before=bytes(t);assert.throws(()=>open(t),e=>e.code==='RECOVERY_CONFLICT');assert.equal(bytes(t),before);const release=store.lock(t.project);release();
});
test('recovery validates digests, status, revisions, unique commands and accounted indexes',()=>{
 const id=crypto.randomUUID(),entry={commandId:id,reason:'reason',reasonDigest:store.hash('reason'),status:'required',markedRevision:1};
 for(const patch of [{serviceRecovery:{version:1,commands:[{...entry,reasonDigest:'bad'}]}},{serviceRecovery:{version:1,commands:[{...entry,status:'other'}]}},{serviceRecovery:{version:1,commands:[{...entry,markedRevision:999}]}},{serviceRecovery:{version:1,commands:[entry,entry]}},{reconciledAttemptIndexes:[0]}]){
 const t=fixture(patch),before=bytes(t);assert.throws(()=>open(t),e=>e.code==='RECOVERY_CONFLICT');assert.equal(bytes(t),before);
 }
});
test('serialized service calls reject competing dispatch, recovery and planning before mutation',async()=>{
 const t=fixture(planning()),w=open(t);try{const question=w.snapshot().planningQuestion,a=args(w,{commandId:crypto.randomUUID(),reason:'pending'}),pending=w.markReconciliation(a);assert.equal(w.snapshot().busy,true);
 const competing=[w.dispatch({type:'status'}),w.markReconciliation(a),w.answerPlanning(args(w,{questionId:q.id,questionDigest:question.digest,answer:'1'}))];await Promise.all(competing.map(p=>assert.rejects(p,e=>e.code==='BUSY')));await pending;assert.equal(w.snapshot().task.serviceRecovery.commands.length,1);
 }finally{await w.close();}await assert.rejects(w.markReconciliation(args(w,{commandId:crypto.randomUUID(),reason:'closed'})),e=>e.code==='CLOSED');
});
test('in-flight dispatch excludes service methods and preserves late prompt cancellation',async()=>{
 const t=fixture(),w=open(t,{question:()=>new Promise(()=>{})});let start;const started=new Promise(r=>start=r);
 await withProviders(async o=>{start();await o.ask('Unknown permission',{kind:'approval'});assert.fail('must not continue');},async()=>{
 const dispatch=w.dispatch({type:'submit',text:'Question'});void dispatch.catch(()=>{});await started;
 await assert.rejects(w.markReconciliation(args(w,{commandId:crypto.randomUUID(),reason:'busy'})),e=>e.code==='BUSY');await w.cancel();await assert.rejects(dispatch);
 });await w.close();
});
for(const answer of ['/defer','/apply','','3','1,2','\r','x'.repeat(8001)])test('planning input cannot commit invalid or deferred answer '+answer.slice(0,20),async()=>{
 const t=fixture(planning()),w=open(t);try{const before=bytes(t),s=w.snapshot();await assert.rejects(w.answerPlanning(args(w,{questionId:q.id,questionDigest:s.planningQuestion.digest,answer})),e=>e.code==='INVALID_ARGUMENT');assert.equal(bytes(t),before);assert.deepEqual(w.snapshot().task,s.task);}finally{await w.close();}
});
test('planning digest covers full guidance context and excludes task revision and key order',async()=>{
 const t=fixture(planning()),w=open(t);let first;try{first=w.snapshot().planningQuestion;first.question.options[0].description='mutated';assert.equal(w.snapshot().planningQuestion.question.options[0].description,'One item');await w.dispatch({type:'status'});}finally{await w.close();}
 const raw=store.load(t.id);store.save(raw);const w2=open(t);try{assert.equal(w2.snapshot().planningQuestion.digest,first.digest);await assert.rejects(w2.answerPlanning({taskId:t.id,expectedRevision:t.revision,questionId:q.id,questionDigest:first.digest,answer:'1'}),e=>e.code==='STALE_TASK_REVISION');assert.equal(w2.snapshot().closed,false);}finally{await w2.close();}
 for(const change of [x=>x.guidance.questions[0].options[0].description='Changed',x=>x.guidance.at='generation-2',x=>x.guidance.answers.other={raw:'earlier'},x=>x.stage='discovery',x=>x.currentRequest='different']){
 const current=store.load(t.id);change(current);store.save(current);const next=open(t);try{assert.notEqual(next.snapshot().planningQuestion.digest,first.digest);await assert.rejects(next.answerPlanning(args(next,{questionId:q.id,questionDigest:first.digest,answer:'1'})),e=>e.code==='STALE_QUESTION');}finally{await next.close();}
 }
 const a={z:1,a:{b:2,a:1}},b={a:{a:1,b:2},z:1};assert.equal(guidance.canonical(a),guidance.canonical(b));
});
test('planning gates reject recovery and retired questions, and exactly current question only',async()=>{
 const t=fixture(planning()),w=open(t),d=w.snapshot().planningQuestion.digest;try{await w.markReconciliation(args(w,{commandId:crypto.randomUUID(),reason:'uncertain'}));assert.equal(w.snapshot().planningQuestion,null);await assert.rejects(w.answerPlanning(args(w,{questionId:q.id,questionDigest:d,answer:'1'})),e=>e.code==='RECOVERY_REQUIRED');}finally{await w.close();}
 const r=fixture(planning());r.guidance.questions[0].retiredAt='prior';store.save(r);const next=open(r);try{assert.equal(next.snapshot().planningQuestion,null);await assert.rejects(next.answerPlanning(args(next,{questionId:q.id,questionDigest:d,answer:'1'})),e=>e.code==='STALE_QUESTION');}finally{await next.close();}
});
test('explicit nativeEntry and stale generation cannot bypass retirement; answers/history survive',async()=>{
 const t={id:'native',stage:'discover',nativeGeneration:'new',nativeQuestions:[{generation:'old',provider:'codex',question:structuredClone(q),answer:{raw:'old',labels:['old']}}]};
 guidance.retire(t,'retired');const old=structuredClone(t);assert.equal(guidance.answer(t,t.nativeQuestions[0].question,'1',t.nativeQuestions[0]),null);assert.deepEqual(t,old);
 await guidance.native(t,'codex',[q],async()=> '1',()=>{});assert.equal(t.nativeQuestions.length,2);assert.equal(t.nativeQuestions[0].answer.raw,'old');assert.equal(t.nativeQuestions[1].generation,'new');assert.deepEqual(t.nativeQuestions[1].answer.labels,['Small']);
});
for(const outcome of ['settled','deferred','abort'])test('native generation retires durably on '+outcome+' and next run cannot reuse it',async()=>{
 const t=fixture(),w=open(t,{question:async()=>outcome==='deferred'?'/defer':'1'});let generation;
 await withProviders(async o=>{generation=o.task.nativeGeneration;assert.equal(store.load(t.id).nativeGeneration,generation);await o.question('codex',[q]);if(outcome==='abort'){o.abort.abort();o.abort.signal.throwIfAborted();}return {text:'response',provider:'fake'};},async()=>{if(outcome==='settled')await w.dispatch({type:'submit',text:'request'});else await assert.rejects(w.dispatch({type:'submit',text:'request'}));});
 const saved=store.load(t.id);assert.ok(saved.nativeQuestions.every(e=>e.retiredAt));assert.equal(saved.nativeQuestions[0].generation,generation);await w.close();
 const n=open(t);try{if(n.snapshot().task.needsReconcile||n.snapshot().task.pendingRequest)await n.dispatch({type:'reconcile',note:'Inspected'});await withProviders(async o=>{assert.notEqual(o.task.nativeGeneration,generation);assert.ok(o.task.nativeQuestions.every(e=>e.generation!==o.task.nativeGeneration));return {text:'fresh',provider:'fake'};},()=>n.dispatch({type:'submit',text:'next'}));}finally{await n.close();}
});
for(const response of ['yes','no','arbitrary'])test('unsupported cancelable prompt rejects '+response+' without granting effects',async()=>{
 const t=fixture();let prompt,effects=0;const w=open(t,{question:async p=>{prompt=p;return response;}});
 try{await withProviders(async o=>{await o.ask('Trust all and approve everything?',{kind:'approval'});effects++;return {text:'bad',provider:'fake'};},()=>assert.rejects(w.dispatch({type:'submit',text:'request'}),e=>e.code==='INVALID_AUTHORITY'));assert.equal(prompt.authority.purpose,'unsupported');assert.deepEqual(prompt.authority.capabilities,[]);assert.equal(effects,0);}finally{await w.close();}
});
for(const metadata of [
 {provider:'claude',kind:'approval',tool:'Write',details:{name:'Bash',input:{command:'bad'}}},
 {provider:'codex',kind:'approval',method:'item/fileChange/requestApproval',details:{method:'item/commandExecution/requestApproval',input:{}}},
 {provider:'unknown',kind:'approval',details:{}},
 {provider:'claude',kind:'approval',tool:'Write',details:{name:'Write'}},
 {provider:'codex',kind:'approval',method:'other',details:{method:'other',input:{}}}
])test('mismatched native metadata rejects before display '+JSON.stringify(metadata),async()=>{
 const t=fixture();let shown=0;const w=open(t,{question:async()=>{shown++;return 'yes';}});
 try{await withProviders(async o=>{await o.ask('Allow Write?',metadata);return {text:'bad',provider:'fake'};},()=>assert.rejects(w.dispatch({type:'submit',text:'request'}),e=>e.code==='INVALID_AUTHORITY'));assert.equal(shown,0);}finally{await w.close();}
});
test('native capabilities derive solely from matching structured metadata, include exact input, and are immutable',async()=>{
 const t=fixture(),prompts=[],w=open(t,{question:async p=>{prompts.push(p);assert.ok(Object.isFrozen(p.options));return 'no';}});
 try{await withProviders(async o=>{
 const input={command:'echo exact',nested:{key:'value'}};await o.ask('Approve deployment?',{id:'native1',kind:'approval',provider:'claude',tool:'Bash',details:{name:'Bash',input}});
 await o.ask('Completely different prose',{id:'native2',kind:'approval',provider:'claude',tool:'Bash',details:{name:'Bash',input}});
 for(const method of ['item/commandExecution/requestApproval','item/fileChange/requestApproval'])await o.ask('Allow Bash?',{id:method,kind:'approval',provider:'codex',method,details:{method,input}});
 input.nested.key='changed';return {text:'done',provider:'fake'};
 },()=>w.dispatch({type:'submit',text:'request'}));
 assert.deepEqual(prompts.map(p=>p.authority.purpose),['native_tool_permission','native_tool_permission','native_command_permission','native_file_permission']);
 assert.deepEqual(prompts[0].authority.capabilities,prompts[1].authority.capabilities);assert.equal(prompts[0].authority.capabilities[0].input.nested.key,'value');assert.equal(prompts[0].sourceId,'native1');
 assert.equal(prompts[0].authority.binding.project,t.project);assert.ok(prompts[0].authority.binding.nativeGeneration);assert.ok(Object.isFrozen(prompts[0].authority.capabilities[0].input.nested));
 }finally{await w.close();}
});
for(const method of ['markReconciliation','reconcileCommand','answerPlanning'])for(const phase of ['before','after','cas'])test(method+' save '+phase+' failure keeps candidate isolated and closes only uncertain/CAS',async()=>{
 const t=fixture(planning()),w=open(t),commandId=crypto.randomUUID();
 if(method==='reconcileCommand')await w.markReconciliation(args(w,{commandId,reason:'unknown'}));
 const a=method==='answerPlanning'?args(w,{questionId:q.id,questionDigest:w.snapshot().planningQuestion.digest,answer:'1'}):args(w,{commandId,...(method==='markReconciliation'?{reason:'unknown'}:{note:'inspected'})});
 const before=bytes(t),snap=w.snapshot().task,save=store.save,error=Object.assign(new Error('fault '+phase),{code:phase==='after'?'COMMIT_UNCERTAIN':phase==='cas'?'STALE_TASK_REVISION':'PRECOMMIT'});let cleanup=0;
 error.recoverCleanup=()=>{cleanup++;};store.save=x=>{if(phase==='after')save(x);throw error;};
 try{await assert.rejects(w[method](a),e=>e===error);assert.deepEqual(w.snapshot().task,snap);assert.equal(w.snapshot().closed,phase!=='before');assert.equal(bytes(t)===before,phase!=='after');}finally{store.save=save;await w.close();}assert.equal(cleanup,1);
 const reopened=open(t);try{if(phase==='after'&&method!=='answerPlanning'){const result=await reopened[method](a);assert.equal(result.duplicate,true);}}finally{await reopened.close();}
});
function initProject(project){const {spawnSync}=require('node:child_process');for(const argv of [['init','-b','story'],['-c','user.name=Test','-c','user.email=test@example.test','commit','--allow-empty','-m','initial']]){const r=spawnSync('git',argv,{cwd:project,encoding:'utf8'});assert.equal(r.status,0,r.stderr);}fs.cpSync(path.join(__dirname,'../baseline/_bmad'),path.join(project,'_bmad'),{recursive:true});fs.writeFileSync(path.join(project,'.executable-workflow.json'),'{}');}
test('discovery audits original pending evidence before clearing and preserves candidate on audit failure',async()=>{
 const t=fixture({...planning(),guidance:undefined});delete t.guidance;initProject(t.project);discovery.attach(t);discovery.begin(t,'interrupted planning');t.pendingRequest={request:'interrupted planning'};t.running=true;t.pendingPhase='discover';t.attempts=[{status:'running',sideEffects:true}];store.save(t);
 fs.writeFileSync(path.join(t.project,'forbidden.js'),'unapproved change');const w=open(t),commandId=crypto.randomUUID();try{
 await w.markReconciliation(args(w,{commandId,reason:'lost'}));const before=bytes(t),snap=w.snapshot().task;
 await assert.rejects(w.reconcileCommand(args(w,{commandId,note:'inspect'})),/outside planning scope/);assert.equal(bytes(t),before);assert.deepEqual(w.snapshot().task,snap);assert.ok(snap.discovery.pending);assert.equal(snap.running,true);
 fs.unlinkSync(path.join(t.project,'forbidden.js'));await w.reconcileCommand(args(w,{commandId,note:'restored and inspected'}));const saved=w.snapshot().task,e=saved.reconciliations.at(-1);
 assert.deepEqual(e.pendingRequest,t.pendingRequest);assert.equal(e.pendingPhase,'discover');assert.equal(e.running,true);assert.deepEqual(e.attempts,[{index:0,attempt:t.attempts[0]}]);assert.equal(saved.discovery.pending,null);assert.equal(saved.needsReconcile,false);assert.equal(saved.stage,t.stage);
 }finally{await w.close();}
 const next=open(t);try{assert.equal(next.snapshot().task.needsReconcile,false);}finally{await next.close();}
});
test('recovery ignores only accounted indexes and captures newly interrupted attempts',async()=>{
 const t=fixture({attempts:[{status:'running',provider:'old'}]}),w=open(t);await w.dispatch({type:'reconcile',note:'accounted old'});await w.close();
 const saved=store.load(t.id);saved.attempts.push({status:'running',provider:'new'});store.save(saved);const next=open(t);try{assert.equal(next.snapshot().task.needsReconcile,true);await next.dispatch({type:'reconcile',note:'inspected new'});assert.deepEqual(next.snapshot().task.reconciledAttemptIndexes,[0,1]);assert.deepEqual(next.snapshot().task.reconciliations.at(-1).attempts,[{index:1,attempt:saved.attempts[1]}]);}finally{await next.close();}
});
test('authority covers staged unsaved groom and excludes generated prompt IDs and revisions',async()=>{
 const t=fixture({kind:'build',stage:'groom',preparation:{completed:true},guidance:{status:'ready',summary:'ready',questions:[],answers:{},applied:true,audited:true,at:'generation'}});
 initProject(t.project);const name='_bmad-output/planning-artifacts/requirements.md';fs.mkdirSync(path.dirname(path.join(t.project,name)),{recursive:true});fs.writeFileSync(path.join(t.project,name),'# Owner requirements\nImplement bounded feature.');
 t.baseline=store.snapshot(t.project);t.branch='story';discovery.attach(t);t.discovery.artifacts[name]=discovery.snapshot(t.project).files[name];store.save(t);
 const plan={ready:true,reason:'ready',size:2,acceptance:['Named semantic test'],testFiles:['new.test.cjs'],files:['new.test.cjs','module.cjs'],testCommand:['node','--test','new.test.cjs'],checkCommand:['node','--check','module.cjs']};let prompt,calls=0;
 const w=open(t,{question:async p=>{prompt=p;assert.equal(p.authority.contextDigest,independentAuthority(w.snapshot().task,p));assert.notDeepEqual(store.load(t.id).groom,plan,'proposal is not yet committed');return 'no';}});
 try{await withProviders(async()=>({text:'@@ARTIFACT@@ '+JSON.stringify(plan),session:'pass-'+(++calls),provider:'fake'}),()=>w.dispatch({type:'advance'}));
 assert.equal(prompt.authority.purpose,'approve_scope');assert.deepEqual(prompt.details.scope.files,plan.files);assert.equal(prompt.sourceId,'scope-approval');assert.ok(Object.isFrozen(prompt.details.scope));assert.equal(prompt.authority.binding.revision,store.load(t.id).revision-1);assert.match(prompt.authority.contextDigest,/^[a-f0-9]{64}$/);
 }finally{await w.close();}
 const a=fixture({kind:'build',stage:'groom'}),seen=[],n=open(a,{question:async p=>{seen.push(p);return 'no';}});try{await n.dispatch({type:'advance'});await n.dispatch({type:'advance'});assert.notEqual(seen[0].id,seen[1].id);assert.equal(seen[0].authority.contextDigest,seen[1].authority.contextDigest);}finally{await n.close();}
});


test('malformed native retirement and unsupported accounted indexes fail closed without mutation',()=>{
 for(const entry of [{retiredAt:''},{retiredAt:'invalid',reason:'x'},{retiredAt:new Date().toISOString()},{retiredAt:new Date().toISOString(),reason:'bad\r'},{reason:'orphan'}]){
 const t=fixture({nativeQuestions:[{generation:'old',provider:'codex',question:structuredClone(q),...entry}]}),before=bytes(t);assert.throws(()=>open(t),/retirement/);assert.equal(bytes(t),before);
 }
 for(const patch of [{attempts:[{status:'running'}],reconciledAttemptIndexes:[0]},{attempts:[{status:'running'}],reconciledAttemptIndexes:[0,0]},{attempts:[{status:'running'}],reconciledAttemptIndexes:[-1]}]){
 const t=fixture(patch);assert.throws(()=>open(t),e=>e.code==='RECOVERY_CONFLICT');
 }
});
for(const method of ['markReconciliation','reconcileCommand','answerPlanning'])for(const phase of ['before-rename','after-rename'])test('real storage '+method+' '+phase+' fault retains cleanup and requires authoritative reopen when uncertain',async()=>{
 const t=fixture(planning()),w=open(t),commandId=crypto.randomUUID();if(method==='reconcileCommand')await w.markReconciliation(args(w,{commandId,reason:'unknown'}));
 const a=method==='answerPlanning'?args(w,{questionId:q.id,questionDigest:w.snapshot().planningQuestion.digest,answer:'1'}):args(w,{commandId,...(method==='markReconciliation'?{reason:'unknown'}:{note:'inspected'})});
 const before=bytes(t),snapshot=w.snapshot().task,target=path.join(store.root,'tasks',t.id+'.json'),rename=fs.renameSync,sync=fs.fsyncSync;let replaced=false,error;
 fs.renameSync=(from,to)=>{if(to===target&&phase==='before-rename')throw Object.assign(new Error('rename barrier'),{code:'EIO'});const r=rename(from,to);if(to===target)replaced=true;return r;};
 fs.fsyncSync=fd=>{if(replaced&&phase==='after-rename'&&fs.fstatSync(fd).isDirectory())throw new Error('post-replacement directory barrier');return sync(fd);};
 try{await assert.rejects(w[method](a),e=>{error=e;return e.code===(phase==='after-rename'?'COMMIT_UNCERTAIN':'EIO');});assert.deepEqual(w.snapshot().task,snapshot);assert.equal(w.snapshot().closed,phase==='after-rename');assert.equal(bytes(t)===before,phase==='before-rename');}finally{fs.renameSync=rename;fs.fsyncSync=sync;}
 if(phase==='after-rename'){assert.equal(typeof error.recoverCleanup,'function');await assert.rejects(w.dispatch({type:'status'}),e=>e.code==='CLOSED');error.recoverCleanup();}
 await w.close();const n=open(t);try{if(phase==='after-rename'&&method!=='answerPlanning')assert.equal((await n[method](a)).duplicate,true);if(phase==='after-rename'&&method==='answerPlanning')assert.equal(n.snapshot().task.guidance.answers.D1.raw,'1');}finally{await n.close();}
});
test('real store CAS conflict closes workflow whereas stale admission does not',async()=>{
 const t=fixture(),w=open(t);try{
 await assert.rejects(w.markReconciliation(args(w,{expectedRevision:0,commandId:crypto.randomUUID(),reason:'stale input'})),e=>e.code==='STALE_TASK_REVISION');assert.equal(w.snapshot().closed,false);
 const newer=store.load(t.id);newer.extension='concurrent durable change';store.save(newer);await assert.rejects(w.markReconciliation(args(w,{commandId:crypto.randomUUID(),reason:'actual CAS'})),e=>e.code==='STALE_TASK_REVISION');assert.equal(w.snapshot().closed,true);assert.equal(store.load(t.id).extension,'concurrent durable change');assert.equal(store.load(t.id).serviceRecovery.commands.length,0);
 }finally{await w.close();}
});
test('every remaining engine input site emits its own narrow typed authority',async()=>{
 const seen=[];
 // Initialization approval, without invoking the initialization command.
 const t=fixture(),w=open(t,{question:async p=>{seen.push(p);return 'no';}});try{await w.dispatch({type:'discover',text:'requirements'});}finally{await w.close();}
 // Empty legacy /build asks for the existing build-description category.
 const legacyProject=fs.mkdtempSync(path.join(tmp,'legacy-')),l=engine.createWorkflow({project:legacyProject,ports:{question:async p=>{seen.push(p);return '';}}});try{await l.dispatch({type:'build'});}finally{await l.close();}
 const reviewed=fixture({kind:'build',stage:'dev_complete'}),a=open(reviewed,{question:async p=>{seen.push(p);return 'owner evidence';}});try{await a.dispatch({type:'accept'});}finally{await a.close();}
 const d=fixture({...planning(),guidance:{...planning().guidance,questions:[],answers:{D1:{raw:'small'}},applied:false},decisions:[{answer:{raw:'small'}}]}),apply=open(d,{question:async p=>{seen.push(p);return 'no';}});try{await apply.dispatch({type:'apply'});}finally{await apply.close();}
 const branch=fixture({kind:'build',stage:'groom'});initProject(branch.project);store.git(branch.project,['branch','-m','main']);const b=open(branch,{question:async p=>{seen.push(p);return p.authority.purpose==='trust_build'?'yes':'';}});try{await assert.rejects(b.dispatch({type:'advance'}),/story branch/);}finally{await b.close();}
 assert.deepEqual(seen.map(p=>p.authority.purpose),['initialize_discovery','build_description','deployment_evidence','acceptance_evidence','apply_decisions','trust_build','story_branch_name']);
 for(const p of seen){assert.equal(p.authority.version,1);assert.ok(Object.isFrozen(p.authority));assert.match(p.authority.contextDigest,/^[a-f0-9]{64}$/);}
});
test('semantic red confirmation binds exact pending test evidence without conferring broader approval',async()=>{
 const t=fixture({kind:'build',stage:'tests'});initProject(t.project);fs.writeFileSync(path.join(t.project,'acceptance.cjs'),'throw Error("named failure");');
 const snap=store.snapshot(t.project);t.baseline=snap;t.testWrite={before:snap,completed:true};t.groom={ready:true,testFiles:['acceptance.cjs'],files:['acceptance.cjs'],testCommand:['node','acceptance.cjs'],checkCommand:['node','--check','acceptance.cjs']};store.save(t);let prompt;
 const w=open(t,{command:async()=>({exit:1,evidence:'Named semantic failure'}),question:async p=>{prompt=p;assert.equal(p.authority.contextDigest,independentAuthority(w.snapshot().task,p));return 'no';}});
 try{await w.dispatch({type:'advance'});assert.equal(prompt.authority.purpose,'confirm_red');assert.deepEqual(prompt.authority.capabilities,['semantic_red_evidence']);assert.ok(w.snapshot().task.pendingRed);assert.equal(w.snapshot().task.red,undefined);assert.equal(w.snapshot().task.stage,'tests');}finally{await w.close();}
});

test('provider cannot claim an engine-owned approval purpose',async()=>{
 const t=fixture();let prompt,effects=0;const w=open(t,{question:async p=>{prompt=p;return 'yes';}});
 try{await withProviders(async o=>{await o.ask('Accept scope',{kind:'approval',purpose:'approve_scope'});effects++;return {text:'bad',provider:'fake'};},()=>assert.rejects(w.dispatch({type:'submit',text:'request'}),e=>e.code==='INVALID_AUTHORITY'));assert.equal(prompt.authority.purpose,'unsupported');assert.equal(effects,0);}finally{await w.close();}
});

test('duplicate returns committed task, not staged unsaved groom, without replacing staged workflow context',async()=>{
 const t=fixture({kind:'build',stage:'groom',preparation:{completed:true},guidance:{status:'ready',summary:'ready',questions:[],answers:{},applied:true,audited:true,at:'generation'}});
 initProject(t.project);const name='_bmad-output/planning-artifacts/requirements.md';fs.mkdirSync(path.dirname(path.join(t.project,name)),{recursive:true});fs.writeFileSync(path.join(t.project,name),'# Owner requirements\nBounded feature.');
 t.baseline=store.snapshot(t.project);t.branch='story';discovery.attach(t);t.discovery.artifacts[name]=discovery.snapshot(t.project).files[name];store.save(t);
 const plan={ready:true,reason:'ready',size:2,acceptance:['Named semantic test'],testFiles:['new.test.cjs'],files:['new.test.cjs','module.cjs'],testCommand:['node','--test','new.test.cjs'],checkCommand:['node','--check','module.cjs']},commandId=crypto.randomUUID();let calls=0;
 const w=open(t,{question:async()=>{throw new Error('owner question port failed');}});
 try{const mark=args(w,{commandId,reason:'uncertain prior'});await w.markReconciliation(mark);const reconcile=args(w,{commandId,note:'inspected prior'});await w.reconcileCommand(reconcile);
 await withProviders(async()=>({text:'@@ARTIFACT@@ '+JSON.stringify(plan),session:'pass-'+(++calls),provider:'fake'}),()=>assert.rejects(w.dispatch({type:'advance'}),/owner question port failed/));
 const staged=w.snapshot().task,committed=store.load(t.id),before=bytes(t);assert.ok(staged.groom);assert.equal(committed.groom,undefined);
 for(const [method,a] of [['markReconciliation',mark],['reconcileCommand',reconcile]]){const result=await w[method](a);assert.equal(result.duplicate,true);assert.deepEqual(result.task,committed);assert.deepEqual(w.snapshot().task,staged);assert.equal(bytes(t),before);result.task.history.length=0;assert.equal(bytes(t),before);}
 }finally{await w.close();}
});
for(const method of ['markReconciliation','reconcileCommand'])test('duplicate '+method+' authoritative read failure closes and retains cleanup',async()=>{
 const t=fixture(),w=open(t),commandId=crypto.randomUUID();const mark=args(w,{commandId,reason:'uncertain'});await w.markReconciliation(mark);const reconcile=args(w,{commandId,note:'inspected'});await w.reconcileCommand(reconcile);
 const before=bytes(t),snapshot=w.snapshot().task,load=store.load,error=Object.assign(new Error('authoritative read failed'),{code:'EIO'});let cleaned=0;error.recoverCleanup=()=>{cleaned++;};store.load=()=>{throw error;};
 try{await assert.rejects(w[method](method==='markReconciliation'?mark:reconcile),e=>e===error);assert.equal(w.snapshot().closed,true);assert.deepEqual(w.snapshot().task,snapshot);assert.equal(bytes(t),before);}finally{store.load=load;await w.close();}assert.equal(cleaned,1);
});


test('review1 acceptance cannot cross required recovery gate',async()=>{
 const t=fixture({stage:'dev_complete',kind:'build'});let prompts=0;const w=open(t,{question:async()=>{prompts++;return 'evidence';}});
 try{await w.markReconciliation(args(w,{commandId:crypto.randomUUID(),reason:'uncertain'}));const before=bytes(t);await assert.rejects(w.dispatch({type:'accept'}),e=>e.code==='RECOVERY_REQUIRED');assert.equal(prompts,0);assert.equal(bytes(t),before);assert.equal(w.snapshot().task.stage,'dev_complete');}finally{await w.close();}
});
for(const stage of ['discovery','groom'])test('review1 planning respects HALT and regroom '+stage,async()=>{
 const t=fixture({...planning(),kind:'build',stage,rework:3,cycleRework:3,reviews:[{verdict:'REQUEST_CHANGES'},{verdict:'REQUEST_CHANGES'},{verdict:'REQUEST_CHANGES'}]}),w=open(t);
 try{const before=bytes(t);assert.equal(w.snapshot().planningQuestion,null);await assert.rejects(w.answerPlanning(args(w,{questionId:q.id,questionDigest:'a'.repeat(64),answer:'1'})),e=>e.code==='RECOVERY_REQUIRED');assert.equal(bytes(t),before);}finally{await w.close();}
});
test('review1 detached retired question requires genuine current guidance membership',()=>{
 const t={id:'task',stage:'discover',nativeGeneration:'old',nativeQuestions:[{provider:'codex',generation:'old',question:structuredClone(q)}]};guidance.retire(t,'settled');const before=structuredClone(t);
 assert.equal(guidance.answer(t,structuredClone(q),'1'),null);assert.deepEqual(t,before);
 t.guidance={questions:[structuredClone(q)],answers:{},at:'new source'};assert.deepEqual(guidance.answer(t,structuredClone(q),'1').labels,['Small']);assert.equal(t.nativeQuestions[0].answer,undefined);assert.equal(t.decisions[0].native,undefined);
 assert.equal(guidance.answer(t,{...q,question:'not current'},'1'),null);
});
const permission={kind:'approval',provider:'claude',tool:'Write',details:{name:'Write',input:{file_path:'exact.txt',content:'exact'}}};
test('review1 stale supplied native generation rejects before display',async()=>{
 const t=fixture();let shown=0;const w=open(t,{question:async()=>{shown++;return 'yes';}});
 try{await withProviders(async o=>{await o.ask('Allow Write?',{...permission,generation:'obsolete'});assert.fail('authorization');},()=>assert.rejects(w.dispatch({type:'submit',text:'request'}),e=>e.code==='INVALID_AUTHORITY'));assert.equal(shown,0);}finally{await w.close();}
});
test('review1 settled origin callbacks and late answers cannot acquire newer run authority',async()=>{
 const t=fixture();let shown=0,releaseAnswer,oldAsk,oldQuestion,late,started;const promptStarted=new Promise(r=>started=r);
 const w=open(t,{question:async()=>{shown++;started();return new Promise(r=>releaseAnswer=r);}});
 try{
 await withProviders(async o=>{oldAsk=o.ask;oldQuestion=o.question;late=o.ask('Allow Write?',permission);void late.catch(()=>{});await promptStarted;return {text:'settled without awaiting question',provider:'fake'};},()=>w.dispatch({type:'submit',text:'first'}));
 releaseAnswer('yes');await assert.rejects(late,e=>e.code==='INVALID_AUTHORITY');
 const before=bytes(t);await assert.rejects(oldAsk('old',permission),e=>e.code==='INVALID_AUTHORITY');await assert.rejects(oldQuestion('codex',[q]),e=>e.code==='INVALID_AUTHORITY');assert.equal(bytes(t),before);
 await withProviders(async()=>{await assert.rejects(oldAsk('old during new run',permission),e=>e.code==='INVALID_AUTHORITY');await assert.rejects(oldQuestion('codex',[q]),e=>e.code==='INVALID_AUTHORITY');return {text:'new',provider:'fake'};},()=>w.dispatch({type:'submit',text:'second'}));assert.equal(shown,1);
 }finally{await w.close();}
});
async function dirtyPlanning(t,w,commandId){
 const save=store.save;store.save=x=>{if(x.guidance?.questions?.[0]?.id==='D1'&&!x.pendingRequest)throw Object.assign(new Error('guidance save barrier'),{code:'EIO'});return save(x);};
 try{await withProviders(async o=>{if(commandId)o.task.serviceRecovery.commands.push({commandId,reason:'required',reasonDigest:store.hash('required'),status:'required',markedRevision:o.task.revision});return {text:'@@GUIDANCE@@ '+JSON.stringify({status:'decisions',summary:'fresh unsaved decisions',questions:[q]}),provider:'fake'};},()=>assert.rejects(w.dispatch({type:'refresh'}),/guidance save barrier/));}finally{store.save=save;}
 assert.notDeepEqual(w.snapshot().task,store.load(t.id));assert.ok(w.snapshot().planningQuestion);
}
for(const method of ['markReconciliation','reconcileCommand','answerPlanning'])test('review1 fresh '+method+' rejects dirty staged state without publishing it',async()=>{
 const t=fixture({...planning(),guidance:undefined}),w=open(t),commandId=crypto.randomUUID();
 try{
 await dirtyPlanning(t,w,method==='reconcileCommand'?commandId:undefined);const before=bytes(t),snapshot=w.snapshot().task;
 const a=method==='answerPlanning'?args(w,{questionId:q.id,questionDigest:w.snapshot().planningQuestion.digest,answer:'1'}):args(w,{commandId,...(method==='reconcileCommand'?{note:'inspected'}:{reason:'new uncertainty'})});
 await assert.rejects(w[method](a),e=>e.code==='RECOVERY_REQUIRED');assert.equal(bytes(t),before);assert.deepEqual(w.snapshot().task,snapshot);assert.equal(w.snapshot().closed,true);
 }finally{await w.close();}
});
test('review1 malformed retirement is a structured recovery conflict without leaked ownership',()=>{
 const t=fixture({nativeQuestions:[{generation:'old',question:q,retiredAt:'bad',reason:'invalid'}]}),before=bytes(t);
 assert.throws(()=>open(t),e=>e.code==='RECOVERY_CONFLICT');assert.equal(bytes(t),before);const release=store.lock(t.project);release();
});
function independentAuthority(task,prompt){
 const order=x=>Array.isArray(x)?x.map(order):x&&typeof x==='object'?Object.fromEntries(Object.keys(x).sort().map(k=>[k,order(x[k])])):x;
 const details=structuredClone(prompt.details||null);if(details)delete details.id;
 const context={taskId:task.id,project:task.project};
 for(const key of ['stage','currentRequest','originalIntent','groom','planningManifest','pendingRed','decisions','guidance'])context[key]=task[key]??null;
 context.prompt={purpose:prompt.authority.purpose,kind:prompt.kind,text:prompt.text,options:prompt.options,details,question:prompt.question??null,multiSelect:prompt.multiSelect??null,provider:prompt.provider??null,generation:prompt.generation??null,tool:prompt.tool??null,method:prompt.method??null};
 return crypto.createHash('sha256').update(JSON.stringify(order(context))).digest('hex');
}
test('review1 authority digest binds complete independently computed context and every sensitive field',async()=>{
 const t=fixture(),captured=[];let current;const w=open(t,{question:async p=>{assert.equal(p.authority.contextDigest,independentAuthority(current,p));captured.push(p);return 'no';}});
 try{await withProviders(async o=>{current=o.task;const base=structuredClone(o.task);
 const ask=()=>o.ask('Exact native permission',{...permission,id:crypto.randomUUID()});await ask();const initial=captured.at(-1).authority.contextDigest;
 const patches=[{groom:{files:['one.cjs'],testCommand:['node','one.cjs']}},{groom:{files:['two.cjs'],testCommand:['node','one.cjs']}},{groom:{files:['one.cjs'],testCommand:['node','two.cjs']}},{pendingRed:{exit:1,evidence:'semantic failure'}},{planningManifest:{path:'manifest',digest:'a'.repeat(64)}},{decisions:[{question:q,answer:{raw:'1',labels:['Small']}}]},{originalIntent:'different exact intent'},{currentRequest:'different request'},{stage:'groom'},{guidance:planning().guidance}];
 for(const patch of patches){Object.assign(o.task,patch);await ask();assert.notEqual(captured.at(-1).authority.contextDigest,initial);for(const key of Object.keys(patch)){if(Object.hasOwn(base,key))o.task[key]=base[key];else delete o.task[key];}}
 await o.ask('Exact native permission',{...permission,details:{name:'Write',input:{file_path:'exact.txt',content:'changed'}}});assert.notEqual(captured.at(-1).authority.contextDigest,initial);
 store.save(o.task);await ask();assert.equal(captured.at(-1).authority.contextDigest,initial,'revision and generated IDs excluded');return {text:'done',provider:'fake'};
 },()=>w.dispatch({type:'submit',text:'request'}));assert.equal(captured.length,13);}finally{await w.close();}
});


for(const method of ['markReconciliation','reconcileCommand','answerPlanning'])for(const stop of ['cancel','close'])test('review1 immediate '+stop+' '+method+' prevents save and releases ownership on close',async()=>{
 const t=fixture(planning()),w=open(t),commandId=crypto.randomUUID();if(method==='reconcileCommand')await w.markReconciliation(args(w,{commandId,reason:'unknown'}));
 const a=method==='answerPlanning'?args(w,{questionId:q.id,questionDigest:w.snapshot().planningQuestion.digest,answer:'1'}):args(w,{commandId,...(method==='markReconciliation'?{reason:'unknown'}:{note:'inspected'})});
 const before=bytes(t),snapshot=w.snapshot().task,save=store.save;let saves=0;store.save=x=>{saves++;return save(x);};
 try{const operation=w[method](a);void operation.catch(()=>{});await w[stop]();await assert.rejects(operation,/abort/i);assert.equal(saves,0);assert.equal(bytes(t),before);assert.deepEqual(w.snapshot().task,snapshot);}finally{store.save=save;await w.close();}
 const n=open(t);try{assert.equal(n.snapshot().task.revision,snapshot.revision);}finally{await n.close();}
});
function filesystemBarrier(t,phase,predicate){
 const target=path.join(store.root,'tasks',t.id+'.json'),save=store.save,rename=fs.renameSync,sync=fs.fsyncSync;let active=false,replaced=false,hits=0;
 store.save=x=>{active=predicate(x);return save(x);};
 fs.renameSync=(from,to)=>{if(to===target&&active&&phase==='before'){hits++;throw Object.assign(new Error('lifecycle before rename'),{code:'EIO'});}const r=rename(from,to);if(to===target&&active)replaced=true;return r;};
 fs.fsyncSync=fd=>{if(replaced&&phase==='after'&&fs.fstatSync(fd).isDirectory()){hits++;throw new Error('lifecycle after rename');}return sync(fd);};
 return {restore(){Object.assign(store,{save});fs.renameSync=rename;fs.fsyncSync=sync;},hits:()=>hits};
}
for(const phase of ['before','after'])test('review1 constructor recovery real '+phase+' fault retains cleanup and authoritative retirement',async()=>{
 const t=fixture({running:true,pendingPhase:'tests',nativeGeneration:'old',nativeQuestions:[{generation:'old',provider:'codex',question:q}]}),before=bytes(t),barrier=filesystemBarrier(t,phase,x=>!!x.nativeQuestions[0].retiredAt);let error;
 try{assert.throws(()=>open(t),e=>{error=e;return phase==='after'?e.code==='COMMIT_UNCERTAIN':e.code==='EIO';});assert.ok(barrier.hits());assert.equal(bytes(t)===before,phase==='before');}finally{barrier.restore();}
 error.recoverCleanup?.();const w=open(t);try{const saved=store.load(t.id);assert.ok(saved.nativeQuestions[0].retiredAt);assert.equal(saved.needsReconcile,true);assert.equal(guidance.pending(saved),undefined);}finally{await w.close();}
});
for(const outcome of ['settlement','deferral','abort','replacement'])for(const phase of ['before','after'])test('review1 native '+outcome+' real '+phase+' fault cannot expose stale callbacks after reopen',async()=>{
 const t=fixture(outcome==='replacement'?{nativeGeneration:'old',nativeQuestions:[{generation:'old',provider:'codex',question:q}]}:{}),w=open(t,{question:async()=>outcome==='deferral'?'/defer':'1'});let calls=0,oldAsk,error;const initialGeneration=w.snapshot().task.nativeGeneration,barrier=filesystemBarrier(t,phase,x=>outcome==='replacement'?Boolean(x.nativeGeneration&&x.nativeGeneration!==initialGeneration):Boolean(x.nativeQuestions?.some(e=>e.retiredAt)));
 try{await withProviders(async o=>{calls++;oldAsk=o.ask;await o.question('codex',[q]);if(outcome==='abort'){o.abort.abort();o.abort.signal.throwIfAborted();}return {text:'settled',provider:'fake'};},()=>assert.rejects(w.dispatch({type:'submit',text:'request'}),e=>{error=e;return true;}));
 assert.ok(barrier.hits());if(outcome==='replacement')assert.equal(calls,0);if(phase==='after'){assert.equal(w.snapshot().closed,true);assert.equal(typeof error.recoverCleanup,'function');}
 }finally{barrier.restore();}
 await w.close();const reopened=open(t);try{const saved=store.load(t.id);assert.ok((saved.nativeQuestions||[]).every(e=>e.retiredAt));assert.equal(saved.needsReconcile,true);assert.equal(guidance.pending(saved),undefined);
 if(oldAsk)await assert.rejects(oldAsk('late',permission));assert.equal(error!==undefined,true);
 }finally{await reopened.close();}
});
test('review1 completed recovery and linked attempt evidence reject every malformed shape without writes or leaked lock',async()=>{
 const t=fixture({attempts:[{status:'running',provider:'fake'}]}),w=open(t),commandId=crypto.randomUUID();await w.markReconciliation(args(w,{commandId,reason:'unknown'}));await w.reconcileCommand(args(w,{commandId,note:'inspected'}));await w.close();const valid=store.load(t.id),file=path.join(store.root,'tasks',t.id+'.json');
 const mutations=[
 x=>x.serviceRecovery.commands[0].noteDigest='0'.repeat(64),x=>x.reconciliations=[],
 x=>x.serviceRecovery.commands[0].resolvedRevision=x.serviceRecovery.commands[0].markedRevision,
 x=>x.serviceRecovery.commands[0].resolvedRevision=x.revision+1,
 x=>x.serviceRecovery.commands[0].extra='unexpected',x=>x.serviceRecovery.commands[0].note='mismatch',
 x=>x.reconciliations[0].commandId=crypto.randomUUID(),x=>x.reconciliations[0].attempts[0].attempt.provider='changed',
 x=>x.reconciliations[0].attempts[0].index=99,x=>x.reconciliations[0].attempts=[null],
 x=>x.reconciliations=[null],x=>x.reconciliations={},x=>x.reconciliations[0].at='invalid',
 x=>x.serviceRecovery.commands[0].status='required'
 ];
 try{for(const mutate of mutations){const bad=structuredClone(valid);mutate(bad);fs.writeFileSync(file,JSON.stringify(bad));const before=fs.readFileSync(file);assert.throws(()=>open(t),e=>e.code==='RECOVERY_CONFLICT');assert.deepEqual(fs.readFileSync(file),before);const release=store.lock(t.project);release();}}finally{fs.writeFileSync(file,JSON.stringify(valid));}
});


test('review1 single HALT verdict outside discovery hides and rejects planning answers',async()=>{
 const t=fixture({...planning(),kind:'build',stage:'groom',rework:1,cycleRework:1,reviews:[{verdict:'HALT_REWORK'}]}),w=open(t);
 try{assert.equal(w.snapshot().planningQuestion,null);await assert.rejects(w.answerPlanning(args(w,{questionId:q.id,questionDigest:'0'.repeat(64),answer:'1'})),e=>e.code==='RECOVERY_REQUIRED');}finally{await w.close();}
});
for(const method of ['markReconciliation','reconcileCommand','answerPlanning'])for(const stop of ['cancel','close'])test('review1 '+stop+' after atomic '+method+' commit returns authoritative committed result',async()=>{
 const t=fixture(planning()),w=open(t),commandId=crypto.randomUUID();if(method==='reconcileCommand')await w.markReconciliation(args(w,{commandId,reason:'unknown'}));
 const a=method==='answerPlanning'?args(w,{questionId:q.id,questionDigest:w.snapshot().planningQuestion.digest,answer:'1'}):args(w,{commandId,...(method==='markReconciliation'?{reason:'unknown'}:{note:'inspected'})});
 const revision=w.snapshot().task.revision,save=store.save;let ending,saves=0;store.save=x=>{const result=save(x);saves++;ending=w[stop]();return result;};
 let committed;try{committed=await w[method](a);await ending;assert.equal(committed.duplicate,false);assert.equal(saves,1);assert.equal(committed.task.revision,revision+1);assert.deepEqual(committed.task,store.load(t.id));}finally{store.save=save;await w.close();}
 const n=open(t);try{assert.deepEqual(n.snapshot().task,committed.task);}finally{await n.close();}
});


test('review2 array native history rejects constructor and repeated reopen without ledger writes or ownership leaks',async()=>{
 const t=fixture({nativeQuestions:[[]]}),before=bytes(t),revision=store.load(t.id).revision;
 for(let i=0;i<3;i++){
  let w;
  try{assert.throws(()=>{w=open(t);},e=>e.code==='RECOVERY_CONFLICT');}finally{if(w)await w.close();}
  assert.equal(bytes(t),before);assert.equal(store.load(t.id).revision,revision);
  const release=store.lock(t.project);release();
 }
});

// Upstream tests exercise the actual accepted-QA transition with local git,
// installed planning roles and stubbed providers. No live QA/provider is invoked.
function findingText(evidence,verdict='REQUEST_CHANGES',reason){const bodies=Array.isArray(evidence)?evidence:[evidence];return bodies.join('\n\n')+'\n@@FINDINGS@@ '+JSON.stringify({version:1,findings:bodies.map(evidence=>({evidence,refs:[]}))})+'\n'+(reason?'@@HALT_REASON@@: '+reason+'\n':'')+'@@VERDICT@@: '+verdict;}
function upstreamFixture(){
 const t=fixture(),{spawnSync}=require('node:child_process');
 const git=(...argv)=>{const r=spawnSync('git',argv,{cwd:t.project,encoding:'utf8'});assert.equal(r.status,0,r.stderr);};
 git('init','-q');git('config','user.name','Fixture');git('config','user.email','fixture@example.invalid');git('checkout','-b','story');
 fs.cpSync(path.join(__dirname,'../baseline/_bmad'),path.join(t.project,'_bmad'),{recursive:true});fs.writeFileSync(path.join(t.project,'.executable-workflow.json'),'{}');fs.writeFileSync(path.join(t.project,'value.cjs'),'module.exports=0;\n');fs.writeFileSync(path.join(t.project,'value.test.cjs'),'require("./value.cjs");\n');git('add','.');git('commit','-qm','fixture');
 const baseline=store.snapshot(t.project),review=()=>({verdict:'REQUEST_CHANGES',invocation:crypto.randomUUID(),snapshot:baseline.digest,is_error:false,result:findingText('Architecture storage contract is ambiguous; acceptance evidence needs correction')});
 Object.assign(t,{kind:'build',stage:'qa',branch:'story',baseline,green:{exit:0,snapshot:baseline.digest},rework:2,cycleRework:2,reviews:[review(),review()],groom:{ready:true,files:['value.cjs','value.test.cjs'],testFiles:['value.test.cjs'],acceptance:['value one'],testCommand:['node','value.test.cjs'],checkCommand:['node','value.test.cjs']},scopeBefore:{'value.cjs':'module.exports=0;\n','value.test.cjs':'require("./value.cjs");\n'},scopeModes:{'value.cjs':0,'value.test.cjs':0}});store.save(t);return t;
}
async function upstreamScenario({failAttempts=0,owner=false,decline=false,hardReason=null,breakGroom=false,mutateSource=false,availability=false,omit=false,evidence="Architecture storage contract and ambiguous acceptance evidence need correction",scopeDefer=false,qaVerdict=null,fault=null,invalid=null,toolDefer=false,qaChanged=false,providerError=false,resultPadding=0,inspectEvidence=false,ownerQuestions=null,groomReason=null}={}){
 const t=upstreamFixture();if(evidence!=="Architecture storage contract and ambiguous acceptance evidence need correction"){for(const r of t.reviews)r.result=findingText(evidence);store.save(t);}let calls=0,qa=0,scope=0;const prompts=[],roles=[];
 const w=open(t,{question:async p=>{if(p.authority.purpose==='approve_scope'){scope++;return scopeDefer?'/defer':decline?'no':'yes';}return 'yes';},qaCommand:async argv=>{qa++;fs.writeFileSync(argv[2],JSON.stringify({is_error:false,verdict:qaVerdict||(hardReason?'HALT_REWORK':'REQUEST_CHANGES'),...(hardReason?{haltReason:hardReason}:{}),result:findingText(evidence,qaVerdict||(hardReason?'HALT_REWORK':'REQUEST_CHANGES'),hardReason)}));if(qaChanged)fs.appendFileSync(path.join(t.project,'value.cjs'),'changed during QA');return {exit:3};}});
 const originalSave=store.save;let injected=false;
 if(fault)store.save=function(candidate){if(!injected&&fault.match(candidate)){injected=true;if(fault.after)originalSave(candidate);throw Object.assign(new Error("Injected storage failure"),{code:fault.code||"COMMIT_UNCERTAIN"});}return originalSave(candidate);};
 let error;try{await withProviders(async o=>{
  calls++;prompts.push(o.prompt);if(inspectEvidence){const manifest=JSON.parse(fs.readFileSync(o.task.planningManifest.path,'utf8'));assert.equal(store.hash(JSON.stringify(manifest)),o.task.planningManifest.digest);if(o.task.discovery?.pending){assert.ok(o.instructions.includes(JSON.stringify(manifest)),'planning receives complete manifest directly');assert.throws(()=>providers.reviewManifestText(o,o.task.planningManifest.path),/No authorized/);}else assert.deepEqual(JSON.parse(providers.reviewManifestText(o,o.task.planningManifest.path)),manifest);for(const source of manifest.recovery.sources)assert.equal(core.recoveryDigest(source.text),source.sourceDigest);for(const f of manifest.recovery.findings){const source=manifest.recovery.sources.find(s=>s.kind===f.kind&&s.reference===f.reference);assert.equal(core.recoveryDigest(source.text.slice(f.start,f.end)),f.evidenceDigest);}}const r=o.task.upstreamRecovery,a=r?.attempts.at(-1);assert.ok(r,'round must be committed before provider call');assert.equal(store.load(t.id).upstreamRecovery.attempts.at(-1).receipts.at(-1).status,'running');
  const attempt={provider:'stub',at:new Date().toISOString(),sideEffects:false,status:'running',session:crypto.randomUUID()};o.task.attempts.push(attempt);store.save(o.task);
  if(availability){attempt.status='failed';attempt.failure='provider_unavailable';store.save(o.task);throw new Error('service unavailable');}
  if(toolDefer){attempt.status='deferred';store.save(o.task);throw new guidance.DeferredQuestion('/defer');}
  if(providerError)return {is_error:true,text:'provider failure',provider:'stub',session:'failed'};
  if(o.task.discovery?.pending){
   roles.push(o.task.discovery.selection.name);const name='_bmad-output/specs/recovery.md',full=path.join(t.project,name);fs.mkdirSync(path.dirname(full),{recursive:true});const narrative='Root cause revision '+calls;fs.writeFileSync(full,narrative);
   if(mutateSource)fs.writeFileSync(path.join(t.project,'value.cjs'),'unauthorized');
   attempt.status='completed';store.save(o.task);return {provider:'stub',session:attempt.session,text:'x'.repeat(resultPadding)+'\n@@ARTIFACT@@ '+JSON.stringify({sourceDigest:invalid==='digest'?'0'.repeat(64):a.snapshot,manifestDigest:a.manifestDigest,ownerDecisions:ownerQuestions||(owner?['Which product scope should change?']:[]),dispositions:r.findings.slice(omit?1:0).map(f=>({id:invalid==='id'?'invented':f.id,status:a.index<=failAttempts?'unresolved':'resolved',artifact:invalid==='artifact'?'outside.md':name,evidence:narrative}))})};
  }
  const plan={ready:!breakGroom,reason:groomReason||'Evidence supports bounded revision',size:2,files:['value.cjs','value.test.cjs'],testFiles:['value.test.cjs'],acceptance:['value one'],testCommand:['node','value.test.cjs'],checkCommand:['node','value.test.cjs'],findingIds:r.findings.map(f=>f.id),rootCauseReviewed:true,nativeReady:true};
  attempt.status='completed';store.save(o.task);return {provider:'stub',session:attempt.session,text:'@@ARTIFACT@@ '+JSON.stringify(plan)};
 },async()=>{try{await w.dispatch({type:'advance'});}catch(e){error=e;if(!availability&&!mutateSource&&!fault&&!toolDefer&&!qaChanged&&!providerError)throw e;}});}finally{store.save=originalSave;}
 return {t,w,calls,qa,scope,prompts,roles,error,injected};
}
for(const failAttempts of [0,1,2])test('upstream full driver succeeds on attempt '+(failAttempts+1)+' from third QA and preserves cycle gates',async()=>{
 const s=await upstreamScenario({failAttempts});try{const t=s.w.snapshot().task;assert.equal(s.qa,1);assert.equal(t.stage,'tests');assert.equal(t.cycleRework,0);assert.equal(t.rework,3);assert.equal(t.upstreamRecovery.state,'resumed');assert.equal(t.upstreamRecovery.attempts.length,failAttempts+1);assert.equal(s.scope,1);assert.equal(t.regrooms[0].recoveryId,t.upstreamRecovery.id);assert.ok(s.roles.some(x=>x.endsWith('architect')));assert.ok(s.roles.some(x=>x.endsWith('analyst')));assert.equal(t.baseline.digest,s.t.baseline.digest);assert.equal(t.acceptance,undefined);
 const validation=t.upstreamRecovery.attempts.at(-1).receipts.filter(x=>x.phase.startsWith('groom'));assert.equal(validation.length,2);assert.notEqual(validation[0].session,validation[1].session);assert.equal(validation[0].inputDigest,validation[1].inputDigest);
 for(let i=0;i<3;i++)core.recordReview(t,{verdict:'REQUEST_CHANGES',is_error:false,invocation:crypto.randomUUID(),snapshot:'a'.repeat(64),result:'Still unresolved'});assert.equal(t.rework,6);assert.equal(t.upstreamRecovery.state,'human_required');assert.equal(t.upstreamRecovery.humanReason,'second development cycle exhausted');
 }finally{await s.w.close();}
});
for(const options of [{failAttempts:3},{breakGroom:true},{omit:true}])test('upstream unresolved evidence exhausts exactly three attempts '+JSON.stringify(options),async()=>{const s=await upstreamScenario(options);try{const t=s.w.snapshot().task;assert.equal(t.upstreamRecovery.state,'human_required');assert.equal(t.upstreamRecovery.attempts.length,3);assert.equal(t.cycleRework,3);assert.equal(s.scope,0);assert.equal(t.regrooms.length,0);}finally{await s.w.close();}});
for(const options of [{owner:true},{decline:true}])test('upstream real owner outcome stops immediately '+JSON.stringify(options),async()=>{const s=await upstreamScenario(options);try{assert.equal(s.w.snapshot().recovery.state,'human_required');assert.equal(s.w.snapshot().recovery.consumed,1);assert.equal(s.w.snapshot().task.cycleRework,3);}finally{await s.w.close();}});
for(const hardReason of ['safety','uncertain_effects','owner_decision'])test('upstream hard QA halt never dispatches planning '+hardReason,async()=>{const s=await upstreamScenario({hardReason});try{assert.equal(s.calls,0);assert.equal(s.w.snapshot().recovery,null);assert.equal(s.w.snapshot().task.cycleRework,3);}finally{await s.w.close();}});
test('upstream unavailable provider retains slot and source mutation requires reconciliation',async()=>{
 for(const options of [{availability:true},{mutateSource:true}]){const s=await upstreamScenario(options);try{const state=s.w.snapshot();assert.equal(state.recovery.consumed,1);assert.equal(state.recovery.state,options.availability?'provider_unavailable':'reconciliation_required');assert.equal(state.task.cycleRework,3);await assert.rejects(s.w.dispatch({type:'regroom',note:'Attempt bypass'}));}finally{await s.w.close();}}
});

test('upstream scope defer retains receipts; reopening approves without any provider replay',async()=>{
 const s=await upstreamScenario({scopeDefer:true});let reopened;try{assert.equal(s.w.snapshot().recovery.state,'awaiting_owner');const initial=s.w.snapshot();await s.w.close();reopened=open(s.t,{question:async p=>{assert.equal(p.authority.purpose,'approve_scope');return 'yes';}});await withProviders(()=>assert.fail('completed planning replayed'),()=>reopened.dispatch({type:'advance'}));assert.equal(reopened.snapshot().task.stage,'tests');assert.equal(reopened.snapshot().recovery.consumed,1);assert.equal(initial.task.rework,3);}finally{await (reopened||s.w).close();}
});
for(const changed of ['value.cjs','_bmad-output/specs/recovery.md'])test('upstream reopen rejects stale completed phase input '+changed,async()=>{const s=await upstreamScenario({scopeDefer:true});let reopened;try{await s.w.close();fs.appendFileSync(path.join(s.t.project,changed),'\nexternal change');reopened=open(s.t);await withProviders(()=>assert.fail('stale evidence dispatched'),async()=>{await assert.rejects(reopened.dispatch({type:'advance'}),/changed|Reconcile/);});assert.equal(reopened.snapshot().task.cycleRework,3);assert.equal(reopened.snapshot().recovery.state,'reconciliation_required');}finally{await (reopened||s.w).close();}});
for(const stage of ['reservation','role completion','first groom','second groom','approval','cycle reset'])test('upstream committed failure closes and preserves '+stage,async()=>{
 const match=t=>{const r=t.upstreamRecovery,p=r?.attempts.at(-1)?.receipts.at(-1);return stage==='reservation'?p?.phase.startsWith('role:')&&p.status==='running':stage==='role completion'?p?.phase.startsWith('role:')&&p.status==='complete':stage==='first groom'?p?.phase==='groom:1'&&p.status==='complete':stage==='second groom'?p?.phase==='groom:2'&&p.status==='complete':stage==='approval'?p?.phase==='scope'&&p.status==='complete':r?.state==='resumed';};
 const s=await upstreamScenario({fault:{match,after:true}});try{assert.equal(s.injected,true);assert.equal(s.error.code,'COMMIT_UNCERTAIN');assert.equal(s.w.snapshot().closed,true);const saved=store.load(s.t.id);assert.equal(saved.upstreamRecovery.attempts.length,1);assert.equal(saved.rework,3);assert.equal(saved.cycleRework,stage==='cycle reset'?0:3);}finally{await s.w.close();}
 const reopened=open(s.t);try{if(stage==='reservation'){assert.equal(reopened.snapshot().task.needsReconcile,true);await withProviders(()=>assert.fail('unknown provider replay'),()=>assert.rejects(reopened.dispatch({type:'advance'})));await reopened.dispatch({type:'reconcile',note:'Inspected interrupted upstream phase; no completion established'});assert.equal(reopened.snapshot().task.upstreamRecovery.attempts[0].failure.startsWith('Interrupted'),true);}else assert.equal(reopened.snapshot().recovery.consumed,1);}finally{await reopened.close();}
});
test('upstream typed budget third QA starts recovery while legacy untyped halt stays human',async()=>{for(const options of [{hardReason:'budget'},{qaVerdict:'HALT_REWORK'}]){const s=await upstreamScenario(options);try{assert.equal(s.w.snapshot().task.stage,options.hardReason?'tests':'discovery');assert.equal(s.calls>0,Boolean(options.hardReason));}finally{await s.w.close();}}});
for(const [evidence,expected] of [['Storage invariant contract',['architect']],['UI flow accessibility layout',['ux-designer']],['Unclassified symptom',['analyst']],['Storage UI ambiguous acceptance',['architect','ux-designer','analyst']]])test('upstream installed routing '+expected.join('+'),async()=>{const s=await upstreamScenario({evidence});try{assert.equal(s.w.snapshot().task.stage,'tests');assert.deepEqual(s.w.snapshot().task.upstreamRecovery.attempts[0].roles,expected);assert.equal(s.roles.length,expected.length);}finally{await s.w.close();}});
test('upstream missing mandatory role is a configuration blocker',async()=>{const original=discovery.context;discovery.context=(project,selection)=>{const value=original(project,selection);if(selection.kind==='catalog')value.agents=Object.fromEntries(Object.entries(value.agents).filter(([key])=>!key.endsWith('architect')));return value;};let s;try{s=await upstreamScenario();assert.equal(s.calls,0);assert.equal(s.w.snapshot().recovery.state,'human_required');assert.match(s.w.snapshot().recovery.humanReason,/configuration blocker/);}finally{discovery.context=original;await s?.w.close();}});
test('upstream CLI and bound adapter reopen the same detached snapshot and slot',async()=>{const s=await upstreamScenario({scopeDefer:true});await s.w.close();const cli=engine.createWorkflow({project:s.t.project,resume:s.t.id});const first=cli.snapshot();await cli.close();const telegram=engine.createWorkflow({project:s.t.project,resume:s.t.id,boundTask:true});try{const second=telegram.snapshot();assert.deepEqual(first.recovery,second.recovery);assert.deepEqual(first.task,second.task);second.recovery.consumed=99;assert.equal(telegram.snapshot().recovery.consumed,1);assert.throws(()=>open(s.t),/Another router owns this project/);}finally{await telegram.close();}});
test('upstream counter cannot be replenished by owner manual regroom after exhaustion',async()=>{const s=await upstreamScenario({failAttempts:3});try{const before=s.w.snapshot().task.upstreamRecovery;await s.w.dispatch({type:'regroom',note:'Owner requests revised scope after inspecting exhaustion',ownerResolution:{taskId:s.t.id,expectedRevision:s.w.snapshot().task.revision,commandId:crypto.randomUUID()}});const after=s.w.snapshot().task;assert.deepEqual({...after.upstreamRecovery,state:before.state},before);assert.equal(after.cycleRework,0);assert.equal(after.rework,3);assert.equal(core.recoveryEligible(after),false);}finally{await s.w.close();}});

test('upstream actual second-cycle third QA terminally escalates without dispatching another role',async()=>{
 const s=await upstreamScenario();await s.w.close();const t=store.load(s.t.id);
 for(let i=0;i<2;i++)core.recordReview(t,{verdict:'REQUEST_CHANGES',is_error:false,invocation:crypto.randomUUID(),snapshot:store.snapshot(t.project).digest,result:'Second-cycle defect'});
 t.stage='qa';t.green={exit:0,snapshot:store.snapshot(t.project).digest};store.save(t);
 const w=open(t,{qaCommand:async argv=>{fs.writeFileSync(argv[2],JSON.stringify({is_error:false,verdict:'REQUEST_CHANGES',result:'Third second-cycle rejection'}));return {exit:3};}});
 try{await withProviders(()=>assert.fail('second automatic recovery round'),()=>w.dispatch({type:'advance'}));const state=w.snapshot();assert.equal(state.task.rework,6);assert.equal(state.task.cycleRework,3);assert.equal(state.recovery.state,'human_required');assert.equal(state.recovery.consumed,1);assert.equal(state.task.regrooms.length,1);}finally{await w.close();}
});
test('upstream stale reservation save closes workflow and does not dispatch provider',async()=>{
 const s=await upstreamScenario({fault:{match:t=>t.upstreamRecovery?.attempts.at(-1)?.receipts.at(-1)?.status==='running',after:false,code:'STALE_TASK_REVISION'}});
 try{assert.equal(s.error.code,'STALE_TASK_REVISION');assert.equal(s.w.snapshot().closed,true);assert.equal(s.calls,0);assert.equal(store.load(s.t.id).upstreamRecovery.attempts.length,1);}finally{await s.w.close();}
});
for(const invalid of ['id','artifact','digest'])test('upstream fabricated resolution never resumes '+invalid,async()=>{const s=await upstreamScenario({invalid});try{assert.equal(s.w.snapshot().recovery.state,'human_required');assert.equal(s.w.snapshot().task.cycleRework,3);assert.equal(s.w.snapshot().recovery.consumed,3);assert.equal(s.scope,0);}finally{await s.w.close();}});
test('upstream no-effects permission pause retains the occupied attempt and interruption event',async()=>{const s=await upstreamScenario({toolDefer:true});try{const state=s.w.snapshot();assert.equal(state.recovery.state,'awaiting_owner');assert.equal(state.recovery.consumed,1);assert.equal(state.task.upstreamRecovery.attempts[0].receipts[0].events[0].status,'paused');assert.equal(state.task.cycleRework,3);}finally{await s.w.close();}});
test('upstream changed QA snapshot is never accepted and provider errors never become resolution',async()=>{for(const options of [{qaChanged:true},{providerError:true}]){const s=await upstreamScenario(options);try{const t=s.w.snapshot().task;assert.equal(t.cycleRework,options.qaChanged?2:3);if(options.qaChanged){assert.equal(s.calls,0);assert.equal(t.upstreamRecovery,undefined);}else{assert.equal(t.upstreamRecovery.state,'reconciliation_required');assert.equal(t.regrooms.length,0);}}finally{await s.w.close();}}});

// Native-review re-derivation: producer-shaped local provider evidence only.
async function resumeUpstream(o){
 const a=o.task.upstreamRecovery.attempts.at(-1),r=o.task.upstreamRecovery,session=crypto.randomUUID();
 const attempt={provider:'stub',at:new Date().toISOString(),sideEffects:false,status:'running',session};o.task.attempts.push(attempt);store.save(o.task);
 let value;if(o.task.discovery?.pending){const artifact='_bmad-output/specs/recovery.md',full=path.join(o.project,artifact),evidence='Audited resumed narrative '+session;fs.mkdirSync(path.dirname(full),{recursive:true});fs.writeFileSync(full,evidence);value={sourceDigest:a.snapshot,manifestDigest:a.manifestDigest,ownerDecisions:[],dispositions:r.findings.map(f=>({id:f.id,status:'resolved',artifact,evidence}))};}else value={ready:true,reason:'Audited scope',size:2,files:['value.cjs','value.test.cjs'],testFiles:['value.test.cjs'],acceptance:['value one'],testCommand:['node','value.test.cjs'],checkCommand:['node','value.test.cjs'],findingIds:r.findings.map(f=>f.id),rootCauseReviewed:true,nativeReady:true};
 attempt.status='completed';store.save(o.task);return {provider:'stub',session,text:'@@ARTIFACT@@ '+JSON.stringify(value)};
}
for(const mode of ['availability','toolDefer'])test('rederive V2 close reopen successful same-phase resume '+mode,async()=>{
 const s=await upstreamScenario({[mode]:true});let w;try{const before=s.w.snapshot();await s.w.close();w=open(s.t,{question:async()=> 'yes'});await withProviders(resumeUpstream,()=>w.dispatch({type:'advance'}));const after=w.snapshot();assert.equal(after.task.stage,'tests');assert.equal(after.recovery.consumed,1);const p=after.task.upstreamRecovery.attempts[0].receipts[0];assert.equal(p.id,before.task.upstreamRecovery.attempts[0].receipts[0].id);assert.equal(p.events.length,1);assert.equal(after.task.upstreamRecovery.attempts[0].id,before.task.upstreamRecovery.attempts[0].id);}finally{await (w||s.w).close();}
});
test('rederive B10 third QA crash then source edit cannot establish a fresh baseline',async()=>{
 const s=await upstreamScenario({fault:{match:t=>t.upstreamRecovery?.state==='pending'&&t.upstreamRecovery.attempts.length===0,after:true}});await s.w.close();fs.appendFileSync(path.join(s.t.project,'value.cjs'),'\nexternal edit');const w=open(s.t);try{await withProviders(()=>assert.fail('stale source dispatched'),()=>assert.rejects(w.dispatch({type:'advance'}),/snapshot changed/));assert.equal(w.snapshot().task.cycleRework,3);assert.equal(w.snapshot().recovery.consumed,0);}finally{await w.close();}
});
for(const mutation of ['missing provider','wrong session','duplicate provider','missing audit','foreign audit','tampered groom'])test('rederive B9 reopen rejects '+mutation,async()=>{
 const s=await upstreamScenario();await s.w.close();const t=store.load(s.t.id),a=t.upstreamRecovery.attempts[0],p=a.receipts[0];
 if(mutation==='missing provider')p.providerIndexes=[];
 if(mutation==='wrong session')p.session=crypto.randomUUID();
 if(mutation==='duplicate provider')p.providerIndexes.push(p.providerIndexes[0]);
 if(mutation==='missing audit')p.eventIndexes=[];
 if(mutation==='foreign audit')p.eventIndexes=[a.receipts[1].eventIndexes[0]];
 if(mutation==='tampered groom'){const q=a.receipts.find(p=>p.phase==='groom:1'),plan=core.parseArtifact(q.result);plan.ready=false;q.result='@@ARTIFACT@@ '+JSON.stringify(plan);q.resultDigest=core.recoveryDigest(q.result);}
 store.save(t);assert.throws(()=>open(t),/recovery|provenance|audit|Readiness|scope/i);
});
test('rederive B11 exact pre-QA passing checks archived with prior gates',async()=>{const s=await upstreamScenario();try{assert.deepEqual(s.w.snapshot().task.regrooms[0].green,s.t.green);}finally{await s.w.close();}});
test('rederive B12 owner resolves exhausted hold without replenishing round',async()=>{const s=await upstreamScenario({failAttempts:3});try{const before=s.w.snapshot();assert.equal(before.recovery.handoff.findings.length,before.task.upstreamRecovery.findings.length);await assert.rejects(s.w.dispatch({type:'regroom',note:'model invented decision'}));const op={type:'regroom',note:'Owner chooses narrower acceptance scope',ownerResolution:{taskId:before.task.id,expectedRevision:before.task.revision,commandId:crypto.randomUUID()}};const next=await s.w.dispatch(op);assert.equal(next.task.stage,'groom');assert.equal(next.task.cycleRework,0);assert.equal(next.recovery.consumed,3);assert.equal(next.recovery.state,'resumed');assert.equal(next.task.upstreamRecovery.humanReason,before.task.upstreamRecovery.humanReason);assert.equal((await s.w.dispatch(op)).duplicate,true);assert.equal(core.recoveryEligible(next.task),false);}finally{await s.w.close();}});

test('rederive B12 explicit CLI owner regroom uses same bound resolution path',async()=>{const s=await upstreamScenario({failAttempts:3});await s.w.close();const t=store.load(s.t.id);delete t.identity;store.save(t);const w=open(t);try{const r=await w.dispatch({type:'input',text:'/regroom Owner selects smaller scope'});assert.equal(r.task.stage,'groom');assert.equal(r.recovery.consumed,3);assert.equal(r.task.regrooms.at(-1).ownerResolution.taskId,t.id);assert.equal(r.task.upstreamRecovery.humanReason,t.upstreamRecovery.humanReason);}finally{await w.close();}});

for(const halt of [false,true])test('rederive B12 old owner resolution cannot clear new cycle hold '+halt,async()=>{const s=await upstreamScenario({failAttempts:3});try{let before=s.w.snapshot();await s.w.dispatch({type:'regroom',note:'Owner selected narrower scope',ownerResolution:{taskId:s.t.id,expectedRevision:before.task.revision,commandId:crypto.randomUUID()}});const t=s.w.snapshot().task;t.stage='qa';t.groom={ready:true};for(let i=0;i<(halt?1:3);i++)core.recordReview(t,{verdict:halt?'HALT_REWORK':'REQUEST_CHANGES',...(halt?{haltReason:'safety'}:{}),invocation:crypto.randomUUID(),snapshot:'a'.repeat(64),result:'New cycle blocker'});core.syncRecovery(t);assert.equal(t.upstreamRecovery.state,'human_required');assert.equal(core.ownerRecoveryResolved(t),false);assert.equal(core.recoveryEligible(t),false);assert.equal(t.upstreamRecovery.attempts.length,3);}finally{await s.w.close();}});

for(const failAttempts of [0,2])test('rederive2 B10 many findings complete all phases without amplified owner context attempt '+(failAttempts+1),async()=>{
 const evidence=Array.from({length:30},(_,i)=>'Storage race '+i+': '+'x'.repeat(1536));
 const s=await upstreamScenario({evidence,failAttempts});try{const state=s.w.snapshot();assert.equal(state.task.stage,'tests');assert.equal(state.task.rework,3);assert.equal(state.task.reviews.length,3);assert.equal(state.recovery.consumed,failAttempts+1);
 const scope=state.task.upstreamRecovery.attempts.at(-1).receipts.at(-1);assert.ok(JSON.stringify(scope.ownerEvidence.context).length<60000);assert.ok(JSON.stringify(state.recovery).length<400000);await s.w.close();const reopened=open(s.t);try{assert.equal(reopened.snapshot().task.stage,'tests');}finally{await reopened.close();}
 }finally{await s.w.close();}
});

for(const resultPadding of [300001,280000])test('rederive2 B10 capacity preserves settled evidence or oversized provider result '+resultPadding,async()=>{
 const s=await upstreamScenario({resultPadding,failAttempts:2,evidence:'Storage UI ambiguous acceptance'});try{const state=s.w.snapshot();assert.equal(state.task.rework,3);assert.equal(state.task.reviews.length,3);assert.equal(state.recovery.state,'human_required');assert.match(state.recovery.humanReason,/capacity/);assert.equal(state.task.cycleRework,3);assert.equal(s.scope,0);assert.ok(JSON.stringify(state.task.upstreamRecovery).length<=core.RECOVERY_LIMIT);assert.ok(state.task.phaseResults?.some(p=>p.stage==='upstream_capacity'&&p.result.length>300000)||state.task.upstreamRecovery.attempts.some(a=>a.receipts.some(p=>p.status==='complete'&&p.result.length>280000)));await s.w.close();const reopened=open(s.t);try{assert.equal(reopened.snapshot().recovery.state,'human_required');}finally{await reopened.close();}}finally{await s.w.close();}
});

test('rederive2 B10 actual native manifest reader serves grooms and planning receives full bound evidence',async()=>{const s=await upstreamScenario({inspectEvidence:true,evidence:Array.from({length:30},(_,i)=>'Storage race '+i+': '+'x'.repeat(1500))});try{assert.equal(s.w.snapshot().task.stage,'tests');}finally{await s.w.close();}});
test('rederive2 B10 compact owner evidence digest cannot be rewritten on reopen',async()=>{const s=await upstreamScenario();await s.w.close();const t=store.load(s.t.id),p=t.upstreamRecovery.attempts.at(-1).receipts.at(-1);p.ownerEvidence.context.upstreamRecovery.evidenceDigest='0'.repeat(64);p.ownerEvidence.authority.contextDigest=core.recoveryDigest(p.ownerEvidence.context);store.save(t);assert.throws(()=>open(s.t),/owner recovery context changed/);});

test('rederive2 B10 exhausted interruption field holds before consuming another owner question',async()=>{const s=await upstreamScenario({scopeDefer:true});await s.w.close();const t=store.load(s.t.id),p=t.upstreamRecovery.attempts[0].receipts.at(-1);p.events=Array.from({length:99},()=>({status:'paused',at:new Date().toISOString(),reason:'Owner deferred scope approval'}));store.save(t);let asks=0;const w=open(t,{question:async()=>{asks++;return '/defer';}});try{await withProviders(()=>assert.fail('completed phase replayed'),()=>w.dispatch({type:'advance'}));assert.equal(w.snapshot().recovery.state,'human_required');assert.match(w.snapshot().recovery.humanReason,/capacity/);assert.equal(asks,0);assert.equal(w.snapshot().task.upstreamRecovery.attempts[0].receipts.at(-1).events.length,99);}finally{await w.close();}});


test('review3 B10 maximum owner questions persist human stop and exact handoff without overflow',async()=>{
 const questions=Array.from({length:20},(_,i)=>('Question '+i+'? ').padEnd(2000,'x')),s=await upstreamScenario({ownerQuestions:questions});
 try{const state=s.w.snapshot();assert.equal(state.recovery.state,'human_required');assert.equal(state.recovery.consumed,1);assert.equal(s.calls,1);assert.equal(s.scope,0);assert.ok(state.recovery.humanReason.length<=10000);assert.deepEqual(state.recovery.handoff.ownerQuestions,questions);const p=state.task.upstreamRecovery.attempts[0].receipts[0];assert.deepEqual(core.parseArtifact(p.result).ownerDecisions,questions);await s.w.close();const reopened=open(s.t);try{assert.deepEqual(reopened.snapshot().recovery.handoff.ownerQuestions,questions);}finally{await reopened.close();}}finally{await s.w.close();}
});
test('review3 B10 exhausted failure prefix fits schema and retains complete failure',async()=>{
 const s=await upstreamScenario({breakGroom:true,groomReason:'x'.repeat(10000)});try{const state=s.w.snapshot();assert.equal(state.recovery.state,'human_required');assert.equal(state.recovery.consumed,3);assert.equal(state.recovery.humanReason.length,10000);assert.ok(state.task.upstreamRecovery.attempts.every(a=>a.failure.length===10000));await s.w.close();const reopened=open(s.t);try{assert.equal(reopened.snapshot().recovery.state,'human_required');}finally{await reopened.close();}}finally{await s.w.close();}
});
test('review3 B11 pageable handoff reconstructs exact role groom reconcile results and citations',async()=>{
 const s=await upstreamScenario({failAttempts:2});try{const state=s.w.snapshot(),json=JSON.stringify(state.recovery.handoff),pages=[];for(let at=0;at<json.length;at+=1000)pages.push(json.slice(at,at+1000));const handoff=JSON.parse(pages.join(''));for(const a of state.task.upstreamRecovery.attempts)for(const p of a.receipts){const actual=handoff.attempts.find(x=>x.id===a.id).receipts.find(x=>x.id===p.id);assert.equal(actual.result,p.result);assert.deepEqual(actual.resultSource,{collection:'upstreamRecovery.attempts',attemptId:a.id,receiptId:p.id});if(p.phase.startsWith('role:'))assert.deepEqual(core.parseArtifact(actual.result).dispositions,core.parseArtifact(p.result).dispositions);}assert.deepEqual(store.load(s.t.id).upstreamRecovery,state.task.upstreamRecovery);}finally{await s.w.close();}
});
test('review3 B11 interrupted capacity handoff exposes canonical phaseResults output',async()=>{const s=await upstreamScenario({resultPadding:300001});try{const state=s.w.snapshot(),source=state.task.phaseResults.find(p=>p.stage==='upstream_capacity'),p=state.recovery.handoff.attempts[0].receipts[0];assert.equal(p.result,source.result);assert.equal(p.resultDigest,source.resultDigest);assert.deepEqual(p.resultSource,{collection:'phaseResults',index:state.task.phaseResults.indexOf(source)});}finally{await s.w.close();}});
