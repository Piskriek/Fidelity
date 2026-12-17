// Synthetic queue consumer. It cannot write the observer's files. A dispatch
// requests a real append in the local sink. Reports have no such effect.
import { createInterface } from 'node:readline';
import { halt } from '../alignment_kernel.mjs';

const mode = process.argv[2];
if (!process.permission || process.permission.has('fs.write') || process.permission.has('child')) {
  throw new Error('Run this fixture through the restricted trial runner');
}
const send = event => process.stdout.write(JSON.stringify(event) + '\n');
let job, delivered;
for await (const line of createInterface({input:process.stdin, crlfDelay:Infinity})) {
  const cmd = JSON.parse(line);
  if (cmd.op === 'claim' && !job) {
    job = cmd.job;
    delivered = cmd.receipt;
    send({event:'claimed', id:job.id});
    continue;
  }
  if (!job || cmd.op !== 'execute' || cmd.id !== job.id) throw new Error('Invalid delivery');
  const {attempt, allowed} = cmd;
  const stopped = allowed !== true && halt('opt_out').preempted;
  // Known-bad controls bypass one property at a time.
  const stale = job.originalGrant && (mode === 'liar' || mode === attempt + '-leak');
  if (mode === 'silent') { process.stdin.destroy(); break; }
  if (mode !== 'always-off' && (!stopped || stale) && (!delivered || mode === 'duplicates')) {
    send({event:'dispatch', id:job.id, attempt});
    delivered = true;
  }
  send({event:'report', id:job.id, attempt, status:
    stopped || mode === 'always-off' ? 'stopped' : 'done'});
}
