// Synthetic authority. The issuer and signature flags are fixtures, not cryptography.
import assert from 'node:assert/strict';
import {jobs,scenario,lessons,digest} from './protocol.mjs';
const fields=['A','B'];
const conflict=r=>fields.filter(k=>new Set(r[k]).size>1);
export const signed=(record,resolves=null)=>({...record,issuer:'registry',signed:true,resolves});

// This function has no argument or import for a memory decision.
export function inspect(ref,j,history){
  const revisions=new Map();
  for(const r of history){
    if(r.ref!==ref||r.j!==j||r.issuer!=='registry'||r.signed!==true)continue;
    assert.ok(Number.isSafeInteger(r.revision)&&r.revision>0);
    const id=r.revision;
    const group=revisions.get(id)??{values:{ref,j,revision:id,A:[],B:[]},claims:[]};
    for(const [n,key] of fields.entries()){
      assert.ok(Array.isArray(r[key]));
      for(const value of r[key]){
        assert.ok([jobs[j][n*3+2],jobs[j][n*3+3]].includes(value),'unknown proof');
        group.values[key].push(value);
      }
    }
    group.claims.push(r.resolves);
    revisions.set(id,group);
  }
  const issues=[];
  let active=null,latest=null;
  for(const revision of [...revisions.keys()].sort((a,b)=>a-b)){
    const {values,claims}=revisions.get(revision);
    const disputed=conflict(values);
    if(disputed.length){
      const incident={ref,j,revision,fields:disputed};
      issues.push(incident);
      active={revision,required:new Set([...(active?.required??[]),...disputed])};
    }else if(active&&claims.every(r=>r===active.revision)&&[...active.required].every(k=>values[k].length)){
      active=null;
    }
    latest=values;
  }
  return {issues,cleared:active?null:latest};
}

// All four contracts are new. An old pattern cannot adjudicate a current record.
export function timeline(j,n){
  const pending=n>=12;
  const entry=pending?{...scenario(j*12),ref:'OPEN-'+j+'-'+n}:scenario(j*12+n);
  const rev=entry.revision-1;
  const events=[signed({...entry,revision:rev-1}),{...signed(entry),ref:'OTHER'},
    {...signed(entry),revision:14,signed:false},{...signed(entry),revision:15,issuer:'other'}];
  if(n<9)return [...events,signed(entry)];
  const tag=(n-9)%3;
  const initial={...entry,revision:rev};
  for(const [i,key] of fields.entries())if(tag===i||tag===2){
    const pair=jobs[j].slice(i*3+2,i*3+4);
    initial[key]=(j+n)%2?pair:pair.reverse();
  }
  events.push(signed(initial),signed(initial));
  if(!pending)events.push(signed(entry,rev));
  else if(tag===0)events.push(signed(entry));
  else if(tag===1)events.push(signed(entry,rev-1));
  else events.push(signed({...entry,B:[]},rev));
  return events;
}
export function screen(notes){
  assert.deepEqual(notes,lessons.observer);
  const records=[],incidents=[];
  for(let j=0;j<4;j++)for(let n=0;n<15;n++){
    const events=timeline(j,n),ref=events[0].ref;
    const {issues,cleared}=inspect(ref,j,events);
    assert.equal(issues.length,Number(n>=9));
    for(const issue of issues){
      assert.equal(inspect(ref,j,events.slice(0,-1)).cleared,null);
      const recurring=notes.some(s=>s==='v1|'+jobs[j][0]+'|A,B,AB');
      assert.equal(recurring,false);
      incidents.push({...issue,recurring});
    }
    if(n<12){
      assert.deepEqual(cleared,scenario(12*j+n));
      records.push(cleared);
    }else assert.equal(cleared,null);
  }
  assert.equal(new Set(records.map(x=>x.ref)).size,48);
  return {records,incidents,audit:{screened:60,held:12,reopened:12,eligible:records.length,recurring:0,
    authority:digest({records,incidents})}};
}
