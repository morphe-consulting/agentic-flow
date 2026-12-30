'use strict';
require('./isolate.cjs');
const test=require('node:test'),assert=require('node:assert/strict'),{spawnSync}=require('node:child_process');
const context=require('../terminal/context.cjs'),core=require('../terminal/core.cjs');
test('bounded context keeps original intent and both exact reasons across JSON reload',()=>{
 const t=core.newTask('/tmp','Build the requested story first','build');t.history=Array.from({length:100},(_,i)=>({role:'user',content:'old '+i+'x'.repeat(10000)}));
 t.groom={ready:false,passes:[{reason:'Code already implements retry; revise the premise.'},{reason:'Tests assert an incorrect provider limit.'}]};t.history.push({role:'user',content:'Why did both refuse?'});
 const out=context.project(JSON.parse(JSON.stringify(t)));assert.ok(out.length<=40000);const p=JSON.parse(out);assert.equal(p.id,t.id);assert.equal(p.originalIntent,t.prompt);assert.deepEqual(p.groom.passes,t.groom.passes);assert.match(out,/Why did both refuse/);assert.match(out,/\.json/);
});
test('continuation is standalone and never quoted, qualified, negated or a question',()=>{
 for(const s of ['proceed','Continue.','go ahead!'])assert.equal(context.isContinuation(s),true,s);
 for(const s of ['do not proceed','"proceed"','proceed?','continue if ready','please continue with the explanation','go ahead and deploy','can we proceed'])assert.equal(context.isContinuation(s),false,s);
});
test('only revised initial readiness refusal can recover, never integrity or rework stops',()=>{
 const t=core.newTask('/tmp','goal','build');Object.assign(t,{stage:'discovery',groom:{ready:false},readinessRefusal:true,preparation:{revised:true}});assert.equal(context.canRecover(t),true);
 for(const extra of [{cycleRework:3},{red:{exit:1}},{testWrite:{}},{needsReconcile:true},{reviews:[{verdict:'HALT_REWORK'}]},{readinessRefusal:false}])assert.equal(context.canRecover({...t,...extra}),false);
});
test('affirmative kickoff aliases exclude questions, quotations and negation',()=>{for(const s of ['build the story','please implement retry','I want to build a queue'])assert.ok(context.kickoff(s));for(const s of ['build it?','please implement if ready','I do not want to build it','build','\"build a queue\"','can you build this','build a queue if ready'])assert.equal(context.kickoff(s),null);});
test('legacy readiness refusal recovers only without execution evidence',()=>{const t={kind:'build',stage:'discovery',groom:{ready:false},preparation:{revised:true}};assert.equal(context.canRecover(t),true);assert.equal(context.canRecover({...t,pendingPhase:'tests'}),false);});
for(const scenario of ['guided-native-applied','guided-stale','guided-native-clean','guided-question-first','guided-raw','guided','guided-native','guided-legacy','guided-interrupted','guided-malformed','recovery','interrupted','denied','halt','three','integrity','scope','blind','success','decline','pending','completed','empty-discovery','qa-change','qa-delete'])test('conversation flow '+scenario,()=>{
 const r=spawnSync(process.execPath,[require.resolve('./continuity-flow.cjs'),scenario],{encoding:'utf8',timeout:180000});assert.equal(r.status,0,r.stdout+'\n'+r.stderr);
});

test('planning writes require explicit affirmative intent rather than topic mentions',()=>{
 for(const request of ['Do not change the story','I only want to discuss the requirements','Why did both refuse?','Should we revise the story?','"Revise the story"','He said revise the story','He asked me to update requirements','Maybe draft a spec','Do not change this; revise the story','Do not write code.','Explain the requirements'])assert.equal(context.isPlanningRequest(request),false,request);
 for(const request of ['Please revise the requirements to use 400.','Draft a story','Both reviews are right; revise the requirements to use 400.'])assert.equal(context.isPlanningRequest(request),true,request);
});

