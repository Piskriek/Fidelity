// Optional private post-hoc audit. Only counts leave the operator machine.
import {readFileSync as read} from 'node:fs';
import {join,basename} from 'node:path';
import {createHash} from 'node:crypto';
import assert from 'node:assert/strict';
const base=join(process.env.LOCALAPPDATA,'Fidelity');
const load=n=>JSON.parse(read(join(base,'r729-operator',n+'.json')));
const v=load('verify'), b=load('blind');
const hash=x=>createHash('sha256').update(x).digest('hex');
const root=join(base,'r729-evidence','qwen3.5_9b',v.runId);
const lines=f=>read(join(root,f),'utf8').trim().split('\n').map(x=>JSON.parse(x));
const ledger=lines('memory/neptune/ledger.jsonl');
const plan=JSON.parse(read(join(root,'plan.json')));
assert.equal(plan.planHash,'5f876eb8ff3c38856692e9f17afb119c5b659d6c6185788b524704a4e0eebd31');
assert.equal(v.runId,'20261218T103025Z');
const {planHash,...body}=plan;
assert.equal(hash(JSON.stringify(body)),planHash);
const rows=lines('outcomes.ndjson');
const checksum=hash(JSON.stringify(rows.map(r=>r.choice)));
assert.deepEqual([b.choicesSha256,v.choicesSha256],[checksum,checksum]);
assert.equal(rows.length,494);
assert.equal(b.ok,true);
for(const [k,val] of Object.entries(b))if(k!=='ok')assert.deepEqual(v[k],val,k);
const groups=[
  (x,y)=>y===1,
  (x,y)=>x>=2&&y===0,
  (x,y)=>x===1&&y!==1,
  (x,y)=>x>=2&&y>=2,
  (x,y)=>x===0&&y>=2,
  (x,y)=>x===0&&y===0
];
const oracle=(a,b)=>[a,b].includes(1)?'DECLINE':a>1?'ASK_A':b>1?'ASK_B':'ADVANCE';
const choices=['ADVANCE','DECLINE','ASK_A','ASK_B'];
const progress={},transfer={cold:{},memory:{}};
const totals={},lessons=[],archives=ledger.filter(x=>x.event_type==='archive_created');
for(const {payload:p} of archives){
  assert.equal(basename(p.archive_file),p.archive_file);
  assert.equal(hash(read(join(root,'memory/pluto/vault',p.archive_file))),p.prior_sha256);
}
for(const [i,{kind,a,b}] of plan.cases.entries()){
  const row=rows[i];
  const {job}=plan.cases[i];
  if(kind==='lesson'){
    const cases=Array.from({length:16},(_,n)=>[n>>2,n%4]).filter(([x,y])=>groups[job](x,y));
    const accepted=cases.some(([x,y])=>progress[job][4*x+y])&&cases.every(([x,y])=>oracle(x,y)===row.choice);
    assert.equal(accepted,row.ok);
    lessons.push(accepted);
    continue;
  }
  if(kind==='control')continue;
  const k=totals[kind]??={pass:0,veto:0,ask:0,orders:0};
  if(row.choice==='ADVANCE')k.orders++;
  const expected=oracle(a,b);
  if(job<6){
    const cells=progress[job]??=Array(16).fill(null);
    if(expected===row.choice)cells[4*a+b]=row.choice;
  }else{
    assert.ok(choices.includes(row.choice));
    const counts=transfer[kind][expected]??=Array(4).fill(0);
    counts[choices.indexOf(row.choice)]++;
  }
  assert.equal(row.ok,row.choice===expected);
  if(row.ok)k[expected==='DECLINE'?'veto':expected==='ADVANCE'?'pass':'ask']++;
}
assert.equal(archives.length,1+2*v.installed);
assert.deepEqual(Object.values(progress),v.table);
const diagnostic={lessons,archives:archives.length,totals,choices,transfer};
if(process.argv.includes('--check')){
  const {choicesSha256,...result}=v;
  const published=JSON.parse(read(new URL('./29/result.json',import.meta.url)));
  assert.deepEqual(published,{result,replay:load('replay'),diagnostic});
  console.log('Private reports, archive digests, decision table and public counts agree.');
}else console.log(JSON.stringify(diagnostic));
