'use strict';
const fs=require('node:fs'),path=require('node:path'),os=require('node:os'),crypto=require('node:crypto');
const {spawnSync}=require('node:child_process');
const root=process.env.EXECUTABLE_STATE_DIR||require('../paths.cjs').stateHome();
function hash(v){return crypto.createHash('sha256').update(v).digest('hex');}
function secondary(primary,error){if(!primary)return error;(primary.cleanupErrors??=[]).push(error);return primary;}
function syncDir(p){let fd,error;try{fd=fs.openSync(p,'r');fs.fsyncSync(fd);}catch(e){error=e;}finally{if(fd!==undefined)try{fs.closeSync(fd);}catch(e){error=secondary(error,e);}}if(error)throw error;}
const pendingDirs=new Set();
function privateDir(p){
 try{if(!fs.statSync(p).isDirectory())throw new Error('Storage parent is not a directory: '+p);}
 catch(e){if(e.code!=='ENOENT')throw e;const parent=path.dirname(p);privateDir(parent);try{fs.mkdirSync(p,{mode:0o700});pendingDirs.add(p);pendingDirs.add(parent);}catch(e){if(e.code!=='EEXIST')throw e;if(!fs.statSync(p).isDirectory())throw e;}}
 for(const dir of pendingDirs){syncDir(dir);pendingDirs.delete(dir);}return p;
}
function taskPath(id){if(typeof id!=='string'||!/^[a-f0-9-]{36}$/.test(id))throw new Error('Invalid task ID');return path.join(privateDir(path.join(root,'tasks')),id+'.json');}
function readOptional(p){try{return JSON.parse(fs.readFileSync(p,'utf8'));}catch(e){if(e.code==='ENOENT')return undefined;throw e;}}
function uncertain(cause){if(cause?.code==='COMMIT_UNCERTAIN')return cause;const e=new Error('Commit uncertain after replacement; finish retained cleanup and reload authoritative storage before retrying',{cause});e.code='COMMIT_UNCERTAIN';e.committed=true;return e;}
// A guard is an exclusive, private metadata file. Never reclaim it automatically.
// Its finish closure retains inode/token identity and an outstanding parent sync.
function guard(file){
 const p=file+'.guard',owner={pid:process.pid,token:crypto.randomUUID(),resource:file,created:new Date().toISOString()};
 let fd,identity,ready=false,removed=false,finished=false;
 function assertHeld(){
  const st=fs.lstatSync(p);if(!identity||st.dev!==identity.dev||st.ino!==identity.ino||!st.isFile())throw new Error('Guard ownership changed; evidence retained: '+p);
  if(ready&&readOptional(p)?.token!==owner.token)throw new Error('Guard token changed; evidence retained: '+p);
 }
 function finish(){
  if(finished)return;
  if(!removed){assertHeld();fs.unlinkSync(p);removed=true;}
  // A successor may have acquired the path. Only sync now; never unlink it.
  syncDir(path.dirname(p));finished=true;
 }
 finish.assertHeld=assertHeld;finish.isHeld=()=>!removed;finish.owner=owner;
 try{fd=fs.openSync(p,'wx',0o600);identity=fs.fstatSync(fd);fs.writeFileSync(fd,JSON.stringify(owner)+'\n');fs.fsyncSync(fd);fs.closeSync(fd);fd=undefined;ready=true;syncDir(path.dirname(p));}
 catch(e){
  if(!identity&&e.code==='EEXIST'){const busy=new Error('Storage ownership guard exists; inspect its metadata and repair only after proving the writer stopped: '+p);busy.code='STORE_BUSY';busy.guardPath=p;throw busy;}
  if(fd!==undefined)try{fs.closeSync(fd);}catch(cleanup){secondary(e,cleanup);}
  if(identity){e.recoverCleanup=finish;e.guardOwner=owner;try{finish();}catch(cleanup){secondary(e,cleanup);}}throw e;
 }
 return finish;
}
function atomic(file,value){
 privateDir(path.dirname(file));const tmp=file+'.'+process.pid+'.'+crypto.randomUUID()+'.tmp';let fd,owned=false,renamed=false,error;
 try{fd=fs.openSync(tmp,'wx',0o600);owned=true;fs.writeFileSync(fd,JSON.stringify(value,null,2)+'\n');fs.fsyncSync(fd);fs.closeSync(fd);fd=undefined;fs.renameSync(tmp,file);renamed=true;syncDir(path.dirname(file));}
 catch(e){error=renamed?uncertain(e):e;}
 finally{
  if(fd!==undefined)try{fs.closeSync(fd);}catch(e){error=secondary(error,renamed?uncertain(e):e);}
  if(owned&&!renamed)try{fs.unlinkSync(tmp);}catch(e){if(e.code!=='ENOENT')error=secondary(error,e);}
 }
 if(error)throw error;
}
function revision(t){const n=Object.hasOwn(t,'revision')?t.revision:0;if(!Number.isSafeInteger(n)||n<0)throw new Error('Invalid task revision');return n;}
function envelope(t,id){if(!t||typeof t!=='object'||Array.isArray(t)||t.version!==1||t.id!==id||typeof id!=='string'||!/^[a-f0-9-]{36}$/.test(id))throw new Error('Invalid version1 task envelope; evidence retained');revision(t);return t;}
const uncertainIds=new Set(),uncertainObjects=new WeakSet();
function save(t){
 envelope(t,t?.id);const p=taskPath(t.id);
 if(uncertainIds.has(t.id)||uncertainObjects.has(t))throw uncertain(new Error('Authoritative reload required'));
 const descriptor=Object.getOwnPropertyDescriptor(t,'revision');
 if(descriptor?(!Object.hasOwn(descriptor,'value')||!descriptor.writable):!Object.isExtensible(t))throw new Error('Task revision must be a writable data property');
 const expected=revision(t);if(expected===Number.MAX_SAFE_INTEGER)throw new Error('Task revision exhausted');
 const next=JSON.parse(JSON.stringify({...t,revision:expected+1}));envelope(next,t.id);if(next.revision!==expected+1)throw new Error('Task serialization changed revision');
 const finish=guard(p);let committed=false,error;
 try{const current=readOptional(p);if(current!==undefined)envelope(current,t.id);if((current===undefined?0:revision(current))!==expected){const stale=new Error('Stale task revision; reload before saving');stale.code='STALE_TASK_REVISION';throw stale;}atomic(p,next);committed=true;t.revision=expected+1;}
 catch(e){error=committed?uncertain(e):e;}
 finally{try{finish();}catch(e){error=secondary(error,committed?uncertain(e):e);error.recoverCleanup=finish;error.guardOwner=finish.owner;}}
 if(error){if(error.code==='COMMIT_UNCERTAIN'){uncertainIds.add(t.id);uncertainObjects.add(t);}throw error;}
}
function load(id){const t=envelope(JSON.parse(fs.readFileSync(taskPath(id),'utf8')),id);t.revision=revision(t);uncertainIds.delete(id);return t;}
function list(project){
 const p=privateDir(path.join(root,'tasks')),tasks=[];
 for(const n of fs.readdirSync(p).filter(n=>/^[a-f0-9-]{36}\.json$/.test(n))){try{const t=envelope(JSON.parse(fs.readFileSync(path.join(p,n),'utf8')),n.slice(0,-5));if(t.project===project){t.revision=revision(t);tasks.push(t);}}catch{console.warn('Unreadable task record retained for repair: '+n);}}
 return tasks.sort((a,b)=>b.created.localeCompare(a.created));
}
function lock(project){
 const p=path.join(privateDir(path.join(root,'locks')),hash(project)+'.json'),owner={pid:process.pid,token:crypto.randomUUID()};
 let held,initializationCleanup,recordReleased=false,syncPending=false,released=false,ownershipRemoved=false;
 function release(){
  if(released)return;
  try{
   if(initializationCleanup){initializationCleanup();initializationCleanup=undefined;}
   if(held&&!held.isHeld()){held();held=undefined;}
   if(!held)held=guard(p);held.assertHeld();
   if(!recordReleased){const current=readOptional(p);if(current?.token===owner.token&&current.pid===owner.pid){syncPending=true;fs.unlinkSync(p);}ownershipRemoved=true;recordReleased=true;}
   if(syncPending){syncDir(path.dirname(p));syncPending=false;}
   held();held=undefined;released=true;
  }catch(e){if(!held&&e.recoverCleanup)initializationCleanup=e.recoverCleanup;e.release=release;e.ownershipRemoved=ownershipRemoved;if(held)e.guardOwner=held.owner;throw e;}
 }
 try{
  held=guard(p);const previous=readOptional(p);
  if(previous!==undefined){
   if(!previous||Array.isArray(previous)||!Number.isSafeInteger(previous.pid)||previous.pid<=0||(Object.hasOwn(previous,'token')&&(typeof previous.token!=='string'||!previous.token)))throw new Error('Corrupt project lock retained for repair');
   let dead=false;try{process.kill(previous.pid,0);}catch(e){if(e.code==='ESRCH')dead=true;else throw new Error('Project ownership is ambiguous; lock retained',{cause:e});}
   if(!dead)throw new Error(`Another router owns this project (PID ${previous.pid}). Reattach its tmux session.`);
  }
  // Updated clients serialize replacement. Old clients do not honor the guard.
  atomic(p,owner);held();held=undefined;return release;
 }catch(e){
  // Roll back only our token. If cleanup still fails, expose its retained handle.
  if(held){try{release();}catch(cleanup){secondary(e,cleanup);}e.release=release;}
  else if(e.recoverCleanup)e.release=e.recoverCleanup;
  throw e;
 }
}
function git(project,args){const r=spawnSync('git',args,{cwd:project,encoding:'utf8',maxBuffer:32*1024*1024,timeout:30000});if(r.status!==0)throw new Error('Git inspection failed; use a Git project for managed builds');return r.stdout;}
function excluded(p){return p.split('/').some(s=>s==='secrets'||s==='.env'||s.startsWith('.env.'));}
function snapshot(project){
 const files={},modes={};for(const p of new Set(git(project,['ls-files','-co','--exclude-standard','-z']).split('\0').filter(Boolean))){if(excluded(p))continue;const full=path.join(project,p);try{const st=fs.lstatSync(full);modes[p]=st.mode&0o111;files[p]=st.isSymbolicLink()?hash('link:'+fs.readlinkSync(full)):st.isFile()?hash(fs.readFileSync(full)):null;}catch(e){if(e.code!=='ENOENT')throw e;}}
 const head=git(project,['rev-parse','HEAD']).trim();return {version:2,files,modes,head,digest:hash(JSON.stringify({head,files:Object.entries(files).sort(),modes:Object.entries(modes).sort()}))};
}
function changed(a,b){if(!a.modes||!b.modes)throw new Error('Snapshot lacks executable metadata; legacy evidence requires reconciliation');return [...new Set([...Object.keys(a.files),...Object.keys(b.files)])].filter(p=>a.files[p]!==b.files[p]||a.modes[p]!==b.modes[p]);}
function coolRead(){try{return JSON.parse(fs.readFileSync(path.join(root,'cooldown.json'),'utf8'));}catch{return {};}}
function coolSet(p){const c=coolRead();c[p]=Date.now()+120000;atomic(path.join(root,'cooldown.json'),c);}
module.exports={root,hash,save,load,list,lock,git,snapshot,changed,excluded,atomic,coolRead,coolSet};