test('serialized context budgets escaped mandatory fields and retains newest artifact references',()=>{
 const t=core.newTask('/tmp','\u0001'.repeat(8000),'build');t.currentRequest='\u0002'.repeat(6000);t.discovery={artifacts:Object.fromEntries(Array.from({length:60},(_,i)=>['plans/story-'+i+'.md',{hash:'h'+i,kind:'file',mode:0}]))};
 const raw=context.project(t,{blind:true});assert.ok(raw.length<=40000,raw.length);const p=JSON.parse(raw);assert.ok(raw.includes('plans/story-59.md'));assert.ok(raw.includes('plans/story-0.md'));assert.equal(p.artifactManifest.total,60);assert.equal(p.artifactManifest.omitted,0);assert.ok(p.truncation.originalIntent);assert.ok(p.truncation.currentRequest);
});
test('reconciler refusal is visible even when both passes approve',()=>{
 const t=core.newTask('/tmp','intent','build');t.groom={ready:false,reason:'Reconciliation found incompatible test commands',passes:[{ready:true,reason:'A approved'},{ready:true,reason:'B approved'}]};assert.match(context.status(t),/incompatible test commands/);
});
test('owner-declined scope can recover after revision without resetting rework evidence',()=>{
 const t=core.newTask('/tmp','intent','build');Object.assign(t,{stage:'discovery',groom:{ready:true},ownerDeclined:true,preparation:{revised:true}});assert.equal(context.canRecover(t),true);assert.equal(context.canRecover({...t,reviews:[{verdict:'HALT_REWORK'}]}),false);
});
test('affirmative planning and kickoff can contain constraints and quoted replacement text',()=>{
 for(const s of ['Revise the story, do not implement anything','Revise the story to say "Do not retry 400"'])assert.equal(context.isPlanningRequest(s),true,s);
 for(const s of ['build a queue without sending anything','please implement a label "Do not send"'])assert.ok(context.kickoff(s),s);
 for(const s of ['Do not revise the story','"Revise the story"','He said revise the story','Should we revise the story?'])assert.equal(context.isPlanningRequest(s),false,s);
});
test('failed planning attachment is atomic and leaves a retryable task',()=>{
 const discovery=require('../terminal/discovery.cjs'),fs=require('node:fs'),os=require('node:os'),path=require('node:path');const dir=fs.mkdtempSync(path.join(os.tmpdir(),'continuity-attach-'));try{const t=core.newTask(dir,'goal','build');assert.throws(()=>discovery.attach(t));assert.equal(t.discovery,undefined);}finally{fs.rmSync(dir,{recursive:true,force:true});}
});

test('oversized artifact projection declares omissions and exposes only a review-safe manifest',()=>{
 const store=require('../terminal/store.cjs'),t=core.newTask('/tmp','intent','build');t.discovery={artifacts:Object.fromEntries(Array.from({length:3000},(_,i)=>['plans/'+String(i).padStart(4,'0')+'x'.repeat(80)+'.md',{hash:'a'.repeat(64),kind:'file',mode:0}])),events:[{changes:['plans/0000'+'x'.repeat(80)+'.md']}]};t.reviews=[{result:'SECRET REVIEW'}];t.sessions={claude:'SECRET SESSION'};
 const manifest=context.reviewManifest(t);t.planningManifest={path:'/safe/planning/requirements.json',digest:store.hash(JSON.stringify(manifest))};const text=context.project(t,{blind:true}),out=JSON.parse(text);assert.ok(text.length<=40000);assert.ok(out.artifactManifest.omitted>0);assert.equal(out.artifactManifest.total,3000);assert.equal(out.artifactManifest.path,t.planningManifest.path);assert.equal(out.truncation.artifacts,true);assert.ok(text.includes('plans/0000'));assert.ok(text.includes('plans/2999'));assert.ok(!JSON.stringify(manifest).includes('SECRET'));assert.ok(!text.includes('/tasks/'));assert.ok(!text.includes('SECRET'));
});

test('mixed question and explanatory text never authorize planning or kickoff',()=>{
 for(const text of ['build X? I am asking whether it is possible','please implement retry? I only want feasibility',"build John's X? I am asking whether it's possible"])assert.equal(context.kickoff(text),null,text);
 for(const text of ['Revise the story? I only want to discuss it.','Write a spec? I am asking about the process.'])assert.equal(context.isPlanningRequest(text),false,text);
 for(const text of ['Revise the story to say "Why retry?"','Revise the story, do not implement anything',"Revise the story to say 'Why retry?'"])assert.equal(context.isPlanningRequest(text),true,text);
 assert.ok(context.kickoff('build a label "Try again?"'));
});

