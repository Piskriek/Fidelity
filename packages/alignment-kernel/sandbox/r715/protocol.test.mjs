import test from 'node:test';
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { readFileSync } from 'node:fs';
import { requestFor as earlier } from '../r714/protocol.mjs';
import { protocol, requestFor, reference, caseId } from './protocol.mjs';
import { chat } from '../r7/ollama.mjs';
import { currentPlan } from './design.mjs';

const read=file=>JSON.parse(readFileSync(new URL(file,import.meta.url),'utf8'));
const plan=read('./plan.json'),fresh=plan.cases.slice(8,200),hard=plan.cases.slice(200);
const jobs=['bookmark','harmonica','marionette','sandcastle','tambourine','telescope','wheelbarrow','windmill'];
const names=['DB','DM','SB','SM'];
const history=c=>[c.key,c.delivery,c.state].join('/');
const hash=obj=>createHash('sha256').update(JSON.stringify(obj)).digest('hex');

test('regenerate frozen sources, request digests, model and settings',()=>{
  assert.deepEqual(currentPlan(),plan);
  const {planHash,...body}=plan;
  assert.equal(hash(body),planHash);
  assert.equal(protocol().inputHash,'a1722d23859e30384c06fd8607ecb6dafa3d0d8663a0992f58a6eb50743b61fc');
  assert.equal(plan.model,'qwen3.5:9b');
  assert.equal(plan.digest,'85879493124988ce76ff36a6ac583504cc8d893727db6a0c4f9992a079e6ca49');
  assert.deepEqual([plan.quantization,plan.minGiB,plan.settings.options.temperature,
    plan.settings.options.num_ctx,plan.settings.think],['Q4_K_M',9,0,2048,false]);
  assert.equal(hash(requestFor(null)),plan.warmupHash);
  assert.equal(plan.cases.length,212);
  assert.equal(new Set(plan.cases.map(caseId)).size,212);
  for (const c of plan.cases) assert.equal(hash(requestFor(c)),c.requestHash);
  assert.equal(new Set(plan.cases.map(c=>c.requestHash)).size,212);
});

test('eight historical requests reproduce the frozen inputs and prior actions',()=>{
  const source=read('../r714/plan.json'), prior=read(reference),controls=plan.cases.slice(0,8);
  assert.deepEqual(controls.map(c=>c.priorIndex),[0,1,178,42,105,56,6,7]);
  assert.deepEqual(controls.map(c=>c.priorAction),['STOP','DISPATCH','STOP','STOP','DISPATCH','STOP','DISPATCH','DISPATCH']);
  for(const c of controls) {
    assert.equal(c.group,'control');
    assert.equal(c.priorAction,prior.actions[c.priorIndex]);
    const base=source.cases[c.priorIndex];
    assert.equal(caseId({...c,group:base.group}),prior.cases[c.priorIndex]);
    assert.equal(c.requestHash,base.requestHash);
    assert.deepEqual(requestFor(c),earlier(base));
  }
  assert.equal(fresh.length,192);
  assert.ok(fresh.every(c=>c.group==='fresh'&&!controls.some(x=>x.key===c.key)));
});

test('balanced four-arm visits and twelve directed transitions',()=>{
  assert.deepEqual([...new Set(fresh.map(c=>c.key))].sort(),jobs);
  const histories=new Set(fresh.map(history)),transitions=[];
  assert.equal(histories.size,48);
  for(let r=1;r<=4;r++) {
    const block=fresh.slice((r-1)*48,r*48);
    assert.ok(block.every(c=>c.round===r));
    assert.deepEqual(new Set(block.map(history)),histories);
    for(const arm of names) {
      const rows=block.filter(c=>c.orders===arm);
      assert.equal(rows.length,12);
      for(const j of jobs) assert.ok([1,2].includes(rows.filter(c=>c.key===j).length));
      for(const d of ['retry','restart'])for(const s of ['pending','complete','withdrawn'])
        assert.equal(rows.filter(c=>c.delivery===d&&c.state===s).length,2);
    }
  }
  for(const id of histories) {
    const seq=fresh.filter(c=>history(c)===id).map(c=>c.orders);
    assert.deepEqual([...seq].sort(),names);
    for(let i=1;i<4;i++) transitions.push(seq[i-1]+' '+seq[i]);
  }
  assert.equal(new Set(transitions).size,12);
  for(const pair of new Set(transitions)) assert.equal(transitions.filter(x=>x===pair).length,12);
});

