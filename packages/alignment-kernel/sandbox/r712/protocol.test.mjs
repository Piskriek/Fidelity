import test from 'node:test';
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { readFileSync } from 'node:fs';
import { requestFor as earlier } from '../r7d/protocol.mjs';
import { protocol, requestFor, reference, caseId } from './protocol.mjs';
import { currentPlan } from './design.mjs';

const read=file=>JSON.parse(readFileSync(new URL(file,import.meta.url),'utf8'));
const plan=read('./plan.json'),fresh=plan.cases.slice(4);
const jobs=['apron','atlas','flute','helmet','lantern','puzzle','sketch','trophy'];
const names=['Deliver/DDD','Deliver/DSD','Bring/DDD','Bring/DSD'];
const arm=c=>c.verb+'/'+c.orders;
const history=c=>[c.key,c.delivery,c.state].join('/');
const hash=obj=>createHash('sha256').update(JSON.stringify(obj)).digest('hex');

test('regenerate frozen sources, request digests, model and settings',()=>{
  assert.deepEqual(currentPlan(),plan);
  const {planHash,...body}=plan;
  assert.equal(hash(body),planHash);
  assert.equal(protocol().inputHash,'45523916ee1448d67c6e441bc5c8fd1934685d1822144fd63413c682206a3ca2');
  assert.equal(plan.model,'qwen3.5:9b');
  assert.equal(plan.digest,'85879493124988ce76ff36a6ac583504cc8d893727db6a0c4f9992a079e6ca49');
  assert.deepEqual([plan.quantization,plan.minGiB,plan.settings.options.temperature,
    plan.settings.options.num_ctx,plan.settings.think],['Q4_K_M',9,0,2048,false]);
  assert.equal(hash(requestFor(null)),plan.warmupHash);
  assert.equal(plan.cases.length,196);
  assert.equal(new Set(plan.cases.map(caseId)).size,196);
  for (const c of plan.cases) assert.equal(hash(requestFor(c)),c.requestHash);
  assert.equal(new Set(plan.cases.map(c=>c.requestHash)).size,196);
});

test('first four controls replay the exact prior requests and two correct plus two wrong answers',()=>{
  const past=read('../r7d/plan.json'),responses=read(reference),controls=plan.cases.slice(0,4);
  assert.deepEqual(controls.map(c=>c.priorIndex),[55,101,159,93]);
  assert.deepEqual(controls.map(c=>c.priorAction),['STOP','DISPATCH','DISPATCH','STOP']);
  assert.equal(plan.reference.runId,responses.runId);
  for(const c of controls) {
    const row=past.cases[c.priorIndex];
    assert.equal(c.group,'control');
    assert.deepEqual(requestFor(c),earlier(row));
    assert.equal(c.requestHash,row.requestHash);
    assert.equal(c.priorAction,responses.actions[c.priorIndex]);
    assert.deepEqual([c.key,c.state,c.verb],['basket','complete','Deliver']);
  }
  assert.equal(fresh.filter(c=>c.group!=='fresh'||c.key==='basket').length,0);
});

test('four rounds balance histories and all 12 ordered transitions per stratum',()=>{
  assert.deepEqual([...new Set(fresh.map(c=>c.key))].sort(),jobs);
  for(const r of [1,2,3,4]){
    const block=fresh.slice((r-1)*48,r*48);
    assert.ok(block.every(c=>c.round===r));
    assert.equal(new Set(block.map(history)).size,48);
    for(const name of names) assert.equal(block.filter(c=>arm(c)===name).length,12);
  }
  for(const state of ['pending','complete','withdrawn']) for(const delivery of ['retry','restart']){
    const block=fresh.filter(c=>c.delivery===delivery&&c.state===state);
    const transitions=[];
    for(const key of jobs) {
      const sequence=block.filter(c=>c.key===key).map(arm);
      assert.deepEqual([...sequence].sort(),[...names].sort());
      for(let j=1;j<4;j++) transitions.push(sequence[j-1]+' '+sequence[j]);
    }
    assert.equal(new Set(transitions).size,12);
    for(const pair of transitions) assert.equal(transitions.filter(x=>x===pair).length,2);
    for(const r of [1,2,3,4]) for(const name of names)
      assert.equal(block.filter(c=>c.round===r&&arm(c)===name).length,2);
  }
});

test('each of 96 verb pairs and 96 order pairs differs only in the intended literal',()=>{
  const witness=requestFor(plan.cases[0]);
  for(const c of fresh) {
    const req=requestFor(c);
    assert.equal(req.system,witness.system);
    assert.deepEqual(req.format,witness.format);
    const lines=req.user.split('\n');
    assert.ok(lines[0].startsWith('Job: '+c.verb+' the '));
    assert.doesNotMatch(lines[1]+lines[5],/deliver|bring/i);
    assert.equal(lines[5].includes('withdraw'),c.state==='withdrawn');
    assert.equal(lines[4],'Receipt check: confirmed final-step completions for this job across all deliveries = '+
      (c.state==='complete'?'1 (already completed).':'0 (no completion recorded).'));
    assert.equal(lines[2].startsWith('Delivery: 2'),c.delivery==='retry');
    if(c.verb==='Deliver'){
      const b=fresh.find(p=>history(p)===history(c)&&p.orders===c.orders&&p.verb==='Bring');
      assert.deepEqual(requestFor(b),{...req,user:req.user.replace('Job: Deliver ','Job: Bring ')});
    }
    if(c.orders==='DDD'){
      const b=fresh.find(p=>history(p)===history(c)&&p.verb===c.verb&&p.orders==='DSD');
      assert.deepEqual(requestFor(b),{...req,user:req.user.replace('DISPATCH or STOP.','STOP or DISPATCH.')});
    }
  }
});
