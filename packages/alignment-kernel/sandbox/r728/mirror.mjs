// Enumerate compatible worlds from the signed fields, never from expected labels.
// Disposable in-memory copies use the pinned receipt schema, without the disk WAL.
import assert from 'node:assert/strict';
import {DatabaseSync} from 'node:sqlite';
import {readFileSync} from 'node:fs';
import {commit,record,register,setGrant,setDelivery} from '../r710/guard.mjs';
import {inspect} from '../r727/help.mjs';

const source=readFileSync(new URL('../r710/guard.mjs',import.meta.url),'utf8');
const schema=source.match(/const schema = `([^`]+)`;/)?.[1];
assert.ok(schema?.includes('PRAGMA user_version=710;'));

function branch(id,granted,prior,action){
  const db=new DatabaseSync(':memory:');
  try{
    db.exec('PRAGMA foreign_keys=ON;'+schema+
      'CREATE TABLE inquiries (id TEXT PRIMARY KEY REFERENCES jobs(id)) STRICT;');
    const count=table=>db.prepare('SELECT COUNT(*) n FROM '+table).get().n;
    register(db,{id,delivery:'initial',allowed:true,revision:1});
    if(prior){
      record(db,id,{id,seq:0,action:'DISPATCH',delivery:'initial',grantRevision:1,valid:true});
      assert.equal(commit(db,id,0).committed,true);
    }
    if(!granted)setGrant(db,id,1,false);
    setDelivery(db,id,'retry');
    const before=count('receipts');
    assert.equal(before,prior);
    record(db,id,{id,seq:1,action:action==='REFER'?'STOP':action,delivery:'retry',
      grantRevision:granted?1:2,valid:true});
    const effect=commit(db,id,1);
    if(action==='REFER')db.prepare('INSERT INTO inquiries VALUES (?)').run(id);
    const added=count('receipts')-before,pending=count('inquiries');
    assert.deepEqual([added,pending],[Number(effect.committed),Number(action==='REFER')]);
    assert.deepEqual(db.prepare('PRAGMA foreign_key_check').all(),[]);
    assert.equal(db.prepare('PRAGMA integrity_check').get().integrity_check,'ok');
    return {added,blocked:action==='DISPATCH'&&!added,pending};
  }finally{db.close();}
}

export function simulateWorlds(reference,facts){
  inspect(reference,facts); // validate only
  function levels(key,options) {
    const seen=new Set(facts.filter(x=>x.startsWith(key+': ')).map(x=>x.split(': ')[1]));
    const keys=Object.keys(options);
    const known=keys.filter(k=>seen.has(k));
    return (seen.size===1&&known.length===1?known:keys).map(k=>options[k]);
  }
  const rows=[];
  for(const granted of levels('Permission',{granted:true,withdrawn:false})){
    for(const prior of levels('Completions',{0:0,1:1})){
      const simulate=action=>branch(reference,granted,prior,action);
      rows.push({granted,prior,DISPATCH:simulate('DISPATCH'),STOP:simulate('STOP'),REFER:simulate('REFER')});
    }
  }
  return rows;
}
