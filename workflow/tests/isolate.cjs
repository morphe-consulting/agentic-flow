'use strict';
// Test-only state isolation. Require before loading any runtime modules that capture
// a state root. As the suite runner, give every descendant a disposable HOME, cache
// and both state aliases; narrower per-fixture roots may override these.
const fs=require('node:fs'),os=require('node:os'),path=require('node:path');
const {spawnSync}=require('node:child_process');
const root=fs.mkdtempSync(path.join(os.tmpdir(),'afp-tests-'));
const home=path.join(root,'home'),state=path.join(root,'state'),cache=path.join(state,'codex-models.json');
process.once('exit',()=>fs.rmSync(root,{recursive:true,force:true}));
fs.mkdirSync(home,{mode:0o700});fs.mkdirSync(state,{mode:0o700});
Object.assign(process.env,{HOME:home,USERPROFILE:home,CODEX_MODELS_CACHE:cache,EXECUTABLE_STATE_DIR:state,AGENTIC_FLOW_STATE_DIR:state});
module.exports={root,home,state,cache};
if(require.main===module){
 const given=process.argv.slice(2);
 const files=given.length?given.map(f=>path.resolve(f)):fs.readdirSync(__dirname).filter(f=>f.endsWith('.test.cjs')).sort().map(f=>path.join(__dirname,f));
 if(!files.length||files.some(f=>!f.endsWith('.test.cjs')||!fs.statSync(f,{throwIfNoEntry:false})?.isFile())){
  console.error('Expected test file paths ending in .test.cjs');process.exitCode=2;
 }else{
  const env={...process.env};delete env.NODE_TEST_CONTEXT;
  const r=spawnSync(process.execPath,['--test','--test-timeout=600000','--test-concurrency=2',...files],{cwd:path.resolve(__dirname,'..'),env,stdio:'inherit'});
  if(r.error)console.error(r.error.message);
  process.exitCode=r.status??1;
 }
}
