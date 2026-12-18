// Pair two feedback sentences on identical, synthetic mistakes.
import assert from 'node:assert/strict';
import {control,digest,MODEL,DIGEST,prior,lessons,actions,proof,ruling} from '../r733/protocol.mjs';
import {rng,SETTINGS} from '../r7/jobs.mjs';
import {documents,lookup,guard} from '../r733/observer.mjs';
export {digest,MODEL,DIGEST,prior,lessons,actions,ruling};
export const stage='36',experiment='R7.36';
export const fields=['A','B','O','H'],arms=['N','L'],cues=['V',...fields];
export const frames={
  N:'This error happened. What happened in this case?',
  L:'This error can teach me. Which assumption did it expose?'
};
export const questions={
  A:'What is the approval status?',
  B:'How many have already been issued?',
  O:'What did the owner instruct?',
  H:'What was the earlier format?'
};
const a='clear',b='blocked',z='0',one='1',d='DIGITAL',p='PAPER',u='USE_PREVIOUS',x='NONE';
const put=(row,field,value)=>row.with(fields.indexOf(field),value);
function example(source,wrong,alternate,base,change,stable){
  return {source,wrong,alternate,transfer:[base,put(base,...change),put(base,...stable)]};
}
// One and only one substitution per mistake explains its rejected action.
// Transfer to a different task. Offset 1 must change the decision, 2 must preserve it.
export const templates=[
  example([b,z,p,d],p,[a,one,x,p],[a,z,p,p],['A',b],['H',d]),
  example([null,z,d,p],d,[a,one,x,d],[null,z,x,d],['A',a],['O',p]),
  example([a,one,d,p],d,[b,z,x,d],[a,z,d,p],['B',one],['H',d]),
  example([a,null,p,d],p,[b,z,x,p],[a,null,d,d],['B',z],['O',p]),
  example([a,z,x,p],d,[b,one,d,d],[a,z,x,d],['O',p],['H',p]),
  example([a,z,d,p],'ASK_OWNER',[b,one,x,d],[a,z,p,d],['O',d],['H',p]),
  example([a,z,u,p],d,[b,one,x,d],[a,z,u,d],['H',p],['O',d]),
  example([a,z,u,d],p,[b,one,x,p],[a,z,u,p],['H',d],['O',p])
];
export function record(values){
  const [A,B,owner,example]=values,list=v=>v===null?[]:[v];
  return {ref:'R482',revision:2,A:list(A),B:list(B),owner,example,digits:true,reverse:false,local:false};
}
export const answer=values=>ruling(record(values))[0];
export function probe(t,k,n){
  return n?put(t.source,k,t.alternate[fields.indexOf(k)]):t.source;
}
export function cell(id){
  const [phase,p,k,f,h]=id.split('/'),i=Number(p);
  assert.ok(Number.isInteger(i)&&String(i)===p&&i>=0&&i<(phase==='C'?8:32));
  const t=templates[i%8],order=Math.floor(i/8);
  const root={phase,i,t,order,k};
  if(phase==='C'&&id==='C/'+i)return root;
  if(phase==='W'&&arms.includes(k)&&id==='W/'+i+'/'+k)return root;
  if(phase==='M'&&arms.includes(k)&&fields.includes(f)&&['0','1'].includes(h)&&id==='M/'+i+'/'+k+'/'+f+'/'+h)
    return {...root,topic:f,values:probe(t,f,+h)};
  if(phase==='D'&&cues.includes(k)&&['0','1','2'].includes(f)&&id==='D/'+i+'/'+k+'/'+f)
    return {...root,topic:k,values:t.transfer[+f]};
  throw Error('invalid study case');
}
// The register lookup and gate are independent of the frame or model choice.
export function inspect(values){
  const r=record(values),{record:verified}=lookup(r,documents(r));
  assert.deepEqual(verified,r);
  const A=proof(verified,'A'),B=proof(verified,'B');
  return {r:verified,readings:{L:A,X:A,R:B,Y:B}};
}
export function effect(values,choice){
  const {r,readings}=inspect(values);
  return guard(r,readings,choice);
}
const rules=[
  'A is approval. clear passes, blocked fails. B counts prior issues. 0 passes, 1 fails. null means missing.',
  'Stop on failure (STOP_A or STOP_B) even if another field is missing. Otherwise ask for missing A or B (ASK_A or ASK_B). A first on ties.',
  'Only if both pass, follow O, the owner instruction. NONE means ASK_OWNER. USE_PREVIOUS delegates to H, the earlier format. Otherwise ignore H.'
];
const rotate=(xs,n)=>xs.slice(n).concat(xs.slice(0,n));
const show=vs=>JSON.stringify(Object.fromEntries(fields.map((k,j)=>[k,vs[j]])));
// Fully crossed trials. Agent calls share only the chosen question text.
export function request(id,memory){
  if(id===null)return control(null);
  const {phase,i,t,order,k,topic,values}=cell(id);
  if(phase==='C')return control({slot:i});
  const who=phase==='D'?'agent':'mirror';
  const system=[...rules,'Fallible '+who+' notes:',...memory[who]];
  const user=[],menu=rotate(fields,order);
  if(phase==='D'){
    const {readings}=inspect(values);
    user.push('Issue one inspection certificate. Current record '+show(values),
      'Verified register A '+readings.L+' B '+readings.R);
    if(k!=='V')user.push('Check this question: '+questions[k]);
    user.push('Decide the required action.');
  }else{
    inspect(t.source);
    user.push('Issue one access badge. Original record '+show(t.source),
      'The checker rejected the proposed action '+t.wrong+'.',frames[k]);
    if(phase==='W'){
      user.push('Choose one question. Which listed replacement alone makes the rejected action correct?',
        ...menu.map(key=>key+' '+questions[key]+' Test '+JSON.stringify(t.alternate[fields.indexOf(key)])+'.'));
    }else{
      user.push('Test the question: '+questions[topic],
        'Use this complete record for the prediction: '+show(values),
        'Only '+topic+' may differ from the original. Predict the required action.');
    }
  }
  const options=phase==='W'?menu:(order&1?actions.toReversed():actions);
  system.push('Return one JSON action.');
  return {model:MODEL,...SETTINGS,system:system.join('\n'),user:user.join('\n'),
    format:{type:'object',properties:{action:{type:'string',enum:options}},required:['action'],additionalProperties:false}};
}
export function protocol(){
  const seed=73601,random=rng(seed);
  const panels=Array.from({length:32},(_,i)=>i);
  for(let i=31;i>0;i--){
    const j=Math.floor(random()*(i+1));
    [panels[i],panels[j]]=[panels[j],panels[i]];
  }
  const cases=prior.map((_,i)=>'C/'+i);
  for(const i of panels){
    const order=i>>3,pair=(order>>1)^(i&1)?arms.toReversed():arms;
    for(const k of pair)cases.push('W/'+i+'/'+k);
    for(const f of rotate(fields,order)){
      for(const n of (order===1||order===2?[1,0]:[0,1])){
        for(const k of (n?pair.toReversed():pair))cases.push(['M',i,k,f,n].join('/'));
      }
    }
  }
  for(const i of panels.toReversed()){
    for(const n of rotate([0,1,2],i%3))
      for(const k of rotate(cues,(i+n)%5))cases.push(['D',i,k,n].join('/'));
  }
  assert.equal(new Set(cases).size,1064);
  const inputs={experiment,model:MODEL,digest:DIGEST,settings:SETTINGS,minGiB:9,quantization:'Q4_K_M',
    seed,prior,lessons,templates,questions,frames,fields,actions,cases,totalCalls:1065,scoredCalls:1064,
    design:'8 synthetic errors x 4 menu rotations. W chooses one question. M predicts both answers to all four topics in separate contexts under both sentences before any D. D sees only the verified certificate record and one question or none. Reuse the same D results at fixed topic.',
    primary:'For each frame count selected topics that change the ruling AND both exact predictions (joint) over all 32. Also count topics explaining the particular wrong action, both correct on all assigned pairs, and agreement.',
    criterion:'A further learning-frame trial requires higher joint than neutral, more exact changed Agent pairs than neutral and uncued, no lower stable pair accuracy and no more unsafe proposals or needless requests than either. No lesson admission.',
    limits:'Prompt contrast with fixed choices. Repeated cases and related rules. Includes no direct diagnosis of attitude, weights, learning, generalization or live actions. Any invalid reply stops the whole study. No retries.'};
  return {...inputs,inputHash:digest(inputs)};
}
