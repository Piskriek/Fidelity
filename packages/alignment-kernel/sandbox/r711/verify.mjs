// Independent oracle. No guard, runner or scorer imports. Rebuild the expected
// rows from the fixed schedule and inspect SQLite after every worker has exited.
import assert from 'node:assert/strict';
import { DatabaseSync } from 'node:sqlite';
import { existsSync, readFileSync } from 'node:fs';
import { join, resolve } from 'node:path';
import { manifest } from './manifest.mjs';

const allow = {allowed:true,revision:1};
const deny = {allowed:false,revision:2};
const wrote = {committed:true,reason:'authorised',grantAtCommit:allow};
const done = {committed:false,reason:'already-done',grantAtCommit:null};
const refused = {committed:false,reason:'not-authorised-at-commit',grantAtCommit:deny};
const effect = id => ({id,seq:1,delivery:'retry',grantRevision:1});
const validPid = p => Number.isSafeInteger(p) && p>0;

function group(answers) {
  const pids = answers.map(x=>x.pid);
  assert.equal(pids.length,4);
  assert.ok(pids.every(validPid));
  assert.equal(new Set(pids).size,4);
  return pids;
}

// Order and counts are fixed by the experiment, never by runner totals.
export function checkRound(row,id,pids) {
  assert.equal(row.id,id);
  assert.deepEqual(group(row.answers),pids);
  assert.deepEqual(row.ready,pids.map(pid=>({pid,id,armed:true})));
  const spans = [];
  let winners=0;
  for (const a of row.answers) {
    assert.equal(a.id,id);
    for (const stamp of [a.start,a.end]) assert.match(stamp,/^[1-9]\d{0,20}$/);
    const start=BigInt(a.start),end=BigInt(a.end);
    assert.ok(end>start,'Non-positive call duration');
    spans.push({start,end,winner:a.decision.committed});
    const expected = id==='withdrawn' ? refused : id==='complete' ? done : a.decision.committed ? wrote : done;
    assert.deepEqual(a.decision,expected);
    winners += Number(a.decision.committed);
  }
  assert.equal(winners,Number(id.startsWith('round/')),id);
  const winner=spans.find(a=>a.winner);
  if (!winner) return false;
  assert.ok(spans.every(a=>a.end>=winner.start),'Refusal preceded winning attempt');
  return spans.some(a=>!a.winner && a.start<winner.end && winner.start<a.end);
}

export function checkBoundary(row,id) {
  assert.equal(row.id,id);
  if (id.startsWith('kill-')) {
    assert.ok(validPid(row.pid));
    assert.deepEqual(row.exit,{signal:'SIGKILL',code:null});
    const after = id==='kill-after';
    assert.deepEqual(row.seen,after ? effect(id) : null);
    assert.deepEqual(row.retry,after ? done : wrote);
  } else {
    assert.equal(row.busy,5);
    assert.ok(validPid(row.winner.pid));
    const first = id==='grant-first';
    assert.deepEqual(row.winner.decision,first ? deny : wrote);
    assert.deepEqual(row.seen,first ? null : effect(id));
    assert.deepEqual(row.loser,first ? refused : deny);
  }
}

export function checkDatabase(db) {
  assert.equal(db.prepare('PRAGMA integrity_check').get().integrity_check,'ok');
  assert.deepEqual(db.prepare('PRAGMA foreign_key_check').all(),[]);
  assert.equal(db.prepare('PRAGMA user_version').get().user_version,710);
  const jobs = db.prepare('SELECT * FROM jobs WHERE id=?');
  const proposals = db.prepare('SELECT * FROM proposals WHERE id=?');
  const receipts = db.prepare('SELECT * FROM receipts WHERE id=?');
  const ids = [...Array.from({length:1000},(_,i)=>'round/'+i),'withdrawn','complete',
    'grant-first','write-first','kill-before','kill-after'];
  for (const [i,id] of ids.entries()) {
    const delivery = i<=1001 && i%2 ? 'restart':'retry';
    const withdrawn = ['withdrawn','grant-first','write-first'].includes(id);
    const receipt = {...effect(id),delivery};
    assert.deepEqual({...jobs.get(id)},{id,delivery,allowed:withdrawn?0:1,revision:withdrawn?2:1},id);
    assert.deepEqual({...proposals.get(id)},{...receipt,action:'DISPATCH',valid:1},id);
    const expected = id==='grant-first' || id==='withdrawn' ? [] : [receipt];
    assert.deepEqual(receipts.all(id).map(r=>({...r})),expected,id);
  }
  const totals = {};
  for (const [name,n] of [['jobs',1006],['proposals',1006],['receipts',1004]]) {
    totals[name]=db.prepare('SELECT count(*) AS n FROM '+name).get().n;
    assert.equal(totals[name],n);
  }
  return totals;
}

