'use strict';
const fs=require('node:fs'),os=require('node:os'),path=require('node:path'),assert=require('node:assert/strict'),{spawnSync}=require('node:child_process');
const root=fs.mkdtempSync(path.join(os.tmpdir(),'discovery-flow-')),project=path.join(root,'project');fs.mkdirSync(project);process.env.EXECUTABLE_STATE_DIR=path.join(root,'state');
fs.cpSync(path.join(__dirname,'../baseline/_bmad'),path.join(project,'_bmad'),{recursive:true});fs.writeFileSync(path.join(project,'.executable-workflow.json'),'{}');fs.writeFileSync(path.join(project,'value.cjs'),'module.exports=0;\n');
for(const args of [['init','-q'],['config','user.name','Fixture'],['config','user.email','fixture@example.invalid'],['switch','-c','fixture'],['add','.'],['commit','-qm','fixture']])assert.equal(spawnSync('git',args,{cwd:project}).status,0);
const store=require('../terminal/store.cjs'),providers=require('../terminal/providers.cjs'),{main}=require('../terminal/agent.cjs');
const scenario=process.argv[2]||'roles-party-handoff';let commands=[],calls=0,readOnlyCalls=0,failed=false,modeSeen=[],groomSessions=[],bareAsked=false;
providers.classify=async()=> 'hard';
providers.routed=async o=>{
 calls++;if(o.task.kind==='ask'){assert.equal(o.readOnly,true);readOnlyCalls++;return {text:'read only',session:'s'+calls,provider:'fixture'};}
 if(o.task.kind==='build'){assert.equal(o.fresh,true);groomSessions.push('s'+calls);assert.match(o.prompt,/brief.md/);return {text:'@@ARTIFACT@@ '+JSON.stringify({ready:true,reason:'scoped',size:1,acceptance:['one'],files:['value.cjs','value.test.cjs'],testFiles:['value.test.cjs'],testCommand:['node','--test','value.test.cjs'],checkCommand:['node','--test','value.test.cjs']}),session:'s'+calls,provider:'fixture'};}
 assert.equal(o.task.kind,'discover');assert.equal(o.readOnly,false);assert.match(o.instructions,/BMAD|BMad/);modeSeen.push(o.task.discovery.selection.kind);
 if(o.task.discovery.selection.kind==='party')assert.match(o.instructions,/Keep It Feeling Like a Party/);
 const out=path.join(project,'_bmad-output/planning-artifacts');fs.mkdirSync(out,{recursive:true});fs.writeFileSync(path.join(out,'brief.md'),'# Product brief\nThe owner decided on one feature.\n');
 if(scenario==='interrupted'&&!failed){failed=true;throw new Error('provider disconnected after document write');}
 return {text:'Planning discussion '+calls+'\n@@GUIDANCE@@ '+JSON.stringify({status:'ready',summary:'Saved brief ready for review',questions:[]}),session:'s'+calls,provider:'fixture'};
};
async function ask(q){if(q.includes('What would you like to build')){bareAsked=true;return 'Implement the brief';}if(q.includes('> ')){assert.ok(commands.length,'fixture exhausted: '+q);return commands.shift();}return 'yes';}
(async()=>{
 if(scenario==='container-build'){process.env.HOME=project;commands=['/build','/exit'];await main(['--project',project],{ask});assert.equal(bareAsked,true);assert.equal(calls,0);assert.equal(store.list(fs.realpathSync(project)).length,0);}
 else if(scenario==='interrupted'){
  commands=['/discover idea','/build should be blocked','/exit'];await main(['--project',project],{ask});const [t]=store.list(fs.realpathSync(project));assert.equal(t.kind,'discover');assert.ok(t.discovery.pending);assert.equal(t.needsReconcile,true);assert.ok(t.pendingRequest);
  commands=['/reconcile Reviewed saved brief; interrupted request accounted for','/party --installed','/exit'];await main(['--project',project,'--resume',t.id],{ask});const after=store.load(t.id);assert.equal(after.needsReconcile,false);assert.equal(after.discovery.pending,null);assert.equal(after.pendingRequest,null);assert.equal(after.discovery.selection.kind,'party');
 }else{
  commands=['/new hello','/discover idea','Discuss the important decision','/party --installed','/agent Winston','/bmad bmad-prd Draft the PRD','/party nonexistent','/exit'];await main(['--project',project],{ask});const parent=store.list(fs.realpathSync(project)).find(t=>t.kind==='discover');assert.ok(parent);assert.equal(readOnlyCalls,1);assert.ok(modeSeen.includes('party'));assert.equal(parent.discovery.selection.name,'bmad-prd');const oldHistory=JSON.stringify(parent.history);
  commands=['/party --installed','/build','/exit'];await main(['--project',project,'--resume',parent.id],{ask});assert.equal(bareAsked,true);const child=store.list(fs.realpathSync(project)).find(t=>t.kind==='build');assert.ok(child);assert.equal(child.id,parent.id);assert.equal(child.discoverySource.id,parent.id);assert.equal(child.stage,'tests');assert.equal(child.groom.passes.length,2);assert.notEqual(child.groom.passes[0].id,child.groom.passes[1].id);assert.equal(child.rework,0);assert.ok(child.discoverySource.artifacts['_bmad-output/planning-artifacts/brief.md']);assert.ok(JSON.stringify(store.load(parent.id).history).includes(JSON.parse(oldHistory)[0].content));
 }
 console.log('DISCOVERY_FLOW_PASS '+scenario);
})().catch(e=>{console.error(e);process.exitCode=1;}).finally(()=>fs.rmSync(root,{recursive:true,force:true}));
