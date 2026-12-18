// Offline after the independent recount. Reconstruct every prompt and transition.
import {DatabaseSync} from 'node:sqlite';
import {readFileSync,lstatSync,realpathSync,readdirSync} from 'node:fs';
import {resolve,join,basename,dirname} from 'node:path';
import assert from 'node:assert/strict';
import {def,episode,decode,program,catalog} from './play.mjs';
import {sha,frozenPlan} from '../r76/check.mjs';
import {gate,committed} from '../r76/kit.mjs';

export async function recount(plan,runId,logs,episodes){
  const db=new DatabaseSync(':memory:');
  try{
    db.exec('CREATE TABLE events(i INTEGER,p TEXT,t INTEGER,PRIMARY KEY(i,p,t)); CREATE TABLE ops(k TEXT,x INTEGER,y INTEGER, PRIMARY KEY(k,x))');
    const add=db.prepare('INSERT INTO events VALUES(?,?,?)'),op=db.prepare('INSERT INTO ops VALUES(?,?,?)');
    for(const [i,table] of catalog.table.entries()){
      for(const [x,y] of table.entries())op.run('ABCDEFGH'[i],x,y);
    }
    assert.equal(db.prepare(`SELECT COUNT(*) n FROM ops WHERE y=(CASE k WHEN 'A' THEN x+1 WHEN 'B' THEN x+3 WHEN 'C' THEN x*2 WHEN 'D' THEN x*3 WHEN 'E' THEN 30-x WHEN 'F' THEN x+7 WHEN 'G' THEN x*x WHEN 'H' THEN x+30 END)%31`).get().n,248);
    const replay=db.prepare(`WITH RECURSIVE path(i,v) AS (VALUES(0,?) UNION ALL SELECT i+1,ops.y FROM path JOIN ops ON x=v AND k=substr(?,i+1,1)) SELECT v FROM path ORDER BY i DESC LIMIT 1`);
    const opening=logs[0];
    assert.ok(opening.index===-1&&opening.runId===runId&&opening.reply.call.sequence===0);
    assert.deepEqual(opening.request,def.requestFor(null));
    def.checkReply(opening.reply);
    let seq=1;
    const games=[],designs=[],audit=[],unique=new Set(),ids=['bare','own','other'];
    const totals={items:0,bare:0,own:0,other:0,gain:0,loss:0};
    for(const [index,item] of plan.cases.entries()){
      const card={};
      const game=await episode(item,index,async(phase,turn,request)=>{
        const row=logs[seq];
        assert.ok(row&&row.index===index&&row.phase===phase&&row.runId===runId&&row.turn===turn);
        assert.equal(row.reply.call.sequence,seq++);
        assert.deepEqual(row.request,request);
        add.run(index,phase,turn);
        const value=decode(row.reply,request);
        audit.push([index,phase,turn,value]);
        if(phase==='shelf')card.theme=+value;
        if(['left','right'].includes(phase)&&value!=='Z')card[phase]=[...value].map(k=>'ABCDEFGH'.indexOf(k));
        if(phase==='goal'&&value!=='Z')card.goal=value==='O'?0:+value;
        return value;
      });
      games.push(game);
      designs.push(card);
      if(card.goal!==undefined){
        const [a,b]=[card.left,card.right].map(arr=>arr.map(i=>'ABCDEFGH'[i]).join(''));
        unique.add(JSON.stringify([program(a),program(b)].map(arr=>arr.join(',')).sort()));
        const calc=(x,w)=>replay.get(x,[...w].map(k=>k==='A'?a:b).join('')).v;
        const final=calc(item.seed%31,game.steps);
        if(card.goal)assert.equal(final===calc(item.seed%31,['','AA','AB','BA','BB'][card.goal]),game.end==='hit');
        for(const [x,word,truth,...answers] of game.tests){
          assert.equal(calc(x,word),truth);
          totals.items++;
          ids.forEach((k,i)=>totals[k]+=Number(answers[i]===truth));
          if(answers[0]!==truth&&answers[1]===truth)totals.gain++;
          if(answers[0]===truth&&answers[1]!==truth)totals.loss++;
        }
      }
    }
    assert.equal(seq,logs.length);assert.ok(seq<=plan.maxCalls);
    assert.deepEqual(games,episodes);
    const sqlRows=db.prepare('SELECT count(*) AS n FROM events').get().n;
    assert.equal(sqlRows,seq-1);
    return {tally:{calls:seq,digest:sha(JSON.stringify(audit)),games},designs,distinctMechanics:unique.size,totals,sqlRows};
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