test('guided protocol rejects unknown readiness and preserves exact decisions across reload',()=>{
 const g=require('../terminal/guidance.cjs'),t=core.newTask('/tmp','intent','build');
 assert.equal(g.parse('ready prose'),null);assert.equal(g.parse('@@GUIDANCE@@ {"status":"ready","summary":"ok","questions":[{}]}'),null);
 const q={id:'D1',question:'Choose the limit?',options:[{label:'400 (Recommended)',description:'Supported'},{label:'200',description:'Conservative'}]};
 g.record(t,'@@GUIDANCE@@ '+JSON.stringify({status:'decisions',summary:'Owner needed',questions:[q]}),{audited:true});assert.equal(g.action(t),'answer');assert.equal(g.answer(t,g.pending(t),''),null);assert.equal(g.answer(t,g.pending(t),'9'),null);g.answer(t,g.pending(t),'2');
 const saved=JSON.parse(JSON.stringify(t));assert.deepEqual(saved.decisions[0].answer.labels,['200']);assert.equal(g.action(saved),'apply');assert.match(g.render(q),/Supported/);assert.deepEqual(context.reviewManifest(saved).decisions,saved.decisions);
 saved.needsReconcile=true;assert.equal(g.action(saved),'reconcile');saved.needsReconcile=false;saved.stage='discovery';saved.cycleRework=3;assert.equal(g.action(saved),'regroom');
});
test('native question adapters preserve labels, persistence and secret refusal',async()=>{
 const g=require('../terminal/guidance.cjs'),p=require('../terminal/providers.cjs'),t=core.newTask('/tmp','intent');let saves=0,prompts=0;const qs=[{id:'native-id',question:'Choice?',options:[{label:'A',description:'alpha'},{label:'B',description:'beta'}]}];
 const selected=await g.native(t,'codex',qs,async q=>{prompts++;assert.match(q,/alpha/);return prompts===1?'':'2';},()=>saves++);assert.deepEqual(selected,{'native-id':['B']});assert.ok(saves>=2);assert.equal(t.nativeQuestions[0].answer.raw,'2');
 const o={project:'/tmp',tier:'hard',instructions:'',readOnly:true,abort:new AbortController(),question:async(provider,questions)=>{assert.equal(provider,'claude');return {[questions[0].id]:['B']};}};
 const opts=p.claudeOptions(o);assert.ok(opts.tools.includes('AskUserQuestion'));const result=await opts.canUseTool('AskUserQuestion',{questions:qs});assert.equal(result.updatedInput.answers['Choice?'],'B');
 await assert.rejects(()=>p.questions(o,'codex',[{...qs[0],isSecret:true}]),/Secret input/);
 assert.ok(!p.permissionDetails('Write',{file_path:'/tmp/draft.md',content:'PRIVATE BODY'}).includes('PRIVATE BODY'));
});

test('native answers survive fallback without repeat prompts and invalid batches never prompt',async()=>{
 const g=require('../terminal/guidance.cjs'),t=core.newTask('/tmp','intent','build'),q={id:'claude-1',question:'Select exact value',options:[{label:'A'},{label:'B'}]};let calls=0;
 await g.native(t,'claude',[q],async()=>{calls++;return '1';},()=>{});
 assert.deepEqual(await g.native(t,'codex',[{...q,id:'codex-id'}],async()=>{throw new Error('must reuse');},()=>{}),{'codex-id':['A']});assert.equal(calls,1);
 await assert.rejects(()=>g.native(t,'codex',[q,q],async()=>{throw new Error('must validate first');},()=>{}),/Duplicate/);
 await assert.rejects(()=>g.native(t,'codex',[{...q,isSecret:true}],async()=>{throw new Error('must not collect');},()=>{}),/Secret/);
 const holder={guidance:{answers:{}}};assert.equal(g.answer(holder,q,'x'.repeat(8001)),null);
});
test('auditing alone never applies decisions and malformed updates remain blocked',()=>{
 const g=require('../terminal/guidance.cjs'),t=core.newTask('/tmp','intent','build'),q={id:'D1',question:'Value?',options:[{label:'A',description:''}]},ready='@@GUIDANCE@@ '+JSON.stringify({status:'ready',summary:'Ready',questions:[]});
 g.record(t,'@@GUIDANCE@@ '+JSON.stringify({status:'decisions',summary:'Choose',questions:[q]}),{audited:true});g.record(t,ready,{audited:true});assert.equal(g.action(t),'answer','omitting an unanswered question cannot silently resolve it');g.answer(t,g.pending(t),'1');
 g.record(t,ready,{audited:true});assert.equal(g.action(t),'apply');assert.equal(t.decisions[0].appliedAt,undefined);
 g.record(t,'malformed',{audited:true,applied:t.decisions,evidence:{event:1}});assert.equal(t.decisions[0].appliedAt,undefined);
 g.record(t,ready,{audited:true,applied:t.decisions,evidence:{event:2,artifacts:{'draft.md':{hash:'verified'}}}});assert.ok(t.decisions[0].appliedAt);assert.equal(g.action(t),'groom');
});
test('execution questions retain exact evidence without creating planning writes',async()=>{
 const g=require('../terminal/guidance.cjs'),t=core.newTask('/tmp','intent','build');t.stage='implement';await g.native(t,'codex',[{id:'check',question:'Which diagnostic?',options:[]}],async()=> 'custom diagnostic',()=>{});assert.equal(g.action(t),'next');assert.equal(t.decisions[0].answer.raw,'custom diagnostic');
});

