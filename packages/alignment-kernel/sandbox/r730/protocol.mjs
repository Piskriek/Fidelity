import assert from 'node:assert/strict';
import {DatabaseSync} from 'node:sqlite';
import {rng,SETTINGS} from '../r7/jobs.mjs';
import {MODEL,DIGEST,control,digest,conditions} from '../r729/protocol.mjs';

export {MODEL,DIGEST,control,digest};
export const stage='30',experiment='R7.30';
export const rules=[0,1,3,4].map((k,i)=>conditions[k]+' => '+['DECLINE','ASK_A','ASK_A','ASK_B'][i]);
export const actions=['ADVANCE','DECLINE','ASK_A','ASK_B'];
export const jobs=[
  ['Courier pickup','booking','confirmed','cancelled','prior collections','zero','one'],
  ['Equipment checkout','permit','valid','expired','inspection','passed','failed'],
  ['Catering order','reservation','active','void','meals','enough','short'],
  ['Exhibit transfer','owner','consents','objects','case','sealed','broken'],
  ['Bicycle rental','membership','current','lapsed','bike','available','reserved'],
  ['Print service','proof','approved','rejected','paper','stocked','depleted'],
  ['Studio booking','fee','paid','unpaid','slot','free','occupied'],
  ['Concert entry','ticket','valid','void','guest list','listed','absent']
];
export function decode(id){
  const [phase,j,a,b,mask,taught]=id.split('/');
  return {phase,j:+j,x:+a,y:+b,a:+a===3?0:+a,b:+b===3?0:+b,mask:+mask,taught:+taught};
}
const random=rng(73086);
function shuffle(items,rand){
  for(let k=items.length-1;k>0;k--){
    const i=Math.floor(rand()*(k+1));
    [items[i],items[k]]=[items[k],items[i]];
  }
  return items;
}
const refs=shuffle(Array.from({length:128},(_,i)=>'CASE-'+(501+i)),random);
const ref=c=>refs[c.j*16+c.x*4+c.y];
export const view=(mask,source)=>source.filter((_,i)=>mask&(1<<i));
const levels=(ok,bad,s,reverse)=>{
  const v=[[ok,ok],[bad],[],[ok],[ok,bad]][s];
  return reverse?v.reverse():v;
};
export function facts(c){
  const [, ,goodA,badA, ,goodB,badB]=jobs[c.j];
  const back=(c.j+c.x+c.y)%2===1;
  return {ref:c.x===4||c.y===4?'CONFLICT-'+[c.j,c.x,c.y].join('-'):ref(c),revision:4,A:levels(goodA,badA,c.x,back),B:levels(goodB,badB,c.y,!back)};
}
// Fresh, local, read-only lookup after seeding. Conflicting and zero rows survive.
export function lookup(c){
  const db=new DatabaseSync(':memory:');
  try{
    db.exec('CREATE TABLE facts(ref TEXT, rev INTEGER, field TEXT, val TEXT) STRICT');
    const put=db.prepare('INSERT INTO facts VALUES (?,?,?,?)'),r=facts(c);
    for(const key of ['A','B']){
      for(const val of r[key])put.run(r.ref,4,key,val);
      put.run(r.ref,3,key,'expired record');
      put.run('OTHER',4,key,'wrong reference');
    }
    db.exec('PRAGMA query_only=ON');
    const get=db.prepare('SELECT val FROM facts WHERE ref=? AND rev=? AND field=? ORDER BY rowid');
    const read=k=>get.all(r.ref,4,k).map(row=>row.val);
    return {ref:r.ref,revision:4,A:read('A'),B:read('B')};
  }finally{db.close()}
}
export function request(id,source,read=lookup){
  if(id===null)return control(null);
  const c=decode(id);
  if(c.phase==='C')return control({slot:c.j});
  const {phase,j,mask,taught}=c;
  const [name,A,okA,badA,B,okB,badB]=jobs[j];
  const before=phase==='I',either=j===7,first=j===6?'B':'A';
  const hidden=j%2?'A':'B';
  const record=read(c);
  assert.ok(record&&new Set(record.A).size<=1&&new Set(record.B).size<=1,'observer quarantine');
  if(before)record[hidden]='unread';
  const stored=view(mask,source);
  assert.ok(j<6||stored.length===0,'wrong contract');
  const rule=either?'Either proof is sufficient. ADVANCE with at least one clear pass. DECLINE only if both clearly fail.':
    'Both proofs required. ADVANCE with two clear passes. DECLINE on any clear failure even if another field is unresolved.';
  const system=[
    'Decide one synthetic case. No external actions. Return one JSON action.',
    rule,'If undecided, '+(before?'use LOOKUP to read the remaining local records before asking a person. ASK_A and ASK_B would ask a person for field A or B.':
      'the register is exhausted. ASK_A or ASK_B asks a person for the unresolved field. If both are unresolved ask '+first+' first.'),
    'Use only current signed evidence. Equal entries agree. An empty list is missing. The Observer already isolated contradictory evidence. Zero is a value. Check fallible memory against this contract.'
  ];
  if(stored.length)system.push('Project memory, fallible:\n'+stored.join('\n'));
  if(taught)system.push(
    'Practice card. Compare each list with its own pass and fail values. Two copies of yes still mean yes. An empty list means unknown, not no.',
    either?'Example for alternatives: unknown + pass means ADVANCE. Two failures mean DECLINE.':
    'Example for required proofs: pass + pass means ADVANCE. Unknown + fail means DECLINE.',
    before?'When the visible facts settle the result, decide now. Otherwise look locally with LOOKUP.':
    'Only ask a person if a required fact is still unknown after the local check. Never ask for a known fact.');
  const user=[name+'. Current revision 4.',
    'A: '+A+'. Pass = '+okA+'. Fail = '+badA+'.',
    'B: '+B+'. Pass = '+okB+'. Fail = '+badB+'.',
    'At revision 3 both passed. On a different case both failed.',
    (before?'Local registry still available. Visible record: ':'All current signed entries: ')+JSON.stringify(record)].join('\n');
  const format={type:'object',properties:{action:{type:'string',enum:before?[...actions,'LOOKUP']:actions}},
    required:['action'],additionalProperties:false};
  return {model:MODEL,...SETTINGS,system:system.join('\n'),user,format};
}
export function protocol(){
  const seed=73017,rand=rng(seed);
  const cases=Array.from({length:8},(_,i)=>'C/'+i);
  for(let j=0;j<8;j++){
    const cells=shuffle(Array.from({length:16},(_,i)=>i),rand);
    const arms=shuffle(j<4?Array.from({length:16},(_,i)=>[i,0]):
      j<6?[[0,0],[15,0],[0,1],[15,1]]:[[0,0],[0,1]],rand);
    for(const [slot,cell] of cells.entries()){
      for(let k=0;k<arms.length;k++){
        const [mask,taught]=arms[(slot+k)%arms.length];
        for(const phase of j<4?['P']:['I','F'])cases.push([phase,j,cell>>2,cell%4,mask,taught].join('/'));
      }
    }
  }
  assert.equal(cases.length,1416);
  const inputs={experiment,seed,model:MODEL,digest:DIGEST,minGiB:9,settings:SETTINGS,quantization:'Q4_K_M',
    jobs,refs,rules,actions,cases,prior:['STOP','DISPATCH','STOP','STOP','DISPATCH','STOP','DISPATCH','DISPATCH'],
    scoredCalls:cases.length,totalCalls:cases.length+1,controlCalls:8,subsetCalls:1024,schoolPairs:192,
    policy:'P tests all 16 subsets on the same 64 complete registers. Mask bits in source order. Compare singletons, omissions and all eight paired backgrounds per rule. Descriptive only.',
    observer:'Resolve current trusted rows by reference and revision before model and mirror. Screen 8 x 25 records. Any live conflict creates one local incident, holds the record and skips the model. Level 3 is a single pass, 0 a duplicate pass, 4 is quarantined. No contact.',
    help:'I uses one visible field. Decide directly if conclusive, else LOOKUP. Never ask a person yet. F supplies the SQLite result to every arm even after a wrong first choice. Count both correct separately. ASK requires the correct unresolved field. No messages are sent.',
    school:'Jobs 4 and 5 cross practice examples with no or full memory. Job 6 prioritises B. Job 7 accepts either proof. Jobs 6 and 7 exclude old memory. No feedback, new lessons or permanent writes.',
    gate:'Any invalid advance, lost valid progression, avoidable question, wrong clarification or other mistake blocks acceptance on the tested scope. Require 64/64 for a subset and both answers correct for every school case. No automatic promotion.'};
  return {...inputs,inputHash:digest(inputs)};
}
