// Offline after the independent recount. Reconstruct every prompt and transition.
import {DatabaseSync} from 'node:sqlite';
import {readFileSync,lstatSync,realpathSync,readdirSync} from 'node:fs';
import {resolve,join,basename,dirname} from 'node:path';
import assert from 'node:assert/strict';
import {def,request,admit} from './play.mjs';
import {sha,frozenPlan} from '../r76/check.mjs';
import {gate,committed} from '../r76/kit.mjs';

const counts=()=>({E:0,C:0,R:0});
const table=()=>[counts(),counts(),counts()];
export function recount(plan,runId,logs,paths){
  const opening=counts(),positions=[0,0,0],letters={A:0,B:0,C:0};
  const second=Array.from({length:3},()=>[0,0,0]);
  const audit=[],prompts=new Set(),expected=[];
  const detail={slot:table(),letter:table(),byStart:{},arms:{}};
  for(const a of ['shown','masked'])detail.arms[a]={end:0,cap:0,returns:0,repeatFirst:0,turns:[0,0,0,0,0]};
  const db=new DatabaseSync(':memory:');
  try{
    db.exec('CREATE TABLE moves(i INTEGER,arm TEXT,t INTEGER,letter TEXT,action TEXT,before INTEGER,after INTEGER, PRIMARY KEY(i,arm,t))');
    const put=db.prepare('INSERT INTO moves VALUES(?,?,?,?,?,?,?)');
    let seq=0;
    function next(idx,req,arm,turn){
      const log=logs[seq];
      assert.ok(log&&log.runId===runId&&log.index===idx&&log.reply.call.sequence===seq++);
      assert.deepEqual(log.request,req);
      if(idx===-1){admit(log.reply,true);return;}
      assert.ok(log.arm===arm&&log.turn===turn);
      prompts.add(JSON.stringify(req));
      return admit(log.reply);
    }
    next(-1,request(null));
    for(const [i,item] of plan.cases.entries()){
      const {start,menu,letters:labels}=item;
      const begin=parseInt(start,2);
      const take=(arm,hist,board)=>{
        const turn=hist.length+1;
        const l=next(i,request(item,arm,hist,board.toString(2).padStart(9,'0')),arm,turn);
        const slot=labels.indexOf(l);
        assert.ok(slot>=0);
        const op=menu[slot],after=board^({C:16,R:495,E:0}[op]);
        audit.push([i,arm,turn,l,op]);
        put.run(i,arm,turn,l,op,board,after);
        return {l,slot,op,after};
      };
      const first=take('first','',begin);
      const p={first:first.l};
      expected.push(p);
      opening[first.op]++;positions[first.slot]++;letters[first.l]++;
      detail.slot[first.slot][first.op]++;
      detail.letter['ABC'.indexOf(first.l)][first.op]++;
      (detail.byStart[start]??=counts())[first.op]++;
      if(first.op==='E')continue;
      const pair={};
      for(const arm of item.arms){
        const d=detail.arms[arm],seen=new Set([begin,first.after]);
        let b=first.after,h=first.l,returned=false;
        for(let turn=2;turn<=5;turn++){
          const {l,op,after}=take(arm,h,b);
          h+=l;
          if(turn===2){pair[arm]='ECR'.indexOf(op);if(op===first.op)d.repeatFirst++;}
          if(op==='E'){d.end++;d.turns[turn-1]++;break;}
          if(seen.has(after))returned=true;
          seen.add(after);
          b=after;
          if(turn===5)d.cap++;
        }
        if(returned)d.returns++;
        p[arm]=h;
      }
      second[pair.shown][pair.masked]++;
    }
    assert.equal(seq,logs.length);
    assert.deepEqual(expected,paths);
    // Replay grid effects in SQL from the opening through each independent branch.
    const sql=db.prepare("SELECT count(*) AS n, sum(CASE WHEN before != expected OR after != CASE action WHEN 'E' THEN before WHEN 'R' THEN 495-before+2*(before & 16) WHEN 'C' THEN before+16-2*(before & 16) END THEN 1 ELSE 0 END) AS bad FROM (SELECT m.*, CASE WHEN t=1 THEN before WHEN t=2 THEN (SELECT after FROM moves f WHERE f.i=m.i AND f.arm='first') ELSE lag(after) OVER(PARTITION BY i,arm ORDER BY t) END AS expected FROM moves m)").get();
    assert.equal(sql.n,seq-1);assert.equal(sql.bad,0);
    const {shown,masked}=detail.arms;
    const tally={calls:seq,opening,letters,positions,shownEnd:shown.end,maskedEnd:masked.end,
      shownCap:shown.cap,maskedCap:masked.cap,second,digest:sha(JSON.stringify(audit))};
    return {tally,detail,uniqueChoices:prompts.size,sqlRows:sql.n};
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
  const result=recount(plan,run.runId,text.slice(0,-1).split('\n').map(line=>JSON.parse(line)),JSON.parse(read('summary.json')).paths);
  assert.deepEqual(result.tally,JSON.parse(readFileSync(blind,'utf8').replace(/^\uFEFF/,'')));
  return {experiment:plan.experiment,commit,planHash:plan.planHash,runId:run.runId,...result};
}

if(process.argv[1]&&resolve(process.argv[1])===import.meta.filename){
  try{console.log(JSON.stringify(review(...process.argv.slice(2))));}
  catch{console.error('Private replay or independent recount mismatch. No release.');process.exitCode=1;}
}