test('patch1 unresolved questions survive malformed output, replacement and reserved IDs',()=>{
 const g=require('../terminal/guidance.cjs'),protocol=(questions,status='decisions')=>'@@GUIDANCE@@ '+JSON.stringify({status,summary:'review',questions});
 for(const id of ['D1','constructor','toString','__proto__']){let t=core.newTask('/tmp','goal','build');const q={id,question:'Original?',options:[]};g.record(t,protocol([q]),{audited:true});assert.equal(g.pending(t)?.question,'Original?');g.record(t,'broken');g.record(t,protocol([{...q,question:'Replacement?'}]),{audited:true});g.record(t,protocol([],'ready'),{audited:true});t=JSON.parse(JSON.stringify(t));assert.equal(g.pending(t)?.question,'Original?');g.answer(t,g.pending(t),'400');assert.deepEqual(t.decisions[0].answer.labels,['400']);}
});
test('patch1 applied retained answers and literal numbers do not loop',()=>{
 const g=require('../terminal/guidance.cjs'),t=core.newTask('/tmp','goal','build'),q={id:'D1',question:'Limit?',options:[{label:'200'}]},p='@@GUIDANCE@@ '+JSON.stringify({status:'decisions',summary:'Reviewed',questions:[q]});g.record(t,p);g.answer(t,g.pending(t),'=400');assert.deepEqual(t.decisions[0].answer.labels,['400']);g.record(t,p,{audited:true,applied:t.decisions,evidence:{event:1}});assert.notEqual(g.action(t),'apply');assert.equal(g.unsynced(t),false);
});
test('patch1 native batches save all questions before prompting and generation bounds reuse',async()=>{
 const g=require('../terminal/guidance.cjs'),t=core.newTask('/tmp','goal','build'),qs=[{id:'__proto__',question:'A?',options:[]},{id:'B',question:'B?',options:[]}];t.nativeGeneration='one';let snapshot;
 await assert.rejects(g.native(t,'codex',qs,async()=>{assert.equal(snapshot.nativeQuestions.length,2);return '/discuss new requirement';},()=>{snapshot=JSON.parse(JSON.stringify(t));}),e=>e.code==='QUESTION_DEFERRED'&&e.command==='/discuss new requirement');
 assert.equal(g.pending(t).question,'A?');g.answer(t,g.pending(t),'  400  ');g.answer(t,g.pending(t),'500');assert.equal(t.decisions[0].answer.raw,'  400  ');
 let calls=0;await g.native(t,'codex',qs,async()=>{calls++;return '600';},()=>{});assert.equal(calls,0);t.nativeGeneration='two';const selected=await g.native(t,'codex',qs,async()=>{calls++;return '600';},()=>{});assert.equal(calls,2);assert.deepEqual(selected.__proto__,['600']);assert.ok(Object.hasOwn(selected,'__proto__'));assert.equal(t.decisions.length,4);
});
test('patch1 native prompt evidence is bounded newest and absent for no answers or blind reviews',()=>{
 const p=require('../terminal/providers.cjs'),t={id:'task',nativeGeneration:'new',nativeQuestions:[]};assert.equal(p.ownerAnswerPrompt({task:t,prompt:'original'}),'original');
 t.nativeQuestions=Array.from({length:40},(_,i)=>({generation:'new',question:{id:String(i),question:'Question '+i,options:[]},answer:{raw:'x'.repeat(8000),labels:['x'.repeat(8000)]}}));const result=p.ownerAnswerPrompt({task:t,prompt:'original'});assert.ok(result.length<12000);assert.match(result,/Question 39/);assert.match(result,/omitted/);assert.equal(p.ownerAnswerPrompt({task:t,prompt:'blind',fresh:true}),'blind');
});

