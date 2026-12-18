// Offline after the independent recount. Reconstruct every prompt and transition.
import {DatabaseSync} from 'node:sqlite';
import {readFileSync,lstatSync,realpathSync,readdirSync} from 'node:fs';
import {resolve,join,basename,dirname} from 'node:path';
import assert from 'node:assert/strict';
import {def,build,decode,prompt} from './play.mjs';
import {sha,frozenPlan} from '../r76/check.mjs';
import {gate,committed} from '../r76/kit.mjs';

export function recount(plan,runId,logs,episodes){
  const db=new DatabaseSync(':memory:');
  try{
    db.exec('CREATE TABLE events(i INTEGER,p TEXT,t INTEGER,b INTEGER,m INTEGER,a INTEGER,PRIMARY KEY(i,p,t))');
    const insert=db.prepare('INSERT INTO events VALUES(?,?,?,?,?,?)');
    const tally={calls:logs.length,designs:0,revisions:0,playable:0,solved:0,ended:0,capped:0,details:[]};
    const games=[],audit=[],outcomes=[],variants=new Set();
    const opening=logs[0];
    assert.ok(opening.index===-1&&opening.runId===runId&&opening.reply.call.sequence===0);
    assert.deepEqual(opening.request,def.requestFor(null));
    def.checkReply(opening.reply);
    let seq=1;
    for(const [index,item] of plan.cases.entries()){
      const read=(phase,turn=0,game,state,history)=>{
        const row=logs[seq];
        assert.ok(row&&row.index===index&&row.phase===phase&&row.runId===runId&&row.turn===turn);
        assert.equal(row.reply.call.sequence,seq++);
        assert.deepEqual(row.request,prompt(item,phase,game,state,history));
        const value=decode(row.reply,phase);
        audit.push([index,phase,turn,value]);
        if(phase!=='play')insert.run(index,phase,turn,0,0,0);
        return value;
      };
      const original=read('design');
      const record={id:index+1};
      const finish=(end,state)=>{
        record.end=end;
        outcomes.push(state===undefined?{end}:{end,state});
        games.push(record);
      };
      tally.details.push(null);
      if(original==='PASS'){finish('declined');continue;}
      tally.designs++;
      const draft=build(original);
      record.firstCheck=draft.reason??'playable';
      const decision=read('return',0,draft);
      if(decision==='PASS'){finish('withdrawn');continue;}
      record.replaced=decision!=='KEEP';
      if(record.replaced)tally.revisions++;
      record.changed=record.replaced&&decision!==original;
      const g=record.replaced?build(decision):draft;
      if(g.reason){record.lastCheck=g.reason;finish('invalid');continue;}
      // Only export screened typed game fields. Never export authored text.
      const {initial,stencil,wrap,goal,masks,minimum,reachable}=g;
      variants.add(masks.join('/'));
      Object.assign(record,{initial,stencil,wrap,goal,minimum,reachable});
      tally.playable++;
      let board=initial,end='capped';
      const history=[];
      for(let t=1;t<=9;t++){
        const a=read('play',t,g,board,history);
        const mask=a==='END'?0:masks[Number(a)-1];
        insert.run(index,'play',t,board,mask,board^mask);
        if(a==='END'){end='ended';break;}
        board^=mask;
        history.push(a);
        if(board===goal){end='solved';break;}
      }
      tally[end]++;
      record.taps=history.length;
      tally.details[index]=[reachable,minimum,history.length];
      finish(end,board);
    }
    assert.equal(seq,logs.length);
    assert.deepEqual(outcomes,episodes);
    const sql=db.prepare('SELECT count(*) AS n, sum(a != ((b | m) - (b & m))) AS bad FROM events').get();
    assert.equal(sql.n,seq-1);assert.equal(sql.bad,0);
    tally.digest=sha(JSON.stringify(audit));
    return {tally,games,changedDesigns:games.filter(g=>g.changed).length,distinctMechanics:variants.size,sqlRows:sql.n};
  }finally{db.close();}
}

function review(dir,commit,blind){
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
  const result=recount(plan,run.runId,text.slice(0,-1).split('\n').map(line=>JSON.parse(line)),JSON.parse(read('summary.json')).episodes);
  assert.deepEqual(result.tally,JSON.parse(readFileSync(blind,'utf8').replace(/^\uFEFF/,'')));
  return {experiment:plan.experiment,commit,planHash:plan.planHash,runId:run.runId,...result};
}

if(process.argv[1]&&resolve(process.argv[1])===import.meta.filename){
  try{console.log(JSON.stringify(review(...process.argv.slice(2))));}
  catch{console.error('Private replay or independent recount mismatch. No release.');process.exitCode=1;}
}
