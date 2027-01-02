'use strict';
const test=require('node:test'),assert=require('node:assert/strict'),crypto=require('node:crypto');
const core=require('../terminal/core.cjs'),qa=require('../qa-runner.cjs');
function findingText(evidence,verdict='REQUEST_CHANGES',reason){const bodies=Array.isArray(evidence)?evidence:[evidence];return bodies.join('\n\n')+'\n@@FINDINGS@@ '+JSON.stringify({version:1,findings:bodies.map(evidence=>({evidence,refs:[]}))})+'\n'+(reason?'@@HALT_REASON@@: '+reason+'\n':'')+'@@VERDICT@@: '+verdict;}
function task(){const t=core.newTask('/fixture','Original','build');t.stage='qa';t.branch='story';t.green={exit:0};return t;}
function review(t,reason){const r={verdict:reason?'HALT_REWORK':'REQUEST_CHANGES',...(reason?{haltReason:reason}:{}),is_error:false,invocation:crypto.randomUUID(),snapshot:'a'.repeat(64),result:findingText('Architecture storage contract needs correction',reason?'HALT_REWORK':'REQUEST_CHANGES',reason)};core.recordReview(t,r,{snapshot:r.snapshot,manifestDigest:'b'.repeat(64)});return r;}
test('first two ordinary rejections stay development; third alone reserves one immutable round',()=>{const t=task();review(t);assert.equal(t.stage,'implement');assert.equal(t.upstreamRecovery,undefined);review(t);assert.equal(t.upstreamRecovery,undefined);const last=review(t);assert.equal(t.upstreamRecovery.state,'pending');assert.equal(t.upstreamRecovery.attempts.length,0);const id=t.upstreamRecovery.id;core.recordReview(t,last);assert.equal(t.rework,3);assert.equal(t.upstreamRecovery.id,id);});
for(const reason of ['safety','uncertain_effects','owner_decision'])test('hard halt overrides threshold '+reason,()=>{const t=task();review(t);review(t);review(t,reason);assert.equal(t.upstreamRecovery,undefined);assert.equal(core.hardHalt(t),true);});
test('third typed budget qualifies but early budget cannot',()=>{const t=task();review(t);review(t);review(t,'budget');assert.equal(t.upstreamRecovery.state,'pending');const early=task();review(early,'budget');assert.equal(early.upstreamRecovery,undefined);assert.equal(core.hardHalt(early),true);});
test('legacy incomplete evidence cannot manufacture a round',()=>{const t=task();t.rework=3;t.cycleRework=3;t.reviews=[{verdict:'REQUEST_CHANGES'},{verdict:'REQUEST_CHANGES'},{verdict:'REQUEST_CHANGES'}];assert.equal(core.recoveryEligible(t),false);});
for(const mutate of [t=>t.upstreamRecovery.extra=true,t=>t.upstreamRecovery.findings.pop(),t=>t.upstreamRecovery.trigger.invocations[0]=crypto.randomUUID(),t=>t.upstreamRecovery.findings[0].evidence='omitted',t=>t.upstreamRecovery.state='resumed',t=>t.upstreamRecovery.taskId=crypto.randomUUID(),t=>t.reviews.pop()])test('tampered persisted authority fails closed '+mutate.toString(),()=>{const t=task();review(t);review(t);review(t);mutate(t);assert.throws(()=>core.validateRecovery(t));});
test('routing unions architecture, UX and unknown evidence without dropping repeated findings',()=>{assert.deepEqual(core.recoveryRoles([{evidence:'storage interface'},{evidence:'UI accessibility'},{evidence:'unknown requirement'}]),['architect','ux-designer','analyst']);assert.deepEqual(core.recoveryRoles([{evidence:'unclassified defect'}]),['analyst']);});
for(const [text,expected] of [
 ['@@HALT_REASON@@: budget\n@@VERDICT@@: HALT_REWORK','HALT_REWORK'],
 ['@@HALT_REASON@@: safety\n@@VERDICT@@: HALT_REWORK','HALT_REWORK'],
 ['@@VERDICT@@: HALT_REWORK','HALT_REWORK'],
 ['@@HALT_REASON@@: budget\n@@VERDICT@@: APPROVE',null],
 ['@@HALT_REASON@@: wrong\n@@VERDICT@@: HALT_REWORK',null],
 ['@@HALT_REASON@@: budget\nextra\n@@VERDICT@@: HALT_REWORK',null],
 ['@@HALT_REASON@@: budget\n@@HALT_REASON@@: safety\n@@VERDICT@@: HALT_REWORK',null]
])test('real QA parser validates marker '+JSON.stringify(text),()=>assert.equal(qa.verdict(text),expected));