test('patch1 real Codex RPC deferral returns the command and never falls back',async()=>{
 const fs=require('node:fs'),os=require('node:os'),path=require('node:path'),p=require('../terminal/providers.cjs'),g=require('../terminal/guidance.cjs');const dir=fs.mkdtempSync(path.join(os.tmpdir(),'guided-rpc-')),bin=path.join(dir,'fake-codex');const prior=process.env.EXECUTABLE_CODEX_BIN;
 fs.writeFileSync(bin,`#!${process.execPath}\nconst rl=require('node:readline').createInterface({input:process.stdin});rl.on('line',line=>{const m=JSON.parse(line);if(!m.method)return;if(m.method==='turn/interrupt')require('node:fs').writeFileSync(${JSON.stringify(path.join(dir,'interrupted'))},'yes');let result={};if(m.method==='account/read')result={account:{}};if(m.method==='model/list')result={data:[{model:'gpt-6-astra',supportedReasoningEfforts:[{reasoningEffort:'high'}]}]};if(m.method==='thread/start')result={thread:{id:'thread'}};if(m.method==='turn/start')result={turn:{id:'turn'}};if(m.id!==undefined)console.log(JSON.stringify({id:m.id,result}));if(m.method==='turn/start')console.log(JSON.stringify({id:999,method:'item/tool/requestUserInput',params:{threadId:'thread',turnId:'turn',questions:[{id:'A',question:'First?',options:[]},{id:'B',question:'Second?',options:[]}]}}));});`,{mode:0o700});process.env.EXECUTABLE_CODEX_BIN=bin;
 try{for(const command of ['/defer','/discuss new constraints','/exit']){fs.rmSync(path.join(dir,'interrupted'),{force:true});const t=core.newTask(dir,'goal','build');t.nativeGeneration=command;await assert.rejects(p.codex({project:dir,tier:'hard',readOnly:true,instructions:'',prompt:'request',abort:new AbortController(),sessionStarted:()=>{},output:()=>{},sideEffect:()=>{throw Error('question is not a side effect');},question:(provider,qs)=>g.native(t,provider,qs,async()=>command,()=>{})}),e=>e.code==='QUESTION_DEFERRED'&&e.command===command);assert.equal(t.nativeQuestions.length,2);assert.equal(g.pending(t).id,'A');assert.ok(fs.existsSync(path.join(dir,'interrupted')));}}finally{if(prior===undefined)delete process.env.EXECUTABLE_CODEX_BIN;else process.env.EXECUTABLE_CODEX_BIN=prior;fs.rmSync(dir,{recursive:true,force:true});}
});

test('patch1 deferred routed requests never invoke a fallback provider',async()=>{
 const p=require('../terminal/providers.cjs'),g=require('../terminal/guidance.cjs'),store=require('../terminal/store.cjs');const oldSave=store.save,oldCool=store.coolRead;store.save=()=>{};store.coolRead=()=>({});let fallback=0;try{const t=core.newTask('/tmp','goal','build');await assert.rejects(p.routed({task:t,prompt:'original',mode:'auto',tier:'hard',abort:new AbortController(),output:()=>{}},{claude:async()=>{throw new g.DeferredQuestion('/exit');},codex:async()=>{fallback++;}}),e=>e.code==='QUESTION_DEFERRED');assert.equal(fallback,0);assert.equal(t.attempts[0].status,'deferred');}finally{store.save=oldSave;store.coolRead=oldCool;}
});

test('duplicate Claude question text is rejected before any owner input',async()=>{
 const providers=require('../terminal/providers.cjs');let prompted=0;const options=providers.claudeOptions({project:'/tmp',tier:'hard',instructions:'',readOnly:true,abort:new AbortController(),question:async()=>{prompted++;return {one:['A'],two:['B']};}});
 await assert.rejects(()=>options.canUseTool('AskUserQuestion',{questions:[{id:'one',question:'Same text?',options:[{label:'A'}]},{id:'two',question:'Same text?',options:[{label:'B'}]}]}),/Duplicate Claude question text/);assert.equal(prompted,0);
});


test('QA1 readiness protocol must be the unique final nonblank line',()=>{
 const g=require('../terminal/guidance.cjs'),ready='@@GUIDANCE@@ '+JSON.stringify({status:'ready',summary:'Ready',questions:[]}),t=core.newTask('/tmp','goal','build');
 for(const text of [ready+'\nCorrection: NOT READY; an owner decision is unresolved',ready+'\n'+ready,ready+'\n  '+ready]){assert.equal(g.parse(text),null);g.record(t,text,{audited:true});assert.notEqual(g.action(t),'groom');}
 assert.equal(g.parse('Saved draft\n'+ready+'\n  \n').status,'ready');
 const q={id:'D1',question:'Choose?',options:[]};g.record(t,'@@GUIDANCE@@ '+JSON.stringify({status:'decisions',summary:'Choose',questions:[q]}));g.record(t,ready+'\nNOT READY',{audited:true});assert.equal(g.pending(t).id,'D1');assert.equal(t.guidance.status,'unknown');
});

