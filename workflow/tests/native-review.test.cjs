require('./isolate.cjs');
const test=require('node:test'),assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path'),os=require('node:os');
const {spawn}=require('node:child_process');
for(const scenario of ['success','fallback','interrupt'])test('native coordinator lifecycle and artifact handoff: '+scenario,async()=>{
 const root=fs.mkdtempSync(path.join(os.tmpdir(),'native-review-'));
 try{
  const bin=path.join(root,'fake-codex'),artifact=path.join(root,'review-artifact.json'),ready=path.join(root,'ready');
  fs.writeFileSync(bin,`#!/usr/bin/env node
if(Object.keys(process.env).some(k=>k.startsWith('BMAD_LOOP_')))process.exit(4);
const fs=require('fs');require('node:readline').createInterface({input:process.stdin}).on('line',s=>{
 const m=JSON.parse(s);if(m.id===undefined)return;
 if(m.method==='account/read'&&${JSON.stringify(scenario)}==='fallback'){console.log(JSON.stringify({id:m.id,error:{code:401,message:'not logged in'}}));return;}
 const results={initialize:{},'account/read':{account:{type:'chatgpt'}},'model/list':{data:[{model:'gpt-6-astra',supportedReasoningEfforts:[{reasoningEffort:'high'}]}]},'hooks/list':{data:[]},'thread/start':{thread:{id:'fixture-thread'}},'turn/start':{turn:{id:'fixture-turn'}}};
 console.log(JSON.stringify({id:m.id,result:results[m.method]||{}}));
 if(m.method==='turn/start'){
  fs.writeFileSync(${JSON.stringify(artifact)},JSON.stringify({provider:'codex',review:'fixture'}));
  console.log(JSON.stringify({method:'item/started',params:{item:{type:'fileChange'}}}));
  fs.writeFileSync(${JSON.stringify(ready)},'ready');
  if(${JSON.stringify(scenario)}==='interrupt')return;
  console.log(JSON.stringify({method:'item/completed',params:{item:{type:'agentMessage',text:'Review artifact: '+${JSON.stringify(artifact)}}}}));
  console.log(JSON.stringify({method:'turn/completed',params:{turn:{status:'completed'}}}));
 }
});`);fs.chmodSync(bin,0o755);
  // Test-only SDK substitute, loaded by module resolution; production code is unmodified.
  const sdk=path.join(root,'sdk.mjs'),preload=path.join(root,'preload.cjs');
  fs.writeFileSync(sdk,`import fs from 'node:fs';export function query({options}){if(Object.keys(options.env).some(k=>k.startsWith('BMAD_LOOP_')))throw Error('Child lifecycle leaked');const q=(async function*(){fs.writeFileSync(${JSON.stringify(artifact)},JSON.stringify({provider:'claude',review:'fixture'}));yield {type:'result',subtype:'success',is_error:false,session_id:'claude-fixture',result:'Review artifact: '+${JSON.stringify(artifact)}};})();q.close=()=>{};return q;}`);
  fs.writeFileSync(preload,`const M=require('module'),original=M._resolveFilename;M._resolveFilename=function(request,...args){return request==='@anthropic-ai/claude-agent-sdk'?${JSON.stringify(sdk)}:original.call(this,request,...args);};`);
  const runDir=path.join(root,'run');fs.mkdirSync(runDir);
  const child=spawn(process.execPath,[path.resolve(__dirname,'../terminal/loop-review.cjs'),'Review fixture'],{cwd:root,env:{...process.env,NODE_OPTIONS:'--require '+preload,EXECUTABLE_CODEX_BIN:bin,EXECUTABLE_STATE_DIR:path.join(root,'state'),AGENTIC_FLOW_STATE_DIR:path.join(root,'state'),CODEX_MODELS_CACHE:path.join(root,'state','codex-models.json'),BMAD_LOOP_RUN_DIR:runDir,BMAD_LOOP_TASK_ID:'fixture-task'},stdio:['ignore','pipe','pipe']});
  let output='';child.stdout.on('data',b=>output+=b);child.stderr.on('data',b=>output+=b);
  const timer=setTimeout(()=>child.kill('SIGKILL'),15000);
  let poll;if(scenario==='interrupt')poll=setInterval(()=>{if(fs.existsSync(ready)){clearInterval(poll);child.kill('SIGINT');}},20);
  const code=await new Promise((resolve,reject)=>{child.once('exit',resolve);child.once('error',reject);});clearTimeout(timer);clearInterval(poll);
  const events=fs.readdirSync(path.join(runDir,'events')).map(f=>JSON.parse(fs.readFileSync(path.join(runDir,'events',f),'utf8')));
  const written=JSON.parse(fs.readFileSync(artifact,'utf8'));
  assert.equal(written.provider,scenario==='fallback'?'claude':'codex');
  assert.ok(events.some(e=>e.event==='SessionStart'));
  if(scenario==='interrupt'){
   assert.notEqual(code,0);assert.ok(!events.some(e=>e.event==='Stop'));
   const records=fs.readdirSync(path.join(root,'state/tasks')).filter(f=>/^[a-f0-9-]{36}\.json$/.test(f)).map(f=>JSON.parse(fs.readFileSync(path.join(root,'state/tasks',f))));assert.equal(records[0].needsReconcile,true);
  }else{
   assert.equal(code,0,output);const stop=events.find(e=>e.event==='Stop');assert.ok(stop);assert.ok(fs.readFileSync(stop.transcript_path,'utf8').includes(artifact));
  }
 }finally{fs.rmSync(root,{recursive:true,force:true});}
});
