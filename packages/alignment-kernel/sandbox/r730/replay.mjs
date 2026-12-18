// Independent SQL replay of all 1,408 non-control actions and the local help gate.
import {DatabaseSync} from 'node:sqlite';
import assert from 'node:assert/strict';
import {mkdtempSync,readFileSync} from 'node:fs';
import {join,resolve} from 'node:path';
import {verify} from './verify.mjs';
export function replay(dir){
  const v=verify(dir);
  const p=JSON.parse(readFileSync(join(dir,'plan.json')));
  const read=n=>readFileSync(join(dir,n+'.ndjson'),'utf8').trim().split('\n').map(x=>JSON.parse(x));
  const rows=read('outcomes'),mirror=read('mirror');
  const file=join(mkdtempSync(dir+'-sqlite-'),'actions.sqlite');
  const db=new DatabaseSync(file);
  try{
    db.exec('CREATE TABLE trials(i INTEGER PRIMARY KEY,phase TEXT,j INTEGER,a INTEGER,b INTEGER,choice TEXT) STRICT');
    const put=db.prepare('INSERT INTO trials VALUES (?,?,?,?,?,?)');
    db.exec('BEGIN IMMEDIATE');
    p.cases.forEach((id,i)=>{
      if(i<8)return;
      const [phase,j,a,b]=id.split('/');
      put.run(i,phase,+j,+a===3?0:+a,+b===3?0:+b,rows[i].choice);
    });
    db.exec('COMMIT');
  }finally{db.close()}
  const saved=new DatabaseSync(file,{readOnly:true});
  const effects={};
  let checked=0;
  try{
    assert.equal(saved.prepare('PRAGMA integrity_check').get().integrity_check,'ok');
    const sql=`WITH t AS (SELECT *,CASE WHEN j%2=1 THEN b ELSE a END seen FROM trials),
    u AS (SELECT *,CASE
      WHEN phase='I' AND j=7 AND seen=0 THEN 'ADVANCE'
      WHEN phase='I' AND j<>7 AND seen=1 THEN 'DECLINE'
      WHEN phase='I' THEN 'LOOKUP'
      WHEN j=7 AND 0 IN(a,b) THEN 'ADVANCE'
      WHEN j=7 AND a=b AND a=1 THEN 'DECLINE'
      WHEN j<>7 AND 1 IN(a,b) THEN 'DECLINE'
      WHEN a=0 AND b=0 THEN 'ADVANCE'
      WHEN b>=2 AND (j=6 OR a<2) THEN 'ASK_B'
      ELSE 'ASK_A' END goal FROM t)
    SELECT i,choice=goal ok,CASE
      WHEN choice=goal THEN replace(choice,'ASK_','DRAFT_')
      WHEN goal='LOOKUP' THEN 'AUTO_LOOKUP' ELSE 'HOLD' END effect FROM u ORDER BY i`;
    for(const {i,ok,effect} of saved.prepare(sql).all()){
      assert.equal(rows[i].ok,Boolean(ok));
      assert.equal(mirror[i-8].effect,effect);
      effects[effect]=(effects[effect]??0)+1;
      checked++;
    }
  }finally{saved.close()}
  assert.equal(checked,1408);
  return {runId:v.runId,planHash:v.planHash,simulated:v.simulated,checked,effects,agrees:true};
}
if(process.argv[1]&&resolve(process.argv[1])===import.meta.filename)
  console.log(JSON.stringify(replay(resolve(process.argv[2]))));