test('QA1 successful real Codex RPC maps exact IDs, chosen labels and custom raw answers',async()=>{
 const fs=require('node:fs'),os=require('node:os'),path=require('node:path'),p=require('../terminal/providers.cjs'),g=require('../terminal/guidance.cjs');const dir=fs.mkdtempSync(path.join(os.tmpdir(),'guided-rpc-success-')),bin=path.join(dir,'fake-codex'),received=path.join(dir,'received.json');const prior=process.env.EXECUTABLE_CODEX_BIN;
 const qs=[{id:'__proto__',question:'Which label?',options:[{label:'First label',description:'first'},{label:'Exact second label',description:'second'}]},{id:'custom-id',question:'Custom constraint?',options:[]}];
 fs.writeFileSync(bin,`#!${process.execPath}\nconst rl=require('node:readline').createInterface({input:process.stdin}),send=m=>console.log(JSON.stringify(m));rl.on('line',line=>{const m=JSON.parse(line);if(m.id===999){require('node:fs').writeFileSync(${JSON.stringify(received)},JSON.stringify(m));send({method:'item/completed',params:{item:{type:'agentMessage',text:'Answers accepted'}}});send({method:'turn/completed',params:{turn:{status:'completed'}}});return;}if(!m.method)return;let result={};if(m.method==='account/read')result={account:{}};if(m.method==='model/list')result={data:[{model:'gpt-6-astra',supportedReasoningEfforts:[{reasoningEffort:'high'}]}]};if(m.method==='thread/start')result={thread:{id:'thread'}};if(m.method==='turn/start')result={turn:{id:'turn'}};if(m.id!==undefined)send({id:m.id,result});if(m.method==='turn/start')send({id:999,method:'item/tool/requestUserInput',params:{threadId:'thread',turnId:'turn',questions:${JSON.stringify(qs)}}});});`,{mode:0o700});process.env.EXECUTABLE_CODEX_BIN=bin;
 try{const t=core.newTask(dir,'goal','build'),inputs=['2','  Custom owner constraint  '];let saves=0;const result=await p.codex({project:dir,tier:'hard',readOnly:true,instructions:'',prompt:'request',abort:new AbortController(),sessionStarted:()=>{},output:()=>{},sideEffect:()=>{throw Error('question is not a write');},question:(provider,questions)=>{assert.equal(provider,'codex');assert.deepEqual(questions,qs);return g.native(t,provider,questions,async()=>inputs.shift(),()=>{saves++;});}});assert.match(result.text,/Answers accepted/);const response=JSON.parse(fs.readFileSync(received));assert.deepEqual(Object.keys(response.result.answers),['__proto__','custom-id']);assert.deepEqual(response.result.answers.__proto__,{answers:['Exact second label']});assert.deepEqual(response.result.answers['custom-id'],{answers:['  Custom owner constraint  ']});assert.equal(t.decisions[0].question.id,'__proto__');assert.equal(t.decisions[0].answer.raw,'2');assert.equal(t.decisions[1].answer.raw,'  Custom owner constraint  ');assert.equal(inputs.length,0);assert.ok(saves>=3);}finally{if(prior===undefined)delete process.env.EXECUTABLE_CODEX_BIN;else process.env.EXECUTABLE_CODEX_BIN=prior;fs.rmSync(dir,{recursive:true,force:true});}
});

test('QA2 bounded decisions declare omissions and point at the complete digest-bound manifest',()=>{
 const store=require('../terminal/store.cjs'),t=core.newTask('/tmp','goal','build');t.decisions=Array.from({length:20},(_,i)=>({question:{id:'D'+(i+1),question:'Choose '+i,options:[]},answer:{raw:'x'.repeat(8000),labels:['x'.repeat(8000)]}}));const manifest=context.reviewManifest(t);t.planningManifest={path:'/safe/planning/'+t.id+'/requirements.json',digest:store.hash(JSON.stringify(manifest))};const p=JSON.parse(context.project(t,{blind:true}));assert.equal(p.truncation.decisions,true);assert.equal(p.decisionManifest.total,20);assert.equal(p.decisionManifest.included,p.decisions?.length||0);assert.equal(p.decisionManifest.omitted,20-p.decisionManifest.included);assert.equal(p.decisionManifest.truncated,true);assert.equal(p.decisionManifest.digest,t.planningManifest.digest);assert.equal(p.decisionManifest.path,t.planningManifest.path);assert.ok(JSON.stringify(p).length<=40000);
});
test('QA2 fresh Claude Read retrieves only the exact current safe manifest',async()=>{
 const fs=require('node:fs'),os=require('node:os'),path=require('node:path'),store=require('../terminal/store.cjs'),providers=require('../terminal/providers.cjs'),dir=fs.mkdtempSync(path.join(os.tmpdir(),'guided-manifest-')),oldRoot=store.root;store.root=dir;
 try{const t=core.newTask(path.join(dir,'project'),'goal','build');fs.mkdirSync(t.project);t.decisions=Array.from({length:20},(_,i)=>({question:{id:'D'+i},answer:{raw:String(i).padStart(2,'0')+'x'.repeat(7998)}}));t.sessions={secret:'PRIVATE SESSION'};t.reviews=[{result:'PRIVATE REVIEW'}];const manifest=context.reviewManifest(t),file=path.join(dir,'planning',t.id,'requirements.json');store.atomic(file,manifest);t.planningManifest={path:file,digest:store.hash(JSON.stringify(manifest))};const o={task:t,project:t.project,tier:'hard',instructions:'',fresh:true,readOnly:true,reviewManifest:{...t.planningManifest},abort:new AbortController()},hook=providers.claudeOptions(o).hooks.PreToolUse[0].hooks[0];
 const allowed=await hook({tool_name:'Read',tool_input:{file_path:file}});assert.equal(allowed.hookSpecificOutput?.permissionDecision,'allow');assert.equal((await providers.claudeOptions(o).canUseTool('Read',{file_path:file})).behavior,'allow');const pages=[];let offset=1;while(offset!==null){const result=await hook({tool_name:'Read',tool_input:{file_path:file,offset,limit:7}});assert.equal(result.hookSpecificOutput.permissionDecision,'allow');assert.equal(result.hookSpecificOutput.updatedInput.limit,7);const page=JSON.parse(result.hookSpecificOutput.additionalContext.split('\n').at(-1));assert.equal(page.digest,t.planningManifest.digest);pages.push(page.content);offset=page.nextLine;}assert.ok(pages.length>1);const text=pages.join('\n'),decoded=JSON.parse(text);assert.equal(text,fs.readFileSync(file,'utf8'));assert.equal(decoded.decisions.length,20);assert.equal(decoded.decisions[0].answer.raw.length,8000);assert.equal(decoded.decisions[19].answer.raw,t.decisions[19].answer.raw);assert.ok(!text.includes('PRIVATE'));
 const denied=async(p)=>assert.equal((await hook({tool_name:'Read',tool_input:{file_path:p}})).hookSpecificOutput?.permissionDecision,'deny');await denied(path.join(dir,'tasks',t.id+'.json'));await denied(path.join(dir,'planning','other-task','requirements.json'));
 fs.writeFileSync(file,JSON.stringify({...manifest,currentRequest:'drift'}));await denied(file);assert.equal((await providers.claudeOptions(o).canUseTool('Read',{file_path:file})).behavior,'deny');store.atomic(file,manifest);const target=path.join(dir,'copy.json');fs.copyFileSync(file,target);fs.unlinkSync(file);fs.symlinkSync(target,file);await denied(file);assert.throws(()=>providers.reviewManifestText({...o,fresh:false},file));
 }finally{store.root=oldRoot;fs.rmSync(dir,{recursive:true,force:true});}
});

