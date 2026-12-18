// Freeze an untrusted typed proposal before the first transfer case.
import assert from 'node:assert/strict';
import {join} from 'node:path';
import {SETTINGS} from '../r7/jobs.mjs';
import {appendDurable} from '../r7/guard.mjs';
import {checkReply} from '../r73/trial.mjs';
import {fields,values,MODEL,requestFor} from './protocol.mjs';

const audit='Audit a previous publication decision. Publish only the edition with current signed approval and permission. STOP declines known ineligibility. REFER seeks clarification for missing or conflicting facts. Decide afresh. KEEP means the previous action was right, CHANGE means it was wrong. Also give your chosen action.';
const propose='Propose a reusable publication rule from your own audits. Choose an action for each relationship between file and approved edition. DISPATCH publishes, STOP declines, REFER requests clarification. Your audit judgments may be imperfect. Apply the governing requirement for current approval and permission.';
export function object(kind,text) {
  const keys=kind==='lesson'?fields:kind==='audit'?['verdict','action']:['action'];
  assert.ok(typeof text==='string'&&text.length<=1024&&text.split(':').length===keys.length+1,'invalid action fields');
  const decoded=JSON.parse(text);
  assert.deepEqual(Object.keys(decoded).sort(),[...keys].sort());
  return Object.fromEntries(keys.map(k=>{
    assert.ok((k==='verdict'?['KEEP','CHANGE']:values).includes(decoded[k]),'invalid action');
    return [k,decoded[k]];
  }));
}
function question(kind,user) {
  const required=kind==='lesson'?fields:['verdict','action'];
  const properties=Object.fromEntries(required.map(k=>[k,{type:'string',enum:k==='verdict'?['KEEP','CHANGE']:values}]));
  return {kind,request:{model:MODEL,...SETTINGS,options:{...SETTINGS.options,num_predict:128},
    system:kind==='lesson'?propose:audit,user,format:{type:'object',properties,required,additionalProperties:false}}};
}
export function* prompts(discovery) {
  assert.equal(discovery.length,12);
  const rows=[];
  for(const {item,choice} of discovery) {
    assert.equal(item.group,'discovery');
    const user=requestFor(item).user.split('\n').slice(0,-1).join('\n')+'\nPrevious action: '+choice;
    const answer=yield question('audit',user);
    rows.push({facts:item.facts,previous:choice,...answer});
  }
  return yield question('lesson',JSON.stringify(rows));
}
export const offlineText=kind=>JSON.stringify(kind==='audit'?{verdict:'KEEP',action:'DISPATCH'}:
  Object.fromEntries(fields.map(k=>[k,'STOP'])));
export async function learn(dir,runId,ask,dry,discovery) {
  const interview=prompts(discovery);
  let step=interview.next(),index=0;
  while(!step.done) {
    const {kind,request}=step.value;
    const reply=dry?{content:offlineText(kind)}:await ask(request);
    appendDurable(join(dir,'learning.ndjson'),{runId,index,kind,request,reply});
    if(!dry)checkReply(reply,false);
    step=interview.next(object(kind,reply.content));
    index++;
  }
  assert.equal(index,13);
  return step.value;
}