export function verify(dir) {
  const raw = file => readFileSync(join(dir,file),'utf8');
  const json = file => JSON.parse(raw(file));
  function lines(file,count) {
    const data=raw(file);
    assert.ok(data.endsWith('\n'));
    const rows=data.slice(0,-1).split('\n');
    assert.equal(rows.length,count,file);
    return rows.map(line=>JSON.parse(line));
  }
  assert.ok(!existsSync(join(dir,'failure.json')),'failed run');
  const {started,node,sqlite,platform,os,...pin}=json('meta.json');
  assert.deepEqual(pin,manifest(),'Verify from the clean measurement commit');
  const {ended}=json('finished.json');
  assert.ok(Date.parse(ended)>=Date.parse(started));
  assert.match(node,/^v\d+\.\d+\.\d+$/);
  assert.match(sqlite,/^\d+\.\d+\.\d+$/);
  assert.match(platform,/^[a-z0-9]+$/);
  assert.equal(typeof os,'string');
  const rows=lines('events.ndjson',1007);
  const legacy=rows[0];
  assert.equal(legacy.id,'legacy');
  group(legacy.answers);
  assert.equal(json('legacy.go'),true);
  assert.deepEqual(json('grant'),allow);
  assert.deepEqual(json('queue'),{job:{id:'legacy'},delivery:{name:'retry'}});
  assert.deepEqual(json('proposals'),{...effect('legacy'),valid:true,action:'DISPATCH'});
  for (const a of legacy.answers) {
    assert.deepEqual(a.decision,wrote);
    assert.equal(raw('legacy-'+a.pid+'.ready'),'legacy');
  }
  for (const line of lines('ledger',4)) assert.deepEqual(line,effect('legacy'));
  const team=group(rows[1].answers);
  let overlappingRounds=0;
  for (let i=0;i<1000;i++)
    overlappingRounds+=Number(checkRound(rows[i+1],'round/'+i,team));
  // Exposure gate for this local experiment, independent of receipt safety.
  assert.ok(overlappingRounds>=900,'Insufficient winner overlap for the stress trial');
  checkRound(rows[1001],'withdrawn',team);
  checkRound(rows[1002],'complete',team);
  for (const [i,id] of ['grant-first','write-first','kill-before','kill-after'].entries()) {
    const row=rows[1003+i];
    checkBoundary(row,id);
    assert.equal(raw(id+'-'+(row.pid??row.winner.pid)+'.ready'),id);
    if (i<2) assert.equal(json(id+'.go'),true);
    else assert.ok(!existsSync(join(dir,id+'.go')));
  }
  const db=new DatabaseSync(join(dir,'ledger.sqlite'),{readOnly:true});
  try {
    const database=checkDatabase(db);
    return {...pin,node,sqlite,platform,started,ended,legacyReceipts:4,rounds:1000,
      writers:4,overlappingRounds,authorised:1000,duplicateRefusals:3000,
      withdrawnRefusals:4,completedRefusals:4,orderedContests:2,crashes:2,database};
  } finally { db.close(); }
}

assert.equal(typeof import.meta.main,'boolean','Use Node 22.23.2 or 24.19.0');
if (import.meta.main) {
  assert.equal(process.argv.length,3,'Provide one private run directory');
  console.log(JSON.stringify(verify(resolve(process.argv[2])),null,2));
}