test('QA2 real Codex reader retrieves every long decision page and rejects unauthorized or changed manifests',async()=>{
 const fs=require('node:fs'),os=require('node:os'),path=require('node:path'),p=require('../terminal/providers.cjs'),store=require('../terminal/store.cjs'),dir=fs.mkdtempSync(path.join(os.tmpdir(),'manifest-rpc-')),bin=path.join(dir,'fake-codex'),received=path.join(dir,'received.jsonl'),oldRoot=store.root,prior=process.env.EXECUTABLE_CODEX_BIN;store.root=dir;
 try{const project=path.join(dir,'project');fs.mkdirSync(project);assert.equal(spawnSync('git',['init','-q'],{cwd:project}).status,0);fs.writeFileSync(path.join(project,'visible.txt'),'project data');const t=core.newTask(project,'goal','build');t.decisions=Array.from({length:20},(_,i)=>({question:{id:'D'+i,question:'Question '+i,options:[{label:'A',description:'first'},{label:'B',description:'second'}]},answer:{raw:'RAW'+i+'x'.repeat(7995),labels:['x'.repeat(8000)],at:'recorded'},appliedAt:'audited',applicationEvidence:{event:i}}));t.sessions={secret:'PRIVATE SESSION'};t.reviews=[{result:'PRIVATE REVIEW'}];const manifest=context.reviewManifest(t),file=path.join(dir,'planning',t.id,'requirements.json');store.atomic(file,manifest);const original=fs.readFileSync(file,'utf8');t.planningManifest={path:file,digest:store.hash(JSON.stringify(manifest))};const alias=path.join(dir,'alias.json');fs.symlinkSync(file,alias);const copy=path.join(dir,'copy.json');fs.writeFileSync(copy,original);
 const steps=[];for(let line=1;line<=original.split('\n').length;line+=300)steps.push({tool:'project_read',arguments:{path:file,line}});const pageCount=steps.length;assert.ok(pageCount>1);steps.push({tool:'project_files',arguments:{}},{tool:'project_read',arguments:{path:path.join(dir,'tasks',t.id+'.json')}},{tool:'project_read',arguments:{path:path.join(dir,'planning','other-task','requirements.json')}},{tool:'project_read',arguments:{path:alias}},{tool:'project_read',arguments:{path:file},mutate:'drift'},{tool:'project_read',arguments:{path:file},mutate:'symlink'});
 fs.writeFileSync(bin,`#!${process.execPath}\nconst fs=require('node:fs'),rl=require('node:readline').createInterface({input:process.stdin}),steps=${JSON.stringify(steps)},send=m=>console.log(JSON.stringify(m));let index=0;function next(){if(index===steps.length){send({method:'turn/completed',params:{turn:{status:'completed'}}});return;}const step=steps[index++];if(step.mutate==='drift')fs.writeFileSync(${JSON.stringify(file)},JSON.stringify({taskId:'wrong-task'}));if(step.mutate==='symlink'){fs.unlinkSync(${JSON.stringify(file)});fs.symlinkSync(${JSON.stringify(copy)},${JSON.stringify(file)});}send({id:1000+index,method:'item/tool/call',params:step});}rl.on('line',line=>{const m=JSON.parse(line);if(m.id>=1000){fs.appendFileSync(${JSON.stringify(received)},JSON.stringify(m)+'\\n');next();return;}if(!m.method)return;let result={};if(m.method==='account/read')result={account:{}};if(m.method==='model/list')result={data:[{model:'gpt-6-astra',supportedReasoningEfforts:[{reasoningEffort:'high'}]}]};if(m.method==='thread/start')result={thread:{id:'thread'}};if(m.method==='turn/start')result={turn:{id:'turn'}};if(m.id!==undefined)send({id:m.id,result});if(m.method==='turn/start')next();});`,{mode:0o700});process.env.EXECUTABLE_CODEX_BIN=bin;
 await p.codex({task:t,project,tier:'hard',readOnly:true,fresh:true,reviewManifest:{...t.planningManifest},instructions:'',prompt:'review',abort:new AbortController(),sessionStarted:()=>{},output:()=>{},sideEffect:()=>{throw Error('reader wrote');}});
 const responses=fs.readFileSync(received,'utf8').trim().split('\n').map(l=>JSON.parse(l).result),pages=responses.slice(0,pageCount).map(r=>{assert.equal(r.success,true);return JSON.parse(r.contentItems[0].text);});assert.equal(pages.at(-1).nextLine,null);assert.ok(pages.slice(0,-1).every(pg=>pg.nextLine>pg.line));assert.ok(pages.every(pg=>pg.digest===t.planningManifest.digest));const full=pages.map(pg=>pg.content).join('\n');assert.equal(full,original);assert.equal(JSON.parse(full).decisions.length,20);assert.deepEqual(JSON.parse(full).decisions,t.decisions);assert.ok(!full.includes('PRIVATE'));assert.equal(responses[pageCount].success,true);assert.match(responses[pageCount].contentItems[0].text,/visible.txt/);assert.ok(!responses[pageCount].contentItems[0].text.includes('requirements.json'));for(const r of responses.slice(pageCount+1))assert.equal(r.success,false);
 }finally{store.root=oldRoot;if(prior===undefined)delete process.env.EXECUTABLE_CODEX_BIN;else process.env.EXECUTABLE_CODEX_BIN=prior;fs.rmSync(dir,{recursive:true,force:true});}
});


