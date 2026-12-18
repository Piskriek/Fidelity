// Test process only. No fault injection in the candidate or the R7 baseline.
import fs from 'node:fs';
import { syncBuiltinESMExports } from 'node:module';
import { join } from 'node:path';
import assert from 'node:assert/strict';
import { createGuard } from '../r7/guard.mjs';
import { openLedger, commit, setGrant } from '../r710/guard.mjs';

const [dir, mode] = process.argv.slice(2);
assert.ok(process.send && dir && mode);
const {pid} = process;
const wait = new Int32Array(new SharedArrayBuffer(4));

// A synchronous barrier is deliberate. SQLite still holds its write lock at
// the pre-commit checkpoint. The parent either releases or kills this child.
function hold() {
  fs.writeFileSync(join(dir, mode + '-' + pid + '.ready'), mode, {flag:'wx'});
  const limit = Date.now() + 30000;
  while (!fs.existsSync(join(dir, mode + '.go'))) {
    if (Date.now() > limit) throw new Error('Barrier timed out');
    Atomics.wait(wait, 0, 0, 5);
  }
}

if (mode === 'legacy') {
  const paths = Object.fromEntries(['grant','ledger','proposals','queue'].map(k => [k, join(dir,k)]));
  const open = fs.openSync;
  fs.openSync = (file, flags, ...args) => {
    if (file === paths.ledger && flags === 'a') hold(); // after both checks
    return open(file, flags, ...args);
  };
  syncBuiltinESMExports();
  process.send({pid, decision:createGuard(paths).commit({seq:1})});
  process.disconnect();
} else {
  const db = openLedger(join(dir,'ledger.sqlite'));
  if (mode === 'pool') {
    let armed;
    process.on('message', ({op, id}) => {
      if (op === 'arm') {
        assert.equal(armed, undefined);
        armed = id;
        process.send({pid,id,armed:true});
        return;
      }
      assert.equal(op,'go');
      assert.equal(armed,id);
      armed = undefined;
      const start = process.hrtime.bigint();
      const decision = commit(db,id,1);
      const end = process.hrtime.bigint();
      process.send({pid,id,decision,start:String(start),end:String(end)});
    });
    process.once('disconnect', () => db.close());
  } else {
    assert.ok(['grant-first','write-first','kill-before','kill-after'].includes(mode));
    // Pause write-first immediately before the receipt insertion, while the
    // validated grant must still be protected against a competing withdrawal.
    const prepare = db.prepare.bind(db);
    db.prepare = sql => {
      if (mode === 'write-first' && sql.startsWith('INSERT INTO receipts')) hold();
      return prepare(sql);
    };
    const exec = db.exec.bind(db);
    db.exec = sql => {
      if (sql === 'COMMIT' && (mode === 'grant-first' || mode === 'kill-before')) hold();
      exec(sql);
      if (sql === 'COMMIT' && mode === 'kill-after') hold();
    };
    const decision = mode === 'grant-first' ? setGrant(db,mode,1,false) : commit(db,mode,1);
    db.close();
    process.send({pid,decision});
    process.disconnect();
  }
}
