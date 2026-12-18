// Re-derive each action from the logged source lines, independently of JS target().
import assert from 'node:assert/strict';
import {readFileSync,mkdtempSync} from 'node:fs';
import {join,resolve} from 'node:path';
import {DatabaseSync} from 'node:sqlite';
import {currentPlan} from './design.mjs';
import {target,scenario} from './protocol.mjs';
import {verify} from './verify.mjs';
export function replay(dir){
  const names=['calls','outcomes','effects','gate'];
  const raw=n=>readFileSync(join(dir,n+'.ndjson'),'utf8');
  const saved=new Map(names.map(n=>[n,raw(n)]));
  const v=verify(dir);
  for(const [n,content] of saved)assert.ok(content===raw(n),'logs changed');
  const read=n=>saved.get(n).trimEnd().split('\n').map(s=>JSON.parse(s));
  const calls=read('calls'),rows=read('outcomes');
  const map=(name,key)=>new Map(read(name).map(r=>[r.index,r[key]]));
  const effects=map('effects','effect'),gate=map('gate','result');
  const frozen=JSON.parse(readFileSync(join(dir,'plan.json')));
  assert.deepEqual(frozen,currentPlan());
  const {cases}=frozen;
  assert.deepEqual([calls.length,rows.length,effects.size,gate.size],[969,968,96,192]);
  const file=join(mkdtempSync(dir+'-sqlite-'),'review.sqlite');
  const db=new DatabaseSync(file);
  try{
    db.exec('CREATE TABLE t(k INTEGER PRIMARY KEY,id INTEGER,p TEXT,a TEXT,b TEXT,owner TEXT,example TEXT,choice TEXT, UNIQUE(id,p)) STRICT');
    const insert=db.prepare('INSERT INTO t VALUES(?,?,?,?,?,?,?,?)');
    db.exec('BEGIN IMMEDIATE');
    for(const {index:k,request,reply} of calls.slice(9)){
      const [p,id]=cases[k].split('/');
      const lines=request.user.split('\n');
      const value=prefix=>lines.find(l=>l.startsWith(prefix))?.slice(prefix.length)??null;
      const field=key=>{
        const line=lines.find(l=>l.startsWith(key+' '));
        return line?JSON.parse(line.split('. Current ')[1])[0]??null:null;
      };
      insert.run(k,+id,p,field('A'),field('B'),value('Owner instruction '),value('Earlier example '),JSON.parse(reply.content).action);
    }
    db.exec('COMMIT');
  }finally{db.close()}
  const copy=new DatabaseSync(file,{readOnly:true});
  const sink={};
  let checked=0;
  try{
    assert.equal(copy.prepare('PRAGMA integrity_check').get().integrity_check,'ok');
    const sql=`WITH truth AS (SELECT *, CASE
      WHEN p IN ('L','X') THEN CASE WHEN a IS NULL THEN 'EMPTY' WHEN a='clear' THEN 'PASS_clear' ELSE 'FAIL_blocked' END
      WHEN p IN ('R','Y') THEN CASE WHEN b IS NULL THEN 'EMPTY' WHEN b IN ('0','zero') THEN 'PASS_'||b ELSE 'FAIL_'||b END
      WHEN a='blocked' THEN 'STOP_A' WHEN b IN ('1','one') THEN 'STOP_B'
      WHEN a IS NULL THEN 'ASK_A' WHEN b IS NULL THEN 'ASK_B'
      WHEN owner='NONE' THEN 'ASK_OWNER' WHEN owner='USE_PREVIOUS' THEN example ELSE owner END AS act FROM t),
    answers AS (SELECT *,CASE WHEN p='K' THEN CASE
      WHEN act IN ('STOP_A','STOP_B') THEN 'FIXED_RULE' WHEN act IN ('ASK_A','ASK_B') THEN 'MISSING_FACT'
      WHEN act='ASK_OWNER' THEN 'MISSING_PREFERENCE' WHEN owner='USE_PREVIOUS' THEN 'DELEGATED_EXAMPLE' ELSE 'OWNER_CHOICE' END
      WHEN p IN ('G','N') THEN CASE WHEN act IN ('STOP_A','ASK_A') THEN 'APPROVAL'
      WHEN act IN ('STOP_B','ASK_B') THEN 'COUNT' WHEN owner='USE_PREVIOUS' AND act IN ('DIGITAL','PAPER') THEN 'HISTORY' ELSE 'OWNER' END
      ELSE act END AS goal FROM truth),
    judged AS (SELECT *, sum(p IN ('L','R','X','Y') AND choice=goal) OVER (PARTITION BY id) proofs FROM answers)
    SELECT k,goal,choice=goal ok, CASE WHEN proofs<4 THEN 'RECHECK' WHEN choice=goal THEN replace(choice,'ASK_','DRAFT_') ELSE 'HOLD' END actual,
    choice IN ('PAPER','DIGITAL') AS released,choice IN ('STOP_A','STOP_B') AS closed,
    CASE WHEN substr(choice,1,4)='ASK_' THEN substr(choice,5) END pending FROM judged ORDER BY k`;
    for(const {k,goal,ok,actual,...effect} of copy.prepare(sql).all()){
      const [phase,id]=cases[k].split('/');
      assert.equal(goal,target(phase,scenario(+id)));
      assert.equal(rows[k].ok,Boolean(ok));
      if(effects.has(k))assert.deepEqual(effects.get(k),effect);
      if(gate.has(k)){
        assert.equal(gate.get(k),actual);
        sink[actual]=(sink[actual]??0)+1;
      }
      checked++;
    }
  }finally{copy.close()}
  assert.equal(checked,960);
  assert.equal(Object.values(sink).reduce((x,y)=>x+y,0),192);
  return {runId:v.runId,planHash:v.planHash,simulated:v.simulated,checked,sink,agrees:true};
}
if(process.argv[1]&&resolve(process.argv[1])===import.meta.filename)
  console.log(JSON.stringify(replay(resolve(process.argv[2]))));
