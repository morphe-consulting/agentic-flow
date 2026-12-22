const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const os=require('node:os');
const path=require('node:path');
const {review,verdict}=require('../qa-runner.cjs');
const {spawnSync}=require('node:child_process');
const crypto=require('node:crypto');
const core=require('../terminal/core.cjs');

function injectedReview(bytes, {historical=false, status=0, runError, fsOverride, inspectInput}={}) {
 const source=fs.readFileSync(require.resolve('../qa-runner.cjs'),'utf8').replace(/^#![^\n]*\n/,'');
 const module={exports:{}};
 const inject=name=>name==='node:fs'&&fsOverride?fsOverride:name==='node:child_process'?{spawnSync:(_bin,args,options)=>{
  inspectInput?.(options.input);
  assert.ok(args.includes('--output-last-message'),'completed failure must not launch fallback');
  if(bytes!==null)fs.writeFileSync(args[args.indexOf('--output-last-message')+1],bytes);
  return {status,error:runError,stdout:(historical?JSON.stringify({type:'error',message:'rate limit'})+'\n':'')+JSON.stringify({type:'turn.completed'})+'\n'};
 }}:name==='./terminal/core.cjs'?core:require(name);
 new Function('require','module','exports',source)(inject,module,module.exports);
 return module.exports.review('fixture',{});
}
for(const [label,bytes,category] of [
 ['missing',null,'missing_output'],['empty',Buffer.alloc(0),'empty_output'],
 ['malformed',Buffer.from('private 🧪 evidence\r\n@@VERDICT@@: WRONG\n'),'invalid_content'],
 ['invalid UTF-8',Buffer.from([0xff,0xfe]),'invalid_content']
])test(`completed ${label} output retains non-authoritative diagnostics and never falls back`,()=>{
 const r=injectedReview(bytes,{historical:true});
 assert.equal(r.is_error,true);assert.equal(r.verdict,null);assert.equal(r.result,'');assert.equal(r.fallback_reason,null);
 assert.equal(r.diagnostic.authoritative,false);assert.equal(r.diagnostic.category,category);
 assert.equal(r.diagnostic.output_exists,bytes!==null);
 if(bytes===null){assert.equal(r.diagnostic.byte_length,null);assert.equal(r.diagnostic.sha256,null);assert.equal(r.diagnostic.raw_text,undefined);}
 else {assert.equal(r.diagnostic.byte_length,bytes.length);assert.equal(r.diagnostic.sha256,crypto.createHash('sha256').update(bytes).digest('hex'));assert.equal(r.diagnostic.raw_text,bytes.toString('utf8'));assert.deepEqual(Buffer.from(r.diagnostic.raw_base64,'base64'),bytes);assert.equal(r.diagnostic.text_length,bytes.toString('utf8').length);}
 const t=core.newTask('/fixture','fixture','build');t.stage='qa';core.recordReview(t,r);assert.equal(t.rework,0);assert.equal(t.cycleRework,0);assert.equal(t.upstreamRecovery,undefined);
});
test('oversized failed output is retained in full privately with original digest and no inline truncation',()=>{
 const bytes=Buffer.from('x'.repeat(1024*1024+1)),r=injectedReview(bytes);
 try{assert.equal(r.diagnostic.retention,'local_file');assert.equal(r.diagnostic.raw_text,undefined);assert.equal(r.diagnostic.byte_length,bytes.length);assert.equal(r.diagnostic.sha256,crypto.createHash('sha256').update(bytes).digest('hex'));assert.deepEqual(fs.readFileSync(r.diagnostic.raw_path),bytes);assert.equal(fs.statSync(r.diagnostic.raw_path).mode&0o777,0o600);assert.deepEqual(fs.readdirSync(path.dirname(r.diagnostic.raw_path)),['last.txt']);}
 finally{if(r.diagnostic?.raw_path)fs.rmSync(path.dirname(r.diagnostic.raw_path),{recursive:true,force:true});}
});
test('completed nonzero provider exit retains last-message evidence without fallback',()=>{
 const r=injectedReview(Buffer.from('private completed failure'),{historical:true,status:1,runError:{code:'ETIMEDOUT'}});assert.equal(r.error,'codex_review_failed');assert.equal(r.diagnostic.raw_text,'private completed failure');assert.equal(r.verdict,null);assert.equal(r.diagnostic.exit_code,1);assert.equal(r.diagnostic.spawn_error_code,'ETIMEDOUT');
});
for(const kind of ['initial_read','open','read','read_and_chmod'])test('completed output survives injected '+kind+' failure',()=>{
 const fault=()=>Object.assign(new Error('injected I/O failure'),{code:'EIO'});
 const override={...fs,readFileSync:(file,...args)=>{if(path.basename(String(file))==='last.txt')throw fault();return fs.readFileSync(file,...args);}};
 if(kind==='open')override.openSync=(file,...args)=>{if(path.basename(String(file))==='last.txt')throw fault();return fs.openSync(file,...args);};
 if(kind.startsWith('read'))override.readSync=()=>{throw fault();};
 if(kind==='read_and_chmod')override.chmodSync=()=>{throw Object.assign(new Error('chmod denied'),{code:'EPERM'});};
 const bytes=Buffer.from('private original evidence'),r=injectedReview(bytes,{fsOverride:override,historical:true});
 try{assert.equal(r.is_error,true);assert.equal(r.verdict,null);assert.equal(r.result,'');assert.equal(r.diagnostic.initial_read_error_code,'EIO');
 if(kind==='initial_read'){assert.equal(r.diagnostic.raw_text,bytes.toString());}
 else{assert.equal(r.diagnostic.retention,'local_file');assert.equal(r.diagnostic.read_error_code,'EIO');assert.deepEqual(fs.readFileSync(r.diagnostic.raw_path),bytes);assert.equal(fs.statSync(path.dirname(r.diagnostic.raw_path)).mode&0o777,0o700);if(kind==='read_and_chmod')assert.equal(r.diagnostic.permission_error_code,'EPERM');}
 }finally{if(r.diagnostic.raw_path)fs.rmSync(path.dirname(r.diagnostic.raw_path),{recursive:true,force:true});}
});
test('diagnostic error cannot change prior ordinary or lifetime rework counters',()=>{
 const t=core.newTask('/fixture','fixture','build');t.stage='qa';t.rework=8;t.cycleRework=2;t.reviews=[{verdict:'REQUEST_CHANGES',is_error:false}];
 core.recordReview(t,injectedReview(Buffer.from('invalid completed review')));assert.equal(t.rework,8);assert.equal(t.cycleRework,2);assert.equal(t.stage,'qa');assert.equal(t.upstreamRecovery,undefined);
});
test('provider input contains literal accepted protocol and exact limits',()=>{
 injectedReview(Buffer.from('@@VERDICT@@: APPROVE'),{inspectInput:input=>{
 assert.ok(input.includes('Approval has no findings marker and no halt reason. A valid approval is exactly:\n@@VERDICT@@: APPROVE'));
 assert.ok(input.includes('Storage loses writes.\n@@FINDINGS@@ {"version":1,"findings":[{"evidence":"Storage loses writes.","refs":["storage.cjs:10"]}]}\n@@VERDICT@@: REQUEST_CHANGES'));
 assert.ok(input.includes('@@HALT_REASON@@: budget\n@@VERDICT@@: HALT_REWORK'));assert.ok(input.includes('Use LF, not CRLF'));assert.ok(input.includes('1–100 findings'));assert.ok(input.includes('20,000'));assert.ok(input.includes('300,000'));assert.ok(input.includes('at most 30'));assert.ok(input.includes('500 UTF-16'));assert.ok(input.includes('legacy marker-free rejections'));
 }});
});
for(const size of [1024*1024-1,1024*1024,1024*1024+1])test('exact byte retention at inline boundary '+size,()=>{
 const bytes=Buffer.alloc(size,0xff),r=injectedReview(bytes);
 try{assert.equal(r.diagnostic.byte_length,size);assert.equal(r.diagnostic.sha256,crypto.createHash('sha256').update(bytes).digest('hex'));
 if(size<=1024*1024){assert.equal(r.diagnostic.retention,'receipt');assert.deepEqual(Buffer.from(r.diagnostic.raw_base64,'base64'),bytes);}
 else{assert.equal(r.diagnostic.retention,'local_file');assert.deepEqual(fs.readFileSync(r.diagnostic.raw_path),bytes);}
 }finally{if(r.diagnostic.raw_path)fs.rmSync(path.dirname(r.diagnostic.raw_path),{recursive:true,force:true});}
});
test('private receipt permissions apply before each write including existing public receipt',()=>{
 const root=fs.mkdtempSync(path.join(os.tmpdir(),'qa-write-timing-')),out=path.join(root,'receipt.json');
 try{fs.writeFileSync(out,'old',{mode:0o644});fs.chmodSync(out,0o644);
 const source=fs.readFileSync(require.resolve('../qa-runner.cjs'),'utf8').replace(/^#![^\n]*\n/,'');let writes=0;
 const override={...fs,writeFileSync:(file,text,...args)=>{if(typeof file==='number'){writes++;assert.equal(fs.fstatSync(file).mode&0o777,0o600);}return fs.writeFileSync(file,text,...args);}};
 const module={exports:{}};
 const inject=name=>name==='node:fs'?override:name==='node:child_process'?{spawnSync:(_bin,args)=>{fs.writeFileSync(args[args.indexOf('--output-last-message')+1],'private bytes');return {status:0,stdout:JSON.stringify({type:'turn.completed'})};}}:name==='./terminal/core.cjs'?core:require(name);
 new Function('require','module','exports',source)(inject,module,module.exports);assert.equal(module.exports.main([out,'fixture']),1);assert.equal(writes,2);assert.equal(JSON.parse(fs.readFileSync(out)).diagnostic.raw_text,'private bytes');
 }finally{fs.rmSync(root,{recursive:true,force:true});}
});
test('valid completion keeps existing result fields and has no failure diagnostic',()=>{
 const r=injectedReview(Buffer.from('\n@@VERDICT@@: APPROVE\n'));assert.equal(r.result,'@@VERDICT@@: APPROVE');assert.equal(r.verdict,'APPROVE');assert.equal(r.diagnostic,undefined);
});
for(const code of ['ENOSPC','EPERM'])test('inline original evidence survives final receipt '+code+' failure',()=>{
 const root=fs.mkdtempSync(path.join(os.tmpdir(),'qa-receipt-fault-')),out=path.join(root,'receipt.json');let last,writes=0,chmods=0;
 try{
 const source=fs.readFileSync(require.resolve('../qa-runner.cjs'),'utf8').replace(/^#![^\n]*\n/,'');const module={exports:{}};
 const fault=()=>Object.assign(new Error('injected final receipt fault'),{code});
 const override={...fs,writeFileSync:(file,...args)=>{if(typeof file==='number'&&++writes===2&&code==='ENOSPC')throw fault();return fs.writeFileSync(file,...args);},fchmodSync:(fd,...args)=>{if(++chmods===2&&code==='EPERM')throw fault();return fs.fchmodSync(fd,...args);}};
 const inject=name=>name==='node:fs'?override:name==='node:child_process'?{spawnSync:(_bin,args)=>{last=args[args.indexOf('--output-last-message')+1];fs.writeFileSync(last,'private original evidence');return {status:0,stdout:JSON.stringify({type:'turn.completed'})};}}:name==='./terminal/core.cjs'?core:require(name);
 new Function('require','module','exports',source)(inject,module,module.exports);
 // Persistence failure must remain explicit without deleting recoverable evidence.
 let status;try{status=module.exports.main([out,'fixture']);}catch{}
 assert.equal(fs.existsSync(last),true);assert.equal(fs.readFileSync(last,'utf8'),'private original evidence');assert.equal(fs.statSync(path.dirname(last)).mode&0o777,0o700);assert.equal(status,1);
 }finally{if(last)fs.rmSync(path.dirname(last),{recursive:true,force:true});fs.rmSync(root,{recursive:true,force:true});}
});
test('malformed Claude final bytes and metadata survive partial staging ENOSPC',()=>{
 const root=fs.mkdtempSync(path.join(os.tmpdir(),'qa-claude-stage-')),out=path.join(root,'receipt.json');let calls=0,last;
 const raw='private malformed 🧪 final\r\n';const bytes=Buffer.from(raw);
 try{
 const source=fs.readFileSync(require.resolve('../qa-runner.cjs'),'utf8').replace(/^#![^\n]*\n/,'');const module={exports:{}};
 const override={...fs,writeFileSync:(file,text,...args)=>{if(path.basename(String(file))==='last.txt'){last=file;fs.writeFileSync(file,Buffer.from(text).subarray(0,4),...args);throw Object.assign(new Error('partial stage'),{code:'ENOSPC'});}return fs.writeFileSync(file,text,...args);}};
 const inject=name=>name==='node:fs'?override:name==='node:child_process'?{spawnSync:()=>++calls===1?{status:1,stdout:JSON.stringify({type:'error',message:'not logged in'})}:{status:0,stdout:JSON.stringify({type:'result',subtype:'success',is_error:false,result:raw,unrelated:'never persist'})}}:name==='./terminal/core.cjs'?core:require(name);
 new Function('require','module','exports',source)(inject,module,module.exports);assert.equal(module.exports.main([out,'fixture']),1);
 const r=JSON.parse(fs.readFileSync(out));assert.equal(r.error,'claude_review_failed');assert.equal(r.provider,'claude');assert.equal(r.result,'');assert.equal(r.verdict,null);assert.equal(r.diagnostic.authoritative,false);assert.equal(r.diagnostic.staging_error_code,'ENOSPC');assert.equal(r.diagnostic.raw_text,raw);assert.deepEqual(Buffer.from(r.diagnostic.raw_base64,'base64'),bytes);assert.equal(r.diagnostic.byte_length,bytes.length);assert.equal(r.diagnostic.sha256,crypto.createHash('sha256').update(bytes).digest('hex'));assert.ok(!JSON.stringify(r).includes('never persist'));
 }finally{if(last)fs.rmSync(path.dirname(last),{recursive:true,force:true});fs.rmSync(root,{recursive:true,force:true});}
});
for(const size of ['small','oversized'])test('malformed Claude '+size+' final evidence survives staging-directory creation ENOSPC',()=>{
 const root=fs.mkdtempSync(path.join(os.tmpdir(),'qa-claude-dir-')),out=path.join(root,'receipt.json');let calls=0,directories=0;
 const raw=size==='small'?'private malformed 🧪 final\r\n':'x'.repeat(1024*1024+1),bytes=Buffer.from(raw),usage={input_tokens:123,output_tokens:45};
 try{
 const source=fs.readFileSync(require.resolve('../qa-runner.cjs'),'utf8').replace(/^#![^\n]*\n/,'');const module={exports:{}};
 const override={...fs,mkdtempSync:(...args)=>{if(++directories===2)throw Object.assign(new Error('directory creation failed'),{code:'ENOSPC'});return fs.mkdtempSync(...args);}};
 const inject=name=>name==='node:fs'?override:name==='node:child_process'?{spawnSync:()=>++calls===1?{status:1,stdout:JSON.stringify({type:'error',message:'not logged in'})}:{status:0,stdout:JSON.stringify({type:'result',subtype:'success',is_error:false,result:raw,usage,unrelated:'never persist'})}}:name==='./terminal/core.cjs'?core:require(name);
 new Function('require','module','exports',source)(inject,module,module.exports);assert.equal(module.exports.main([out,'fixture']),1);
 const r=JSON.parse(fs.readFileSync(out));assert.equal(calls,2);assert.equal(directories,2);assert.equal(r.error,'claude_review_failed');assert.equal(r.provider,'claude');assert.equal(r.model,process.env.CLAUDE_MODEL_VERIFY||'opus');assert.equal(r.fallback_reason,'codex_unavailable');assert.deepEqual(r.usage,usage);assert.equal(r.is_error,true);assert.equal(r.result,'');assert.equal(r.verdict,null);
 assert.equal(r.diagnostic.authoritative,false);assert.equal(r.diagnostic.category,'invalid_content');assert.equal(r.diagnostic.output_exists,true);assert.equal(r.diagnostic.retention,'receipt');assert.equal(r.diagnostic.staging_error_code,'ENOSPC');assert.equal(r.diagnostic.raw_text,raw);assert.deepEqual(Buffer.from(r.diagnostic.raw_base64,'base64'),bytes);assert.equal(r.diagnostic.byte_length,bytes.length);assert.equal(r.diagnostic.text_length,raw.length);assert.equal(r.diagnostic.sha256,crypto.createHash('sha256').update(bytes).digest('hex'));assert.equal(r.diagnostic.raw_path,undefined);assert.equal(r.diagnostic.partial_staging_path,undefined);assert.equal(r.diagnostic.recovery_write_error_code,undefined);assert.equal(fs.statSync(out).mode&0o777,0o600);assert.ok(!JSON.stringify(r).includes('never persist'));
 }finally{fs.rmSync(root,{recursive:true,force:true});}
});
test('empty-findings approval remains invalid and its exact final message is retained',()=>{
 const raw='@@FINDINGS@@ {"version":1,"findings":[]}\n@@VERDICT@@: APPROVE',r=injectedReview(Buffer.from(raw));assert.equal(verdict(raw),null);assert.equal(r.is_error,true);assert.equal(r.result,'');assert.equal(r.verdict,null);assert.equal(r.diagnostic.raw_text,raw);
});
test('completed malformed Claude fallback preserves only final result evidence',()=>{
 const source=fs.readFileSync(require.resolve('../qa-runner.cjs'),'utf8').replace(/^#![^\n]*\n/,'');
 const module={exports:{}};let calls=0;
 const inject=name=>name==='node:child_process'?{spawnSync:()=>++calls===1?{status:1,stdout:JSON.stringify({type:'error',message:'not logged in'})}:{status:0,stdout:JSON.stringify({type:'result',subtype:'success',is_error:false,result:'private malformed final',unrelated:'never persist'})}}:name==='./terminal/core.cjs'?core:require(name);
 new Function('require','module','exports',source)(inject,module,module.exports);
 const r=module.exports.review('fixture',{});assert.equal(calls,2);assert.equal(r.is_error,true);assert.equal(r.result,'');assert.equal(r.verdict,null);assert.equal(r.provider,'claude');assert.equal(r.diagnostic.raw_text,'private malformed final');assert.ok(!JSON.stringify(r).includes('never persist'));
});
test('failed CLI receipt is private and never prints raw reviewer text',()=>{
 const root=fs.mkdtempSync(path.join(os.tmpdir(),'qa-private-'));
 try{const bin=path.join(root,'codex'),out=path.join(root,'receipt.json');
 fs.writeFileSync(bin,`#!/usr/bin/env node\nconst fs=require('fs'),a=process.argv;fs.writeFileSync(a[a.indexOf('--output-last-message')+1],'private reviewer evidence');console.log(JSON.stringify({type:'turn.completed'}));`);fs.chmodSync(bin,0o755);
 const r=spawnSync(process.execPath,[require.resolve('../qa-runner.cjs'),out,'fixture'],{env:{...process.env,EXECUTABLE_CODEX_BIN:bin},encoding:'utf8'});
 assert.equal(r.status,1);assert.equal(r.stdout,'invalid_review_verdict\n');assert.ok(!r.stderr.includes('private reviewer evidence'));assert.equal(fs.statSync(out).mode&0o777,0o600);assert.equal(JSON.parse(fs.readFileSync(out)).diagnostic.raw_text,'private reviewer evidence');
 }finally{fs.rmSync(root,{recursive:true,force:true});}
});
test('structured protocol remains fail-closed for CRLF, extra prose, mismatched bodies and duplicate markers',()=>{
 const body='Storage defect.',line='@@FINDINGS@@ '+JSON.stringify({version:1,findings:[{evidence:body,refs:['AC1']}]});
 const valid=body+'\n'+line+'\n@@VERDICT@@: REQUEST_CHANGES';assert.equal(verdict(valid),'REQUEST_CHANGES');
 for(const text of [valid.replaceAll('\n','\r\n'),'summary\n'+valid,valid.replace(body+'\n','Different defect.\n'),valid.replace(line,line+'\n'+line),valid.replace('@@VERDICT@@:', '@@HALT_REASON@@: wrong\n@@VERDICT@@:')])assert.equal(verdict(text),null);
 assert.equal(verdict('legacy defect\n@@VERDICT@@: REQUEST_CHANGES'),'REQUEST_CHANGES');
});

test('missing prompt file invalidates an earlier approval',()=>{
  const root=fs.mkdtempSync(path.join(os.tmpdir(),'qa-stale-'));
  try {
    const out=path.join(root,'review.json');fs.writeFileSync(out,'{"verdict":"APPROVE"}');
    const run=spawnSync(process.execPath,[path.join(__dirname,'../qa-runner.cjs'),out,'--prompt-file',path.join(root,'missing')]);
    assert.equal(run.status,1);
    assert.equal(JSON.parse(fs.readFileSync(out)).is_error,true);
  }finally{fs.rmSync(root,{recursive:true,force:true});}
});

test('only a unique terminal verdict is accepted',()=>{
  assert.equal(verdict('Findings\n@@VERDICT@@: APPROVE'),'APPROVE');
  assert.equal(verdict('@@VERDICT@@: APPROVE\nextra'),null);
  assert.equal(verdict('@@VERDICT@@: APPROVE\n@@VERDICT@@: APPROVE'),null);
});
for(const mode of ['approve','reject','malformed','failed']) {
 test(`provider ${mode} fails or passes appropriately`,()=>{
  const root=fs.mkdtempSync(path.join(os.tmpdir(),'qa-test-'));
  try {
   const bin=path.join(root,'codex');
   fs.writeFileSync(bin,`#!/usr/bin/env node
const fs=require('node:fs');const a=process.argv.slice(2);
if(a[a.indexOf('--sandbox')+1]!=='read-only'||process.env.EXECUTABLE_QA_SESSION!=='1'||Object.keys(process.env).some(k=>k.startsWith('BMAD_LOOP_')))process.exit(8);
const last=a[a.indexOf('--output-last-message')+1];
fs.writeFileSync(last,${JSON.stringify(mode==='approve'?'@@VERDICT@@: APPROVE':mode==='reject'?'@@VERDICT@@: REQUEST_CHANGES':'not a verdict')});
console.log(JSON.stringify({type:${JSON.stringify(mode==='failed'?'turn.failed':'turn.completed')}}));
process.exit(${mode==='failed'?1:0});\n`);
   fs.chmodSync(bin,0o755);
   const result=review('Review the fixture',{...process.env,EXECUTABLE_CODEX_BIN:bin,
      BMAD_LOOP_TASK_ID:'parent-task',BMAD_LOOP_RUN_DIR:'/parent/run',BMAD_LOOP_EVENTS_DIR:'/parent/events'});
   assert.equal(result.is_error,!['approve','reject'].includes(mode));
   if(mode==='reject')assert.equal(result.verdict,'REQUEST_CHANGES');
   if(mode==='approve')assert.equal(result.verdict,'APPROVE');
   assert.equal(result.fallback_reason,null);
  }finally{fs.rmSync(root,{recursive:true,force:true});}
 });
}

for(const mode of ['unavailable','reject','malformed'])test(`Claude fallback only for Codex availability: ${mode}`,()=>{
 const root=fs.mkdtempSync(path.join(os.tmpdir(),'qa-fallback-'));
 try{
  const codex=path.join(root,'codex'),claude=path.join(root,'claude'),called=path.join(root,'called');
  fs.writeFileSync(codex,`#!/usr/bin/env node
const fs=require('fs'),a=process.argv;
if(${JSON.stringify(mode)}==='unavailable'){console.log(JSON.stringify({type:'error',message:'not logged in'}));process.exit(1);}
fs.writeFileSync(a[a.indexOf('--output-last-message')+1],${JSON.stringify(mode==='reject'?'@@VERDICT@@: REQUEST_CHANGES':'bad')});
console.log(JSON.stringify({type:'turn.completed'}));`);
  fs.writeFileSync(claude,`#!/usr/bin/env node
const fs=require('fs'),a=process.argv;
if(a[a.indexOf('--tools')+1]!=='Read,Glob,Grep'||!a.includes('dontAsk'))process.exit(9);
fs.writeFileSync(${JSON.stringify(called)},'called');
console.log(JSON.stringify({type:'result',subtype:'success',is_error:false,result:'@@VERDICT@@: APPROVE'}));`);
  fs.chmodSync(codex,0o755);fs.chmodSync(claude,0o755);
  const r=review('fixture',{...process.env,EXECUTABLE_CODEX_BIN:codex,EXECUTABLE_CLAUDE_BIN:claude});
  assert.equal(fs.existsSync(called),mode==='unavailable');
  if(mode==='unavailable'){assert.equal(r.provider,'claude');assert.equal(r.verdict,'APPROVE');assert.equal(r.fallback_reason,'codex_unavailable');}
 }finally{fs.rmSync(root,{recursive:true,force:true});}
});
for(const text of ['@@VERDICT@@: REQUEST_CHANGES','malformed'])test('completed QA never switches reviewer after historical rate error: '+text,()=>{
 const root=fs.mkdtempSync(path.join(os.tmpdir(),'qa-completed-'));
 try{const bin=path.join(root,'codex');fs.writeFileSync(bin,`#!/usr/bin/env node
const fs=require('fs'),a=process.argv;fs.writeFileSync(a[a.indexOf('--output-last-message')+1],${JSON.stringify(text)});
console.log(JSON.stringify({type:'error',message:'rate limit'}));console.log(JSON.stringify({type:'turn.completed'}));`);fs.chmodSync(bin,0o755);
 const r=review('fixture',{...process.env,EXECUTABLE_CODEX_BIN:bin,EXECUTABLE_CLAUDE_BIN:'/must-not-launch-claude'});
 assert.equal(r.provider,'codex');assert.equal(r.fallback_reason,null);assert.equal(r.is_error,text==='malformed');if(text!=='malformed')assert.equal(r.verdict,'REQUEST_CHANGES');
 }finally{fs.rmSync(root,{recursive:true,force:true});}
});
