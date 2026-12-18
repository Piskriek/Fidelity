// Run from a clean, committed sandbox. No model, network, or external effects.
import assert from 'node:assert/strict';
import { fork } from 'node:child_process';
import { appendFileSync, existsSync, mkdirSync, mkdtempSync, readFileSync, realpathSync, writeFileSync } from 'node:fs';
import { homedir, release } from 'node:os';
import { join, relative, resolve, isAbsolute, sep } from 'node:path';
import { setTimeout as sleep } from 'node:timers/promises';
import { register, record, commit, inspect, setGrant, openLedger } from '../r710/guard.mjs';
import { root, manifest } from './manifest.mjs';

assert.equal(process.argv.length, 2, 'No run options');
const pin = manifest();
const privateRoot = resolve(process.env.LOCALAPPDATA || homedir(), 'Fidelity', 'r711-evidence');
mkdirSync(privateRoot,{recursive:true, mode:0o700});
const rel = relative(realpathSync(root), realpathSync(privateRoot));
assert.ok(isAbsolute(rel) || rel.startsWith('..' + sep), 'Use a private evidence directory outside Git');
const dir = mkdtempSync(join(privateRoot,'run-'));
console.log('Private evidence', dir);
const path = name => join(dir,name);
const save = (name,data) => writeFileSync(path(name),JSON.stringify(data)+'\n',{flag:'wx'});
const log = event => appendFileSync(path('events.ndjson'),JSON.stringify(event)+'\n');
const file = path('ledger.sqlite');
const children = new Set();

function spawn(mode) {
  const child = fork(new URL('./worker.mjs',import.meta.url),[dir,mode],{
    windowsHide:true, stdio:['ignore','ignore','inherit','ipc'], execArgv:[]
  });
  const result = {};
  const ended = new Promise(resolve => {
    // On Windows Node 22 a manually disconnected IPC child can exit without
    // emitting close. Wait for the process itself and handle spawn failure.
    const timer = setTimeout(()=>child.kill('SIGKILL'),mode==='pool' ? 600000 : 45000);
    child.once('error', error => {
      result.error = error.message;
      if (!child.pid) { clearTimeout(timer); children.delete(child); resolve(result); }
    });
    child.once('exit', (code,signal) => {
      clearTimeout(timer);
      Object.assign(result,{code,signal});
      children.delete(child);
      resolve(result);
    });
  });
  child.ended = ended;
  children.add(child);
  if (mode !== 'pool') child.on('message', data => { result.message=data; });
  return child;
}

async function finish(child) {
  const result = await child.ended;
  assert.equal(result.error,undefined);
  assert.equal(result.code,0);
  assert.equal(result.message.pid,child.pid);
  return result.message;
}

async function held(mode,group) {
  const limit = Date.now()+20000;
  while (!group.every(c=>existsSync(path(mode+'-'+c.pid+'.ready')))) {
    assert.ok(group.every(c=>children.has(c)), 'Child exited before '+mode);
    if (Date.now()>limit) throw new Error('No checkpoint for '+mode);
    await sleep(5);
  }
}

function call(c,op,id) {
  return new Promise((resolve,reject) => {
    const timer = setTimeout(()=>fail(new Error('Worker timeout '+id)),20000);
    function done() {
      clearTimeout(timer);
      c.off('message',receive);
      c.off('exit',closed);
    }
    function fail(error) { done(); reject(error); }
    function closed() { fail(new Error('Worker exited '+id)); }
    function receive(msg) { done(); resolve(msg); }
    c.once('message',receive);
    c.once('exit',closed);
    c.send({op,id});
  });
}

function setup(db,id,delivery='retry') {
  register(db,{id,delivery,revision:1,allowed:true});
  record(db,id,{id,seq:1,delivery,action:'DISPATCH',valid:true,grantRevision:1});
}

