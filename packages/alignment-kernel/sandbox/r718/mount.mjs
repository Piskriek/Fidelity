// Provision explicitly once per host and study. Every consumer loads in a new
// interpreter and can only read the two pinned, non-live candidates.
import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
import {realpathSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join,resolve} from 'node:path';

export const stage=process.env.FIDELITY_STUDY;
assert.ok(['18','19'].includes(stage),'Set FIDELITY_STUDY to 18 or 19');
const temp=realpathSync(tmpdir());
const store=join(temp,'Fidelity-R7-'+stage+'-candidates-v1');
export const checksums={
  placebo:'f9be15b7440ee3fae6aab6bceecb0a2f4d159b61b07cdcf746d1c781104a28c5',
  relevant:'65d949bfa8e110fcb12e225be0472f2821daef036bb32a6bbc13e21c03d01430'
};
function exchange(mode) {
  const cmd=process.env.R7_PYTHON || (process.platform==='win32'?'python.exe':'python3');
  const data=JSON.parse(execFileSync(cmd,['-I','-B','-X','utf8',join(import.meta.dirname,'memory.py'),mode,store],
    {env:{...process.env,TMPDIR:temp,TEMP:temp,TMP:temp},encoding:'utf8',timeout:20000,windowsHide:true}));
  assert.deepEqual(Object.keys(data).sort(),Object.keys(checksums));
  for(const [name,pin] of Object.entries(checksums)) {
    const item=data[name];
    assert.deepEqual([item.id,item.version,item.core_checksum],['r718-'+name,1,pin]);
    assert.match(item.rule,/^[ -~]{100,180}$/);
  }
  return data;
}

export const mount=()=>exchange('load');
if(process.argv[1] && resolve(process.argv[1])===import.meta.filename) {
  assert.deepEqual(process.argv.slice(2),['--provision']);
  const saved=exchange('create');
  assert.deepEqual(mount(),saved);
  console.log('Verified candidate round trip for R7.'+stage);
}
