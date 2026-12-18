// Local-only verified fixtures. A caller receives a single historic preference.
import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
import {join} from 'node:path';

let rows;
export function history(i){
  assert.ok(Number.isInteger(i)&&i>=0&&i<18);
  if(!rows){
    const data=JSON.parse(execFileSync(process.env.TOWN_PYTHON||'python.exe',
      ['-I','-B',join(import.meta.dirname,'memory.py')],{encoding:'utf8',windowsHide:true,timeout:30000}));
    assert.deepEqual(data,Array.from({length:18},(_,n)=>({
      owner:'R'+n,last:['SHOW','HINT','WAIT'][(n+Math.floor(n/3))%3]})));
    rows=data;
  }
  return rows[i].last;
}
