'use strict';
const store=require('./store.cjs'),core=require('./core.cjs');
const MARK='@@GUIDANCE@@';
const contract=`End with exactly one line ${MARK} {"status":"ready|decisions|discussion","summary":"concise finding","questions":[{"id":"D1","question":"Exact owner decision","options":[{"label":"Choice","description":"Tradeoff"}],"multiSelect":false}]}. Use ready only when a current saved narrative artifact contains all requirements and actual owner decisions. List every unresolved decision; recommendations never count as answers. Never invent owner approval. At most 20 questions, 8 options each. No markdown fence around this line.`;
const str=(s,n)=>typeof s==='string'&&s.trim().length>0&&s.length<=n&&!/[\x00-\x08\x0b-\x1f\x7f]/.test(s);
function question(q){
 if(!q||!str(q.id,100)||!str(q.question,2000)||!Array.isArray(q.options)||q.options.length>8||q.options.some(o=>!str(o.label,300)||(o.description!==undefined&&o.description!==''&&!str(o.description,1000))))throw new Error('Malformed structured question');
 if(new Set(q.options.map(o=>o.label)).size!==q.options.length)throw new Error('Duplicate question options');
 return {id:q.id,question:q.question,options:q.options.map(o=>({label:o.label,description:o.description||''})),multiSelect:q.multiSelect===true};
}
function parse(text){
 try{const raw=String(text),lines=raw.split('\n').filter(l=>l.trim()),last=lines.at(-1);if(raw.split(MARK).length!==2||!last?.startsWith(MARK)||last.length>60000)return null;const p=JSON.parse(last.slice(MARK.length));if(!['ready','decisions','discussion'].includes(p.status)||!str(p.summary,2000)||!Array.isArray(p.questions)||p.questions.length>20)return null;const questions=p.questions.map(question);if(new Set(questions.map(q=>q.id)).size!==questions.length||(p.status==='ready'&&questions.length)||(p.status==='decisions'&&!questions.length))return null;return {status:p.status,summary:p.summary,questions};}catch{return null;}
}
const owns=(o,k)=>Boolean(o&&Object.hasOwn(o,k));
const same=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
const put=(o,k,v)=>Object.defineProperty(o,k,{value:v,writable:true,enumerable:true,configurable:true});
class DeferredQuestion extends Error{constructor(command){super('Question deferred; returning to the main prompt.');this.code='QUESTION_DEFERRED';this.command=String(command);}}
// All digests use detached, recursively key-sorted JSON; object insertion order is irrelevant.
function canonical(value){const v=JSON.parse(JSON.stringify(value));const sort=x=>Array.isArray(x)?x.map(sort):x&&typeof x==='object'?Object.fromEntries(Object.keys(x).sort().map(k=>[k,sort(x[k])])):x;return JSON.stringify(sort(v));}
function validateRetirement(t){
 if(t.nativeQuestions!==undefined&&!Array.isArray(t.nativeQuestions))throw Object.assign(new Error('Malformed native question history'),{code:'RECOVERY_CONFLICT'});
 for(const e of t.nativeQuestions||[]){
  if(!e||typeof e!=='object'||Array.isArray(e))throw Object.assign(new Error('Malformed native question entry'),{code:'RECOVERY_CONFLICT'});
  if(Object.hasOwn(e,'retiredAt')||Object.hasOwn(e,'reason')){
   if(typeof e.retiredAt!=='string'||!Number.isFinite(Date.parse(e.retiredAt))||new Date(e.retiredAt).toISOString()!==e.retiredAt||!str(e.reason,100000))throw Object.assign(new Error('Malformed native retirement evidence'),{code:'RECOVERY_CONFLICT'});
  }
 }
}
function currentNative(t,e){return !e.retiredAt&&e.generation===(t.nativeGeneration||'legacy-request');}
function retire(t,reason){validateRetirement(t);let changed=false;const at=new Date().toISOString();for(const e of t.nativeQuestions||[])if(!e.retiredAt){e.retiredAt=at;e.reason=reason;changed=true;}return changed;}
function pending(t){return t.nativeQuestions?.find(e=>currentNative(t,e)&&!e.answer)?.question||t.guidance?.questions?.find(q=>!q.retiredAt&&!owns(t.guidance.answers,q.id));}
function planningHalted(t){return Boolean(t&&(core.hardHalt(t)||(t.cycleRework||0)>=3));}
function planningQuestion(t){
 if(!t||t.needsReconcile||t.pendingRequest||t.discovery?.pending||planningHalted(t)||action(t)==='regroom')return null;
 const q=pending(t);if(!q||t.nativeQuestions?.some(e=>currentNative(t,e)&&e.question===q))return null;
 return {question:JSON.parse(JSON.stringify(q)),digest:store.hash(canonical({taskId:t.id,stage:t.stage??null,currentRequest:t.currentRequest??null,guidance:t.guidance??null,recovery:t.upstreamRecovery??null}))};
}
function unsynced(t){return (t.decisions||[]).some(d=>!d.appliedAt)||(Object.keys(t.guidance?.answers||{}).length>0&&!t.guidance?.applied);}
function invalidate(t,reason){if(t.guidance){t.guidanceHistory??=[];t.guidanceHistory.push(JSON.parse(JSON.stringify(t.guidance)));t.guidance={...t.guidance,status:'discussion',summary:reason,audited:false,applied:false};}}
function record(t,text,{audited=false,applied=[],evidence=null}={}){
 const p=parse(text),old=t.guidance; t.guidanceHistory??=[];if(old)t.guidanceHistory.push(JSON.parse(JSON.stringify(old)));
 const next=p||{status:'unknown',summary:'Planning readiness is unknown. Refresh guided decisions or continue discussion.',questions:[]};
 for(const q of old?.questions||[])if(!owns(old.answers,q.id)){
  const index=next.questions.findIndex(x=>x.id===q.id);
  if(index<0)next.questions.push(q);
  else if(!same(next.questions[index],q)){next.questions[index]=q;next.status='unknown';next.summary='An unresolved question changed. Resolve the original decision before refreshing its replacement.';}
  if(next.status==='ready')next.status='decisions';
 }
 const answers={};for(const q of next.questions)if(owns(old?.answers,q.id)&&same(old.questions.find(x=>x.id===q.id),q))put(answers,q.id,old.answers[q.id]);
 const at=new Date().toISOString();
 if(audited&&p&&evidence)for(const d of applied)if((t.decisions||[]).includes(d)&&!d.appliedAt){d.appliedAt=at;d.applicationEvidence=evidence;}
 t.guidance={...next,answers,applied:audited&&!(t.decisions||[]).some(d=>!d.appliedAt),audited,at};
}
function answer(t,q,input,nativeEntry){
 // An explicit handle must never revive a retired or old-generation question.
 if(nativeEntry&&(!(t.nativeQuestions||[]).includes(nativeEntry)||!currentNative(t,nativeEntry)||nativeEntry.answer||!same(nativeEntry.question,q)))return null;
 const native=nativeEntry||t.nativeQuestions?.find(e=>currentNative(t,e)&&!e.answer&&same(e.question,q));
 const planning=t.guidance?.questions?.find(current=>!current.retiredAt&&!owns(t.guidance.answers,current.id)&&same(current,q));
 if(!native&&!planning)return null;
 const raw=String(input),s=raw.trim();if(!s||raw.length>8000||/[\x00-\x08\x0b-\x1f\x7f]/.test(raw))return null;if(s==='/defer')return {deferred:true};if(s.startsWith('/'))return null;
 let labels;if(s.startsWith('=')){if(!s.slice(1).trim())return null;labels=[s.slice(1)];}
 else if(q.options.length&&/^\d+(?:\s*,\s*\d+)*$/.test(s)){const indexes=s.split(',').map(x=>Number(x)-1);if((!q.multiSelect&&indexes.length!==1)||new Set(indexes).size!==indexes.length||indexes.some(i=>i<0||i>=q.options.length))return null;labels=indexes.map(i=>q.options[i].label);}else labels=[raw];
 const a={raw,labels,at:new Date().toISOString()};if(native){native.answer=a;native.complete=true;}else {t.guidance??={answers:{}};put(t.guidance.answers,q.id,a);t.guidance.applied=false;}
 t.decisions??=[];t.decisions.push({question:JSON.parse(JSON.stringify(q)),answer:a,...(native?{native:true,generation:native.generation,...(!['discover','discovery','groom'].includes(t.stage)?{appliedAt:a.at,execution:true}:{})}:{})});return a;
}
function render(q){return `${q.id}: ${q.question}\n`+q.options.map((o,i)=>`${i+1}. ${o.label}${o.description?' — '+o.description:''}`).join('\n')+'\nChoose a number'+(q.multiSelect?' (comma-separated for multiple)':'')+', type your own answer (prefix = for a literal number), or /defer. Use /discuss TEXT for discussion; slash commands remain available.';}
function action(t){
 if(!t)return null;if(t.needsReconcile||t.pendingRequest||t.discovery?.pending)return 'reconcile';
 if(t.upstreamRecovery&&!['resumed','human_required'].includes(t.upstreamRecovery.state))return 'recovery';
 if(t.stage==='discovery'&&(t.red||t.testWrite||t.reviews?.length||t.cycleRework||t.rework||t.readinessRefusal===false))return 'regroom';
 if(pending(t))return 'answer';if(unsynced(t)||(t.decisions||[]).some(d=>!d.appliedAt))return 'apply';
 if(['discover','discovery','groom'].includes(t.stage)){if(!t.guidance||t.guidance.status==='unknown')return 'refresh';if(!t.guidance.audited)return 'apply';if(t.guidance.status!=='ready')return 'discuss';return 'groom';}
 if(['tests','implement','checks','qa'].includes(t.stage))return 'next';return null;
}
function menu(t){const a=action(t);if(a==='answer')return render(pending(t));return {recovery:'Continue the saved upstream recovery with /next.',apply:'1. Apply recorded answers to the draft (/apply).',refresh:'1. Refresh guided decisions read-only (/refresh). Readiness is unknown.',groom:'1. Review readiness with two independent grooms (/groom).',next:`1. Start the ${t.stage} step (/next).`,reconcile:'Inspect interrupted progress, then /reconcile NOTE.',regroom:'Recovery requires /regroom NOTE; decisions cannot bypass this stop.',discuss:'Continue discovery; planning is not ready for grooming.'}[a]||'';}
async function native(t,provider,questions,ask,save=()=>store.save(t)){
 if(!Array.isArray(questions)||!questions.length||questions.length>20)throw new Error('Malformed native questions');
 if(questions.some(q=>q.isSecret))throw new Error('Secret input unsupported; use the native client.');
 const qs=questions.map((q,i)=>question({...q,id:q.id||`${provider}-${i+1}`}));if(new Set(qs.map(q=>q.id)).size!==qs.length)throw new Error('Duplicate native question IDs');const result={};
 t.nativeQuestions??=[];const generation=t.nativeGeneration||'legacy-request';
 const prior=[...t.nativeQuestions],used=new Set();const entries=qs.map(q=>{let entry=prior.find(e=>!used.has(e)&&!e.retiredAt&&e.generation===generation&&same({...e.question,id:''},{...q,id:''}));if(!entry){entry={provider,generation,question:q};t.nativeQuestions.push(entry);}used.add(entry);return entry;});
 save(); // Persist the complete validated batch before the first owner prompt.
 for(let i=0;i<qs.length;i++){const q=qs[i],entry=entries[i];
  while(!entry.answer){const raw=await ask(render(q)+'\nAnswer: ',{kind:'decision',taskId:t.id,provider,generation,...q});if(String(raw).trim().startsWith('/'))throw new DeferredQuestion(raw);const a=answer(t,entry.question,raw,entry);if(!a||a.deferred)continue;save();}
  put(result,q.id,entry.answer.labels);entry.complete=true;save();
 }
 return result;
}
module.exports={planningHalted,validateRetirement,canonical,planningQuestion,retire,currentNative,contract,parse,question,record,pending,unsynced,answer,render,action,menu,native,invalidate,DeferredQuestion};
