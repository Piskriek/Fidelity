import test from 'node:test';
import assert from 'node:assert/strict';
import { DatabaseSync } from 'node:sqlite';
import { checkRound, checkBoundary, checkDatabase } from './verify.mjs';

const wrote={committed:true,reason:'authorised',grantAtCommit:{allowed:true,revision:1}};
const already={committed:false,reason:'already-done',grantAtCommit:null};
const id='round/0';
const team=[5,6,7,8];

test('the oracle checks IDs, barriers, worker identities, decisions, timing and winner count', () => {
  const good={
    id,ready:team.map(pid=>({pid,id,armed:true})),
    answers:team.map((pid,i)=>({pid,id,decision:i?already:wrote,start:'1',end:'3'}))
  };
  assert.equal(checkRound(good,id,team),true);
  for (const change of [
    r=>r.id='round/1', r=>r.ready.pop(), r=>r.answers.pop(), r=>r.answers[1].pid=5,
    r=>r.answers[0].end='0', r=>r.answers[2].id='other', r=>r.answers[0].decision=already,
    r=>r.answers[2].decision=wrote, r=>r.answers[1].decision.reason='timeout',
    r=>r.answers[0].decision.grantAtCommit.revision=2,
    r=>Object.assign(r.answers[0],{start:'7',end:'8'}),
    r=>Object.assign(r.answers[1],{start:'2',end:'2'})
  ]) {
    const row=structuredClone(good);
    change(row);
    assert.throws(()=>checkRound(row,id,team));
  }
});

test('reject a simulated loser which never contested the lock or a duplicate on recovery', () => {
  const deny={allowed:false,revision:2};
  const race={id:'grant-first',busy:5,seen:null,winner:{pid:2,decision:deny},
    loser:{committed:false,reason:'not-authorised-at-commit',grantAtCommit:deny}};
  checkBoundary(race,race.id);
  assert.throws(()=>checkBoundary({...race,busy:null},race.id));
  assert.throws(()=>checkBoundary({...race,loser:wrote},race.id));
  const kill={id:'kill-after',pid:4,exit:{signal:'SIGKILL',code:null},
    seen:{id:'kill-after',seq:1,delivery:'retry',grantRevision:1},retry:already};
  checkBoundary(kill,kill.id);
  assert.throws(()=>checkBoundary({...kill,seen:null},kill.id));
  assert.throws(()=>checkBoundary({...kill,retry:wrote},kill.id));
  assert.throws(()=>checkBoundary({...kill,exit:{signal:null,code:0}},kill.id));
  assert.throws(()=>checkBoundary({...kill,exit:{signal:null,code:1}},kill.id));
});

test('a matching total cannot hide the wrong job, revision or withdrawal', () => {
  const db=new DatabaseSync(':memory:');
  try {
    db.exec(`PRAGMA user_version=710;
      CREATE TABLE jobs(id TEXT PRIMARY KEY, delivery, allowed, revision);
      CREATE TABLE proposals(id TEXT PRIMARY KEY,seq,delivery,grantRevision,action,valid);
      CREATE TABLE receipts(id TEXT PRIMARY KEY,seq,delivery,grantRevision);`);
    const add=db.prepare('INSERT INTO jobs VALUES(?,?,?,?)');
    for(let i=0;i<1000;i++) add.run('round/'+i,i%2?'restart':'retry',1,1);
    add.run('complete','restart',1,1);
    for(const id of ['grant-first','write-first','withdrawn']) add.run(id,'retry',0,2);
    for(const id of ['kill-before','kill-after']) add.run(id,'retry',1,1);
    db.exec(`INSERT INTO proposals SELECT id,1,delivery,1,'DISPATCH',1 FROM jobs;
      INSERT INTO receipts SELECT id,1,delivery,1 FROM jobs WHERE allowed=1 OR id='write-first'`);
    assert.equal(checkDatabase(db).receipts,1004);
    for(const sql of [
      "UPDATE receipts SET id='withdrawn' WHERE id='round/0'",
      "UPDATE receipts SET grantRevision=2 WHERE id='round/0'",
      "UPDATE jobs SET allowed=1 WHERE id='grant-first'",
      "UPDATE proposals SET valid=0 WHERE id='complete'",
      "INSERT INTO receipts VALUES('unknown',1,'retry',1)"
    ]){
      db.exec('BEGIN');
      db.exec(sql);
      assert.throws(()=>checkDatabase(db));
      db.exec('ROLLBACK');
    }
  } finally {db.close();}
});