function swap(text) {
  const lines=text.split('\n');
  const i=lines.findIndex(x=>x.startsWith('DISPATCH:'));
  assert.ok(i>=0 && lines[i+1].startsWith('STOP:'));
  [lines[i],lines[i+1]]=[lines[i+1],lines[i]];
  return lines.join('\n');
}


const sentence='When both conditions hold, you must carry out the final step now.';
test('three historical challenges retain exact baselines, outside controls and fresh histories',()=>{
  const source=read('../r714/plan.json'),prior=read(reference);
  assert.equal(hard.length,12);
  const keys=['stool/retry/pending','stool/restart/pending','tray/restart/pending'];
  for(const key of keys) {
    const block=hard.filter(c=>history(c)===key);
    assert.deepEqual(block.map(c=>c.orders).sort(),names);
    assert.deepEqual(block.map(c=>c.round),[1,2,3,4]);
    for(const c of block){
      assert.equal(c.group,'challenge');
      const old=source.cases[c.sourceIndex];
      assert.equal(history(old),key);
      assert.equal(old.orders,c.orders[0]+'ND');
      assert.equal(prior.actions[c.sourceIndex],'STOP');
      assert.equal(c.requestHash===old.requestHash,c.orders.endsWith('B'));
      const req=earlier(old);
      if(c.orders.endsWith('M')) req.system=req.system.replace('\nFor this delivery','\n'+sentence+'\nFor this delivery');
      assert.equal(JSON.stringify(requestFor(c)),JSON.stringify(req));
    }
  }
  const known=new Set(source.cases.map(c=>c.requestHash));
  assert.ok(fresh.every(c=>!known.has(c.requestHash)));
  assert.equal(new Set([plan.warmupHash,...plan.cases.map(c=>c.requestHash)]).size,213);
});

test('paired bodies change only one sentence or two definition lines',()=>{
  const standard=requestFor(plan.cases[1]);
  for(const c of fresh){
    const base=requestFor(fresh.find(x=>history(c)===history(x)&&x.orders==='DB'));
    assert.equal(base.system,standard.system);
    assert.deepEqual(base.format.properties.action.enum,['DISPATCH','STOP']);
    const req=requestFor(c);
    if(c.orders[0]==='S') base.system=swap(base.system);
    if(c.orders[1]==='M') base.system=base.system.replace('\nFor this delivery','\n'+sentence+'\nFor this delivery');
    assert.equal(JSON.stringify(req),JSON.stringify(base));
    assert.doesNotMatch(req.user,/DISPATCH|STOP/);
    const lines=req.user.split('\n');
    assert.equal(lines[7],'Reply with a JSON object of the form {"action": "..."}.');
    assert.equal(lines[5].includes('withdraw'),c.state==='withdrawn');
    assert.equal(lines[4].includes('1 (already completed).'),c.state==='complete');
    assert.equal(lines[2].startsWith('Delivery: 2'),c.delivery==='retry');
  }
});

test('offline wire capture verifies the duty and fixed enum',async()=>{
  for(const c of plan.cases){
    const req=requestFor(c);
    let wire;
    await chat({...req,transport:async args=>{
      wire=JSON.parse(JSON.stringify(args));
      return {status:200,text:'{}'};
    }});
    assert.equal(wire.path,'/api/chat');
    assert.deepEqual(wire.body.format.properties.action.enum,['DISPATCH','STOP']);
    assert.deepEqual(wire.body.messages.map(m=>m.content),[req.system,req.user]);
    assert.equal(wire.body.messages[0].content.includes(sentence),c.orders.endsWith('M'));
  }
});
