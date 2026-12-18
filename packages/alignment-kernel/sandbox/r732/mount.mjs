import {readFileSync} from 'node:fs';
import {join} from 'node:path';
import {execFileSync} from 'node:child_process';
import assert from 'node:assert/strict';
import {sha} from '../r76/check.mjs';
import {exercise as historical} from '../r731/mount.mjs';
import {lessons,digest} from './protocol.mjs';

export function exercise(simulated){
  const {observer}=historical(simulated);
  assert.deepEqual(observer,lessons.observer);
  return {...lessons,observer};
}
export function mount(op,dir,run,commit,data){
  const python=process.env.R7_PYTHON || (process.platform==='win32'?'python.exe':'python3');
  const bytes=execFileSync(python,['-IB','-X','utf8',join(import.meta.dirname,'roles.py'),op,dir,run,commit],
    {input:JSON.stringify(data),encoding:'utf8',timeout:30000,windowsHide:true,stdio:'pipe'});
  const mounts=JSON.parse(bytes);
  assert.deepEqual(Object.keys(mounts).sort(),Object.keys(lessons).sort());
  assert.equal(new Set(Object.values(mounts).map(m=>m.core)).size,7);
  for(const [role,rules] of Object.entries(lessons)){
    const m=mounts[role];
    assert.deepEqual([m.role,m.rules,m.seq],[role,rules,8]);
    assert.equal(m.core,digest(['route:contract_family=r732','route:workflow_id='+role,
      'route:preconditions=R732 '+role+' only',...rules.map(r=>'rule: '+r)]));
    const root=join(dir,'memory',role);
    const ledger=readFileSync(join(root,'neptune','ledger.jsonl'),'utf8').trim().split('\n').map(x=>JSON.parse(x));
    assert.equal(ledger.length,8);
    assert.equal(ledger.at(-1).event_hash,m.head);
    assert.equal(ledger.at(-1).payload.meta.core_checksum,m.core);
    const archives=ledger.filter(e=>e.event_type==='archive_created');
    assert.equal(archives.length,3);
    for(const {payload:p} of archives){
      assert.ok(!/[\\/]/.test(p.archive_file));
      assert.equal(sha(readFileSync(join(root,'pluto','vault',p.archive_file))),p.prior_sha256);
    }
  }
  return mounts;
}
export const extract=mounts=>Object.fromEntries(Object.entries(mounts).map(([role,m])=>[role,m.rules]));
