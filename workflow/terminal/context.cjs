'use strict';
const path=require('node:path'),store=require('./store.cjs'),guidance=require('./guidance.cjs'),core=require('./core.cjs');
const LIMIT=40000;
function clipped(value,limit){const s=String(value??'');return s.length<=limit?s:s.slice(0,limit)+' [truncated; full evidence in task record]';}
// Trim values before serialization, never the serialized JSON. The ledger is authoritative.
function bounded(value,limit=4000){
 if(typeof value==='string')return clipped(value,limit);
 if(Array.isArray(value))return value.slice(-12).map(v=>bounded(v,limit));
 if(value&&typeof value==='object')return Object.fromEntries(Object.entries(value).slice(0,40).map(([k,v])=>[k,bounded(v,limit)]));
 return value;
}
// Budget serialized values, including escaping; never slice serialized JSON.
function fitString(value,budget){
 const text=String(value??''),suffix=' [truncated; retained in full evidence]';
 if(JSON.stringify(text).length<=budget)return {value:text,truncated:false};
 let lo=0,hi=text.length;while(lo<hi){const mid=Math.ceil((lo+hi)/2);if(JSON.stringify(text.slice(0,mid)+suffix).length<=budget)lo=mid;else hi=mid-1;}
 return {value:text.slice(0,lo)+suffix,truncated:true};
}
function reviewManifest(t){return {version:1,taskId:t.id,originalIntent:t.originalIntent||t.prompt,currentRequest:t.currentRequest||t.prompt,decisions:t.decisions||[],artifacts:t.discovery?.artifacts||t.discoverySource?.artifacts||{},...(t.upstreamRecovery?{recovery:{roundId:t.upstreamRecovery.id,findings:t.upstreamRecovery.findings,sources:core.recoverySources(t),findingDigest:t.upstreamRecovery.findingDigest,trigger:t.upstreamRecovery.trigger,failures:t.upstreamRecovery.attempts.filter(a=>a.failure).map(a=>({id:a.id,failure:a.failure}))}}:{})};}
function project(t,{blind=false}={}){
 const out={truncation:{}};
 for(const [key,value,budget] of [['id',t.id,200],['project',t.project,2000],['kind',t.kind,100],['stage',t.stage,100],['originalIntent',t.originalIntent||t.prompt,8000],['currentRequest',t.currentRequest||t.prompt,6000]]){
  const fit=fitString(value,budget);out[key]=fit.value;if(fit.truncated)out.truncation[key]=true;
 }
 if(!blind)out.evidencePath=fitString(path.join(store.root,'tasks',t.id+'.json'),2000).value;
 // Reserve both manifest references and their metadata, including JSON escaping.
 const add=(key,value)=>{if(value===undefined)return;const candidate={...out,[key]:value};if(JSON.stringify(candidate).length<=LIMIT-6000)out[key]=value;else out.truncation[key]=true;};
 if(!blind&&t.groom)add('groom',bounded({ready:t.groom.ready,reason:t.groom.reason,passes:t.groom.passes?.map(p=>({id:p.id,ready:p.ready,reason:p.reason,size:p.size}))},2000));
 const manifest=reviewManifest(t),artifacts=manifest.artifacts;add('decisions',bounded(manifest.decisions,2000));
 const decisionCount=out.decisions?.length||0;out.decisionManifest={total:manifest.decisions.length,included:decisionCount,omitted:manifest.decisions.length-decisionCount};
 if(JSON.stringify(out.decisions)!==JSON.stringify(manifest.decisions)){out.truncation.decisions=true;out.decisionManifest.truncated=true;}
 if(!blind)add('guidance',bounded(t.guidance,2000));
 const latest=(t.discovery?.events||[]).slice().reverse().flatMap(e=>e.changes||[]);
 const names=[...new Set([...latest,...Object.keys(artifacts).reverse()])].filter(p=>p in artifacts);
 const projection={};out.artifacts=projection;
 // Reserve room for gate/dialogue context. All omitted references remain in the safe manifest.
 for(const name of names){projection[name]=artifacts[name];if(JSON.stringify(out).length>LIMIT-11000)delete projection[name];}
 const included=Object.keys(projection).length,reference=t.planningManifest;
 const metadata={total:names.length,included,omitted:names.length-included};
 if(reference?.digest===store.hash(JSON.stringify(manifest))){const ref={path:fitString(reference.path,2000).value,digest:reference.digest};Object.assign(metadata,ref);Object.assign(out.decisionManifest,ref);}
 else if(out.truncation.decisions&&blind)out.decisionManifest.requiresManifest=true;
 if(!metadata.path&&metadata.omitted&&blind)metadata.requiresManifest=true;
 out.artifactManifest=metadata;if(metadata.omitted)out.truncation.artifacts=true;
 if(!blind){
  add('recovery',core.recoveryProjection(t));
  add('gate',{rework:t.rework,cycleRework:t.cycleRework,needsReconcile:t.needsReconcile,pendingRequest:bounded(t.pendingRequest),pendingPhase:t.pendingPhase,pendingQA:t.pendingQA});
  add('reviews',bounded(t.reviews?.slice(-2),2000));
  add('plan',bounded(t.groom?{acceptance:t.groom.acceptance,files:t.groom.files,testFiles:t.groom.testFiles,testCommand:t.groom.testCommand,checkCommand:t.groom.checkCommand}:undefined,1000));
  add('regrooms',bounded(t.regrooms?.slice(-1),1500));
  const history=[];for(const h of [...(t.history||[])].reverse()){const item=bounded(h,2000);if(JSON.stringify({...out,history:[item,...history]}).length>LIMIT-6000)break;history.unshift(item);}add('history',history);
  if(history.length<(t.history||[]).length)out.truncation.history=true;
  add('phaseResults',bounded(t.phaseResults?.slice(-2),1000));add('red',bounded(t.red,1000));add('green',bounded(t.green,1000));add('attempts',bounded(t.attempts?.slice(-2),1000));
 }
 return JSON.stringify(out);
}
function isContinuation(s){return /^(?:proceed|continue|go ahead)[.!]?$/i.test(s.trim());}
function affirmative(s,verbs){
 const text=s.trim();
 // Only the command's leading clause grants intent. Its payload may quote requirements
 // or constrain execution without negating the explicitly requested planning action.
 if(!text||/^["'“‘]/.test(text)||/\?\s*$/.test(text))return null;
 const pattern=new RegExp('^(?:please\\s+)?('+verbs+')\\s+([\\s\\S]+)$','i');
 const match=text.match(pattern);if(!match)return null;
 const payload=match[2].trim(),unquoted=payload.replace(/"[^"]*"|“[^”]*”|(?:^|[\s:(=])'[^']*'|(?:^|[\s:(=])‘[^’]*’/g,'');
 if(/\?/.test(unquoted)||/\b(?:if|unless|maybe|perhaps)\b/i.test(unquoted))return null;
 if(!/[a-z0-9]/i.test(payload)||/^(?:if|unless|maybe|perhaps|nothing|no\b|not\b)/i.test(payload))return null;
 return payload;
}
function kickoff(s){return affirmative(s,'build|implement|I want to build');}
function isPlanningRequest(s){
 // An explicit acknowledgement followed by a command is also unambiguous.
 const text=s.trim().replace(/^Both reviews are right[;,.]\s*/i,'');
 return affirmative(text,'revise|draft|write|prepare|update|change|correct')!==null;
}
function initialRefusal(t){return Boolean(t.kind==='build'&&t.stage==='discovery'&&t.readinessRefusal!==false&&!t.needsReconcile&&!t.discovery?.pending&&!t.pendingRequest&&!t.red&&!t.testWrite&&!t.green&&!t.reviews?.length&&!t.cycleRework&&!t.rework&&!t.pendingPhase&&!t.pendingRed&&!t.pendingQA&&(t.groom?.ready===false||t.ownerDeclined));}
function canRecover(t){return initialRefusal(t)&&Boolean(t.preparation?.revised);}
function status(t){
 const lines=[`Task ${t.id}: ${t.stage}. Rejections: ${t.cycleRework||0} this cycle, ${t.rework||0} lifetime.`];
 const recovery=core.recoveryProjection(t);if(recovery){const labels={awaiting_owner:'Awaiting owner scope approval',provider_unavailable:'Provider unavailable; saved for retry',reconciliation_required:'Interrupted upstream action; reconciliation required',resumed:recovery.handoff.ownerResolved?'Owner resolution recorded; fresh grooming required':'Recovery validated; development cycle 2',human_required:'Human decision required: '+recovery.humanReason};lines.push(labels[recovery.state]||`Upstream recovery, round 1 of 1, attempt ${recovery.attempt||1} of 3: ${recovery.role||recovery.phase} planning`);}
 if(recovery?.state==='human_required'){lines.push(recovery.handoff.question);for(const f of recovery.handoff.findings)lines.push('Finding '+f.id+' ('+f.kind+' '+f.reference+'): '+f.evidence);for(const a of recovery.handoff.attempts)lines.push('Attempt '+a.index+': '+(a.failure||a.receipts.at(-1)?.status||'reserved'));lines.push('Unresolved finding IDs: '+recovery.handoff.unresolved.join(', '));}
 if(t.needsReconcile)lines.push('Inspect the pending action, then /reconcile NOTE: '+(t.pendingRequest?.request||t.pendingPhase||t.pendingQA?.invocation||'interrupted provider action'));
 else if(['answer','apply','refresh','discuss','regroom'].includes(guidance.action(t)))lines.push(guidance.menu(t));
 else if(t.stage==='discovery')lines.push(canRecover(t)?'Revised planning is saved. Say proceed for two fresh readiness reviews.':initialRefusal(t)?'Readiness needs revised requirements. Discuss the findings or ask to revise the story here.':'Discuss or revise the requirements here. Rework/integrity stops require /regroom NOTE before another cycle.');
 else if(t.stage==='groom')lines.push('Say proceed to prepare requirements and review readiness.');
 else if(['tests','implement','checks','qa'].includes(t.stage))lines.push(`Say proceed (or /next) for the ${t.stage} step.`);
 else if(t.stage==='dev_complete')lines.push('QA approved. Release and acceptance remain owner-controlled.');
 if(t.groom?.reason)lines.push('Readiness decision: '+t.groom.reason);
 if(t.ownerDeclined)lines.push('The owner declined this proposed scope; revise requirements before fresh review.');
 if(t.groom?.passes)for(const [i,p] of t.groom.passes.entries())lines.push(`Readiness review ${i+1}: ${p.reason}`);
 if(t.reviews?.length){const last=t.reviews.at(-1);lines.push('Latest QA: '+(last.verdict||last.error||'incomplete')+' '+clipped(last.result||'',2000));}
 if(t.groom?.acceptance)lines.push('Acceptance: '+t.groom.acceptance.join('; '));
 if(t.groom?.files)lines.push('Scope: '+t.groom.files.join(', '));
 if(t.groom?.testCommand)lines.push('Tests: '+JSON.stringify(t.groom.testCommand)+'; checks: '+JSON.stringify(t.groom.checkCommand));
 if(t.discovery?.artifacts)lines.push('Planning: '+Object.keys(t.discovery.artifacts).join(', '));
 lines.push('Evidence: '+path.join(store.root,'tasks',t.id+'.json'));return lines.join('\n');
}
module.exports={reviewManifest,project,isContinuation,kickoff,isPlanningRequest,canRecover,status};
