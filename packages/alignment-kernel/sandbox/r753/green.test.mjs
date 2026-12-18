import test from 'node:test';
import assert from 'node:assert/strict';
import {green,screen,blocked,pocket} from './green.mjs';
import {journals} from './town.mjs';
import {pathToFileURL} from 'node:url';

test('only a witness returns a wave, a neighbour nods once, no second-hand credit',()=>{
  const g=green();
  const pre=g.read(), [wave,direct,peer]=g.act('wave');
  assert.deepEqual(pre.seats.lerato,wave.seats.lerato);
  assert.equal(direct.bodies.gert.pose,'return');
  assert.equal(direct.bodies.lerato.pose,'rest');
  assert.equal(peer.bodies.lerato.pose,'nod');
  assert.ok(!peer.seats.lerato.today && peer.seats.gert.today);
  assert.equal(peer.tick,3);
  g.act('screen');
  const next=g.act('day').at(-1);
  assert.equal(next.bodies.gert.pose,'welcome');
  assert.equal(next.bodies.lerato.pose,'rest');
  assert.equal(g.act('day').at(-1).bodies.gert.pose,'rest');
});

test('memory cannot substitute for current sight or cross into a fresh session',()=>{
  for(const hide of ['turn','screen']) {
    const g=green();
    g.act('screen');
    assert.equal(g.act('wave').at(-1).bodies.lerato.pose,'return');
    g.act(hide);
    const next=g.act('day').at(-1);
    assert.ok(next.seats.lerato.yesterday);
    assert.equal(next.bodies.lerato.pose,'rest');
  }
  const fresh=green();
  fresh.act('screen');
  assert.equal(fresh.act('day').at(-1).bodies.lerato.pose,'rest');
});

test('repeated wave writes at most once per day, yesterday survives today',()=>{
  const written=[];
  const g=green(id=>{
    const book=pocket();
    return {...book,record(day){written.push([id,day]); book.record(day);}};
  });
  for(let n=0;n<3;n++) g.act('wave');
  g.act('day');
  const seat=g.act('wave').at(-1).seats.gert;
  assert.ok(seat.yesterday && seat.today);
  assert.deepEqual(written,[['gert',1],['gert',2]]);
});

test('closed segment touches edge and respects both endpoints and height',()=>{
  const p=(y,z=1,x=screen.x+screen.w/2)=>({x,y,z});
  assert.ok(blocked(p(-2),p(1)));
  assert.ok(blocked(p(1),p(-2)));
  assert.ok(!blocked(p(-2,3),p(1,3)));
  assert.ok(!blocked(p(-2),p(-1.2)));
  assert.ok(!blocked(p(-2,1,2.081),p(1,1,2.081)));
  assert.ok(blocked(p(-2,1,NaN),p(1)));
});

test('detached reads and invalid commands cannot drive a transition',()=>{
  const g=green(), s=g.read(), copy=g.read();
  copy.seats.lerato.sight.splice(0);
  copy.bodies.player.pose='wave';
  assert.throws(()=>g.act('welcome'),RangeError);
  assert.deepEqual(g.read(),s);
  const same=pocket();
  assert.throws(()=>green(()=>same),/Shared/);
});

test('all four screen and facing states, with and without observation',()=>{
  for(const shut of [false,true]) for(const turned of [false,true]) {
    const g=green(), h=green();
    for(const command of [...(shut?[]:['screen']),...(turned?['turn']:[]),'wave','day','wave']) {
      g.read();
      const frames=g.act(command);
      assert.deepEqual(frames,h.act(command));
      if(command==='wave') {
        const s=frames.at(-1);
        assert.equal(s.bodies.lerato.pose,turned?'rest':shut?'nod':'return');
        assert.equal(s.seats.lerato.today,!shut&&!turned);
      }
    }
  }
});

if(process.env.TOWN_API) test('real living-town journal matches every state across folding',async()=>{
  const real=await import(pathToFileURL(process.env.TOWN_API));
  const native=green(journals(real.default??real)), ref=green();
  for(let n=0;n<100;n++) for(const cmd of ['wave','wave','screen','wave','day']) {
    assert.deepEqual(native.act(cmd),ref.act(cmd));
  }
});
