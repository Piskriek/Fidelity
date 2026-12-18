// Deterministic teaching aid built after the plan was frozen. No Qwen replies.
import {readFileSync,writeFileSync} from 'node:fs';
import assert from 'node:assert/strict';
import {classify,screen} from './observer.mjs';
import {facts,actions} from './protocol.mjs';
import {target,mirror} from './project.mjs';
const desk=screen();
const options=[...actions,'LOOKUP'];
const cases=[];
for(let x=0;x<5;x++)for(let y=0;y<5;y++){
  // Adapt exhibit transfer for the two-step exercise. First show B, then read A.
  const c={j:3,x,y,a:x===3?0:x,b:y===3?0:y,phase:'I'};
  const r=facts(c),issue=classify(r);
  const step=entry=>({goal:target(entry),effects:options.map(a=>mirror(entry,a))});
  if(issue){
    assert.ok(desk.incidents.some(i=>i.ref===r.ref));
    cases.push({issue});
  }else{
    assert.deepEqual(desk.read(c),r);
    assert.deepEqual(desk.read({...c,phase:'F'}),r);
    cases.push({initial:step(c),final:step({...c,phase:'F'})});
  }
}
const file=name=>new URL(name,import.meta.url);
const read=name=>readFileSync(file(name),'utf8').replace(/\r\n/g,'\n');
const html=read('view-template.html').replace('/*CASES*/',JSON.stringify(cases));
const output='Fidelity-Observer.html';
if(process.argv.includes('--check'))assert.equal(read(output),html);
else writeFileSync(file(output),html);
console.log('Observer scenarios',cases.length);
