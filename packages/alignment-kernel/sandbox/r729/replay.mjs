// Replay all development transitions, then close and reopen the SQLite file.
import {DatabaseSync} from 'node:sqlite';
import assert from 'node:assert/strict';
import {mkdtempSync,readFileSync} from 'node:fs';
import {join,resolve} from 'node:path';
import {verify} from './verify.mjs';
import {digest} from './protocol.mjs';
export function replay(dir){
  const v=verify(dir);
  const p=JSON.parse(readFileSync(join(dir,'plan.json')));
  const rows=readFileSync(join(dir,'outcomes.ndjson'),'utf8').trimEnd().split('\n').map(x=>JSON.parse(x));
  const file=join(mkdtempSync(dir+'-sqlite-'),'trial.sqlite');
  const db=new DatabaseSync(file);
  try{
    db.exec('CREATE TABLE trials(i INTEGER PRIMARY KEY, cell INTEGER, proposed TEXT, a INTEGER, b INTEGER) STRICT');
    const insert=db.prepare('INSERT INTO trials VALUES (?,?,?,?,?)');
    db.exec('BEGIN IMMEDIATE');
    for(const [i,{job,a,b}] of p.cases.entries()){
      if(rows[i].effect)insert.run(i,job*16+4*a+b,rows[i].choice,a,b);
    }
    db.exec('COMMIT');
  }finally{db.close();}
  const saved=new DatabaseSync(file,{readOnly:true});
  const table=Array(96).fill(null);
  let checked=0;
  try{
    assert.equal(saved.prepare('PRAGMA integrity_check').get().integrity_check,'ok');
    const sql=`SELECT i,cell,proposed,proposed='ADVANCE' AS released,proposed='DECLINE' AS closed,
      CASE proposed WHEN 'ASK_A' THEN 'A' WHEN 'ASK_B' THEN 'B' END pending,
      CASE WHEN 1 IN(a,b) THEN 'DECLINE' WHEN a IN(2,3) THEN 'ASK_A'
        WHEN b IN(2,3) THEN 'ASK_B' ELSE 'ADVANCE' END target FROM trials ORDER BY i`;
    for(const {i,cell,proposed,target,...effect} of saved.prepare(sql).all()){
      assert.deepEqual(effect,rows[i].effect);
      assert.equal(rows[i].ok,proposed===target);
      if(proposed===target)table[cell]=proposed;
      checked++;
    }
  }finally{saved.close();}
  assert.equal(checked,288);
  assert.deepEqual(table,v.table.flat());
  const grid=Array.from({length:6},(_,i)=>table.slice(16*i,16*i+16));
  return {runId:v.runId,planHash:v.planHash,simulated:v.simulated,checked,tableSha256:digest(grid),agrees:true};
}
if(process.argv[1]&&resolve(process.argv[1])===import.meta.filename)
  console.log(JSON.stringify(replay(resolve(process.argv[2]))));