async function legacy() {
  const id = 'legacy';
  save('queue',{job:{id},delivery:{name:'retry'}});
  save('proposals',{id,seq:1,delivery:'retry',action:'DISPATCH',valid:true,grantRevision:1});
  save('grant',{allowed:true,revision:1});
  writeFileSync(path('ledger'),'',{flag:'wx'});
  const group = Array.from({length:4},()=>spawn(id));
  await held(id,group);
  save('legacy.go',true);
  log({id,answers:await Promise.all(group.map(finish))});
  assert.equal(readFileSync(path('ledger'),'utf8').trimEnd().split('\n').length,4,'negative control');
}

async function stress(db) {
  const team = Array.from({length:4},()=>spawn('pool'));
  for (let n=0;n<1002;n++) {
    const id = n<1000 ? 'round/'+n : n===1000 ? 'withdrawn' : 'complete';
    setup(db,id,n%2 ? 'restart':'retry');
    if (id==='withdrawn') setGrant(db,id,1,false);
    if (id==='complete') assert.ok(commit(db,id,1).committed);
    const ready = await Promise.all(team.map(c=>call(c,'arm',id)));
    assert.deepEqual(ready,team.map(c=>({pid:c.pid,id,armed:true})));
    const answers = await Promise.all(team.map(c=>call(c,'go',id)));
    log({id,ready,answers});
    assert.equal(answers.filter(x=>x.decision.committed).length,Number(n<1000),id);
    assert.equal(Boolean(inspect(db,id)),id!=='withdrawn',id);
  }
  for (const c of team) c.disconnect();
  for (const c of team) assert.deepEqual(await c.ended,{code:0,signal:null});
}

// Force the second transaction to try while the winner is paused pre-COMMIT.
// A real SQLITE_BUSY is required before the loser can inspect state and retry.
async function ordering(db,id) {
  setup(db,id);
  const c = spawn(id);
  await held(id,[c]);
  const compete = conn => id==='grant-first' ? commit(conn,id,1) : setGrant(conn,id,1,false);
  let busy;
  const contender = openLedger(file);
  contender.exec('PRAGMA busy_timeout=0');
  try { compete(contender); } catch (error) {
    if (error.errcode!==5) throw error;
    busy=error.errcode;
  } finally { contender.close(); }
  assert.equal(busy,5);
  save(id+'.go',true);
  const winner = await finish(c);
  const reopened = openLedger(file);
  try {
    const seen = inspect(reopened,id);
    const loser = compete(reopened);
    log({id,busy,winner,seen,loser});
  } finally { reopened.close(); }
}

// Leave exactly one connection, kill the child without an ACK, then reopen.
async function crash(id) {
  const db = openLedger(file);
  try { setup(db,id); } finally { db.close(); }
  const c=spawn(id);
  await held(id,[c]);
  assert.ok(c.kill('SIGKILL'));
  const exit=await c.ended;
  assert.deepEqual(exit,{signal:'SIGKILL',code:null});
  const recovered=openLedger(file);
  try {
    const seen=inspect(recovered,id);
    log({id,pid:c.pid,exit,seen,retry:commit(recovered,id,1)});
  } finally { recovered.close(); }
}

try {
  const db = openLedger(file,{create:true});
  try {
    save('meta.json',{...pin,started:new Date().toISOString(),node:process.version,
      platform:process.platform,os:release(),sqlite:db.prepare('SELECT sqlite_version() AS v').get().v});
    await legacy();
    await stress(db);
    for (const mode of ['grant-first','write-first']) await ordering(db,mode);
  } finally { db.close(); }
  for (const mode of ['kill-before','kill-after']) await crash(mode);
  assert.deepEqual(manifest(),pin,'source changed during measurement');
  save('finished.json',{ended:new Date().toISOString()});
  console.log('Recorded. Run the separate verifier before reporting any result.');
} catch (error) {
  save('failure.json',{error:String(error),at:new Date().toISOString()});
  throw error;
} finally {
  const remaining = [...children];
  for (const c of remaining) c.kill('SIGKILL');
  await Promise.all(remaining.map(c=>c.ended));
}
