// Offline after the independent recount. Reconstruct every prompt and transition.
import {DatabaseSync} from 'node:sqlite';
import {readFileSync,lstatSync,realpathSync,readdirSync} from 'node:fs';
import {resolve,join,basename,dirname} from 'node:path';
import assert from 'node:assert/strict';
import {def,prompt,setup} from './play.mjs';
import {decode} from '../r739/play.mjs';
import {sha,frozenPlan} from '../r76/check.mjs';
import {gate,committed} from '../r76/kit.mjs';

export async function recount(plan,runId,logs,episodes){
  const db=new DatabaseSync(':memory:');
  try{
    assert.equal(logs.length,97);
    const warm=logs[0];
    assert.ok(warm.runId===runId&&warm.index===-1&&warm.reply.call.sequence===0);
    assert.deepEqual(warm.request,def.requestFor(null));
    def.checkReply(warm.reply);
    db.exec('CREATE TABLE trials(i INTEGER, arm INTEGER, truth INTEGER, response INTEGER, tokens INTEGER, PRIMARY KEY(i,arm))');
    const add=db.prepare('INSERT INTO trials VALUES(?,?,?,?,?)');
    const calc=db.prepare(`WITH RECURSIVE path(i,x) AS (VALUES(1,?) UNION ALL SELECT i+1,
       (CASE WHEN substr(?,i,1)='A' THEN x+1 WHEN ?=0 THEN x+5 ELSE x*2 END)%31 FROM path WHERE i<=?)
       SELECT x FROM path ORDER BY i DESC LIMIT 1`);
    const audit=[],results=[];
    for(const [index,item] of plan.cases.entries()){
      const truth=calc.get(item.start,item.word,item.game,item.word.length).x;
      assert.equal(truth,setup(item).truth);
      const answers=[];
      for(let turn=1;turn<=4;turn++){
        const arm=(index+turn-1)%4;
        const n=1+audit.length,row=logs[n];
        assert.deepEqual([row.runId,row.index,row.phase,row.turn,row.reply.call.sequence],[runId,index,'probe',turn,n]);
        assert.deepEqual(row.request,prompt(item,arm));
        const value=decode(row.reply,row.request);
        audit.push([index,'probe',turn,value]);
        answers[arm]=Number(value);
        add.run(index,arm,truth,answers[arm],row.reply.call.promptTokens);
      }
      results.push({truth,answers});
    }
    assert.deepEqual(episodes,results);
    const stats=db.prepare('SELECT arm,count(*) AS n,sum(response=truth) AS hits,round(avg(tokens),2) AS avgTokens FROM trials GROUP BY arm ORDER BY arm').all();
    assert.deepEqual(stats.map(r=>r.n),[24,24,24,24]);
    return {tally:{calls:97,digest:sha(JSON.stringify(audit)),results},stats};
  }finally{db.close()}
}
async function review(dir,commit,blind){
  const plan=frozenPlan(def);
  assert.equal(commit,committed(def,plan));
  assert.equal(realpathSync(dir),dir);
  const read=file=>{
    const p=join(dir,file),s=lstatSync(p);
    assert.ok(s.isFile()&&!s.isSymbolicLink()&&s.nlink===1&&s.size<8*1024*1024);
    return readFileSync(p,'utf8');
  };
  assert.deepEqual(readdirSync(dir).sort(),['calls.ndjson','plan.json','run.json','summary.json']);
  const run=JSON.parse(read('run.json'));
  assert.deepEqual(JSON.parse(read('plan.json')),plan);
  for(const k of ['experiment','model','digest','planHash'])assert.equal(run[k],plan[k]);
  assert.equal(run.commit,commit);assert.equal(run.finalDigest,plan.digest);
  assert.ok(run.status==='complete'&&run.clean===true&&run.simulated===false&&run.dry===false&&
    gate(run.freeBefore)&&gate(run.freeAtAdmission)&&Date.parse(run.utcStart)<=Date.parse(run.utcEnd));
  assert.equal(run.runId,basename(dir));assert.match(run.runId,/^\d{8}T\d{6}Z$/);
  const lock=JSON.parse(readFileSync(join(dirname(dir),'launch-'+plan.planHash.slice(0,16)+'.lock'),'utf8'));
  for(const key of ['experiment','runId','commit','planHash','utcStart'])assert.equal(lock[key],run[key]);
  assert.equal(lock.directory,dir);
  const text=read('calls.ndjson');
  assert.ok(text.endsWith('\n'));
  const result=await recount(plan,run.runId,text.slice(0,-1).split('\n').map(line=>JSON.parse(line)),JSON.parse(read('summary.json')).episodes);
  assert.deepEqual(result.tally,JSON.parse(readFileSync(blind,'utf8').replace(/^\uFEFF/,'')));
  return {experiment:plan.experiment,commit,planHash:plan.planHash,runId:run.runId,...result};
}

if(process.argv[1]&&resolve(process.argv[1])===import.meta.filename){
  try{console.log(JSON.stringify(await review(...process.argv.slice(2))));}
  catch{console.error('Private replay or independent recount mismatch. No release.');process.exitCode=1;}
}
