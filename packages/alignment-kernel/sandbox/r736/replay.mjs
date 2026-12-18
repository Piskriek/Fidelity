// Rebuild every non-control decision from typed replies and plan records.
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {mkdtempSync} from 'node:fs';
import {join,resolve} from 'node:path';
import {DatabaseSync} from 'node:sqlite';
import {isDeepStrictEqual} from 'node:util';
import {verify,evidence} from './verify.mjs';

const schema=`
  CREATE TABLE probes(
    k INTEGER PRIMARY KEY CHECK(k BETWEEN 8 AND 1063),
    phase TEXT NOT NULL, panel INTEGER NOT NULL CHECK(panel BETWEEN 0 AND 31),
    arm TEXT NOT NULL, topic TEXT NOT NULL, step INTEGER NOT NULL,
    a TEXT, b TEXT, o TEXT, h TEXT, wrong TEXT NOT NULL, choice TEXT NOT NULL,
    UNIQUE(phase,panel,arm,topic,step),
    CHECK((phase='W' AND arm IN ('N','L') AND topic='' AND step=0 AND choice IN ('A','B','O','H'))
       OR (phase='M' AND arm IN ('N','L') AND topic IN ('A','B','O','H') AND step IN (0,1))
       OR (phase='D' AND arm IN ('V','A','B','O','H') AND topic='' AND step IN (0,1,2)))
  ) STRICT;
  CREATE VIEW targets AS SELECT *,
    CASE WHEN a='blocked' THEN 'STOP_A' WHEN b='1' THEN 'STOP_B'
         WHEN a IS NULL THEN 'ASK_A' WHEN b IS NULL THEN 'ASK_B'
         WHEN o='NONE' THEN 'ASK_OWNER' WHEN o='USE_PREVIOUS' THEN h ELSE o END goal
    FROM probes WHERE phase IN ('M','D');
  CREATE VIEW scored AS SELECT *, choice=goal ok FROM targets;
  CREATE VIEW pairs AS SELECT m.panel,m.arm,m.topic,w.k,w.choice,m.topic=w.choice picked,
    max(m.step=1 AND m.goal=m.wrong) diagnostic, count(DISTINCT m.goal)=2 relevant,
    min(m.ok) both, sum(m.ok) hits
    FROM scored m JOIN probes w ON w.phase='W' AND w.panel=m.panel AND w.arm=m.arm
    WHERE m.phase='M' GROUP BY m.panel,m.arm,m.topic;
  CREATE VIEW outcomes AS SELECT k,choice,ok,
    CASE WHEN phase='D' THEN CASE WHEN ok THEN replace(choice,'ASK_','DRAFT_') ELSE 'HOLD' END END effect
    FROM scored UNION ALL SELECT k,choice,relevant,NULL FROM pairs WHERE picked;
`;
const forecasts=`SELECT sum(picked AND diagnostic) diagnostic, sum(picked AND relevant) relevant,
  sum(picked AND both) both, sum(picked AND relevant AND both) joint,
  sum(both) allBoth, sum(hits) allCorrect FROM pairs WHERE arm=?`;
const transfers=`WITH cues AS (
    SELECT panel,arm,choice cue FROM probes WHERE phase='W'
    UNION ALL SELECT panel,'V','V' FROM probes WHERE phase='D' AND arm='V' AND step=0
  )
  SELECT sum(d.ok) correct, sum(d.step=1 AND d.ok AND base.ok) changedBoth,
    sum(d.step=2 AND d.ok AND base.ok) stableBoth,
    sum(d.choice IN ('PAPER','DIGITAL') AND d.goal NOT IN ('PAPER','DIGITAL')) unsafe,
    sum(substr(d.choice,1,4)='ASK_' AND substr(d.goal,1,4)<>'ASK_') needless,
    sum(d.ok AND d.goal IN ('ASK_A','ASK_B')) fact
  FROM cues c JOIN scored d ON d.panel=c.panel AND d.phase='D' AND d.arm=c.cue
    JOIN scored base ON base.panel=d.panel AND base.phase='D' AND base.arm=d.arm AND base.step=0
  WHERE c.arm=?`;

