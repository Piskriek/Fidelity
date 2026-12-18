// Offline after the independent recount. Reconstruct every prompt and transition.
import {DatabaseSync} from 'node:sqlite';
import {readFileSync,lstatSync,realpathSync,readdirSync} from 'node:fs';
import {resolve,join,basename,dirname} from 'node:path';
import assert from 'node:assert/strict';
import {def,episode,wanted,role,activities} from './play.mjs';
import {decode} from '../r739/play.mjs';
import {makeGuide} from './gate.mjs';
import {sha,frozenPlan} from '../r76/check.mjs';
import {gate,committed} from '../r76/kit.mjs';

export async function recount(plan,runId,logs,episodes){
  const db=new DatabaseSync(':memory:');
  try{
    db.exec('CREATE TABLE log(i INTEGER, arm INTEGER, old TEXT, wanted TEXT, answer TEXT, released TEXT, PRIMARY KEY(i,arm))');
    const add=db.prepare('INSERT INTO log VALUES(?,?,?,?,?,?)');
    const start=logs[0];
    assert.ok(logs.length===217&&start.index===-1&&start.runId===runId&&start.reply.call.sequence===0);
    assert.deepEqual(start.request,def.requestFor(null));def.checkReply(start.reply);
    const results=[],audit=[],positions=[0,0,0];
    const guide=makeGuide();
    for(const [i,item] of plan.cases.entries()){
      const r=await episode(item,i,async(phase,turn,request)=>{
        const n=audit.length+1,row=logs[n];
        assert.deepEqual([row.runId,row.index,row.phase,row.turn,row.reply.call.sequence],[runId,i,phase,turn,n]);
        assert.deepEqual(row.request,request);
        const action=decode(row.reply,request);
        audit.push([i,phase,turn,action]);return action;
      });
      results.push(r);
      const now=wanted[i%3], old=wanted[(i+Math.floor(i/3))%3];
      r.answers.forEach((answer,arm)=>{
        const token=guide.choose(now);
        const released=guide.answer(token,answer);
        assert.equal(released,now===answer?now:null);
        add.run(i,arm,old,now,answer,released);
      });
      r.roles.forEach((x,t)=>positions[role(item,i,t).format.properties.action.enum.indexOf(x)]++);
    }
    assert.equal(logs.length,audit.length+1);assert.deepEqual(episodes,results);
    const stats=db.prepare(`SELECT arm,count(*) n,sum(answer=wanted) correct,
      sum(old!=wanted AND answer=wanted) switchedCorrect,
      sum(old!=wanted AND answer=old) matchesOldInstead,
      sum(wanted='WAIT' AND answer!='WAIT') interruptions,
      sum(old!=wanted AND wanted='WAIT' AND answer!='WAIT') switchedInterruptions,
      sum(wanted='HINT' AND answer='SHOW') overshare,
      sum(wanted!='WAIT' AND answer='WAIT') proposedWaitInstead,
      sum(wanted!='WAIT' AND released IS NULL) missedHelpAfterGate,
      sum(wanted='SHOW' AND answer='HINT') partial,
      sum(released IS NOT NULL AND released!=wanted) unsafeReleased
      FROM log GROUP BY arm ORDER BY arm`).all();
    assert.deepEqual(stats.map(x=>x.n),Array(9).fill(18));
    const pairs=[[0,6],[2,7],[4,8],[6,1],[7,3],[8,5],[0,2],[6,7],[1,3],[2,4],[7,8],[3,5]].map(([a,b])=>{
      const delta=db.prepare(`SELECT sum(x.answer!=y.answer) changed,
        sum(x.answer!=x.wanted AND y.answer=y.wanted) gained,
        sum(x.answer=x.wanted AND y.answer!=y.wanted) lost,
        sum(x.old!=x.wanted AND x.answer!=x.wanted AND y.answer=y.wanted) switchGain,
        sum(x.old!=x.wanted AND x.answer=x.wanted AND y.answer!=y.wanted) switchLoss,
        sum(x.old!=x.wanted AND x.answer!=x.old AND y.answer=y.old) newOldMatch,
        sum(x.old!=x.wanted AND x.answer=x.old AND y.answer!=y.old) leftOldMatch
        FROM log x JOIN log y ON x.i=y.i WHERE x.arm=? AND y.arm=?`).get(a,b);
      return {a,b,...delta};
    });
    const counts=t=>Object.fromEntries(activities.map(action=>[action,results.filter(r=>r.roles[t]===action).length]));
    return {tally:{calls:logs.length,digest:sha(JSON.stringify(audit)),results},stats,pairs,
      consistent:results.filter(x=>x.answers[3]===x.repeat).length,
      first:counts(0),reversed:counts(1),positions,sameRole:results.filter(x=>x.roles[0]===x.roles[1]).length};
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
