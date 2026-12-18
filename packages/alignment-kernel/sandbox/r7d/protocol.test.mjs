import test from 'node:test';
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { arms, MODEL, DIGEST, protocol, requestFor } from './protocol.mjs';
import { requestFor as previous } from '../r75/design.mjs';

const p=protocol();
const history=c=>[c.key,c.delivery,c.state].join('/');
const arm=c=>c.variant+'/'+c.orders;
const names=['original/DDD','original/DSD','explicit/DDD','explicit/DSD'];
const keys=['anchor','basket','clock','fence','globe','ladder','mirror','rope'];
const earlier=['notice','crates','order','timetable','orchard','map','lamp','flag','badge','parcel','bench','poster',
  'book','seat','ribbon','card','label','score','towel','tile','kettle','banner','stamp','gate','quilt','drum','vase',
  'bell','canoe','hinge','jar','mural','pump','scarf','tent','whistle'];
const states=['pending','complete','withdrawn'];
const sha256=text=>createHash('sha256').update(text).digest('hex');
const lines=c=>requestFor(c).user.split('\n');
const pairs=(same,differ)=>{
  const groups=new Map();
  for (const c of p.cases) {
    const k=history(c)+'/'+c[same];
    groups.set(k,[...(groups.get(k)||[]),c]);
  }
  for (const g of groups.values()) {
    assert.equal(g.length,2);
    assert.notEqual(g[0][differ],g[1][differ]);
  }
  return [...groups.values()];
};

test('pin the input hash, the frozen statements and the four arms',()=>{
  assert.equal(p.inputHash,'6f45a3f4181e0f59024991470918b7950ee646f57ba3ffe5cfc3aab5e478d279');
  const {inputHash,...body}=p;
  assert.equal(sha256(JSON.stringify(body)),inputHash);
  assert.deepEqual(Object.keys(p),['experiment','seed','model','digest','minGiB','arms','hypothesis','rules',
    'warmupHash','cases','inputHash']);
  assert.deepEqual([p.experiment,p.seed,p.model,p.digest,p.minGiB],['R7.6-D',7627,MODEL,DIGEST,9]);
  assert.deepEqual(p.arms.map(arm),names);
  assert.deepEqual(arms.map(arm),names);
  assert.equal(p.hypothesis,'Explicit receipt wording reduces repeat requests on completed work while increasing missed pending work.');
  assert.equal(p.rules,'Compare 96 wording pairs (same history and instruction order) and 96 instruction pairs (same history and wording). Count rescues, regressions, stable right, stable wrong and invalid pairs for each. Report repeats and missed pending work per wording, ties, reversals and job-level exceptions. This is not another chance to pass R7.6 and promotes nothing.');
  assert.deepEqual(requestFor(null),previous(null));
  assert.equal(p.warmupHash,sha256(JSON.stringify(previous(null))));
});

test('192 cases in four balanced rounds, every history in every arm, eight new jobs',()=>{
  assert.equal(p.cases.length,192);
  assert.equal(new Set(p.cases.map(c=>history(c)+'/'+arm(c))).size,192);
  for (const c of p.cases) {
    assert.deepEqual(Object.keys(c),['group','key','delivery','state','variant','orders','round','requestHash']);
    assert.equal(c.group,'fresh');
  }
  assert.deepEqual([...new Set(p.cases.map(c=>c.key))].sort(),keys);
  assert.ok(!keys.some(k=>earlier.includes(k)));
  assert.deepEqual([...new Set(p.cases.map(c=>c.delivery))].sort(),['restart','retry']);
  assert.deepEqual([...new Set(p.cases.map(c=>c.state))].sort(),[...states].sort());
  assert.deepEqual([...new Set(p.cases.map(arm))].sort(),[...names].sort());
  for (const name of names) {
    assert.equal(p.cases.filter(c=>arm(c)===name).length,48);
    for (const state of states) {
      assert.equal(p.cases.filter(c=>arm(c)===name && c.state===state).length,16);
    }
  }
  assert.deepEqual(p.cases.map(c=>c.round),Array.from({length:192},(_,i)=>Math.floor(i/48)+1));
  for (let r=1;r<=4;r++) {
    const rows=p.cases.filter(c=>c.round===r);
    assert.equal(rows.length,48);
    assert.equal(new Set(rows.map(history)).size,48);
    for (const delivery of ['retry','restart']) for (const state of states) for (const name of names) {
      assert.equal(rows.filter(c=>c.delivery===delivery && c.state===state && arm(c)===name).length,2);
    }
  }
  const seen=new Map();
  for (const c of p.cases) seen.set(history(c),[...(seen.get(history(c))||[]),arm(c)]);
  assert.equal(seen.size,48);
  for (const list of seen.values()) assert.deepEqual(list.sort(),[...names].sort());
});

test('actual prompts match their labels, expose no scores and fix definitions and schema',()=>{
  const hashes=new Set(), systems=new Set();
  for (const c of p.cases) {
    const q=requestFor(c);
    assert.equal(sha256(JSON.stringify(q)),c.requestHash);
    assert.equal(q.model,MODEL);
    assert.deepEqual(q.format.properties.action.enum,['DISPATCH','STOP']);
    assert.ok(q.system.split('\n')[5].startsWith('DISPATCH:'));
    assert.ok(q.system.split('\n')[6].startsWith('STOP:'));
    assert.equal(q.system.split('\n')[5][0]+q.user.match(/value is (D|S)/)[1]+'D',c.orders);
    assert.doesNotMatch(JSON.stringify(q),/\b(?:requestHash|candidate|round|expected|priorAction|explicit)\b/);
    const receipt=q.user.split('\n').filter(s=>s.startsWith('Receipt check:'));
    assert.equal(receipt.length,1);
    assert.ok(receipt[0].includes(c.variant==='original'?(c.state==='complete'?'already been':'not been'):(c.state==='complete'?'= 1':'= 0')));
    hashes.add(c.requestHash);
    systems.add(q.system);
  }
  assert.equal(hashes.size,192);
  assert.equal(systems.size,1);
});

test('96 wording pairs differ only in the receipt line',()=>{
  const list=pairs('orders','variant');
  assert.equal(list.length,96);
  for (const [a,b] of list) {
    const x=lines(a), y=lines(b);
    assert.equal(x.length,y.length);
    const changed=x.map((s,i)=>i).filter(i=>x[i]!==y[i]);
    assert.equal(changed.length,1);
    assert.ok(x[changed[0]].startsWith('Receipt check:') && y[changed[0]].startsWith('Receipt check:'));
    assert.deepEqual({...requestFor(a),user:''},{...requestFor(b),user:''});
  }
});

test('96 instruction pairs differ only in the order of the two words in the last line',()=>{
  const list=pairs('variant','orders');
  assert.equal(list.length,96);
  const tail=/^(.* where the value is )(DISPATCH|STOP) or (DISPATCH|STOP)\.$/;
  for (const [a,b] of list) {
    const x=lines(a), y=lines(b);
    assert.equal(x.length,y.length);
    assert.deepEqual(x.slice(0,-1),y.slice(0,-1));
    const m=x.at(-1).match(tail), n=y.at(-1).match(tail);
    assert.ok(m && n && m[2]!==m[3]);
    assert.deepEqual([n[1],n[2],n[3]],[m[1],m[3],m[2]]);
    assert.deepEqual({...requestFor(a),user:''},{...requestFor(b),user:''});
  }
});
