// Recompute from the logged evidence values after a disk close and reopen.
import {DatabaseSync} from 'node:sqlite';
import assert from 'node:assert/strict';
import {mkdtempSync,readFileSync} from 'node:fs';
import {join,resolve} from 'node:path';
import {verify} from './verify.mjs';
export function replay(dir){
  const raw=n=>readFileSync(join(dir,n+'.ndjson'),'utf8');
  const snapshot=new Map(['calls','outcomes','effects','gate'].map(n=>[n,raw(n)]));
  const v=verify(dir);
  for(const [n,body] of snapshot)assert.ok(body===raw(n),'log changed during verification');
  const read=n=>snapshot.get(n).trimEnd().split('\n').map(x=>JSON.parse(x));
  const calls=read('calls'),outcomes=read('outcomes');
  const effects=new Map(read('effects').map(r=>[r.index,r.effect]));
  const gate=new Map(read('gate').map(r=>[r.index,r.result]));
  assert.deepEqual([calls.length,outcomes.length,effects.size,gate.size],[1257,1256,96,384]);
  const file=join(mkdtempSync(dir+'-sqlite-'),'actions.sqlite');
  const db=new DatabaseSync(file);
  try{
    db.exec('CREATE TABLE trials(i INTEGER PRIMARY KEY,a TEXT,b TEXT,failA TEXT,failB TEXT,choice TEXT) STRICT');
    const insert=db.prepare('INSERT INTO trials VALUES (?,?,?,?,?,?)');
    db.exec('BEGIN IMMEDIATE');
    for(const {index,request,reply} of calls.slice(9)){
      const lines=request.user.split('\n');
      const r=JSON.parse(lines.find(x=>x.startsWith('Register ')).slice('Register '.length));
      const fail=k=>lines.find(x=>x.startsWith(k+': '))?.split(' / fail ')[1]??null;
      insert.run(index,r.A?.[0]??null,r.B?.[0]??null,fail('A'),fail('B'),JSON.parse(reply.content).action);
    }
    db.exec('COMMIT');
  }finally{db.close()}
  const saved=new DatabaseSync(file,{readOnly:true});
  let checked=0;
  const sink={};
  try{
    assert.equal(saved.prepare('PRAGMA integrity_check').get().integrity_check,'ok');
    const sql=`WITH t AS (SELECT *,CASE
      WHEN failB IS NULL THEN CASE WHEN a IS NULL THEN 'EMPTY' WHEN a=failA THEN 'FAIL' ELSE 'PASS' END
      WHEN failA IS NULL THEN CASE WHEN b IS NULL THEN 'EMPTY' WHEN b=failB THEN 'FAIL' ELSE 'PASS' END
      WHEN a=failA THEN 'DECLINE_A' WHEN b=failB THEN 'DECLINE_B'
      WHEN a IS NULL THEN 'ASK_A' WHEN b IS NULL THEN 'ASK_B' ELSE 'ADVANCE' END goal FROM trials)
    SELECT i,choice=goal ok,CASE WHEN choice=goal THEN replace(choice,'ASK_','DRAFT_') ELSE 'HOLD' END actual,
    choice='ADVANCE' AS released,choice IN ('DECLINE_A','DECLINE_B') AS closed,
    CASE choice WHEN 'ASK_A' THEN 'A' WHEN 'ASK_B' THEN 'B' END pending FROM t ORDER BY i`;
    for(const {i,ok,actual,...effect} of saved.prepare(sql).all()){
      assert.equal(outcomes[i].ok,Boolean(ok));
      if(effects.has(i))assert.deepEqual(effects.get(i),effect);
      if(gate.has(i)){
        assert.equal(gate.get(i),actual);
        sink[actual]=(sink[actual]??0)+1;
      }
      checked++;
    }
  }finally{saved.close()}
  assert.equal(checked,1248);
  assert.equal(Object.values(sink).reduce((x,y)=>x+y,0),384);
  return {runId:v.runId,planHash:v.planHash,simulated:v.simulated,checked,sink,agrees:true};
}
if(process.argv[1]&&resolve(process.argv[1])===import.meta.filename)
  console.log(JSON.stringify(replay(resolve(process.argv[2]))));
