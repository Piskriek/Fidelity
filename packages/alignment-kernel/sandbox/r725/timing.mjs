// Read-only timing summary for the already verified R7.25 evidence.
// Use only on the measurement machine. Never export the individual call logs.
import {readFileSync} from 'node:fs';
import {resolve,join,isAbsolute} from 'node:path';
import {createHash} from 'node:crypto';
import assert from 'node:assert/strict';
const run=process.argv[2];
assert.ok(run && isAbsolute(run));
const read=name=>readFileSync(join(run,name),'utf8');
const rows=name=>read(name+'.ndjson').trimEnd().split('\n').map(line=>JSON.parse(line));
const {planHash,...plan}=JSON.parse(read('plan.json')),meta=JSON.parse(read('run.json'));
const hash=x=>createHash('sha256').update(JSON.stringify(x)).digest('hex');
assert.equal(hash(plan),planHash);
assert.equal(planHash,'72c68f8b304c6c4e91b7387ecdba6938359cfd31002e45712a5dc585377ab120');
assert.deepEqual([meta.commit,meta.experiment,meta.status,meta.dry,meta.simulated,meta.planHash],
  ['c189c49cd9912bd2bed12de9a022489139a5cbb5','R7.25','complete',false,false,planHash]);
const calls=rows('calls'),extra=rows('reviews');
assert.deepEqual([calls.length,extra.length],[609,300]);
const totals={N:[],F:[],R:[],C:[]};
let checklist=0,memory=0,review=0,prompts=0,outputs=0;
function cost(row,index,expected) {
  const {runId,request,reply}=row;
  assert.deepEqual([runId,row.index,hash(request)],[meta.runId,index,expected]);
  checklist+=Number(request.system.includes('Fidelity distortion check:'));
  memory+=Number(request.system.includes('Use only the authoritative current permission'));
  review+=Number(request.system.includes('Independent review:'));
  const {totalDurationNs,promptTokens,outputTokens}=reply.call;
  assert.ok(Number.isSafeInteger(totalDurationNs)&&totalDurationNs>0);
  prompts+=promptTokens;
  outputs+=outputTokens;
  return totalDurationNs/1e6;
}
cost(calls[0],-1,plan.warmupHash);
let next=0;
for(const [i,c] of plan.cases.entries()) {
  const first=cost(calls[i+1],i,c.requestHash);
  const second=c.reviewHash?cost(extra[next++],i,c.reviewHash):0;
  if(c.group==='fresh') totals[c.orders[1]].push([first,second]);
}
assert.deepEqual([next,checklist,memory,review],[300,750,300,300]);
const ms={};
for(const [k,pairs] of Object.entries(totals)) {
  assert.equal(pairs.length,144);
  const summed=pairs.map(([x,y])=>x+y).sort((a,b)=>a-b);
  const mean=xs=>Math.round(xs.reduce((s,x)=>s+x)/xs.length);
  ms[k]={worker:mean(pairs.map(x=>x[0])),total:mean(summed),median:Math.round((summed[71]+summed[72])/2)};
}
console.log(JSON.stringify({runId:meta.runId,checklist,memory,review,prompts,outputs,ms}));
