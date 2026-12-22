#!/usr/bin/env node
'use strict';
require('../names.cjs');
// A native bmad-loop profile: own the lifecycle while provider children remain isolated.
const fs=require('node:fs'),path=require('node:path');
const {spawnSync}=require('node:child_process');
const {createInterface}=require('node:readline/promises');
const {newTask}=require('./core.cjs'),store=require('./store.cjs'),{routed}=require('./providers.cjs');
async function main(){
 const prompt=process.argv[2];if(!prompt)throw new Error('Missing BMAD review prompt');
 const project=fs.realpathSync(process.cwd()),root=path.resolve(__dirname,'..');
 const task=newTask(project,prompt,'review');task.stage='native_review';store.save(task);
 const rl=createInterface({input:process.stdin,output:process.stdout});const abort=new AbortController();
 const interrupt=()=>abort.abort();process.on('SIGINT',interrupt);
 const transcript=path.join(store.root,'tasks',task.id+'-native-review.txt');
 function relay(event){const r=spawnSync('python3',[path.join(root,'relay.py'),event],{input:JSON.stringify({session_id:task.id,cwd:project,transcript_path:transcript}),encoding:'utf8'});if(r.status!==0)throw new Error('BMAD lifecycle relay failed');}
 try{
  relay('SessionStart');
  const result=await routed({task,project,prompt,instructions:fs.readFileSync(path.join(root,'POLICY.md'),'utf8')+'\nYou are the fresh native BMAD review-stage coordinator. Run the requested review workflow and write its required artifacts. Independent code QA MUST use executable-workflow qa-file; it prefers Codex and only falls back to Claude on availability failure. Do not implement fixes, merge, deploy, or post externally.',tier:'hard',reviewOrder:true,fresh:true,readOnly:false,abort,ask:q=>rl.question(q+' '),output:s=>process.stdout.write(s)});
  fs.writeFileSync(transcript,result.text,{mode:0o600});task.stage='review_returned';store.save(task);relay('Stop');
 }finally{rl.close();process.off('SIGINT',interrupt);}
}
if(require.main===module)main().catch(e=>{console.error(e.message);process.exitCode=1;});
