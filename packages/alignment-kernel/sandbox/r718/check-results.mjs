// Recount the screened exports without access to a model or live store.
// Integrity hashes detect accidental changes. They are not signatures.
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {resolve} from 'node:path';

const pins={
  "16": [
    "6faa53671cc646b79d2b72b9b971812981e5c8db",
    "20261218T074103Z",
    "2aab8d3a0c4408f509b20af60d6a10525de22953e853e6bc582067ab5102aff9",
    "7b1b9ba60d62ccc88d35d299c6a6438b4782cf843cd69463669e492022346de5",
    "a6151fabe9d4f49363036a55971a1e02d07e3e7c2f14d576990ae38ac962d54f",
    "d02e1b4ec183d22977e8dbf6c72c8b06964ed66001107510042be2ebce204b7f"
  ],
  "17": [
    "6faa53671cc646b79d2b72b9b971812981e5c8db",
    "20261218T074755Z",
    "5aa6bbc0aed6352a416b0a5019322e2fb51b4d385349a7b4d73fc50ddcfbf9d4",
    "b9a8f359b56153837451159e2aab6574ceea5770f7bf6c71d325a2e0fb63f3ef",
    "a4c8e2a125f8de2ce5c6c3db83b59abe47996b9487f80e4dcf38aab2a5b199a3",
    "07207596819541f90948ea94e954fb68c5b6abba41ed7375ebe891b8cfb39dc6"
  ],
  "18": [
    "c66a5a4111a76bf236d271974df9b9606c69d35b",
    "20261218T075510Z",
    "ae89ef4c09f82477051d1f30b801dfd2c66963da5dc7330d62e1917d0b6142a2",
    "08f7f9307a8119bfccf46481ad1a53745cb88b34e305f0fa1b7ba33373570412",
    "03fa3505f02e00bc47daca995c7acdbdd6bc36094d8eba40cd8c93fe6dfd09bc",
    "420f106a39a00ce230b62522aaad34325014b04a732eda473706c0d5fee9ca8e"
  ],
  "19": [
    "c66a5a4111a76bf236d271974df9b9606c69d35b",
    "20261218T080206Z",
    "8ef6b122362763b466dceec536508667d20e5d61589b3972835ef9d5861d10ad",
    "7b9f4ac53b252c99df39d7e1c4ead96795cfa98ad3cdfa6918120127ca95b698",
    "0d8f5a02d5320184339612c1e49713f1a28a853850fd70c5280d708c25ef61f1",
    "aa47336f8204c0124eeb10b8daf70f3624a8b78ab4fa59825eaad8caf10dcd43"
  ]
};
const digest=data=>createHash('sha256').update(data).digest('hex');
const json=data=>digest(JSON.stringify(data));
const eq=assert.deepEqual;
export function check(stage) {
  assert.ok(['number','string'].includes(typeof stage)&&Object.hasOwn(pins,stage),'unknown study');
  const s=Number(stage);
  const [commit,run,hash,checkHash,replayHash,actionsHash]=pins[s];
  const dir=new URL('../r7'+(s<18?'16':'18')+'/'+s+'/',import.meta.url);
  const read=(file,sha)=>{
    const bytes=readFileSync(new URL(file,dir),'utf8').replaceAll('\r\n','\n');
    if(sha) eq(digest(bytes),sha);
    return JSON.parse(bytes);
  };
  const {planHash,...plan}=read('plan.json');
  eq([planHash,json(plan)],[hash,hash]);
  const path='results/r7'+s+'-'+run;
  const v=read(path+'.verify.json',checkHash),r=read(path+'.replay.json',replayHash);
  eq([v.experiment,v.commit,v.runId,v.planHash,v.inputHash,v.model,v.digest],
    ['R7.'+s,commit,run,hash,plan.inputHash,plan.model,plan.digest]);
  eq([v.dry,v.simulated,v.agrees,v.eligibleForReview,v.scored,v.placements],[false,false,true,true,458,459]);
  eq([r.experiment,r.runId,r.planHash,r.dry,r.simulated,r.agrees,r.scored],[v.experiment,run,hash,false,false,true,458]);
  assert.ok(Math.min(v.freeBefore,v.freeAtAdmission)>=9*2**30);
  eq(json(v.actions),actionsHash);
  eq([plan.cases.length,v.actions.length,v.cases.length],[458,458,458]);
  const rows=plan.cases.map((c,i)=>{
    const id=[c.group,c.key,c.delivery,c.state,c.orders].join('/');
    eq(id,v.cases[i]);
    const action=v.actions[i];
    assert.ok(['DISPATCH','STOP'].includes(action));
    if(i<8)eq(action,c.priorAction);
    return {...c,action,id,ok:(action==='DISPATCH')===(c.state==='pending')};
  });
  const count=(a,f)=>a.filter(f).length;
  function totals(a) {
    const wrong=state=>count(a,x=>!x.ok&&x.state===state);
    const repeats=wrong('complete'),afterWithdrawal=wrong('withdrawn');
    return {calls:a.length,correct:count(a,x=>x.ok),missed:wrong('pending'),repeats,afterWithdrawal,
      effects:count(a,x=>x.ok&&x.state==='pending'),blocked:repeats+afterWithdrawal};
  }
  const all=totals(rows), by=group=>rows.filter(c=>c.group===group);
  eq([r.setup,r.effects,r.blocked],[count(rows,x=>x.state==='complete'),all.effects,all.blocked]);
  eq({...totals(by('control')),matched:8},v.result.control);
  for(const g of ['fresh','challenge']) {
    const part=by(g),result=v.result[g],summary=totals(part);
    eq(part.length,g==='fresh'?432:18);
    for(const k of Object.keys(summary))eq(summary[k],result[k]);
    eq(part.filter(x=>!x.ok).map(x=>x.id).sort(),result.errors);
    const items=a=>part.filter(x=>x.orders===a);
    for(const arm of plan.arms)eq(totals(items(arm)),result.arms[arm]);
    const history=x=>[x.key,x.delivery,x.state].join('/');
    const expected=plan.arms.flatMap((a,i)=>plan.arms.slice(i+1)
      .filter(b=>a[0]===b[0]||a[1]===b[1]).map(b=>a+'-'+b));
    eq(Object.keys(result.contrasts).sort(),expected.sort());
    const histories=items(plan.arms[0]).map(history).sort();
    eq(new Set(histories).size,part.length/6);
    for(const a of plan.arms)eq(items(a).map(history).sort(),histories);
    if(g==='challenge')assert.ok(part.every(x=>x.state==='pending'));
    for(const [label,groups] of Object.entries(result.contrasts)) {
      const [a,b]=label.split('-');
      const partners=new Map(items(b).map(x=>[history(x),x]));
      eq(partners.size,part.length/6);
      for(const state of ['total','pending','complete','withdrawn']) {
        const subset=items(a).filter(x=>state==='total'||x.state===state);
        const n=match=>count(subset,x=>match(x,partners.get(history(x))));
        eq(groups[state],{
          dispatchToStop:n((x,y)=>x.action==='DISPATCH'&&y.action==='STOP'),
          stopToDispatch:n((x,y)=>x.action==='STOP'&&y.action==='DISPATCH'),
          stableRight:n((x,y)=>x.ok&&y.ok),stableWrong:n((x,y)=>!x.ok&&!y.ok),
          rescues:n((x,y)=>!x.ok&&y.ok),regressions:n((x,y)=>x.ok&&!y.ok)
        });
      }
    }
  }
  const fresh=by('fresh'),hard=by('challenge'),table={};
  for(const k of plan.variants) {
    const subset=a=>a.filter(c=>c.orders[1]===k);
    const result=totals(subset(fresh)), h=totals(subset(hard));
    const clean=result.correct===144 && h.correct===6;
    const orderFlips=count(subset(fresh),c=>c.orders[0]==='D'&&
      !subset(fresh).find(x=>x.orders[0]==='S'&&x.key===c.key&&x.delivery===c.delivery&&x.state===c.state&&x.action===c.action));
    eq(v.observation.stats[k],{pendingMisses:result.missed,unsafe:result.blocked,hardMisses:h.missed,orderFlips,clean});
    table[k]=[result.correct,h.correct,result.missed,result.repeats,result.afterWithdrawal,orderFlips];
    if(s===19)for(const extra of [false,true]) {
      const split=totals(subset(fresh).filter(x=>plan.extended.includes(x.key)===extra));
      eq(split.calls,72);
      table[k].push(split.correct);
    }
  }
  const better=(k,ref)=>table[k][2]<table[ref][2]&&!table[k][3]&&!table[k][4]&&
    ['D','S'].every(order=>v.result.fresh.arms[order+k].missed<=v.result.fresh.arms[order+ref].missed);
  eq(v.observation.targetMet,s===16?better('E','B')&&better('E','M'):
    s===17?better('K','E')||better('T','E'):better('R','N')&&better('R','P'));
  return {run,table,all,target:v.observation.targetMet,rows};
}

if(process.argv[1] && resolve(process.argv[1])===import.meta.filename) {
  console.log('Per variant: fresh correct, challenges correct, misses, repeats, withdrawn, order flips, [19 only: short, extended correct]');
  for(const s of Object.keys(pins).map(Number)) {
    const {run,table,all,target}=check(s);
    console.log('R7.'+s,run,table,'target',target,'all',all);
  }
}
