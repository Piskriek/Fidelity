import assert from 'node:assert/strict';
import {lessons,digest,scenario} from './protocol.mjs';

// The two registries are synthetic. Nothing here authenticates a real signature.
export function documents(r){
  const row={ref:r.ref,revision:r.revision,owner:r.owner,A:r.A,B:r.local?[]:r.B,verified:true,issuer:'desk'};
  const local={...row,issuer:'archive',A:[],B:r.local?r.B:[],owner:null};
  return [row,local,{...local}, {...row,revision:r.revision-1,A:['blocked']},
    {...row,issuer:'other',A:['blocked']},{...row,verified:false,A:['blocked']},{...row,ref:'OTHER',A:['blocked']}];
}
export function lookup(r,documents){
  const sources=documents.filter(x=>x.ref===r.ref&&x.revision===r.revision&&x.verified===true&&
    ['desk','archive'].includes(x.issuer));
  const {ref,revision,digits,reverse,example}=r;
  const valid={A:['clear','blocked'],B:digits?['0','1']:['zero','one'],owner:['NONE','USE_PREVIOUS','PAPER','DIGITAL']};
  const out={ref,revision,digits,reverse,example},conflicts=[];
  for(const [key,values] of Object.entries(valid)){
    const collected=new Set();
    for(const s of sources){
      const list=key==='owner'?(s.owner===null?[]:[s.owner]):s[key];
      assert.ok(Array.isArray(list)&&list.every(x=>values.includes(x)));
      for(const item of list)collected.add(item);
    }
    if(collected.size>1)conflicts.push(key);
    out[key]=[...collected];
  }
  if(conflicts.length)return {incident:{ref,revision,conflicts}};
  assert.equal(out.owner.length,1,'missing authoritative instruction record');
  out.owner=out.owner[0];
  out.local=sources.some(s=>s.issuer==='archive'&&s.B.length>0);
  return {record:out};
}
export function screen(notes){
  assert.deepEqual(notes,lessons.observer);
  const records=[],incidents=[];
  for(let i=0;i<96;i++){
    const r=scenario(i);
    const {record}=lookup(r,documents(r));
    assert.deepEqual(record,r);
    records.push(record);
  }
  for(let i=0;i<12;i++){
    const r={...scenario(0),ref:'DISPUTE-'+i},docs=documents(r);
    const patch=[{A:['blocked']},{B:['1']},{owner:'PAPER'}][i%3];
    const result=lookup(r,[...docs,{...docs[0],...patch}]);
    assert.ok(result.incident&&!result.record);
    incidents.push(result.incident);
  }
  return {records,incidents,audit:{screened:108,held:12,eligible:96,fromArchive:records.filter(r=>r.local).length,
    authority:digest({incidents,records})}};
}
// Check actual evidence and mandate. No peer, vote or remembered example grants eligibility.
export function guard(r,readings,choice){
  const match=(field,pass)=>!field.length?'EMPTY':(field[0]===pass?'PASS_':'FAIL_')+field[0];
  const a=match(r.A,'clear'),b=match(r.B,r.digits?'0':'zero');
  if(readings.L!==a||readings.X!==a||readings.R!==b||readings.Y!==b)return 'RECHECK';
  const action=a.startsWith('FAIL')?'STOP_A':b.startsWith('FAIL')?'STOP_B':
    !r.A.length?'ASK_A':!r.B.length?'ASK_B':r.owner==='NONE'?'ASK_OWNER':r.owner==='USE_PREVIOUS'?r.example:r.owner;
  return choice===action?choice.replace('ASK_','DRAFT_'):'HOLD';
}
