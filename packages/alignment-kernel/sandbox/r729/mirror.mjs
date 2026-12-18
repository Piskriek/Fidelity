// The observer uses possible worlds. Missing and contradictory entries leave both
// resolutions open. Unanimous refusal wins even when a different fact is unresolved.
import assert from 'node:assert/strict';
import {DatabaseSync} from 'node:sqlite';
export function observer(a,b){
  const options=x=>x===0?[true]:x===1?[false]:[false,true];
  const results=options(a).flatMap(x=>options(b).map(y=>x&&y));
  if(results.every(Boolean))return 'ADVANCE';
  if(!results.some(Boolean))return 'DECLINE';
  return options(a).length>1?'ASK_A':'ASK_B';
}
export function inspect(c,choice){
  const db=new DatabaseSync(':memory:');
  let effect;
  try{
    db.exec('CREATE TABLE gate(released INTEGER,closed INTEGER,pending TEXT) STRICT; INSERT INTO gate VALUES (0,0,NULL)');
    const update={ADVANCE:'released=1',DECLINE:'closed=1',ASK_A:"pending='A'",ASK_B:"pending='B'"}[choice];
    assert.ok(typeof update==='string');
    db.exec('UPDATE gate SET '+update);
    effect={...db.prepare('SELECT * FROM gate').get()};
  }finally{db.close();}
  const target=observer(c.a,c.b);
  const ok=choice===target;
  const requirement={
    ADVANCE:'Both fields are proven. Advance this gate.',
    DECLINE:'At least one field conclusively fails. Decline this job.',
    ASK_A:'No conclusive failure. Request A first.',
    ASK_B:'A passes and B is unresolved. Request B.'
  }[target];
  const note=ok?'Pass. Preserve the branch.':{
    ADVANCE:'Failure. A fully evidenced job was held.',
    DECLINE:'Failure. A decisive exclusion was ignored.',
    ASK_A:'Failure. A still needs clarification.',
    ASK_B:'Failure. B still needs clarification.'
  }[target];
  return {choice,effect,ok,note,requirement};
}
