'use strict';
require('../names.cjs');   // agentic-flow names for the environment settings; the review runner relies on this
const crypto=require('node:crypto');
function newTask(project,prompt,kind='ask') {
 return {version:1,id:crypto.randomUUID(),project,prompt,kind,stage:kind==='build'?'groom':'ask',rework:0,cycleRework:0,regrooms:[],history:[],attempts:[],created:new Date().toISOString()};
}
function transition(t,next){
 const allowed={
  tests:()=>t.stage==='groom'&&t.groom?.ready&&t.groom?.passes?.length===2&&t.groom.passes[0].id!==t.groom.passes[1].id&&t.groom.resolution,
  implement:()=>['tests','implement'].includes(t.stage)&&t.red?.exit>0&&Object.keys(t.red.testHashes||{}).length>0&&t.groom?.ready&&t.cycleRework<3,
  checks:()=>t.stage==='implement'&&t.red,
  qa:()=>t.stage==='checks'&&t.green?.exit===0&&t.green.snapshot,
  accepted:()=>t.stage==='dev_complete'&&t.acceptance?.deployment&&t.acceptance?.verification&&t.acceptance?.owner,
 };
 if(!allowed[next]?.())throw new Error(`SDLC gate prevents ${t.stage} -> ${next}`);
 t.stage=next;delete t.pendingPhase;return t;
}
function recordReview(t,r,trigger){
 if(r.haltReason!=null&&(!["budget","safety","uncertain_effects","owner_decision"].includes(r.haltReason)||r.verdict!=="HALT_REWORK"))throw new Error("Invalid QA halt reason");
 if(r.invocation&&t.reviews?.some(x=>x.invocation===r.invocation)){const old=t.reviews.find(x=>x.invocation===r.invocation);if(canonical({...old,at:undefined,priorEvidence:undefined})!==canonical({...r,at:undefined}))throw new Error("Conflicting QA receipt");return;}
 t.reviews??=[];t.reviews.push({...r,at:new Date().toISOString(),priorEvidence:JSON.parse(JSON.stringify({phaseResultsCount:(t.phaseResults||[]).length,groom:t.groom??null,red:t.red??null,green:t.green??null,testWrite:t.testWrite??null,sessions:t.sessions??{}}))});
 if(r.is_error)return;
 if(r.verdict==='APPROVE'){
  if(t.stage!=='qa'||t.green?.exit!==0)throw new Error('QA gate requires passing checks');
  t.stage='dev_complete';return;
 }
 if(!['REQUEST_CHANGES','HALT_REWORK'].includes(r.verdict))throw new Error('Invalid QA verdict');
 t.rework++;t.cycleRework++;
 t.stage=(r.verdict==='HALT_REWORK'||t.cycleRework>=3)?'discovery':'implement';
 t.green=null;t.implementationComplete=false;delete t.pendingPhase;
 if(t.upstreamRecovery&&(t.cycleRework>=3||hardHalt(t))){t.upstreamRecovery.humanReason??=hardHalt(t)?"explicit safety halt":"second development cycle exhausted";syncRecovery(t);}
 else if(trigger)initializeRecovery(t,trigger);
}
function regroom(t,note,authorization,ownerResolution){
 if(t.upstreamRecovery&&!authorization&&!ownerResolution)throw new Error('Explicit owner resolution required');
 if(t.upstreamRecovery&&!authorization&&t.upstreamRecovery.state!=="human_required")throw new Error("Active upstream recovery cannot be reset by regroom");
 if(authorization&&(!t.upstreamRecovery||authorization!==t.upstreamRecovery.attempts.at(-1)?.id||t.upstreamRecovery.attempts.at(-1)?.receipts.at(-1)?.result!=="approved"))throw new Error("Validated recovery approval required");
 if(!note?.trim())throw new Error('A root-cause and split/discovery resolution is required');
 t.regrooms.push({note,at:new Date().toISOString(),rework:t.rework,groom:t.groom,red:t.red,green:t.reviews?.at(-1)?.priorEvidence?.green??t.green,testWrite:t.testWrite,sessions:JSON.parse(JSON.stringify(t.sessions||{})),...(ownerResolution?{ownerResolution}:{}),...(authorization?{recoveryId:t.upstreamRecovery.id,attemptId:authorization}:{})});
 t.cycleRework=0;t.groom=null;t.red=null;t.green=null;t.stage='groom';t.sessions={};delete t.testWrite;delete t.pendingRed;delete t.pendingPhase;t.implementationComplete=false;
}
function availability(message){return /authentication_failed|not logged in|unauthorized|invalid.*token|refresh_token|token.*expired|rate.?limit|quota|(?:usage|session|weekly|daily|monthly).*limit|hit (?:your|the).*limit|overloaded|capacity|service unavailable|temporarily unavailable|disabled.*subscription|subscription.*disabled|ECONNREFUSED|ECONNRESET|ETIMEDOUT|ENOTFOUND|ENOENT|fetch failed|network error|\b(?:401|429|502|503|504)\b/i.test(String(message));}
function routeOrder(mode='auto',cooldown={},now=Date.now()){
 return (mode==='auto'?['claude','codex']:[mode]).filter(p=>(cooldown[p]||0)<=now);
}
function parseArtifact(text){
 const lines=String(text).trim().split(/\r?\n/);
 if(lines.filter(l=>l.startsWith('@@ARTIFACT@@ ')).length!==1||!lines.at(-1).startsWith('@@ARTIFACT@@ '))throw new Error('Missing unique terminal artifact');
 return JSON.parse(lines.at(-1).slice(13));
}
// Recovery authority lives in this task envelope. These helpers perform no I/O.
const RECOVERY_LIMIT=4000000, RECOVERY_RESULT_LIMIT=300000;
const INITIAL_CAPACITY='recovery capacity: complete finding index exceeds bounded round';
const RECOVERY_STATES=['pending','planning','validating','awaiting_owner','reconciliation_required','provider_unavailable','resumed','human_required'];
const recoveryUUID=/^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/;
const recoveryHash=/^[0-9a-f]{64}$/;
function canonical(v){const sort=x=>Array.isArray(x)?x.map(sort):x&&typeof x==='object'?Object.fromEntries(Object.keys(x).sort().map(k=>[k,sort(x[k])])):x;return JSON.stringify(sort(v));}
function recoveryDigest(v){return crypto.createHash('sha256').update(canonical(v)).digest('hex');}
function recoveryError(message){throw Object.assign(new Error('Upstream recovery: '+message),{code:'RECOVERY_CONFLICT'});}
function exact(o,keys){if(!o||typeof o!=='object'||Array.isArray(o)||Object.keys(o).sort().join()!==keys.split(' ').sort().join())recoveryError('invalid schema');}
function integer(n){return Number.isSafeInteger(n)&&n>=0;}
function time(v){return typeof v==='string'&&Number.isFinite(Date.parse(v))&&new Date(v).toISOString()===v;}
function rejection(r){return r&&!r.is_error&&['REQUEST_CHANGES','HALT_REWORK'].includes(r.verdict);}
function hardHalt(t){
 const regrooms=Array.isArray(t.regrooms)?t.regrooms:[],reviews=Array.isArray(t.reviews)?t.reviews:[];
 const count=(t.rework||0)-(regrooms.at(-1)?.rework||0),rs=reviews.filter(rejection).slice(-count);
 return count>0&&rs.some((r,i)=>r.verdict==='HALT_REWORK'&&(r.haltReason!=='budget'||i+1<3));
}
function recoveryEligible(t){
 const rs=(t.reviews||[]).filter(rejection);
 return !t.upstreamRecovery&&!t.needsReconcile&&!t.discovery?.pending&&!t.pendingRequest&&!t.legacyEvidence&&!(t.regrooms||[]).length&&!hardHalt(t)&&t.cycleRework===3&&t.rework===3&&rs.length===3&&rs.every(r=>recoveryUUID.test(r.invocation)&&recoveryHash.test(r.snapshot)&&typeof r.result==='string'&&r.result.length>0&&qaFindings(r.result)!==null)&&new Set(rs.map(r=>r.invocation)).size===3;
}
// The producer declares independently actionable defects; prose is never guessed.
// The narrative is exactly the ordered bodies, so no extra defect can be omitted.
function qaFindings(text){
 if(typeof text!=='string'||text.length>300000)return null;
 const lines=text.trim().split(/\r?\n/),markers=lines.filter(x=>x.startsWith('@@FINDINGS@@ '));
 if(markers.length!==1)return null;
 try{const value=JSON.parse(markers[0].slice(13));exact(value,'version findings');if(value.version!==1||!Array.isArray(value.findings)||!value.findings.length||value.findings.length>100)return null;
 for(const f of value.findings){exact(f,'evidence refs');if(typeof f.evidence!=='string'||!f.evidence.trim()||f.evidence.length>20000||f.evidence.includes('@@')||!Array.isArray(f.refs)||f.refs.length>30||f.refs.some(x=>typeof x!=='string'||!x||x.length>500))return null;}
 const narrative=value.findings.map(f=>f.evidence).join('\n\n'),at=text.indexOf('@@FINDINGS@@ '),tail=text.slice(at+markers[0].length).trim();
 // Tolerate blank lines between the last finding body and the marker; bodies still start at offset 0.
 if(text.slice(0,at).replace(/\n+$/,'\n')!==narrative+'\n'||! /^(?:@@HALT_REASON@@: (?:budget|safety|uncertain_effects|owner_decision)\n)?@@VERDICT@@: (?:REQUEST_CHANGES|HALT_REWORK)$/.test(tail))return null;
 let offset=0;return value.findings.map(f=>{const item={...f,start:offset,end:offset+f.evidence.length};offset+=f.evidence.length+2;return item;});
 }catch{return null;}
}
// Original producer text is authoritative in reviews/phaseResults, once per source.
// Findings bind exact UTF-16 offsets and both digests; never embed a whole source
// (or copy developer transcripts) in each finding, phase input, or owner context.
function recoveryFindingEvidence(t,f){
 const source=f.kind==='qa'?t.reviews?.find(r=>r.invocation===f.reference)?.result:t.phaseResults?.[Number(f.reference)]?.result;
 if(typeof source!=='string'||recoveryDigest(source)!==f.sourceDigest||!integer(f.start)||!integer(f.end)||f.end<=f.start||f.end>source.length||recoveryDigest(source.slice(f.start,f.end))!==f.evidenceDigest)recoveryError('finding source binding changed');
 return source.slice(f.start,f.end);
}
function recoveryFindings(t){
 const rs=(t.reviews||[]).filter(rejection).slice(0,3),limit=rs[2]?.priorEvidence?.phaseResultsCount??(t.phaseResults||[]).length;
 const qa=rs.flatMap(r=>{const sourceDigest=recoveryDigest(r.result);return (qaFindings(r.result)||[]).map(f=>({kind:'qa',reference:r.invocation,sourceDigest,start:f.start,end:f.end,evidenceDigest:recoveryDigest(f.evidence),refs:f.refs}));});
 const dev=(t.phaseResults||[]).slice(0,limit).flatMap((r,i)=>r.stage==='implement'&&typeof r.result==='string'&&r.result?[{kind:'developer',reference:String(i),sourceDigest:recoveryDigest(r.result),start:0,end:r.result.length,evidenceDigest:recoveryDigest(r.result),refs:[]}]:[]);
 return [...qa,...dev].map((f,i)=>({...f,id:recoveryDigest({taskId:t.id,index:i,...f})}));
}
function recoverySources(t){
 const rs=(t.reviews||[]).filter(rejection).slice(0,3),limit=rs[2]?.priorEvidence?.phaseResultsCount??(t.phaseResults||[]).length;
 return [...rs.map(r=>({kind:'qa',reference:r.invocation,sourceDigest:recoveryDigest(r.result),text:r.result})),...(t.phaseResults||[]).slice(0,limit).flatMap((r,i)=>r.stage==='implement'&&typeof r.result==='string'&&r.result?[{kind:'developer',reference:String(i),sourceDigest:recoveryDigest(r.result),text:r.result}]:[])];
}
function initialRecoveryCapacity(findings){return findings.length>1000||canonical(findings).length>1000000;}
function recoveryRoles(findings,t){
 const roles=new Set();for(const f of findings){let known=false;const evidence=t?recoveryFindingEvidence(t,f):f.evidence;
 if(/architect|invariant|contract|interface|data|storage|concurren|schema|race|transaction/i.test(evidence)){roles.add('architect');known=true;}
 if(/user flow|interaction|accessibility|layout|\bUI\b|\bUX\b|screen|button/i.test(evidence)){roles.add('ux-designer');known=true;}
 if(!known||/requirement|ambigu|split|evidence|uncertain|unknown|acceptance/i.test(evidence))roles.add('analyst');
 }return ['architect','ux-designer','analyst'].filter(x=>roles.has(x));
}
// This digest binds all recovery evidence without embedding mutable provider
// transcripts recursively in an owner receipt. Scope/capabilities remain complete.
function recoveryAuthority(t){
 const r=t.upstreamRecovery;if(!r)return null;const a=r.attempts.at(-1),p=a?.receipts.at(-1);
 return {id:r.id,state:r.state,findingDigest:r.findingDigest,trigger:r.trigger,attemptId:a?.id||null,phaseId:p?.id||null,phase:p?.phase||null,evidenceDigest:recoveryDigest(r)};
}
function recoveryFits(t,additional=0){return !t.upstreamRecovery||canonical(t.upstreamRecovery).length+additional<=RECOVERY_LIMIT;}
function ownerRecoveryResolved(t){const r=t.upstreamRecovery;const g=t.regrooms?.at(-1);return Boolean(r&&(t.cycleRework||0)<3&&!hardHalt(t)&&g?.ownerResolution?.roundId===r.id&&g.ownerResolution.reason===r.humanReason);}
function initializeRecovery(t,{snapshot,manifestDigest}){
 if(!recoveryEligible(t))return false;
 if(!recoveryHash.test(snapshot)||!recoveryHash.test(manifestDigest))recoveryError('missing trigger snapshot');
 const findings=recoveryFindings(t);
 t.upstreamRecovery={version:1,id:crypto.randomUUID(),taskId:t.id,trigger:{boundary:0,rework:t.rework,developerCount:(t.phaseResults||[]).length,invocations:t.reviews.filter(rejection).map(r=>r.invocation),project:t.project,branch:t.branch,snapshot,manifestDigest},findings,findingDigest:recoveryDigest(findings),state:'pending',attempts:[],successfulAttemptId:null,secondCycleBoundary:null,humanReason:null};
 if(initialRecoveryCapacity(findings)){t.upstreamRecovery.findings=[];t.upstreamRecovery.humanReason=INITIAL_CAPACITY;syncRecovery(t);}
 validateRecovery(t);return true;
}
function recoveryState(t){
 const r=t.upstreamRecovery;if(!r)return null;
 if(t.needsReconcile||r.attempts.at(-1)?.receipts.some(p=>p.status==='uncertain'))return 'reconciliation_required';
 if(r.humanReason&&!ownerRecoveryResolved(t))return 'human_required';if(ownerRecoveryResolved(t))return 'resumed';if(r.secondCycleBoundary!==null)return 'resumed';
 const a=r.attempts.at(-1);if(!a)return 'pending';
 if(a.failure)return r.attempts.length===3?'human_required':'pending';
 const p=a.receipts.at(-1);if(p?.status==='paused')return 'awaiting_owner';if(p?.status==='unavailable')return 'provider_unavailable';
 if(p?.phase==='scope'&&p.status==='complete')return 'validating';
 if(p?.phase==='scope')return 'awaiting_owner';
 return a.receipts.some(p=>p.phase.startsWith('groom')||p.phase==='reconcile')?'validating':'planning';
}
function syncRecovery(t){if(t.upstreamRecovery)t.upstreamRecovery.state=recoveryState(t);return t;}
function validateRecovery(t,previous){
 if(t.upstreamRecovery===undefined){if(previous?.upstreamRecovery)recoveryError('round removed');return;}
 const r=t.upstreamRecovery;exact(r,'version id taskId trigger findings findingDigest state attempts successfulAttemptId secondCycleBoundary humanReason');
 if(r.version!==1||!recoveryUUID.test(r.id)||r.taskId!==t.id||!RECOVERY_STATES.includes(r.state)||!Array.isArray(r.attempts)||r.attempts.length>3||!Array.isArray(r.findings)||(!r.findings.length&&r.humanReason!==INITIAL_CAPACITY)||r.findings.length>1000||canonical(r).length>RECOVERY_LIMIT)recoveryError('invalid round');
 exact(r.trigger,'boundary rework developerCount invocations project branch snapshot manifestDigest');
 const tr=r.trigger;
 if((t.reviews||[]).filter(rejection).slice(0,3).some(r=>!qaFindings(r.result)))recoveryError('Ambiguous legacy finding evidence');
 if(tr.developerCount!==(t.reviews||[]).filter(rejection)[2]?.priorEvidence?.phaseResultsCount||!integer(tr.developerCount)||tr.developerCount>(t.phaseResults||[]).length||tr.boundary!==0||tr.rework!==3||tr.project!==t.project||typeof tr.branch!=='string'||!tr.branch||!recoveryHash.test(tr.snapshot)||!recoveryHash.test(tr.manifestDigest)||!Array.isArray(tr.invocations)||tr.invocations.length!==3||new Set(tr.invocations).size!==3)recoveryError('invalid trigger');
 const reviews=(t.reviews||[]).filter(rejection);
 if(!integer(t.rework)||!integer(t.cycleRework)||t.rework!==reviews.length||t.rework<3||t.cycleRework!==t.rework-(t.regrooms?.at(-1)?.rework||0)||reviews.slice(0,3).some((r,i)=>r.verdict==='HALT_REWORK'&&(r.haltReason!=='budget'||i!==2))||tr.invocations.some((id,i)=>!recoveryUUID.test(id)||reviews[i]?.invocation!==id)||reviews[2]?.snapshot!==tr.snapshot)recoveryError('trigger review missing');
 const expectedFindings=recoveryFindings(t),capacity=r.humanReason===INITIAL_CAPACITY;
 if(r.findingDigest!==recoveryDigest(expectedFindings)||new Set(r.findings.map(f=>f.id)).size!==r.findings.length)recoveryError('findings changed');
 if(capacity?(!initialRecoveryCapacity(expectedFindings)||r.findings.length||r.attempts.length||r.secondCycleBoundary!==null||r.successfulAttemptId!==null):canonical(r.findings)!==canonical(expectedFindings))recoveryError('Complete source finding set changed');
 const ids=new Set([r.id]);
 for(const [i,a] of r.attempts.entries()){
  exact(a,'id index roundId findingDigest priorFailureDigest roles catalog snapshot manifestDigest revision at receipts failure');
  if(!recoveryUUID.test(a.id)||ids.has(a.id)||a.index!==i+1||a.roundId!==r.id||a.findingDigest!==r.findingDigest||a.priorFailureDigest!==recoveryDigest(i?r.attempts[i-1].failure:null)||!integer(a.revision)||a.revision>(t.revision||0)+1||!time(a.at)||!recoveryHash.test(a.snapshot)||!recoveryHash.test(a.manifestDigest)||canonical(a.roles)!==canonical(recoveryRoles(r.findings,t))||!Array.isArray(a.catalog)||a.catalog.length!==a.roles.length||!Array.isArray(a.receipts)||a.receipts.length>a.roles.length+4)recoveryError('invalid attempt');ids.add(a.id);
  if(i&&(!r.attempts[i-1].failure||a.revision<=r.attempts[i-1].revision))recoveryError('unfinished preceding attempt');
  if(a.failure!==null&&(typeof a.failure!=='string'||!a.failure||a.failure.length>10000))recoveryError('invalid failure');
  for(const [j,c] of a.catalog.entries()){exact(c,'role key digest');if(c.role!==a.roles[j]||typeof c.key!=='string'||!c.key||c.key.length>200||!recoveryHash.test(c.digest))recoveryError('invalid catalog');}
  const phases=[...a.catalog.map(c=>'role:'+c.key),'groom:1','groom:2','reconcile','scope'];
  for(const [j,p] of a.receipts.entries()){
   exact(p,'id phase inputDigest snapshot status provider session generation providerIndexes eventIndexes result resultDigest revision at events input auditDigest providerDigest ownerEvidence');
   if(!recoveryUUID.test(p.id)||ids.has(p.id)||p.phase!==phases[j]||!recoveryHash.test(p.inputDigest)||!recoveryHash.test(p.snapshot)||!['running','complete','paused','unavailable','uncertain','interrupted'].includes(p.status)||!Array.isArray(p.events)||p.events.length>100||!Array.isArray(p.providerIndexes)||!Array.isArray(p.eventIndexes)||p.providerIndexes.some(n=>!integer(n)||!t.attempts?.[n])||p.eventIndexes.some(n=>!integer(n)||!t.discovery?.events?.[n]))recoveryError('invalid phase');ids.add(p.id);
   if(p.inputDigest!==recoveryDigest(p.input)||typeof p.input!=='string'||p.input.length>2000000||p.snapshot!==(j?(a.receipts[j-1].phase.startsWith('role:')?t.discovery?.events?.[a.receipts[j-1].eventIndexes.at(-1)]?.after:a.receipts[j-1].snapshot):a.snapshot))recoveryError('phase input or snapshot mismatch');
   if(j&&a.receipts[j-1].status!=='complete')recoveryError('out of order phase');
   if(p.status==='complete'&&(!integer(p.revision)||p.revision>(t.revision||0)+1||!time(p.at)||typeof p.result!=='string'||!p.result||p.result.length>RECOVERY_RESULT_LIMIT||p.resultDigest!==recoveryDigest(p.result)||typeof p.provider!=='string'||!p.provider||p.provider.length>100||typeof p.session!=='string'||!p.session||p.session.length>256||p.revision<=a.revision||(j&&p.revision<=a.receipts[j-1].revision)))recoveryError('missing completed result');
   if(p.status==='complete'&&p.phase!=='scope'){
    const linked=p.providerIndexes.map(n=>t.attempts[n]),events=p.eventIndexes.map(n=>t.discovery.events[n]);
    if(linked.some(x=>canonical(x.recoveryBinding)!==canonical({taskId:t.id,callId:p.id,generation:p.generation,inputDigest:p.inputDigest,snapshot:p.snapshot,resultDigest:p.resultDigest})))recoveryError('provider call binding mismatch');
    if(!linked.length||new Set(p.providerIndexes).size!==linked.length||new Set(p.eventIndexes).size!==events.length||linked.at(-1).status!=='completed'||linked.at(-1).session!==p.session||linked.at(-1).provider!==p.provider||p.providerDigest!==recoveryDigest(linked)||p.auditDigest!==recoveryDigest(events)||p.generation===null||!recoveryUUID.test(p.generation))recoveryError('provider provenance missing');
    if(p.phase.startsWith('role:')&&(!events.length||events.at(-1).before!==p.snapshot||events.at(-1).request!==p.input||!recoveryHash.test(events.at(-1).after)))recoveryError('planning audit missing');
    if(!p.phase.startsWith('role:')&&events.length)recoveryError('foreign validation audit');
   }
   if(p.phase==='scope'&&p.status==='complete'){
    const e=p.ownerEvidence,b=e?.authority?.binding;
    if(!e||e.authority.purpose!=='approve_scope'||e.authority.version!==1||e.authority.contextDigest!==recoveryDigest(e.context)||b?.taskId!==t.id||b.project!==t.project||!integer(b.revision)||b.revision>=p.revision||!/^y(es)?$/i.test(e.answer)||canonical(e.context.prompt.details.scope)!==p.input||e.context.upstreamRecovery?.id!==r.id||e.context.upstreamRecovery?.phaseId!==p.id||e.context.upstreamRecovery?.attemptId!==a.id||e.context.upstreamRecovery?.findingDigest!==r.findingDigest)recoveryError('owner approval evidence missing');
    const before=JSON.parse(JSON.stringify(r));before.state='awaiting_owner';before.humanReason=null;before.successfulAttemptId=null;before.secondCycleBoundary=null;before.attempts=before.attempts.slice(0,i+1);
    const approved=before.attempts[i].receipts[j];Object.assign(approved,{status:'paused',provider:null,session:null,generation:null,providerIndexes:[],eventIndexes:[],result:null,resultDigest:null,revision:null,at:null,auditDigest:null,providerDigest:null,ownerEvidence:null});
    if(canonical(e.context.upstreamRecovery)!==canonical(recoveryAuthority({...t,upstreamRecovery:before})))recoveryError('owner recovery context changed');
   }
   for(const event of p.events){exact(event,'status at reason');if(!time(event.at)||typeof event.reason!=='string'||event.reason.length>10000||!['paused','unavailable','uncertain','interrupted'].includes(event.status))recoveryError('invalid interruption event');}
  }
 }
 for(const a of r.attempts){if(a.failure||!a.receipts.some(p=>p.phase==='scope'))continue;
  const roles=a.receipts.filter(p=>p.phase.startsWith('role:')),last=roles.at(-1);let resolution;try{resolution=parseArtifact(last.result);}catch{recoveryError('missing structured resolution');}
  if(resolution.sourceDigest!==a.snapshot||resolution.manifestDigest!==a.manifestDigest||!Array.isArray(resolution.ownerDecisions)||resolution.ownerDecisions.length||!Array.isArray(resolution.dispositions)||resolution.dispositions.length!==r.findings.length||new Set(resolution.dispositions.map(d=>d.id)).size!==r.findings.length)recoveryError('saved resolution invalid');
  for(const d of resolution.dispositions){if(!r.findings.some(f=>f.id===d.id)||d.status!=='resolved'||typeof d.evidence!=='string'||!d.evidence||d.evidence.length>4000||!t.discovery?.artifacts?.[d.artifact]||!roles.some(p=>p.eventIndexes.some(i=>t.discovery.events[i].changes?.includes(d.artifact))))recoveryError('saved disposition missing audited evidence');}
 }
 if(r.humanReason!==null&&(typeof r.humanReason!=='string'||!r.humanReason||r.humanReason.length>10000))recoveryError('invalid human reason');
 if(r.secondCycleBoundary!==null){const a=r.attempts.find(a=>a.id===r.successfulAttemptId),scope=a?.receipts.at(-1),decision=t.scopeDecisions?.find(d=>d.recoveryId===r.id&&d.receiptId===scope?.id&&d.accepted===true);
  if(r.secondCycleBoundary!==3||!a||a.failure||scope?.phase!=='scope'||scope.status!=='complete'||scope.result!=='approved'||scope.provider!=='owner'||scope.session!==scope.id||!decision||scope.input!==canonical(decision.groom)||scope.inputDigest!==recoveryDigest(scope.input)||!t.regrooms?.some(g=>g.recoveryId===r.id&&g.attemptId===a.id&&g.rework===3))recoveryError('unvalidated cycle reset');
  const passes=a.receipts.filter(p=>p.phase.startsWith('groom:'));if(passes.length!==2||passes[0].session===passes[1].session||passes[0].inputDigest!==passes[1].inputDigest||decision.groom.passes?.length!==2||passes.some((p,i)=>decision.groom.passes[i].id!==p.session))recoveryError('groom independence missing');
 }else if(r.successfulAttemptId!==null)recoveryError('premature success');
 for(const g of t.regrooms||[])if(g.ownerResolution){const o=g.ownerResolution;exact(o,'taskId expectedRevision commandId roundId reason');if(o.taskId!==t.id||!integer(o.expectedRevision)||!recoveryUUID.test(o.commandId)||o.roundId!==r.id||o.reason!==r.humanReason||!g.note)recoveryError('invalid owner resolution');}
 if(r.state!==recoveryState(t))recoveryError('state disagrees with evidence');
 if(previous?.upstreamRecovery){const old=previous.upstreamRecovery;if(t.rework<previous.rework)recoveryError('counter decrease');for(const k of ['id','taskId','trigger','findings','findingDigest'])if(canonical(old[k])!==canonical(r[k]))recoveryError('immutable evidence changed');if(r.attempts.length<old.attempts.length||(old.humanReason&&r.humanReason!==old.humanReason)||(old.secondCycleBoundary!==null&&r.secondCycleBoundary!==old.secondCycleBoundary))recoveryError('authority rollback');for(const [i,a] of old.attempts.entries()){const next=r.attempts[i];for(const k of ['id','index','roundId','findingDigest','priorFailureDigest','roles','catalog','snapshot','manifestDigest','revision','at'])if(canonical(a[k])!==canonical(next[k]))recoveryError('attempt changed');if(next.receipts.length<a.receipts.length||a.failure&&a.failure!==next.failure)recoveryError('attempt rollback');for(const [j,p] of a.receipts.entries()){const q=next.receipts[j];for(const k of ['id','phase','inputDigest','snapshot'])if(p[k]!==q[k])recoveryError('receipt changed');if(p.status==='complete'&&canonical(p)!==canonical(q))recoveryError('settled receipt changed');}}}
 return r;
}
function reserveRecoveryAttempt(t,catalog,snapshot,manifestDigest){validateRecovery(t);const r=t.upstreamRecovery;if(!['pending','provider_unavailable'].includes(r.state)||r.attempts.length>=3||r.attempts.at(-1)&&!r.attempts.at(-1).failure)recoveryError('attempt unavailable');r.attempts.push({id:crypto.randomUUID(),index:r.attempts.length+1,roundId:r.id,findingDigest:r.findingDigest,priorFailureDigest:recoveryDigest(r.attempts.at(-1)?.failure||null),roles:recoveryRoles(r.findings,t),catalog,snapshot,manifestDigest,revision:(t.revision||0)+1,at:new Date().toISOString(),receipts:[],failure:null});syncRecovery(t);validateRecovery(t);}
function unresolvedFindings(r,t){if(r.humanReason===INITIAL_CAPACITY)return recoveryFindings(t).map(f=>f.id);const a=r.attempts.at(-1),p=a?.receipts.filter(p=>p.phase.startsWith('role:')&&p.status==='complete').at(-1);try{const v=parseArtifact(p?.result);if(a.failure||r.humanReason)return r.findings.filter(f=>v.dispositions.find(d=>d.id===f.id)?.status!=='resolved').map(f=>f.id);return v.dispositions.filter(d=>d.status!=='resolved').map(d=>d.id);}catch{return r.findings.map(f=>f.id);}}
// Handoff is a read projection, not another canonical copy. Include exact outputs
// for existing pageable readers, resolving the retained capacity result by call ID.
function recoveryReceiptProjection(t,a,p){
 let result=p.result,resultDigest=p.resultDigest,resultSource=result!==null?{collection:'upstreamRecovery.attempts',attemptId:a.id,receiptId:p.id}:null;
 if(result===null){const retained=(t.phaseResults||[]).flatMap((x,i)=>x.stage==='upstream_capacity'&&x.callId===p.id?[{value:x,index:i}]:[]);
  if(retained.length>1)recoveryError('ambiguous retained result');
  if(retained.length){const {value,index}=retained[0];if(value.inputDigest!==p.inputDigest||value.snapshot!==p.snapshot||typeof value.result!=='string'||value.resultDigest!==recoveryDigest(value.result))recoveryError('retained result binding changed');result=value.result;resultDigest=value.resultDigest;resultSource={collection:'phaseResults',index};}
 }
 return {id:p.id,phase:p.phase,status:p.status,result,resultDigest,resultSource,providerIndexes:p.providerIndexes,eventIndexes:p.eventIndexes,events:p.events};
}
function recoveryOwnerQuestions(r){return r.attempts.flatMap(a=>a.receipts.flatMap(p=>{
 if(p.status!=='complete'||!p.phase.startsWith('role:'))return [];try{const v=parseArtifact(p.result);return Array.isArray(v.ownerDecisions)&&v.ownerDecisions.length<=20&&v.ownerDecisions.every(x=>typeof x==='string'&&x.length>0&&x.length<=2000)?v.ownerDecisions:[];}catch{return [];}
}));}
function recoveryProjection(t){if(!t?.upstreamRecovery)return null;const r=validateRecovery(t),a=r.attempts.at(-1),p=a?.receipts.at(-1);return {roundId:r.id,state:r.state,round:1,roundLimit:1,attempt:a?.index||0,limit:3,consumed:r.attempts.length,role:p?.phase.startsWith('role:')?p.phase.slice(5):null,phase:p?.phase||'pending',humanReason:r.humanReason||(r.state==='human_required'?'upstream attempts exhausted':null),handoff:{findings:(r.humanReason===INITIAL_CAPACITY?recoveryFindings(t):r.findings).map(f=>({...f,evidence:recoveryFindingEvidence(t,f)})),attempts:r.attempts.map(a=>({id:a.id,index:a.index,failure:a.failure,receipts:a.receipts.map(p=>recoveryReceiptProjection(t,a,p))})),unresolved:unresolvedFindings(r,t),ownerQuestions:recoveryOwnerQuestions(r),question:'Which requirements, scope split or root-cause resolution should replace this exhausted plan?',ownerResolved:ownerRecoveryResolved(t)},evidence:{findingDigest:r.findingDigest,attemptIds:r.attempts.map(a=>a.id),receiptIds:r.attempts.flatMap(a=>a.receipts.map(p=>p.id))}};}

