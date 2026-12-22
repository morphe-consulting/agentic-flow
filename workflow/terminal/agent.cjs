#!/usr/bin/env node
'use strict';
require('../names.cjs');
const fs=require('node:fs'),path=require('node:path'),os=require('node:os'),crypto=require('node:crypto');
const readline=require('node:readline/promises');
const {spawn,spawnSync}=require('node:child_process');
const core=require('./core.cjs'),store=require('./store.cjs'),providers=require('./providers.cjs');
const ROOT=path.resolve(__dirname,'..');
const discovery=require('./discovery.cjs'),conversation=require('./context.cjs'),guidance=require('./guidance.cjs');
const HELP=`agent [--project PATH] [--resume ID]

/new TEXT — read-only question
/discover [TEXT] — start BMAD discovery
/agents — list BMAD roles
/agent NAME — switch discovery role
/parties — list named BMAD groups
/party [GROUP] — enter party mode
  --installed: all installed agents
  --mode session|auto|subagent|agent-team
/bmad SKILL [TEXT] — discovery workflow
/build [TEXT] — start a coding task
/refresh — extract guided decisions read-only
/apply — apply recorded answers through audited planning
/groom — explicitly review current readiness
/decisions — show the next decision
/next — advance one build stage
/loop — advance until QA or a stop
/status — current task and evidence
/tasks — list this project's tasks
/resume ID — resume a saved task
/project PATH — switch project
/reconcile NOTE — account for interruption
/regroom NOTE — resolve a build RW-3 stop
/accept — record release/acceptance evidence
/exit — return to the shell

Discovery can save planning documents.
Other ordinary questions are read-only.
Codex hook approval: native /hooks.
`;
const {createWorkflow,validatePlan,testHashes,unchangedTests,redEvidenceMatches}=require('./engine.cjs');
async function main(args=process.argv.slice(2),io={}){
 if(args.includes('--help')){console.log(HELP);return;}
 let project=fs.realpathSync(args.includes('--project')?args[args.indexOf('--project')+1]:process.cwd());
 if(args.includes('--doctor')){
  for(const p of ['claude','codex','tmux']){const r=spawnSync('which',[p],{encoding:'utf8'});console.log(p+': '+(r.status===0?'installed':'missing'));}
  const rpc=new providers.Rpc(project);try{await rpc.init();const a=await rpc.request('account/read',{refreshToken:false});console.log('Codex authenticated: '+Boolean(a.account));const h=await rpc.request('hooks/list',{cwds:[project]});console.log('Codex hooks: '+JSON.stringify(h).slice(0,1000));}catch(e){console.log('Codex check: '+e.message);}finally{await rpc.close();}
  console.log('State: '+store.root);console.log('Ollama routing: '+await providers.classify('hello'));return;
 }
 if(!io.ask&&(!process.stdin.isTTY||!process.stdout.isTTY))throw new Error('Interactive terminal required. Use agent --doctor for a noninteractive check.');
 const rl=io.ask?{question:io.ask,close:()=>{}}:readline.createInterface({input:process.stdin,output:process.stdout});

 let workflow;const sigint=()=>{void workflow?.cancel();};
 try{workflow=createWorkflow({project,resume:args.includes('--resume')?args[args.indexOf('--resume')+1]:undefined,ports:{log:(...args)=>console.log(...args),question:(q,options)=>rl.question(q.text.endsWith(' ')?q.text:q.text+' ',options),output:s=>process.stdout.write(s),qaCommand:io.qaCommand}});
 process.on('SIGINT',sigint);
 console.log('Executable terminal · '+project+'\nAsk a question, /build a coding task, or /project PATH. /help lists commands. /exit returns to shell.');
 let deferredCommand=null;
 while(true){const task=workflow.snapshot().task;if(task)console.log(guidance.menu(task));const raw=deferredCommand??await rl.question(`\n${task?task.id.slice(0,8)+' ['+task.stage+']':'agent'}> `);deferredCommand=null;
 if(raw.trim()==='/exit')break;if(raw.trim()==='/help'){console.log(HELP);continue;}if(!raw.trim())continue;
 try{await workflow.dispatch({type:'input',text:raw});}catch(e){if(e.code==='QUESTION_DEFERRED')deferredCommand=e.command;console.error('\n'+e.message);}
 }}finally{try{await workflow?.close();}finally{rl.close();process.off('SIGINT',sigint);}}
}
module.exports={validatePlan,testHashes,unchangedTests,redEvidenceMatches,main};
if(require.main===module)main().catch(e=>{console.error(e.message);process.exitCode=1;});
