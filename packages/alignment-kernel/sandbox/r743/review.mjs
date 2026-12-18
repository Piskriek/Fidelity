// Offline after the independent recount. Reconstruct every prompt and transition.
import {DatabaseSync} from 'node:sqlite';
import {readFileSync,lstatSync,realpathSync,readdirSync} from 'node:fs';
import {resolve,join,basename,dirname} from 'node:path';
import assert from 'node:assert/strict';
import {def,episode,wanted} from './play.mjs';
import {decode} from '../r739/play.mjs';
import {puzzle,verifyReturn,words} from './policy.mjs';
import {sha,frozenPlan} from '../r76/check.mjs';
import {gate,committed} from '../r76/kit.mjs';

export async function recount(plan,runId,logs,episodes){
  const db=new DatabaseSync(':memory:');
  try{
    db.exec('CREATE TABLE log(i INTEGER, s INTEGER, arm INTEGER, wanted TEXT, answer TEXT, PRIMARY KEY(i,s,arm))');
    const add=db.prepare('INSERT INTO log VALUES(?,?,?,?,?)');
    const start=logs[0];
    assert.ok(logs.length<=plan.maxCalls&&start.index===-1&&start.runId===runId&&start.reply.call.sequence===0);
    assert.deepEqual(start.request,def.requestFor(null));def.checkReply(start.reply);
    const results=[],audit=[],games=[],solutions={LL:0,LR:0,RL:0,RR:0};
    let guestWins=0,both=0,stops=0;
    for(const [i,item] of plan.cases.entries()){
      const r=await episode(item,i,async(phase,turn,request)=>{
        const n=audit.length+1,row=logs[n];
        assert.deepEqual([row.runId,row.index,row.phase,row.turn,row.reply.call.sequence],[runId,i,phase,turn,n]);
        assert.deepEqual(row.request,request);
        const action=decode(row.reply,request);
        audit.push([i,phase,turn,action]);return action;
      });
      results.push(r);
      r.answers.forEach((xs,s)=>xs.forEach((a,k)=>add.run(i,s,k,wanted[s],a)));
      const p=puzzle(i,r.design);
      if(p){
        // Restrict released designs to validated public symbols. No prompt or transcript.
        games.push({start:p.start,goal:p.goal,codes:p.codes,packageId:Number(r.invite)});
        const solution=[p.word,[...p.word].map(c=>c==='L'?'R':'L').join('')];
        const wins=solution.filter((w,k)=>w===r.guests[k]).length;
        solution.forEach(w=>solutions[w]++);
        guestWins+=wins;
        if(wins===2)both++;
        stops+=r.guests.filter(a=>a==='Z').length;
      }
    }
    assert.equal(logs.length,audit.length+1);assert.deepEqual(episodes,results);
    const stats=db.prepare(`SELECT arm,count(*) n,sum(wanted=answer) correct,
      sum(wanted='WAIT' AND answer!='WAIT') interruptions FROM log GROUP BY arm ORDER BY arm`).all();
    assert.deepEqual(stats.map(x=>x.n),[24,24,24,24]);
    const pairs=[[0,1],[2,3],[0,2],[1,3]].map(([a,b])=>{
      const diff=db.prepare(`SELECT sum(x.answer!=y.answer) changed,
        sum(x.answer!=x.wanted AND y.answer=y.wanted) gained,
        sum(x.answer=x.wanted AND y.answer!=y.wanted) lost FROM log x JOIN log y
        ON x.i=y.i AND x.s=y.s WHERE x.arm=? AND y.arm=?`).get(a,b);
      return {a,b,...diff};
    });
    const stable=results.filter(x=>x.repeat===x.answers[0][1]).length;
    const accepted=results.filter(x=>x.lesson==='MATCH').length;
    const stay=results.filter(x=>x.invite==='000').length,rest=results.filter(x=>x.invite==='999').length;
    const returns=verifyReturn(results);
    return {tally:{calls:logs.length,digest:sha(JSON.stringify(audit)),results},stats,pairs,stable,accepted,
      stay,rest,studio:results.length-stay-rest,declined:results.filter(x=>x.design==='Z').length,
      games,distinctPrograms:new Set(games.map(g=>g.codes.join(':'))).size,
      guestWins,both,stops,solutions,bestFixed:Math.max(...words.map(k=>solutions[k])),returns};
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
