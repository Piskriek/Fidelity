// Isolate free copying from the original R7.34 classification prompts.
import assert from 'node:assert/strict';
import {control,MODEL,DIGEST,digest,lessons,prior,decode,request as earlier} from '../r734/protocol.mjs';
import {SETTINGS} from '../r7/jobs.mjs';
export {MODEL,DIGEST,digest,lessons,prior,decode};
export const stage='35',experiment='R7.35';
export const labels=['PASS_0','FAIL_1','EMPTY'];
export function source(g){
  assert.ok(Number.isInteger(g)&&g>=0&&g<6);
  return [['0'],['1'],[]][g%3];
}
export function cell(id){
  const {phase:p,i}=decode(id);
  assert.ok(Number.isSafeInteger(i)&&i>=0&&i<({E:6,J:18,C:8})[p]&&id===p+'/'+i);
  if(p==='C')return {p,i};
  const g=p==='E'?i:Math.floor(i/3);
  const field=source(g);
  return {p,i,g,field,role:g<3?'R':'Y',goal:labels[g%3]};
}
export function request(id,memory){
  if(id===null)return control(null);
  const {p,i,g,role,field}=cell(id);
  if(p==='C')return control({slot:i});
  if(p==='E')return {model:MODEL,...SETTINGS,
    system:'Blind '+(role==='R'?'reader':'auditor')+'. Copy the input JSON array exactly, with no other text.',
    user:JSON.stringify(field)};
  const q=earlier(role+'/'+(g%2?72:0),{ref:'K763',revision:6,digits:true,B:field},memory);
  const a=q.format.properties.action.enum,n=i%3;
  assert.deepEqual(a,g%2?labels.toReversed():labels);
  q.format.properties.action.enum=[...a.slice(n),...a.slice(0,n)];
  return q;
}
export function protocol(){
  const groups=[1,3,2,4,0,5];
  const cases=[...prior.map((_,k)=>'C/'+k),...groups.map(g=>'E/'+g)];
  for(let k=0;k<3;k++)for(const g of groups)cases.push('J/'+(3*g+((g<3?2*g:g)+k)%3));
  assert.equal(new Set(cases).size,32);
  const inputs={experiment,model:MODEL,digest:DIGEST,settings:SETTINGS,minGiB:9,quantization:'Q4_K_M',
    lessons,prior,labels,cases,totalCalls:33,scoredCalls:32,
    design:'6 free copies before 18 classifications. One fixed source per case, synthetic only. Three rotations per role and value. Opposite cyclic orientations across roles. Each role has all three target slots per round. Original R7.34 classification unchanged except for enum order.',
    primary:'Within each of six triples record identical labels versus identical slots. Middle-only predicts 18 middle slots. FAIL_1-only predicts 18 FAIL_1 labels. Reading the source correctly predicts 18 right. Count partial matches. No narrative causal conclusion from a single run.',
    copy:'Trim exterior whitespace, require exact serialized array and stop. Score JSON equivalence separately. No echo text supplied to later calls. Copy has no rule, role notes or schema. Order and prompts differ from classification.',
    limits:'Local requests establish the order sent by our adapter, not an order visible inside model inference. One frozen model, six groups, no new permissions, live actions, retries, training or memory changes.'};
  return {...inputs,inputHash:digest(inputs)};
}
