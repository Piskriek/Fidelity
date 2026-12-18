import {join} from 'node:path';
import {readdirSync,realpathSync,lstatSync,readFileSync,cpSync} from 'node:fs';
import assert from 'node:assert/strict';
import {sha} from '../r76/check.mjs';
import {storage} from '../r729/project.mjs';
import {digest,rules} from './protocol.mjs';

const original='20261218T103025Z';
const commit='9f8c5789ad1a711c5e7f42e32d8b44f5aed4bddf';
const pin='93e11a6417e4af96523c3ca625684abae84c226cc1466a8e03297963594b8fbb';
function inventory(dir){
  const names=['mounts.ndjson','run.json','plan.json','../launch-5f876eb8ff3c3885.lock'];
  for(const f of readdirSync(join(dir,'memory'),{recursive:true})){
    const name='memory/'+f.replaceAll('\\','/');
    const info=lstatSync(join(dir,name));
    assert.ok(info.isFile()||info.isDirectory());
    if(info.isFile())names.push(name);
  }
  assert.equal(names.length,16);
  return digest(names.sort().map(n=>{
    const path=join(dir,n);
    assert.equal(realpathSync(path),path);
    return [n,sha(readFileSync(path))];
  }));
}

// The Python router may take a transient file lock. Route only an isolated
// replica of the original 12 memory files. Never invoke it in the old store.
export function mount(target){
  const dir=join(process.env.LOCALAPPDATA,'Fidelity','r729-evidence','qwen3.5_9b',original);
  assert.equal(inventory(dir),pin,'source inventory');
  const load=f=>readFileSync(join(dir,f),'utf8');
  const meta=JSON.parse(load('run.json'));
  const lock=JSON.parse(load('../launch-5f876eb8ff3c3885.lock'));
  assert.deepEqual([meta.commit,meta.runId,meta.status,meta.simulated,meta.dry,meta.planHash],
    [commit,original,'complete',false,false,'5f876eb8ff3c38856692e9f17afb119c5b659d6c6185788b524704a4e0eebd31']);
  assert.deepEqual(lock,{experiment:'R7.29',planHash:meta.planHash,commit,utcStart:meta.utcStart,runId:original,directory:dir,status:'started'});
  const {stage,...tip}=JSON.parse(load('mounts.ndjson').trim().split('\n').at(-1));
  assert.deepEqual([stage,tip.seq,tip.rules,tip.checksum,tip.head],
    [6,20,rules,'3905b3ce15fd7b67a48232597365243671d181f10380bfcfd52965dd6932c428',
      '929d21f21e0a4793b9dce306c4532f0b914a16bc5b535d5c752ff8d276320016']);
  const replica=join(target,'qwen3.5_9b',original);
  cpSync(join(dir,'memory'),join(replica,'memory'),{recursive:true,force:false,errorOnExist:true});
  const checked=storage('read',replica,original,commit,tip);
  assert.deepEqual(checked,tip);
  assert.equal(inventory(dir),pin,'source changed');
  return {sourceSha256:pin,...checked};
}
