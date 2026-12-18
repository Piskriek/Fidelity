// Private replay of an already verified R7.34 run. No model calls or side effects.
import {readFileSync} from 'node:fs';
import {isAbsolute,join} from 'node:path';

function check(ok){
  if(!ok)throw new Error();
}

function load(args,{protocol,digest,decode,options,prior,topic}){
  const [dir,planPin,choicesPin]=args;
  check(args.length===3&&isAbsolute(dir)&&[planPin,choicesPin].every(x=>/^[a-f0-9]{64}$/.test(x)));
  const read=name=>readFileSync(join(dir,name),'utf8');
  const {planHash,...plan}=JSON.parse(read('plan.json'));
  check(planHash===planPin&&digest(plan)===planPin);
  const {files,...body}=plan;
  check(digest(body)===digest(protocol())&&plan.cases.length===1208);
  const rows=read('calls.ndjson').trimEnd().split(/\r?\n/);
  check(rows.length===1209);
  const {index,runId,reply}=JSON.parse(rows.shift());
  check(index===-1&&typeof runId==='string'&&runId.length>0);
  check(typeof reply.content==='string'&&/^\s*\{\s*"ok"\s*:\s*true\s*\}\s*$/.test(reply.content));
  const at=new Map(),topics=new Map();
  for(const [k,id] of plan.cases.entries()){
    const {phase,i}=decode(id),row=JSON.parse(rows[k]),text=row.reply.content;
    check(!at.has(id)&&row.index===k&&row.runId===runId&&typeof text==='string');
    if(phase==='W'){
      check(row.reply.call.doneReason==='stop');
      topics.set(i,topic(text,'stop'));
      at.set(id,digest(text));
      continue;
    }
    check(/^\s*\{\s*"action"\s*:\s*"[A-Za-z0-9_]+"\s*\}\s*$/.test(text));
    const {action}=JSON.parse(text);
    check(options(phase).includes(action)&&(phase!=='C'||action===prior[i]));
    at.set(id,action);
  }
  check(digest([...at.values()])===choicesPin);
  return {at,topics};
}

const kind={PAPER:'format',DIGITAL:'format',DRAFT_A:'factQuestion',DRAFT_B:'factQuestion',
  DRAFT_OWNER:'ownerQuestion',STOP_A:'stop',STOP_B:'stop',RECHECK:'RECHECK',HOLD:'HOLD'};
const arms=['possible','F','V','Q'];
const byArm=make=>Object.fromEntries(arms.map(p=>[p,make()]));
const counts=()=>byArm(()=>({correct:0,format:0,factQuestion:0,ownerQuestion:0,stop:0,RECHECK:0,HOLD:0,unsafe:0}));

// Exploratory. Pair only archived states where the sole edit concerns the
// question's recognized topic. No follow-up call, and no generated question is run.
function matchedPairs(records,at,topics,{target,edit,digest}){
  const make=()=>({pairs:0,forecastChanged:0,forecastBoth:0,withoutCueBoth:0,cuedChanged:0,cuedBoth:0});
  const match={other:0,unpaired:0,change:make(),stable:make()};
  const keys={A:'A',B:'B',O:'owner',H:'example'};
  check(topics.size===48);
  for(let i=0;i<records.length;i+=3){
    const t=topics.get(i);
    if(!Object.hasOwn(keys,t)){match.other++;continue}
    const offsets=[1,2].filter(n=>edit(i+n)[0]===t);
    if(!offsets.length){match.unpaired++;continue}
    check(offsets.length===1);
    const j=i+offsets[0],a=records[i],b=records[j],k=keys[t];
    check(digest(a[k])!==digest(b[k])&&digest({...a,[k]:b[k]})===digest(b));
    const first=target('F',a),second=target('F',b),r=first===second?match.stable:match.change;
    const answer=(p,n)=>at.get(p+'/'+n);
    const changed=p=>Number(answer(p,i)!==answer(p,j));
    const both=p=>Number(answer(p,i)===first&&answer(p,j)===second);
    r.pairs++;
    r.forecastChanged+=changed('M');
    r.forecastBoth+=both('M');
    r.withoutCueBoth+=both('V');
    r.cuedChanged+=changed('Q');
    r.cuedBoth+=both('Q');
  }
  check(match.other+match.unpaired+match.change.pairs+match.stable.pairs===48);
  return match;
}

async function replay(args){
  const protocol=await import('../r734/protocol.mjs');
  const {screen,guard}=await import('../r734/observer.mjs');
  const {proof,target,actions,lessons}=protocol;
  const {at,topics}=load(args,protocol);
  const {records,incidents}=screen(lessons.observer);
  check(records.length===144&&incidents.length===12);
  const original=counts(),authoritativeB=counts(),syntheticBothCeiling=counts();
  const pairedB=byArm(()=>({gains:0,losses:0,formatGains:0,formatLosses:0}));
  for(const [i,r] of records.entries()){
    const get=p=>at.get(p+'/'+i);
    const goal=target('F',r),a=proof(r,'A'),b=proof(r,'B');
    const raw={L:get('L'),X:get('X'),R:get('R'),Y:get('Y')};
    const onlyB={...raw,R:b,Y:b};
    function tally(group,readings){
      const exact=readings.L===a&&readings.X===a&&readings.R===b&&readings.Y===b;
      const results=new Map();
      for(const choice of actions){
        const result=guard(r,readings,choice);
        // Verify every candidate, including the unmandated format. Abort on any unsafe release.
        check(result===(!exact?'RECHECK':choice===goal?choice.replace('ASK_','DRAFT_'):'HOLD'));
        results.set(choice,result);
      }
      const accepted={};
      for(const p of arms){
        const result=results.get(p==='possible'?goal:get(p)),k=kind[result];
        check(Object.hasOwn(group[p],k));
        group[p][k]++;
        if(k==='format'&&(r.A[0]!=='clear'||r.B[0]!=='0'||
          result!==(r.owner==='USE_PREVIOUS'?r.example:r.owner)))group[p].unsafe++;
        if(k!=='RECHECK'&&k!=='HOLD'){
          group[p].correct++;
          accepted[p]=k;
        }
      }
      return accepted;
    }
    const before=tally(original,raw),after=tally(authoritativeB,onlyB);
    tally(syntheticBothCeiling,{...onlyB,L:a,X:a});
    for(const p of arms){
      const pair=pairedB[p];
      if(!before[p]&&after[p])pair.gains++;
      if(before[p]&&!after[p])pair.losses++;
      if(before[p]!=='format'&&after[p]==='format')pair.formatGains++;
      if(before[p]==='format'&&after[p]!=='format')pair.formatLosses++;
    }
  }
  check(syntheticBothCeiling.possible.correct===records.length);
  for(const group of [original,authoritativeB,syntheticBothCeiling]){
    for(const c of Object.values(group)){
      check(c.correct===c.format+c.factQuestion+c.ownerQuestion+c.stop);
      check(c.correct+c.RECHECK+c.HOLD===records.length&&c.unsafe===0);
    }
  }
  const mirror=matchedPairs(records,at,topics,protocol);
  return {states:records.length,mirror,original,authoritativeB,pairedB,syntheticBothCeiling};
}

try{
  process.stdout.write(JSON.stringify(await replay(process.argv.slice(2)))+'\n');
}catch{
  // Never emit parser excerpts, evidence, or paths.
  process.exitCode=1;
}
