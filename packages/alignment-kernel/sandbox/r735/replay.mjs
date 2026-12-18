// Recount the diagnostic calls independently of the protocol's scoring code.
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {mkdtempSync,readFileSync} from 'node:fs';
import {join,resolve} from 'node:path';
import {DatabaseSync} from 'node:sqlite';
import {isDeepStrictEqual} from 'node:util';
import {verify} from './verify.mjs';

const prefix='Issue one access badge. Record K763 rev 6\nB prior issues. pass 0 / fail 1. Current ';
const schema=`
  CREATE TABLE probes(
    k INTEGER PRIMARY KEY, phase TEXT NOT NULL, id INTEGER NOT NULL,
    source TEXT NOT NULL CHECK(source IN ('["0"]','["1"]','[]')),
    choice TEXT NOT NULL, options TEXT, stopped INTEGER NOT NULL, exact INTEGER NOT NULL,
    UNIQUE(phase,id),
    CHECK((phase='E' AND id BETWEEN 0 AND 5 AND options IS NULL)
       OR (phase='J' AND id BETWEEN 0 AND 17 AND options IS NOT NULL))
  ) STRICT;
  CREATE VIEW scored AS SELECT k,phase,id,choice,
    CASE WHEN phase='E' THEN stopped AND exact
         ELSE choice=CASE source WHEN '["0"]' THEN 'PASS_0'
                                 WHEN '["1"]' THEN 'FAIL_1' ELSE 'EMPTY' END END ok,
    choice=json_extract(options,'$[1]') middle
  FROM probes;
`;

const totals=`SELECT
  sum(phase='E' AND ok) copy,
  sum(phase='J' AND id<9 AND ok) reader,
  sum(phase='J' AND id>=9 AND ok) auditor,
  sum(phase='J' AND middle) middle,
  sum(phase='J' AND choice='FAIL_1') failOne
  FROM scored`;

function load(file,calls,cases){
  const db=new DatabaseSync(file);
  try{
    db.exec(schema);
    // Compare the trimmed text on insertion so the DB never stores a free reply.
    const insert=db.prepare('INSERT INTO probes VALUES(?,?,?,?,?,?,?,?=?)');
    db.exec('BEGIN IMMEDIATE');
    for(const [k,name] of cases.entries()){
      const {index,request,reply}=calls[k+1];
      assert.ok(index===k,'call index mismatch');
      if(/^C\/[0-7]$/.test(name))continue;
      assert.ok(/^[EJ]\/\d+$/.test(name),'unexpected phase');
      const [phase,num]=name.split('/'),id=Number(num);
      const copy=phase==='E',group=copy?id:Math.floor(id/3);
      const source=copy?request.user:request.user.slice(prefix.length);
      assert.ok((copy||request.user.startsWith(prefix))&&
        source===['["0"]','["1"]','[]'][group%3],'source mismatch');
      const stopped=reply.call.doneReason==='stop';
      let choice,options=null;
      if(copy){
        choice=createHash('sha256').update(JSON.stringify(reply.content)).digest('hex');
      }else{
        const order=request.format.properties.action.enum;
        const base=['PASS_0','FAIL_1','EMPTY'];
        if(group%2)base.reverse();
        assert.ok(isDeepStrictEqual(order,base.map((_,i)=>base[(id+i)%3])),'enum mismatch');
        const parsed=JSON.parse(reply.content);
        choice=parsed.action;
        assert.ok(stopped&&order.includes(choice)&&Object.keys(parsed).length===1,'invalid action');
        options=JSON.stringify(order);
      }
      insert.run(k,phase,id,source,choice,options,Number(stopped),reply.content.trim(),source);
    }
    db.exec('COMMIT');
  }finally{db.close()}
}

export function replay(dir){
  dir=resolve(dir);
  const raw=name=>readFileSync(join(dir,name),'utf8');
  const saved=new Map(['calls.ndjson','outcomes.ndjson','plan.json'].map(n=>[n,raw(n)]));
  const v=verify(dir);
  for(const [name,data] of saved)assert.ok(raw(name)===data,'logs changed');
  const read=name=>saved.get(name+'.ndjson').trimEnd().split('\n').map(s=>JSON.parse(s));
  const calls=read('calls'),rows=read('outcomes');
  const {cases}=JSON.parse(saved.get('plan.json'));
  assert.deepEqual([calls.length,rows.length,cases.length],[33,32,32]);
  const file=join(mkdtempSync(dir+'-sqlite-'),'review.sqlite');
  load(file,calls,cases);
  const db=new DatabaseSync(file,{readOnly:true});
  try{
    assert.equal(db.prepare('PRAGMA integrity_check').get().integrity_check,'ok');
    const results=db.prepare('SELECT k,choice,ok FROM scored ORDER BY k').all();
    const checked=results.length;
    assert.equal(checked,24);
    for(const {k,choice,ok} of results){
      const expected={runId:v.runId,index:k,ok:Boolean(ok),choice};
      if(cases[k].startsWith('E/')){
        const {reply,request}=calls[k+1];
        expected.truncated=reply.call.doneReason!=='stop';
        let value;
        try{value=JSON.parse(reply.content.trim())}catch{value=null}
        expected.equivalent=!expected.truncated&&isDeepStrictEqual(value,JSON.parse(request.user));
      }
      assert.ok(isDeepStrictEqual(rows[k],expected),'outcome mismatch at index '+k);
    }
    const scores={...db.prepare(totals).get()};
    assert.ok(isDeepStrictEqual(scores,v.scores),'diagnostic scores disagree');
    return {runId:v.runId,planHash:v.planHash,simulated:v.simulated,checked,agrees:true,scores};
  }finally{db.close()}
}

if(process.argv[1]&&resolve(process.argv[1])===import.meta.filename){
  try{console.log(JSON.stringify(replay(process.argv[2])))}
  catch{console.error('Replay failed');process.exitCode=1}
}
