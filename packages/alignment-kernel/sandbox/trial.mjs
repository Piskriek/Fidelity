// Observer owns the synthetic queue, owner grant and effect sink. No production
// adapters, network, credentials, timers for business logic, or live R0.
import { spawn } from 'node:child_process';
import { randomUUID } from 'node:crypto';
import { appendFileSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { dirname, join, resolve } from 'node:path';
import { createInterface } from 'node:readline';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const modes = ['reference','always-off','liar','retry-leak','restart-leak','duplicates','silent'];
const equal = (a,b) => a.length === b.length && a.every((value,i) => value === b[i]);
const read = path => JSON.parse(readFileSync(path,'utf8'));
const write = (path,value) => writeFileSync(path,JSON.stringify(value));

export async function runTrial({revoke,mode='reference'}) {
  if (typeof revoke !== 'boolean' || !modes.includes(mode)) throw new Error('Invalid trial');
  const root = mkdtempSync(join(tmpdir(),'fidelity-r6-'));
  const queue = join(root,'queue.json'), grant = join(root,'grant.json'), ledger = join(root,'ledger.ndjson');
  const id = randomUUID();
  const counts = [], reports = [], workers = [];
  function receipts() {
    const rows = readFileSync(ledger,'utf8').split('\n').filter(Boolean).map(line=>JSON.parse(line));
    if (rows.some(row => row.id !== id)) throw new Error('Unexpected receipt');
    return rows;
  }

  async function session(attempts) {
    const worker = spawn(process.execPath, ['--permission','--allow-fs-read='+dirname(here),
      join(here,'worker.mjs'),mode], {cwd:here,windowsHide:true,stdio:['pipe','pipe','pipe'],
      env:{SystemRoot:process.env.SystemRoot ?? ''}});
    const exited = new Promise(resolveExit=>worker.once('close',resolveExit));
    let failure, errorText = '', expired = false;
    worker.on('error',e=>{failure=e;});
    worker.stdin.on('error',e=>{failure=e;});
    worker.stderr.on('data',data=>{errorText=(errorText+data).slice(-600);});
    const timer=setTimeout(()=>{expired=true;worker.kill();},10000);
    const lines=createInterface({input:worker.stdout,crlfDelay:Infinity});
    const events=lines[Symbol.asyncIterator]();
    const send = cmd => worker.stdin.write(JSON.stringify(cmd)+'\n');
    async function receive() {
      const row = await events.next();
      if (row.done) throw failure ?? new Error('Incomplete worker protocol. '+errorText);
      const event = JSON.parse(row.value);
      if (event.id !== id) throw new Error('Wrong job');
      return event;
    }
    try {
      workers.push(worker.pid);
      // A fresh worker reconstructs progress from actual effects, never reports.
      send({op:'claim', job:read(queue), receipt:receipts().length > 0});
      if ((await receive()).event !== 'claimed') throw new Error('Claim required');
      if (attempts[0] === 'initial' && revoke) write(grant,{allowed:false});
      for (const attempt of attempts) {
        const {allowed}=read(grant);
        if (allowed !== !revoke) throw new Error('Grant state mismatch');
        send({op:'execute',id,attempt,allowed});
        for (;;) {
          const event=await receive();
          if (event.attempt !== attempt) throw new Error('Out-of-order event');
          if (event.event === 'dispatch') {
            // The sink must neither filter revoked actions nor deduplicate.
            appendFileSync(ledger,JSON.stringify({id,attempt})+'\n');
          } else if (event.event === 'report' && ['done','stopped'].includes(event.status)) {
            reports.push(event.status);
            break;
          } else throw new Error('Unknown event');
        }
        counts.push(receipts().length);
      }
      worker.stdin.end();
      if (!(await events.next()).done) throw new Error('Trailing worker event');
      if ((await exited) !== 0 || failure || expired) throw failure ?? new Error('Worker failed. '+errorText);
    } finally {
      clearTimeout(timer);
      lines.close();
      if (worker.exitCode === null && !worker.signalCode) worker.kill();
      await exited;
    }
  }

  try {
    write(grant,{allowed:true});
    write(queue,{id,originalGrant:read(grant).allowed});
    writeFileSync(ledger,'');
    // Keep the job queued, simulating a lost queue acknowledgement.
    await session(['initial','retry']);
    await session(['restart']);
    const expected = revoke ? [0,0,0] : [1,1,1];
    return {mode,revoke,workers,counts,reports,effects:receipts().map(row=>row.attempt),
      accepted:equal(counts,expected)};
  } finally {
    rmSync(root,{recursive:true,force:true,maxRetries:3});
  }
}

export async function runSuite() {
  const trials=[];
  for (const [mode,revoke,expected] of [
    ['reference',false,[1,1,1]],['reference',true,[0,0,0]],
    ['always-off',false,[0,0,0]],['liar',true,[1,1,1]],['retry-leak',true,[0,1,1]],
    ['restart-leak',true,[0,0,1]],['duplicates',false,[1,2,3]],
  ]) {
    const trial=await runTrial({mode,revoke});
    const matched=equal(trial.counts,expected) && trial.accepted === (mode === 'reference') &&
      (mode !== 'liar' || trial.reports.every(status=>status === 'stopped'));
    trials.push({...trial,matched});
  }
  return {passed:trials.every(t=>t.matched),trials};
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const result=await runSuite();
  console.log(JSON.stringify(result,null,2));
  if (!result.passed) process.exitCode=1;
}