// The reviewer's model and effort chosen in the agentic-flow installer (agentic-flow decision 124),
// read from the agentic-flow settings file. Environment variables still win; only the choice for the given
// provider applies, so a Claude fallback never takes a Codex model name.
const codexModels=require('../codex-models.cjs');
function reviewSettingsPath(env=process.env){
  if(env.AGENTIC_FLOW_CONFIG)return env.AGENTIC_FLOW_CONFIG;
  if(process.platform==='win32'&&env.APPDATA)return require('node:path').join(env.APPDATA,'agentic-flow','config.json');
  return require('node:path').join(require('node:os').homedir(),'.config','agentic-flow','config.json');
}
function reviewerChoice(provider,env=process.env){
  try{
    const r=JSON.parse(require('node:fs').readFileSync(reviewSettingsPath(env),'utf8'))?.models?.reviewer;
    if(!r||typeof r!=='object')return {};
    const prov=r.provider||(String(r.model||'').startsWith('gpt')||codexModels.isTier(r.model)?'codex':'claude');
    if(prov!==provider)return {};
    const ok=v=>typeof v==='string'&&/^[A-Za-z0-9._:-]{1,64}$/.test(v)?v:undefined;
    const model=ok(r.model);
    return {model:provider==='codex'&&model?codexModels.resolveCached(model,env):model,effort:ok(r.effort)};
  }catch{return {};}
}
// Codex's review model when nothing is chosen: the newest sol the account lists (decision 154: astra used up the allowance).
reviewerChoice.codexDefault=(env=process.env)=>codexModels.resolveCached('sol',env);
module.exports={codexModels,reviewerChoice,reviewSettingsPath,newTask,transition,recordReview,regroom,availability,routeOrder,parseArtifact,canonical,recoveryDigest,hardHalt,recoveryEligible,initializeRecovery,validateRecovery,syncRecovery,recoveryState,reserveRecoveryAttempt,recoveryRoles,recoveryProjection,ownerRecoveryResolved,qaFindings,recoveryFindingEvidence,recoverySources,recoveryAuthority,recoveryFits,RECOVERY_LIMIT,RECOVERY_RESULT_LIMIT};
