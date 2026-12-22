'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),os=require('node:os'),path=require('node:path'),{spawnSync}=require('node:child_process');
if(process.argv[2]==='fixture'){
 const fixture=process.argv[3],scenario=process.argv[4],structured=process.argv[5]==='structured';process.argv[2]=scenario;
 const Module=require('node:module'),load=Module._load,records=[],prompts=[],promptIds=new Set(),dispatchTypes=[];
 Module._load=function(name,parent,...rest){const value=load.call(this,name,parent,...rest);
 if(name.endsWith('/engine.cjs'))return {...value,createWorkflow(options){const question=options.ports?.question;let instance;instance=value.createWorkflow({...options,ports:{...options.ports,question:(q,...args)=>{
  assert.equal(typeof q.id,'string');assert.ok(!promptIds.has(q.id));promptIds.add(q.id);assert.ok(['input','approval','decision'].includes(q.kind));assert.ok(Array.isArray(q.options));assert.ok(Object.hasOwn(q,'taskId'));
  if(q.kind==='decision'){assert.ok(q.taskId);assert.ok(q.sourceId);if(q.sourceId==='D1')assert.deepEqual(q.options,[{label:'400',description:'Recommended supported limit'},{label:'200',description:'Conservative'}]);}
  if(q.sourceId==='scope-approval'){assert.ok(q.taskId);assert.ok(q.details.scope.acceptance.length);assert.ok(q.details.scope.files.length);assert.equal(q.details.scope.passes.length,2);assert.equal(q.details.manifest.taskId,q.taskId);assert.deepEqual(q.details.scope,instance.snapshot().task.groom);assert.deepEqual(q.details.manifest,require('../terminal/context.cjs').reviewManifest(instance.snapshot().task));}
  prompts.push({kind:q.kind,sourceId:q.kind==='decision'?q.sourceId:q.sourceId==='scope-approval'?q.sourceId:null,options:q.options,scope:q.details?.scope?{files:q.details.scope.files,acceptance:q.details.scope.acceptance}:null});return question(q,...args);
 }}});return instance;}};
 if(name==='../terminal/agent.cjs'){
  const original=value.main;return {...value,main:async(args,io)=>{
   const project=args[args.indexOf('--project')+1],resume=args.includes('--resume')?args[args.indexOf('--resume')+1]:undefined;
   if(!structured)await original(args,io);else{
    const w=require('../terminal/engine.cjs').createWorkflow({project,resume,ports:{question:q=>io.ask(q.text),output:s=>process.stdout.write(s),log:(...a)=>console.log(...a),qaCommand:io.qaCommand}});let deferred;
    try{while(true){const task=w.snapshot().task;const raw=deferred??await io.ask(`\n${task?task.id.slice(0,8)+' ['+task.stage+']':'agent'}> `);deferred=null;const line=raw.trim();if(line==='/exit')break;
     const command=line.match(/^\/(\w+)(?:\s+([\s\S]*))?$/);let op={type:'input',text:raw};
     if(command){const [,name,arg]=command;const types={next:'advance',new:'new',agent:'role',bmad:'workflow'};const type=types[name]||name;
      const fields={build:'text',discover:'text',discuss:'text',resume:'id',project:'path',regroom:'note',reconcile:'note',new:'text',role:'name'};
      if(type==='party'){const selection=require('../terminal/discovery.cjs').partySelection(arg||'');op={type:'party',...(selection.installed?{installed:true}:{}),...(selection.group?{group:selection.group}:{}),...(selection.mode?{mode:selection.mode}:{})};if(arg==='--installed')op={type:'party',installed:true};}else if(type==='workflow'){const [name,...text]=arg.split(' ');op={type:'workflow',name,text:text.join(' ')};}else if(fields[type]&&arg!==undefined)op={type,[fields[type]]:arg};else if(['groom','advance','loop','status','tasks','accept','decisions','refresh','apply','defer','agents','parties'].includes(type))op={type};
     }else if(require('../terminal/context.cjs').isContinuation(line)&&task?.kind==='build')op={type:'advance'};
     else if(require('../terminal/guidance.cjs').action(task)==='answer'&&!require('../terminal/context.cjs').isContinuation(line))op={type:'submit',text:raw};
     try{dispatchTypes.push(op.type);await w.dispatch(op);}catch(e){if(e.code==='QUESTION_DEFERRED')deferred=e.command;console.error(e.message);}
    }}finally{await w.close();}
   }
   const tasks=require('../terminal/store.cjs').list(fs.realpathSync(project));records.push(tasks.map(t=>({kind:t.kind,stage:t.stage,prompt:t.prompt,rework:t.rework,cycleRework:t.cycleRework,decisions:(t.decisions||[]).map(d=>({question:d.question,raw:d.answer.raw,labels:d.answer.labels,applied:!!d.appliedAt})),red:t.red?.exit,green:t.green?.exit,reviews:(t.reviews||[]).map(r=>r.verdict),sessions:t.sessions||{},needsReconcile:!!t.needsReconcile,pendingRequest:t.pendingRequest?.request||null,pendingPhase:t.pendingPhase||null,pendingPlanning:!!t.discovery?.pending,pendingQA:!!t.pendingQA,acceptance:t.acceptance||null})).sort((a,b)=>a.prompt.localeCompare(b.prompt)));
  }};
 }return value;};
 process.on('beforeExit',()=>{if(structured&&scenario==='roles-party-handoff'){assert.ok(dispatchTypes.includes('party'));assert.ok(dispatchTypes.includes('workflow'));}console.log('PARITY_RECORD '+JSON.stringify({records,prompts}));});const filename=path.join(__dirname,fixture),compiled=new Module(filename,module);compiled.filename=filename;compiled.paths=Module._nodeModulePaths(__dirname);compiled._compile(fs.readFileSync(filename,'utf8').replace('(async()=>','globalThis.__fixtureDone=(async()=>'),filename);globalThis.__fixtureDone.then(()=>{if(!process.exitCode)console.log('FIXTURE_ASSERTIONS_PASS');});return;
}
const tmp=fs.mkdtempSync(path.join(os.tmpdir(),'engine-flow-'));process.env.EXECUTABLE_STATE_DIR=path.join(tmp,'state');
const {createWorkflow}=require('../terminal/engine.cjs'),providers=require('../terminal/providers.cjs');const routedProvider=providers.routed;
(async()=>{const project=path.join(tmp,'project');fs.mkdirSync(project);spawnSync('git',['init',project]);let unblock,started;const ready=new Promise(r=>started=r);providers.classify=async()=> 'hard';providers.routed=async o=>{started();if(['ownership','cancel'].includes(process.argv[2]))await new Promise(r=>unblock=r);return {text:'hello',provider:'mock'};};
if(process.argv[2]==='classify')providers.classify=async()=>{started();await new Promise(resolve=>unblock=resolve);return 'hard';};
let resume,lateAnswer,rpc,claudeChild;
const descendantFile=path.join(tmp,'descendant.pid');
function treeScript(hung=false){const grandchild='process.on("SIGTERM",()=>{});console.log(process.pid);setTimeout(()=>process.exit(0),10000);';return 'const fs=require("node:fs"),{spawn}=require("node:child_process");process.on("SIGTERM",()=>'+(hung?'{}':'setTimeout(()=>process.exit(0),150)')+');const child=spawn(process.execPath,["-e",'+JSON.stringify(grandchild)+'],{stdio:["ignore","pipe","inherit"]});child.stdout.once("data",b=>{fs.writeFileSync('+JSON.stringify(descendantFile)+',String(b).trim());console.log(JSON.stringify({method:"ready",params:{}}));});process.stdin.resume();setTimeout(()=>process.exit(0),12000);';}

const ports={output:s=>events.push(s),question:async()=>''};
let cancelStatus=false,statusCancellation;
if(process.argv[2]==='retained-status'){
 const t=require('../terminal/core.cjs').newTask(fs.realpathSync(project),'Interrupted test phase','build');Object.assign(t,{stage:'tests',pendingPhase:'tests',needsReconcile:true,rework:2,cycleRework:1,sessions:{'claude:write':'retained-session'}});require('../terminal/store.cjs').save(t);resume=t.id;
 ports.output=text=>{if(cancelStatus&&text.startsWith('Task '))statusCancellation=w.cancel();};
}
if(['claude-defer-clean','claude-defer-effects','claude-defer-unknown'].includes(process.argv[2])){
 ports.question=async()=>'/status';
 if(process.argv[2]==='claude-defer-unknown')providers.routed=options=>providers.questions(options,'claude',[{id:'decision',question:'Which scope?',options:[]}]);
 else providers.routed=o=>routedProvider(o,{claude:async options=>{if(process.argv[2]==='claude-defer-effects')options.sideEffect('Write');await providers.questions(options,'claude',[{id:'decision',question:'Which scope?',options:[{label:'Small',description:'Bounded'}]}]);throw new Error('Deferred question must not continue');},codex:async()=>{throw new Error('Deferral must not fall back');}});
}
if(process.argv[2]==='prompts'){
 const seen=[];ports.question=async q=>{assert.equal(q.taskId,w.snapshot().task.id);assert.ok(!seen.some(p=>p.id===q.id));seen.push(q);if(q.kind==='decision'){assert.deepEqual(q.options,[{label:'Bounded',description:'One feature only'}]);return '  1  ';}assert.equal(q.kind,'approval');assert.deepEqual(q.options,[{label:'Yes',value:'yes'},{label:'No',value:'no'}]);assert.deepEqual(q.details.input,{file_path:'file.txt',content:'complete contents'});return '';};
 providers.routed=async o=>{const answer=await o.question('codex',[{id:'choice',question:'Choose',options:[{label:'Bounded',description:'One feature only'}]}]);assert.deepEqual(answer,{choice:['Bounded']});const permissions=providers.claudeOptions({...o,readOnly:false});for(let i=0;i<2;i++)assert.equal((await permissions.canUseTool('Write',{file_path:'file.txt',content:'complete contents'})).behavior,'deny');assert.equal(seen.length,3);return {text:'Recorded exact answer',provider:'mock'};};
}
if(process.argv[2]==='prompt-cancel'){
 ports.question=()=>new Promise(resolve=>{lateAnswer=resolve;started();});
 providers.routed=async o=>{await o.ask('Approve?',{kind:'approval'});return {text:'late',provider:'mock'};};
}
if(process.argv[2]==='rpc'){
 const executable=path.join(tmp,'mock-codex');fs.writeFileSync(executable,'#!'+process.execPath+'\n'+treeScript(),{mode:0o755});process.env.EXECUTABLE_CODEX_BIN=executable;
 providers.routed=async o=>{rpc=new providers.Rpc(project);await new Promise(resolve=>rpc.notify=()=>resolve());started();try{await new Promise(resolve=>o.abort.signal.addEventListener('abort',resolve,{once:true}));throw new Error('Interrupted');}finally{await rpc.close();}};
}
if(process.argv[2]==='claude-process'){
 const script=path.join(tmp,'mock-claude.cjs');fs.writeFileSync(script,treeScript(true));
 const sdk={query({options}){
  claudeChild=options.spawnClaudeCodeProcess({command:process.execPath,args:[script],cwd:project,env:process.env,signal:new AbortController().signal});
  const readyChild=new Promise(resolve=>claudeChild.stdout.once('data',resolve));
  return {[Symbol.asyncIterator]:async function*(){await readyChild;started();await new Promise(resolve=>options.abortController.signal.addEventListener('abort',resolve,{once:true}));throw new Error('Interrupted');},close(){claudeChild.kill('SIGTERM');},async return(){if(claudeChild.exitCode===null&&claudeChild.signalCode===null)await new Promise(resolve=>claudeChild.once('close',resolve));return {done:true};}};
 }};
 providers.routed=o=>providers.claude(o,sdk);
}
if(process.argv[2]==='acceptance'){
 const t=require('../terminal/core.cjs').newTask(fs.realpathSync(project),'Already reviewed','build');Object.assign(t,{stage:'dev_complete',rework:2,cycleRework:1,sessions:{'codex:write':'retained-session'},originalIntent:'Keep this intent'});require('../terminal/store.cjs').save(t);resume=t.id;
 ports.question=async q=>q.text.startsWith('Deployment')?'release abc':'retrospective complete';
}
if(process.argv[2]==='checks-tree'){
 const script=path.join(tmp,'check-tree.cjs');fs.writeFileSync(script,treeScript());fs.writeFileSync(path.join(project,'test.cjs'),'test evidence');
 for(const args of [['config','user.email','fixture@example.invalid'],['config','user.name','Fixture'],['add','.'],['commit','-qm','fixture']])assert.equal(spawnSync('git',args,{cwd:project}).status,0);
 const store=require('../terminal/store.cjs'),t=require('../terminal/core.cjs').newTask(fs.realpathSync(project),'Checks cancellation','build'),baseline=store.snapshot(project);
 Object.assign(t,{stage:'checks',baseline,branch:'fixture',groom:{files:['test.cjs'],testFiles:['test.cjs'],checkCommand:[process.execPath,script],testCommand:[process.execPath,'test.cjs']},red:{exit:1,testHashes:{'test.cjs':baseline.files['test.cjs']},testModes:{'test.cjs':baseline.modes['test.cjs']}}});store.save(t);resume=t.id;ports.output=text=>{if(text.includes('ready'))started();};
}
if(['qa-cancel','qa-tree'].includes(process.argv[2])){
 for(const args of [['config','user.email','fixture@example.invalid'],['config','user.name','Fixture'],['commit','--allow-empty','-qm','fixture']])assert.equal(spawnSync('git',args,{cwd:project}).status,0);
 const store=require('../terminal/store.cjs'),t=require('../terminal/core.cjs').newTask(fs.realpathSync(project),'QA cancellation','build');
 Object.assign(t,{stage:'qa',baseline:store.snapshot(project),branch:'fixture',groom:{files:[]},green:{exit:0,snapshot:store.snapshot(project).digest},rework:2,cycleRework:2});store.save(t);resume=t.id;
 ports.qaCommand=async(argv,cwd,signal)=>{assert.ok(signal);started();await new Promise(resolve=>unblock=resolve);fs.writeFileSync(argv[2],JSON.stringify({verdict:'APPROVE',is_error:false}));return {exit:0};};
}
if(['init-tree','qa-tree'].includes(process.argv[2])){
 const bin=path.join(tmp,process.argv[2]==='init-tree'?'python3':'node');fs.writeFileSync(bin,'#!'+process.execPath+'\n'+treeScript(),{mode:0o755});process.env.PATH=tmp+path.delimiter+process.env.PATH;delete ports.qaCommand;
 ports.question=async()=> 'yes';ports.output=text=>{if(text.includes('ready'))started();};
}
if(process.argv[2]==='init-port'){ports.question=async()=> 'yes';ports.command=async(argv,cwd,signal)=>{assert.equal(argv[0],'python3');started();await new Promise(resolve=>signal.addEventListener('abort',resolve,{once:true}));return {exit:0};};}
const signals=process.listenerCount('SIGINT'),events=[];const w=createWorkflow({project,resume,ports});assert.equal(process.listenerCount('SIGINT'),signals);
try{const scenario=process.argv[2];if(scenario==='validation'){for(const op of [{type:'shell',argv:['true']},{type:'status',extra:true},{type:'project',path:'/tmp\n/accept'},{type:'advance',text:'x'}])await assert.rejects(w.dispatch(op));}
else if(['ownership','cancel','classify','rpc','claude-process','prompt-cancel','qa-cancel','qa-tree','init-tree','init-port','checks-tree'].includes(scenario)){const pending=w.dispatch((scenario.startsWith('qa-')||scenario==='checks-tree')?{type:'advance'}:scenario.startsWith('init-')?{type:'build',text:'Initialize this project'}:{type:'submit',text:'hello'});void pending.catch(()=>{});await ready;await assert.rejects(w.dispatch({type:'status'}),/busy/i);let done=false;const ending=scenario==='cancel'?w.close().then(()=>done=true):w.cancel().then(()=>done=true);await new Promise(r=>setTimeout(r,20));assert.equal(done,['prompt-cancel','init-port'].includes(scenario));if(!['prompt-cancel','init-port'].includes(scenario))await assert.rejects(w.dispatch({type:'status'}),/busy|closed/i);if(unblock)unblock();await assert.rejects(pending,/abort|interrupt|cancel/i);await ending;if(lateAnswer)lateAnswer('yes');if(rpc)assert.equal(rpc.child.exitCode,0);if(claudeChild)assert.equal(claudeChild.signalCode,'SIGKILL');if(fs.existsSync(descendantFile)){const pid=Number(fs.readFileSync(descendantFile,'utf8'));assert.throws(()=>process.kill(pid,0),/ESRCH/);}if(scenario==='classify'){assert.equal(w.snapshot().task.history.length,0);assert.equal(w.snapshot().task.pendingRequest,undefined);assert.equal(w.snapshot().task.needsReconcile,undefined);}if(scenario==='checks-tree'){assert.equal(w.snapshot().task.needsReconcile,true);assert.equal(w.snapshot().task.pendingPhase,'checks');}if(scenario==='qa-cancel'){assert.equal(w.snapshot().task.reviews?.length||0,0);assert.equal(w.snapshot().task.rework,2);assert.equal(w.snapshot().task.needsReconcile,true);}}
else if(scenario==='retained-status'){
 await w.dispatch({type:'reconcile',note:'Reviewed the interrupted test work'});const before=w.snapshot().task;assert.equal(before.needsReconcile,false);assert.equal(before.pendingPhase,undefined);assert.equal(before.reconciliations.at(-1).pendingPhase,'tests');assert.equal(before.reconciliations.at(-1).note,'Reviewed the interrupted test work');assert.equal(before.stage,'tests');assert.equal(before.id,resume);assert.equal(before.rework,2);assert.equal(before.cycleRework,1);assert.deepEqual(before.sessions,{'claude:write':'retained-session'});const ledger=path.join(require('../terminal/store.cjs').root,'tasks',resume+'.json'),bytes=fs.readFileSync(ledger);cancelStatus=true;
 await assert.rejects(w.dispatch({type:'status'}),/abort/i);await statusCancellation;assert.deepEqual(w.snapshot().task,before);assert.deepEqual(fs.readFileSync(ledger),bytes);
 await w.close();const reopened=createWorkflow({project,resume,ports});try{
  const recovered=reopened.snapshot().task;assert.equal(recovered.needsReconcile,false);assert.equal(recovered.pendingPhase,undefined);assert.deepEqual(recovered,before);assert.deepEqual(fs.readFileSync(ledger),bytes);
  for(const field of ['red','green','reviews','acceptance','completion','devComplete','implementationComplete'])assert.equal(recovered[field],undefined,'inspection must not fabricate '+field);
 }finally{await reopened.close();}
}
else if(scenario==='claude-defer-unknown'){await assert.rejects(w.dispatch({type:'submit',text:'Ask an owner question'}),e=>e.code==='QUESTION_DEFERRED');assert.equal(w.snapshot().task.needsReconcile,true);}
else if(['claude-defer-clean','claude-defer-effects'].includes(scenario)){
 await assert.rejects(w.dispatch({type:'submit',text:'Ask an owner question'}),e=>e.code==='QUESTION_DEFERRED'&&e.command==='/status');const task=w.snapshot().task,effects=scenario==='claude-defer-effects';assert.equal(!!task.needsReconcile,effects);assert.equal(task.attempts[0].sideEffects,effects);assert.equal(task.attempts[0].status,'deferred');assert.equal(task.nativeQuestions[0].answer,undefined);assert.equal(task.rework,0);if(!effects){assert.equal(task.pendingRequest,null);assert.equal((await w.dispatch({type:'status'})).task.needsReconcile,undefined);}else assert.equal(task.pendingRequest.request,'Ask an owner question');
}
else if(scenario==='cli-cleanup'){
 const readline=require('node:readline/promises'),original=readline.createInterface,descriptors=[process.stdin,process.stdout].map(stream=>Object.getOwnPropertyDescriptor(stream,'isTTY'));let closed=0;
 try{for(const stream of [process.stdin,process.stdout])Object.defineProperty(stream,'isTTY',{value:true,configurable:true});readline.createInterface=()=>({close:()=>closed++,question:async()=>'/exit'});await assert.rejects(require('../terminal/agent.cjs').main(['--project',project]),/lock|already|another/i);assert.equal(closed,1);}finally{readline.createInterface=original;[process.stdin,process.stdout].forEach((stream,i)=>{if(descriptors[i])Object.defineProperty(stream,'isTTY',descriptors[i]);else delete stream.isTTY;});}
}
else if(scenario==='acceptance'){const result=await w.dispatch({type:'accept'});assert.equal(result.task.stage,'accepted');assert.deepEqual(result.task.acceptance,{deployment:'release abc',verification:'retrospective complete',owner:'terminal owner'});assert.equal(result.task.sessions['codex:write'],'retained-session');assert.equal(result.task.originalIntent,'Keep this intent');assert.equal(result.task.rework,2);assert.equal(result.task.cycleRework,1);assert.equal(result.task.id,resume);}
else if(scenario==='prompts'){await w.dispatch({type:'submit',text:'Ask me'});assert.equal(w.snapshot().task.decisions[0].answer.raw,'  1  ');}
else if(scenario==='flows'){for(const [fixture,name] of [['continuity-flow.cjs','success'],['continuity-flow.cjs','guided'],['continuity-flow.cjs','guided-native-applied'],['continuity-flow.cjs','recovery'],['continuity-flow.cjs','three'],['continuity-flow.cjs','interrupted'],['discovery-flow.cjs','roles-party-handoff']]){const records=['cli','structured'].map(adapter=>{const r=spawnSync(process.execPath,[__filename,'fixture',fixture,name,adapter],{encoding:'utf8',timeout:180000});assert.equal(r.error,undefined);assert.equal(r.status,0,fixture+' '+name+' '+adapter+'\n'+r.stdout+r.stderr);assert.ok(r.stdout.includes('FIXTURE_ASSERTIONS_PASS'),name+' fixture assertions did not finish');return JSON.parse(r.stdout.split('PARITY_RECORD ').at(-1).trim());});assert.deepEqual(records[1],records[0],fixture+' '+name);const last=records[1].records.at(-1);if(['success','guided'].includes(name)){assert.equal(last[0].stage,'dev_complete');assert.deepEqual(last[0].reviews,['APPROVE']);assert.equal(last[0].red,1);assert.equal(last[0].green,0);}if(name==='guided-native-applied'){assert.equal(last[0].stage,'tests');assert.equal(last[0].decisions[1].raw,'  Keep original intent  ');assert.equal(last[0].decisions[0].applied,true);}if(name==='three')assert.equal(last[0].rework,3);}await w.dispatch({type:'submit',text:'/accept'});assert.equal(w.snapshot().task.prompt,'/accept');assert.equal(w.snapshot().task.kind,'ask');}
else{assert.doesNotMatch(fs.readFileSync(require.resolve('../terminal/engine.cjs'),'utf8'),/process\.(stdin|stdout|stderr)|process\.on\(/);for(const key of ['dispatch','snapshot','cancel','close'])assert.equal(typeof w[key],'function');const completed=await w.dispatch({type:'submit',text:'hello'});assert.equal(completed.busy,false);const request={type:'status'};const read=w.dispatch(request);request.type='submit';request.text='mutated request';await read;assert.equal(w.snapshot().task.prompt,'hello');const beforeCancel=w.snapshot().task;const status=w.dispatch({type:'status'});void status.catch(()=>{});await w.cancel();await assert.rejects(status);assert.deepEqual(w.snapshot().task,beforeCancel);await w.dispatch({type:'discuss',text:'Describe this route:\n/api/users'});const listed=await w.dispatch({type:'tasks'});assert.equal(listed.data.tasks.length,1);assert.equal((await w.dispatch({type:'status'})).data.task.id,w.snapshot().task.id);const s=w.snapshot();s.task.stage='accepted';assert.notEqual(w.snapshot().task.stage,'accepted');assert.equal(process.listenerCount('SIGINT'),signals);}
}finally{await w.close();if(process.argv[2]==='api'){const other=createWorkflow({project});assert.equal((await other.dispatch({type:'tasks'})).data.tasks.length,1);assert.ok(Object.keys((await other.dispatch({type:'agents'})).data.catalog.agents).length);assert.ok(Array.isArray((await other.dispatch({type:'parties'})).data.catalog.groups));await w.close();assert.throws(()=>createWorkflow({project}),/lock|another|already/i);await other.close();}fs.rmSync(tmp,{recursive:true,force:true});}console.log('ENGINE_SCENARIO_PASS '+process.argv[2]);})().catch(e=>{console.error(e);process.exitCode=1;});
