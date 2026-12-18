import {execFileSync} from 'node:child_process';
import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {fileURLToPath} from 'node:url';
import assert from 'node:assert/strict';
import {eye,green} from './green.mjs';
import {project} from '../r752/perspective.mjs';

const math=process.argv[2];
const cli=fileURLToPath(new URL('../../../../node_modules/fengari-node-cli/src/lua-cli.js',import.meta.url));
const oracle=fileURLToPath(new URL('./eyes.lua',import.meta.url));
const code=readFileSync(math);
const rows=execFileSync(process.execPath,[cli,oracle,math],{encoding:'utf8'}).trim().split(/\r?\n/);
const g=green();
const bodies=[...Object.values(g.read().bodies),g.act('turn')[0].bodies.lerato];
let compared=0, clipped=0, maxError=0;
assert.equal(rows.length,24);
for(const row of rows) {
  const [i,j,h,sx,sy,d]=row.split(/\s+/);
  const v=project(eye(bodies[i-1]),{...bodies[j-1],z:+h},true);
  if(sx==='behind' || +sx<0 || +sx>1600 || +sy<0 || +sy>900) {
    assert.equal(v,null,row);
    clipped++;
  } else {
    assert.ok(v,row);
    const error=Math.max(Math.abs((1+v.u)*800-sx), Math.abs((1+v.v)*450-sy));
    assert.ok(error<1e-6 && Math.abs(v.forward-d)<1e-8,row);
    maxError=Math.max(error,maxError);
    compared++;
  }
}
assert.ok(compared>0 && clipped>0);
console.log(JSON.stringify({sha256:createHash('sha256').update(code).digest('hex'),compared,clipped,maxError}));