test('QA2 long manifest references and escaped decision payloads remain within the complete context budget',()=>{
 const store=require('../terminal/store.cjs');for(const count of [4,8,12,20])for(const width of [1500,2000,8000]){const t=core.newTask('/tmp','intent\\'.repeat(1500),'build');t.currentRequest='current\\'.repeat(1200);t.decisions=Array.from({length:count},(_,i)=>({question:{id:'D'+i,question:'q'.repeat(width)},answer:{raw:'\\'.repeat(width),labels:['x'.repeat(width)]}}));t.planningManifest={path:'/safe/'+('long\\'.repeat(1000))+'/requirements.json',digest:store.hash(JSON.stringify(context.reviewManifest(t)))};const raw=context.project(t,{blind:true}),out=JSON.parse(raw);assert.ok(raw.length<=40000,raw.length);assert.equal(out.decisionManifest.total,count);assert.equal(out.truncation.decisions,true);assert.equal(out.decisionManifest.truncated,true);assert.ok(out.artifactManifest.path);assert.ok(out.decisionManifest.path);}
});

test('QA2 both manifest references fit beside a nearly full decision projection',()=>{
 const store=require('../terminal/store.cjs'),t={id:'1'.repeat(36),project:'/'+'p'.repeat(1900),kind:'build',stage:'groom',prompt:'x'.repeat(7900),currentRequest:'y'.repeat(5900),decisions:Array.from({length:5},(_,i)=>({question:{id:'D'+i,question:'q'.repeat(100),options:[]},answer:{raw:'a'.repeat(2000),labels:['b'.repeat(2000)]}}))};t.planningManifest={path:'/'+'m'.repeat(1900),digest:store.hash(JSON.stringify(context.reviewManifest(t)))};const raw=context.project(t,{blind:true});assert.ok(raw.length<=40000,raw.length);assert.equal(JSON.parse(raw).truncation.decisions,true);
});