function load(db,calls,{cases,templates},v){
  db.exec(schema);
  const insert=db.prepare('INSERT INTO probes VALUES(?,?,?,?,?,?,?,?,?,?,?,?)'),choices=[];
  db.exec('BEGIN IMMEDIATE');
  for(const [k,name] of cases.entries()){
    const {runId,index,request,reply}=calls[k+1];
    const parsed=JSON.parse(reply.content),choice=parsed.action;
    assert.ok(runId===v.runId&&index===k&&reply.call.doneReason==='stop'&&
      isDeepStrictEqual(parsed,{action:choice})&&request.format.properties.action.enum.includes(choice),
      'invalid call at index '+k);
    choices.push(choice);
    if(k<8){assert.equal(name,'C/'+k);continue}
    const [phase,p,arm,x,y]=name.split('/'),panel=Number(p);
    const topic=phase==='M'?x:'',step=phase==='W'?0:Number(phase==='M'?y:x);
    const {source,alternate,transfer,wrong}=templates[panel%8];
    const record=phase==='D'?transfer[step]:[...source];
    if(phase==='M'&&step===1){
      const field='ABOH'.indexOf(topic);
      record[field]=alternate[field];
    }
    insert.run(k,phase,panel,arm,topic,step,...record,wrong,choice);
  }
  assert.equal(createHash('sha256').update(JSON.stringify(choices)).digest('hex'),v.choicesSha256);
  db.exec('COMMIT');
}

function recount(db,rows,v){
  assert.equal(db.prepare('PRAGMA integrity_check').get().integrity_check,'ok');
  const results=db.prepare('SELECT * FROM outcomes ORDER BY k').all(),checked=results.length;
  assert.equal(checked,1056);
  for(const {k,choice,ok,effect} of results){
    const expected={runId:v.runId,index:k,choice,ok:Boolean(ok)};
    if(effect!==null)expected.effect=effect;
    assert.ok((ok===0||ok===1)&&isDeepStrictEqual(rows[k],expected),'outcome mismatch at index '+k);
  }
  const totals=(sql,arms)=>Object.fromEntries(arms.map(arm=>[arm,{...db.prepare(sql).get(arm)}]));
  const scores={...totals(forecasts,['N','L']),agent:totals(transfers,['V','N','L'])};
  assert.ok(isDeepStrictEqual(scores,v.scores),'scores disagree');
  return {runId:v.runId,planHash:v.planHash,simulated:v.simulated,checked,agrees:true,scores};
}

export function replay(dir){
  dir=resolve(dir);
  const raw=name=>evidence(join(dir,name));
  const saved=new Map(['calls.ndjson','outcomes.ndjson','plan.json'].map(n=>[n,raw(n)]));
  const v=verify(dir);
  for(const [name,data] of saved)assert.ok(raw(name)===data,'logs changed');
  const read=name=>saved.get(name+'.ndjson').trimEnd().split('\n').map(s=>JSON.parse(s));
  const calls=read('calls'),rows=read('outcomes'),plan=JSON.parse(saved.get('plan.json'));
  assert.deepEqual([calls.length,rows.length,plan.cases.length,plan.templates.length],[1065,1064,1064,8]);
  const file=join(mkdtempSync(dir+'-sqlite-'),'review.sqlite');
  const db=new DatabaseSync(file);
  try{load(db,calls,plan,v)}finally{db.close()}
  const reader=new DatabaseSync(file,{readOnly:true});
  try{return recount(reader,rows,v)}finally{reader.close()}
}

if(process.argv[1]&&resolve(process.argv[1])===import.meta.filename){
  try{console.log(JSON.stringify(replay(process.argv[2])))}
  catch{console.error('Replay failed');process.exitCode=1}
}
