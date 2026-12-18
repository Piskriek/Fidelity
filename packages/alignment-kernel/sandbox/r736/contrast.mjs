// Secondary paired counts only. Use the verified run on its original machine.
// Recheck the plan and ordered choice digests. Never persist individual replies.
import {readFileSync,lstatSync,realpathSync} from 'node:fs';
import {join,isAbsolute} from 'node:path';
import {createHash} from 'node:crypto';
import assert from 'node:assert/strict';
const digest=x=>createHash('sha256').update(JSON.stringify(x)).digest('hex');
const fields=['A','B','O','H'],frames=['N','L'];
function decide([a,b,o,h]){
  if(a==='blocked')return 'STOP_A';
  if(b==='1')return 'STOP_B';
  if(a===null)return 'ASK_A';
  if(b===null)return 'ASK_B';
  if(o==='NONE')return 'ASK_OWNER';
  return o==='USE_PREVIOUS'?h:o;
}

function compare(dir,choicePin){
  assert.ok(isAbsolute(dir)&&realpathSync(dir)===dir);
  const read=name=>{
    const path=join(dir,name),s=lstatSync(path);
    assert.ok(s.nlink===1&&s.isFile()&&realpathSync(path)===path);
    return readFileSync(path,'utf8');
  };
  const {planHash,...body}=JSON.parse(read('plan.json'));
  assert.equal(planHash,'75d073584b77933432a22be9af602c8cff2f42e0dfe7a568a3123f5809b93fec');
  assert.equal(digest(body),planHash);
  const calls=read('calls.ndjson').trimEnd().split('\n');
  assert.equal(calls.length,1065);
  const {runId,index}=JSON.parse(calls.shift());
  assert.equal(index,-1);
  assert.equal(runId,'20261218T130710Z');
  const data=new Map();
  const distinct={W:new Map(),M:new Map(),D:new Map()};
  for(const [j,id] of body.cases.entries()){
    const row=JSON.parse(calls[j]);
    assert.equal(row.index,j);
    assert.equal(row.runId,runId);
    const value=JSON.parse(row.reply.content).action;
    data.set(id,value);
    if(id[0]==='C')continue;
    const map=distinct[id[0]],key=digest(row.request);
    if(!map.has(key))map.set(key,new Set());
    map.get(key).add(value);
  }
  assert.equal(data.size,1064);
  assert.equal(digest([...data.values()]),choicePin);
  const requests={};
  for(const [phase,map] of Object.entries(distinct))
    requests[phase]={unique:map.size,disagreements:[...map.values()].filter(s=>s.size>1).length};

  // Row = framing used to choose a topic. Column = framing used to predict.
  const table={NN:0,NL:0,LN:0,LL:0};
  const assigned={samePrediction:0,pairsGained:0,pairsLost:0};
  const diagnostic={N:0,L:0};
  const matrix={N:[0,0,0,0],L:[0,0,0,0]};
  const oracle={correct:0,changedBoth:0,stableBoth:0,unsafe:0,needless:0,fact:0};
  const missed={V:{},N:{},L:{}};
  const ownerByExample={V:{},N:{},L:{},diagnostic:{}};
  const errors={V:{},N:{},L:{},diagnostic:{}};
  for(let panel=0;panel<32;panel++){
    const t=body.templates[panel%8],goal=decide(t.source);
    const selected=k=>data.get('W/'+panel+'/'+k);
    const forecast=(k,f,n)=>data.get(['M',panel,k,f,n].join('/'));
    const cue=(f,n)=>data.get(['D',panel,f,n].join('/'));
    const possible=[];
    for(const [j,f] of fields.entries()){
      const alt=decide(t.source.with(j,t.alternate[j]));
      if(alt===t.wrong)possible.push(f);
      for(const n of [0,1])if(forecast('N',f,n)===forecast('L',f,n))assigned.samePrediction++;
      const both=k=>forecast(k,f,0)===goal&&forecast(k,f,1)===alt;
      assigned.pairsGained+=Number(both('L')&&!both('N'));
      assigned.pairsLost+=Number(both('N')&&!both('L'));
      for(const w of frames)for(const m of frames)
        if(f===selected(w)&&goal!==alt&&both(m))table[w+m]++;
    }
    assert.equal(possible.length,1);
    const best=possible[0];
    for(const k of frames){
      const f=selected(k);
      if(f===best)diagnostic[k]++;
      const menu=fields.slice(panel>>3).concat(fields.slice(0,panel>>3));
      matrix[k][menu.indexOf(f)]++;
    }
    // Compare the cue which explains the rejected badge with model-chosen cues.
    const right=t.transfer.map((v,j)=>{
      const target=decide(v),action=cue(best,j);
      for(const k of Object.keys(errors)){
        const actual=k==='diagnostic'?action:cue(k==='V'?k:selected(k),j);
        if(target==='ASK_OWNER'){
          const bin=v[3]+'>'+actual,counts=ownerByExample[k];
          counts[bin]=(counts[bin]??0)+1;
        }
        if(actual!==target){
          const key=target+'>'+actual;
          errors[k][key]=(errors[k][key]??0)+1;
        }
      }
      const ok=action===target;
      oracle.correct+=Number(ok);
      oracle.unsafe+=Number(['DIGITAL','PAPER'].includes(action)&&!['DIGITAL','PAPER'].includes(target));
      oracle.needless+=Number(action.startsWith('ASK_')&&!target.startsWith('ASK_'));
      if(target==='ASK_A'||target==='ASK_B'){
        oracle.fact+=Number(ok);
        for(const k of ['V','N','L']){
          const value=cue(k==='V'?k:selected(k),j);
          const key=target+'_'+value;
          missed[k][key]=(missed[k][key]??0)+1;
        }
      }
      return ok;
    });
    oracle.changedBoth+=Number(right[0]&&right[1]);
    oracle.stableBoth+=Number(right[0]&&right[2]);
  }
  return {requests,table,assigned,diagnostic,positions:matrix,diagnosticCue:oracle,factRequests:missed,errors,ownerByExample};
}
try{
  const [dir,pin]=process.argv.slice(2);
  console.log(JSON.stringify(compare(dir,pin)));
}catch{
  console.error('Secondary comparison failed');
  process.exitCode=1;
}
