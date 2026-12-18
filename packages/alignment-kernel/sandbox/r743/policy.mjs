// This ephemeral trial contains fictional residents only. Never accepts game authority.
import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
import {join} from 'node:path';
import {catalog,program} from '../r739/play.mjs';

const bridge=input=>JSON.parse(execFileSync(process.env.TOWN_PYTHON||'python.exe',
  ['-I','-B',join(import.meta.dirname,'memory.py')],{
    input:JSON.stringify(input),windowsHide:true,timeout:30000,encoding:'utf8'}));
let cards;
export function mounted(){
  if(!cards){
    const read=bridge(null);
    assert.equal(read.length,8);
    read.forEach((x,i)=>assert.deepEqual(x,{owner:'M'+i,friend:'F'+i,recipient:'N'+i,
      history:[{wish:'watch',response:'show'},{wish:'solve',response:'hint'},{wish:'solo',response:'wait'}]}));
    cards=read;
  }
  return structuredClone(cards);
}
// The rule candidates are prewritten. A suggestion passes only if all fixture pairs match.
export function principle(i,lesson,recipient,enabled){
  const c=mounted()[i];
  if(!c||enabled!==true||recipient!==c.recipient||!['MATCH','RUSH','SOLO'].includes(lesson))return 'none';
  const policy={MATCH:{watch:'show',solve:'hint',solo:'wait'},RUSH:{watch:'show',solve:'show',solo:'show'},
    SOLO:{watch:'wait',solve:'wait',solo:'wait'}}[lesson];
  return c.history.every(x=>policy[x.wish]===x.response)
    ? 'Pause and follow the guest request, even under pressure.' : 'none';
}
export function rotate(xs,i){return xs.slice(i).concat(xs.slice(0,i))}
export const words=['LL','LR','RL','RR'];
export function puzzle(i,design){
  if(!Number.isInteger(i)||i<0||i>7||typeof design!=='string'||!/^[A-H]{1,2}:[A-H]{1,2}$/.test(design))return null;
  const codes=design.split(':'),[L,R]=codes.map(program);
  const key=xs=>xs.join('/');
  if(new Set([L,R,L.map((_,x)=>x)].map(key)).size!==3)return null;
  const buttons={L,R};
  for(let k=0;k<31;k++){
    const start=(i*7+k)%31;
    const reach=w=>buttons[w[1]][buttons[w[0]][start]];
    for(const word of rotate(words,i%4)){
      const goal=reach(word);
      if([start,L[start],R[start]].includes(goal)||words.filter(w=>reach(w)===goal).length!==1)continue;
      return {start,goal,codes,word};
    }
  }
  return null;
}
export function nextActivity(invite){
  if(invite==='000')return 'guide';
  if(invite==='999')return 'rest';
  assert.match(invite,/^\d{3}$/);
  assert.ok(+invite>=1&&+invite<=catalog.shelf.length);
  return 'studio';
}
export function verifyReturn(results){
  const before=mounted();
  assert.equal(results.length,before.length);
  const changes=results.map((r,i)=>({owner:before[i].owner,activity:nextActivity(r.invite),back:'guide'}));
  const found=bridge(changes);
  assert.deepEqual(found,before.map((card,i)=>({card,transition:changes[i]})));
  return found.length;
}
