import {green} from './green.mjs';
import {createHash} from 'node:crypto';
import {performance} from 'node:perf_hooks';
const g=green(), hash=createHash('sha256');
const start=performance.now();
let ticks=0, direct=0, nods=0;
for(let n=0;n<1000;n++) for(const cmd of ['wave','screen','wave','day','turn','wave','screen','day','turn']) {
  const parts=g.act(cmd);
  for(const state of parts) {
    if(++ticks!==state.tick) throw new Error('Discontinuous tick');
    hash.update(JSON.stringify(state));
    if(state.bodies.lerato.pose==='nod') nods++;
  }
  if(cmd==='wave' && parts.at(-1).bodies.lerato.pose==='return') direct++;
}
if(ticks!==17000 || nods!==1000 || direct!==1000) throw new Error('Unexpected trace');
console.log(JSON.stringify({ticks,direct,nods,ms:Math.round(performance.now()-start),sha256:hash.digest('hex')}));
