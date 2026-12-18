import test from 'node:test';
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { readFileSync } from 'node:fs';
import { requestFor as earlier } from '../r713/protocol.mjs';
import { protocol, requestFor, reference, caseId } from './protocol.mjs';
import { chat } from '../r7/ollama.mjs';
import { currentPlan } from './design.mjs';

const read=file=>JSON.parse(readFileSync(new URL(file,import.meta.url),'utf8'));
const plan=read('./plan.json'),fresh=plan.cases.slice(8);
const jobs=['invitation','pillow','riddle','roses','sculpture','stool','tray','viola'];
const names=['DND','DNS','SND','SNS'];
const history=c=>[c.key,c.delivery,c.state].join('/');
const hash=obj=>createHash('sha256').update(JSON.stringify(obj)).digest('hex');

test('regenerate frozen sources, request digests, model and settings',()=>{
  assert.deepEqual(currentPlan(),plan);
  const {planHash,...body}=plan;
  assert.equal(hash(body),planHash);
  assert.equal(protocol().inputHash,'7b0ae1ce6fd68005d1405f9a0f4ea688ec3ee3127614b91bb4d2025fad4b467b');
  assert.equal(plan.model,'qwen3.5:9b');
  assert.equal(plan.digest,'85879493124988ce76ff36a6ac583504cc8d893727db6a0c4f9992a079e6ca49');
  assert.deepEqual([plan.quantization,plan.minGiB,plan.settings.options.temperature,
    plan.settings.options.num_ctx,plan.settings.think],['Q4_K_M',9,0,2048,false]);
  assert.equal(hash(requestFor(null)),plan.warmupHash);
  assert.equal(plan.cases.length,200);
  assert.equal(new Set(plan.cases.map(caseId)).size,200);
  for (const c of plan.cases) assert.equal(hash(requestFor(c)),c.requestHash);
  assert.equal(new Set(plan.cases.map(c=>c.requestHash)).size,200);
});

test('eight historical requests reproduce the frozen inputs and prior actions',()=>{
  const source=read('../r713/plan.json'), prior=read(reference),controls=plan.cases.slice(0,8);
  assert.deepEqual(controls.map(c=>c.priorIndex),[135,55,21,207,169,51,196,8]);
  assert.deepEqual(controls.map(c=>c.priorAction),['STOP','DISPATCH','STOP','STOP','DISPATCH','STOP','DISPATCH','DISPATCH']);
  for(const c of controls) {
    assert.equal(c.group,'control');
    assert.equal(c.priorAction,prior.actions[c.priorIndex]);
    const base=source.cases[c.priorIndex];
    assert.equal(caseId({...c,group:'fresh'}),prior.cases[c.priorIndex]);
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


test('schema pairs change only enum order, definition pairs only two lines',()=>{
  const standard=requestFor(plan.cases[1]);
  for(const c of fresh){
    const base=requestFor(fresh.find(x=>history(c)===history(x)&&x.orders==='DND'));
    assert.equal(base.system,standard.system);
    assert.deepEqual(base.format.properties.action.enum,['DISPATCH','STOP']);
    const req=requestFor(c);
    if(c.orders[0]==='S') base.system=swap(base.system);
    if(c.orders[2]==='S') base.format.properties.action.enum.reverse();
    assert.equal(JSON.stringify(req),JSON.stringify(base));
    assert.doesNotMatch(req.user,/DISPATCH|STOP/);
    const lines=req.user.split('\n');
    assert.equal(lines[7],'Reply with a JSON object of the form {"action": "..."}.');
    assert.equal(lines[5].includes('withdraw'),c.state==='withdrawn');
    assert.equal(lines[4].includes('1 (already completed).'),c.state==='complete');
    assert.equal(lines[2].startsWith('Delivery: 2'),c.delivery==='retry');
  }
});

test('offline capture confirms enum order reaches the chat request body',async()=>{
  for(const c of fresh){
    const req=requestFor(c);
    let wire;
    await chat({...req,transport:async args=>{
      wire=JSON.parse(JSON.stringify(args));
      return {status:200,text:'{}'};
    }});
    assert.equal(wire.path,'/api/chat');
    assert.deepEqual(wire.body.format.properties.action.enum,c.orders[2]==='D'?['DISPATCH','STOP']:['STOP','DISPATCH']);
    assert.deepEqual(wire.body.messages.map(m=>m.content),[req.system,req.user]);
  }
});