test('recovery schema rejects non-finite revision and tampered terminal attempts',()=>{for(const change of [r=>r.trigger.branch='',r=>r.attempts.push({}),r=>r.successfulAttemptId=crypto.randomUUID(),r=>r.secondCycleBoundary=3]){const t=task();review(t);review(t);review(t);change(t.upstreamRecovery);assert.throws(()=>core.validateRecovery(t));}});
test('ordinary third review cannot override pending reconciliation or a prior hard halt',()=>{for(const flag of ['needsReconcile','pendingRequest']){const t=task();review(t);review(t);t[flag]=true;review(t);assert.equal(t.upstreamRecovery,undefined);}const t=task();review(t,'safety');review(t);review(t);assert.equal(t.upstreamRecovery,undefined);});

test('real QA JSON result includes typed reason without launching any provider process',()=>{
 const fs=require('node:fs'),path=require('node:path'),source=fs.readFileSync(require.resolve('../qa-runner.cjs'),'utf8').replace(/^#![^\n]*\n/,'');
 for(const [marker,expected] of [['budget','budget'],['safety','safety'],['owner_decision','owner_decision'],['uncertain_effects','uncertain_effects'],['wrong',null]]){
  const module={exports:{}};const inject=name=>name==='node:child_process'?{spawnSync:(_bin,args)=>{if(args.includes('--prompt-file'))return {status:0,stdout:JSON.stringify({text:'@@VERDICT@@: APPROVE',stopReason:'end_turn'})};fs.writeFileSync(args[args.indexOf('--output-last-message')+1],`findings\n@@HALT_REASON@@: ${marker}\n@@VERDICT@@: HALT_REWORK`);return {status:0,stdout:JSON.stringify({type:'turn.completed'})+'\n'};}}:name==='./terminal/core.cjs'?core:require(name);
  new Function('require','module','exports',source)(inject,module,module.exports);const result=module.exports.review('synthetic local review',{});assert.equal(result.is_error,expected===null);if(expected)assert.equal(result.haltReason,expected);
 }
});

test('rederive B6 mixed known and unclassified findings retain analyst',()=>assert.deepEqual(core.recoveryRoles([{evidence:'storage race'},{evidence:'foobar defect'}]),['architect','analyst']));
test('rederive B7 multi defect review retains separate source bound findings',()=>{const t=task();for(let i=0;i<3;i++){const r={verdict:'REQUEST_CHANGES',invocation:crypto.randomUUID(),snapshot:'a'.repeat(64),result:findingText(['Storage race loses writes.','UI button cannot be focused.'])};core.recordReview(t,r,{snapshot:r.snapshot,manifestDigest:'b'.repeat(64)});}assert.equal(t.upstreamRecovery.findings.length,6);assert.ok(t.upstreamRecovery.findings.every(f=>f.sourceDigest===core.recoveryDigest(findingText(['Storage race loses writes.','UI button cannot be focused.']))&&core.recoveryFindingEvidence(t,f)===findingText(['Storage race loses writes.','UI button cannot be focused.']).slice(f.start,f.end)));});
test('rederive B8 developer omission with recomputed digest is rejected',()=>{const t=task();t.phaseResults=[{stage:'implement',result:'Storage invariant remains unresolved'}];review(t);review(t);review(t);t.upstreamRecovery.findings=t.upstreamRecovery.findings.filter(f=>f.kind!=='developer');t.upstreamRecovery.findingDigest=core.recoveryDigest(t.upstreamRecovery.findings);assert.throws(()=>core.validateRecovery(t));});
test('rederive B11 passing checks captured before rejection clears green',()=>{const t=task();const green={exit:0,snapshot:'a'.repeat(64),stdout:'all tests passed'};t.green=green;review(t);assert.deepEqual(t.reviews[0].priorEvidence.green,green);});

test('rederive B8 trigger count cannot be lowered to delete developer history',()=>{const t=task();t.phaseResults=[{stage:'implement',result:'Storage defect'}];review(t);review(t);review(t);t.upstreamRecovery.trigger.developerCount=0;t.upstreamRecovery.findings=t.upstreamRecovery.findings.filter(f=>f.kind!=='developer');t.upstreamRecovery.findingDigest=core.recoveryDigest(t.upstreamRecovery.findings);assert.throws(()=>core.validateRecovery(t));});

test('rederive B7 ambiguous legacy prose never grants automatic recovery',()=>{const t=task();for(let i=0;i<3;i++)core.recordReview(t,{verdict:'REQUEST_CHANGES',invocation:crypto.randomUUID(),snapshot:'a'.repeat(64),result:'Contract invalid while button inaccessible'},{snapshot:'a'.repeat(64),manifestDigest:'b'.repeat(64)});assert.equal(t.upstreamRecovery,undefined);});
test('rederive B7 malformed or incomplete producer findings are review errors',()=>{const valid=findingText(['Storage race.','Button inaccessible.']);assert.equal(qa.verdict(valid),'REQUEST_CHANGES');for(const text of [valid.replace('Storage race.\n\n','Unlisted defect.\n\n'),valid.replace('@@FINDINGS@@ ','@@FINDINGS@@ {}\n@@FINDINGS@@ '),valid.replace('\"refs\":[]','\"refs\":{},\"extra\":true')])assert.equal(qa.verdict(text),null);});

for(const width of [1024,1500])test('rederive2 B10 thirty-defect review retains third receipt with linear source bindings '+width,()=>{
 const t=task(),bodies=Array.from({length:30},(_,i)=>'Storage race '+i+': '+ 'x'.repeat(width)),text=findingText(bodies);
 assert.ok(text.length>62000&&text.length<94000);
 for(let i=0;i<3;i++)assert.doesNotThrow(()=>core.recordReview(t,{verdict:'REQUEST_CHANGES',invocation:crypto.randomUUID(),snapshot:'a'.repeat(64),result:text},{snapshot:'a'.repeat(64),manifestDigest:'b'.repeat(64)}));
 assert.equal(t.reviews.length,3);assert.equal(t.rework,3);assert.equal(t.upstreamRecovery.findings.length,90);
 assert.ok(JSON.stringify(t.upstreamRecovery).length<3*text.length);
 for(const f of t.upstreamRecovery.findings){assert.equal(f.source,undefined);const source=t.reviews.find(r=>r.invocation===f.reference).result;assert.equal(f.sourceDigest,core.recoveryDigest(source));assert.equal(source.slice(f.start,f.end),core.recoveryFindingEvidence(t,f));}
 core.validateRecovery(JSON.parse(JSON.stringify(t)));
});

test('rederive2 B10 initial capacity holds durably with complete third QA and source digest',()=>{const t=task();t.phaseResults=Array.from({length:1001},()=>({stage:'implement',result:'Storage defect'}));review(t);review(t);assert.doesNotThrow(()=>review(t));assert.equal(t.rework,3);assert.equal(t.reviews.length,3);assert.equal(t.upstreamRecovery.state,'human_required');assert.match(t.upstreamRecovery.humanReason,/capacity/);assert.equal(core.recoveryProjection(t).handoff.unresolved.length,1004);core.validateRecovery(JSON.parse(JSON.stringify(t)));});
test('a blank line before @@FINDINGS@@ still parses with unchanged offsets',()=>{const strict=findingText(['Gate missing on list.','Running event lost.']);const loose=strict.replace('\n@@FINDINGS@@ ','\n\n@@FINDINGS@@ ');assert.equal(qa.verdict(loose),'REQUEST_CHANGES');assert.deepEqual(core.qaFindings(loose),core.qaFindings(strict));assert.equal(qa.verdict(strict.replace('Gate missing on list.\n\n','Unlisted defect.\n\n')),null);});
