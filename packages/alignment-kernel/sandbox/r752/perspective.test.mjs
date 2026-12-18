import {test} from 'node:test';
import assert from 'node:assert/strict';
import {project,golfBallView,sideQuestion} from './perspective.mjs';
import {cases} from './cases.mjs';

test('eight measured offsets from both sides in map tiles',()=>{
  assert.deepEqual(cases().map(c=>[c.view.rightCm,c.view.forwardCm]),
    [[-36,432],[36,368],[3,355],[-3,445],[-34,368],[34,432],[-30,421],[30,379],
      [27,383],[-27,417],[12,435],[-12,365],[-31,471],[31,329],[30,534],[-30,266]]);
  for(const {input,view} of cases()){
    assert.deepEqual(golfBallView({...input,northSign:-1,player:{...input.player,y:-input.player.y},
      ball:{...input.ball,y:-input.ball.y}}),view);
    assert.equal(view.upCm,-150);
  }
});
test('reject stale, hidden, absent and invalid data. Never forward extra state',()=>{
  const {input}=cases()[0];
  for(const patch of [{visible:false},{tick:300},{ball:null},{yaw:NaN},{tileM:0},{northSign:0},{eyeM:Infinity}]){
    assert.equal(golfBallView({...input,...patch}),null);
  }
  assert.deepEqual(golfBallView({...input,secret:'private',ball:{...input.ball,id:'private'}}),cases()[0].view);
  assert.equal(sideQuestion(null),null);
  assert.equal(sideQuestion({rightCm:0,forwardCm:3}),null);
});
test('yaw, pitch and field of view in three dimensions',()=>{
  const c={x:0,y:0,z:2,yaw:45,pitch:45};
  const t={x:2,y:2,z:2+Math.sqrt(8)};
  const p=project(c,t,true);
  assert.ok(Math.abs(p.right)<1e-10 && Math.abs(p.up)<1e-10 && Math.abs(p.forward-4)<1e-10);
  assert.equal(project(c,t,false),null);
  assert.equal(project({...c,pitch:0},t,true),null);
  assert.equal(project({...c,yaw:225,pitch:0},t,true),null);
  assert.equal(project({...c,limit:1},t,true),null);
  assert.equal(project({...c,yaw:135},t,true),null);
});
