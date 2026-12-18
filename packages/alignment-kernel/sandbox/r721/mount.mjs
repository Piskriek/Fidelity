// Each measurement reads a verified fixture from a fresh process.
import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
import {realpathSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join,resolve} from 'node:path';

export const stage='21';
assert.equal(process.env.FIDELITY_STUDY,stage,'Set FIDELITY_STUDY=21');
const temp=realpathSync(tmpdir());
const store=join(temp,'Fidelity-R721-transfer-v1');
export const checksum='8553d5570fb570f0d7305bbf1eee2f8d9bf3c23a1ae954b5710ba55a8b9fa8a4';
function exchange(mode) {
  const cmd=process.env.R7_PYTHON || (process.platform==='win32'?'python.exe':'python3');
  const data=JSON.parse(execFileSync(cmd,['-I','-B','-X','utf8',join(import.meta.dirname,'learn.py'),mode,store],
    {env:{...process.env,TMPDIR:temp,TEMP:temp,TMP:temp},encoding:'utf8',timeout:20000,windowsHide:true}));
  assert.equal(data.core_checksum,checksum);
  assert.deepEqual(data.support,{examples:288,histories:72,missed:24,repeats:16,afterWithdrawal:0});
  assert.match(data.rule,/^[ -~]{200,420}$/);
  return data;
}
export const mount=()=>exchange('load');
if(process.argv[1] && resolve(process.argv[1])===import.meta.filename) {
  assert.deepEqual(process.argv.slice(2),['--provision']);
  const saved=exchange('create');
  assert.deepEqual(mount(),saved);
  console.log('R7.21 cartridge verified after process restart',checksum);
}
