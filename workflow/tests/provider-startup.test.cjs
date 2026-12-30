require('./isolate.cjs');
const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),os=require('node:os'),path=require('node:path');
const {codex}=require('../terminal/providers.cjs');
for(const cancelled of [true,false])test('Codex startup '+(cancelled?'honors interruption before thread/turn':'inherits native write permissions'),async()=>{
 const root=fs.mkdtempSync(path.join(os.tmpdir(),'codex-start-'));const old=process.env.EXECUTABLE_CODEX_BIN;
 const log=path.join(root,'calls.jsonl'),bin=path.join(root,'codex');
 fs.writeFileSync(bin,`#!/usr/bin/env node
const fs=require('fs');require('readline').createInterface({input:process.stdin}).on('line',s=>{const m=JSON.parse(s);if(m.id===undefined)return;fs.appendFileSync(${JSON.stringify(log)},s+'\\n');
 const data={initialize:{},'account/read':{account:{type:'chatgpt'}},'model/list':{data:[{model:'gpt-6-astra',supportedReasoningEfforts:[{reasoningEffort:'high'}]}]},'hooks/list':{data:[]},'thread/start':{thread:{id:'fixture'}},'turn/start':{turn:{id:'turn'}}};
 setTimeout(()=>{console.log(JSON.stringify({id:m.id,result:data[m.method]}));if(m.method==='turn/start')console.log(JSON.stringify({method:'turn/completed',params:{turn:{status:'completed'}}}));},m.method==='account/read'?300:0);
 });`);fs.chmodSync(bin,0o755);process.env.EXECUTABLE_CODEX_BIN=bin;
 const abort=new AbortController();let timer;
 try{
  if(cancelled)timer=setTimeout(()=>abort.abort(),150);
  const run=codex({project:root,readOnly:false,tier:'hard',instructions:'fixture',prompt:'fixture',abort,sessionStarted:()=>{},sideEffect:()=>{},ask:async()=> 'n',output:()=>{}});
  if(cancelled)await assert.rejects(run);else await run;
  const calls=fs.readFileSync(log,'utf8').trim().split('\n').map(JSON.parse);
  if(cancelled){assert.ok(!calls.some(c=>['thread/start','turn/start'].includes(c.method)));}
  else{const p=calls.find(c=>c.method==='thread/start').params;assert.equal(p.sandbox,undefined);assert.equal(p.approvalPolicy,undefined);assert.deepEqual(require('../codex-models.cjs').cached().models,['gpt-6-astra']);}
 }finally{clearTimeout(timer);if(old===undefined)delete process.env.EXECUTABLE_CODEX_BIN;else process.env.EXECUTABLE_CODEX_BIN=old;fs.rmSync(root,{recursive:true,force:true});}
});
