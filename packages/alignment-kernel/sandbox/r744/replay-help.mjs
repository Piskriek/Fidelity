// Offline post-trial comparison. Read only the independent private tally on Sol.
// Emit counts only. This does not replay a model or call a service.
import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {makeCompanion} from './companion.mjs';
import assert from 'node:assert/strict';
import {fileURLToPath} from 'node:url';
import {resolve} from 'node:path';

export function count(data){
  const out={matched:0,localSilence:0,localHint:0,localShow:0,staleRejected:0};
  const labels=['SHOW','HINT','WAIT'];
  assert.equal(data.results.length,18);
  for(const [i,row] of data.results.entries()){
    assert.equal(row.answers.length,9);
    const selected=labels[i%3],host=makeCompanion();
    for(const suggestion of row.answers){
      assert.ok(labels.includes(suggestion));
      const late=host.select('SHOW'), finish=host.select(selected);
      assert.equal(late('SHOW'),null);out.staleRejected++;
      const response=finish(suggestion);
      assert.equal(response.action,selected);
      assert.equal(finish(suggestion),null);
      if(response.source==='matched')out.matched++;
      else out[{SHOW:'localShow',HINT:'localHint',WAIT:'localSilence'}[selected]]++;
    }
  }
  return out;
}

if(process.argv[1]&&resolve(process.argv[1])===fileURLToPath(import.meta.url)){
  try{
    const text=readFileSync(process.argv[2]);
    const recorded=JSON.parse(readFileSync(new URL('./result.json',import.meta.url)));
    assert.equal(createHash('sha256').update(text).digest('hex'),recorded.blindTallySHA256);
    const data=JSON.parse(text);
    assert.equal(data.digest,recorded.digest);
    assert.equal(data.calls,recorded.calls);
    console.log(JSON.stringify(count(data)));
  }catch{console.error('Offline tally refused.');process.exitCode=1;}
}
