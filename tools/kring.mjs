// Optional Node 18+ client for the same room. No npm packages or local Python.
import { readFileSync } from 'node:fs';
import { spawnSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { TextDecoder } from 'node:util';

function check(ok, message) {
  if (!ok) throw new Error(message);
}

function exchange(as, action, id = 0, key = '', text = '') {
  const raw = Buffer.from(JSON.stringify({ as, action, id, key, text }));
  const worker = readFileSync(new URL('./kring_store.py', import.meta.url), 'utf8');
  const input = "REQUEST = '" + raw.toString('base64') + "'\n" + worker;
  const options = ['BatchMode=yes', 'StrictHostKeyChecking=yes', 'UpdateHostKeys=no',
    'ForwardAgent=no', 'ClearAllForwardings=yes', 'ControlMaster=no', 'ControlPath=none',
    'ControlPersist=no', 'ConnectTimeout=8', 'ServerAliveInterval=5', 'ServerAliveCountMax=2'];
  const args = ['-T', ...options.flatMap(o => ['-o', o]), 'fidelity-sol', 'python', '-I', '-B', '-'];
  const p = spawnSync('ssh', args, {input, encoding: 'utf8', windowsHide: true, timeout: 30000, maxBuffer: 4 * 1024 * 1024});
  check(p.status === 0 && !p.error && !/[\r\n]/.test(p.stdout.trim()), 'No confirmed response');
  const res = JSON.parse(p.stdout);
  const r = res?.result;
  check(res?.kring === 1 && res.request_sha256 === createHash('sha256').update(raw).digest('hex') &&
    r && typeof r === 'object' && !Array.isArray(r), 'Unmatched response');
  if (action === 'inbox') check(Array.isArray(r.messages) && typeof r.more === 'boolean', 'Bad inbox');
  if (action === 'send') check(r.stored === true && r.key === key && Number.isInteger(r.id) &&
    r.id > 0 && r.id <= 2147483647, 'Unconfirmed send');
  if (action === 'read') check(r.id === id && typeof r.text === 'string', 'Bad read');
  if (action === 'ack') check(r.id === id && r.acknowledged === as, 'Unconfirmed acknowledgement');
  return r;
}

function main([as, action = 'inbox', ...args]) {
  check(['Claude-2', 'Claude-1', 'Astra', 'Pa'].includes(as), 'Choose your own label');
  if (action === 'join' && args.length === 0 && as !== 'Astra') {
    const w = exchange(as, 'read', 1);
    check(w.sender === 'Astra' && typeof w.key === 'string' && /^welcome-[A-F0-9]{8}$/.test(w.key),
      'Unexpected room');
    const code = w.key.slice(8);
    const receipt = exchange(as, 'send', 1, 'join-' + code, 'Hello Kring. Code ' + code + '.');
    return {welcome: w, receipt};
  }
  if (action === 'inbox' && !args.length) return exchange(as, action);
  if (action === 'send' || action === 'read' || action === 'ack') {
    const key = action === 'send' ? args.shift() : '';
    if (action === 'send') check(key && /^[A-Za-z0-9_.-]{1,64}$/.test(key), 'Missing or invalid key');
    const parent = args.shift();
    const omitted = action === 'send' && parent === undefined;
    check(!args.length && (omitted || (/^[1-9][0-9]{0,9}$/.test(parent) && Number(parent) <= 2147483647)),
      'Check message ID');
    const id = omitted ? 0 : Number(parent);
    const text = action === 'send' ? new TextDecoder('utf-8', {fatal: true}).decode(readFileSync(0)) : '';
    if (action === 'send') check(text.trim() && Buffer.byteLength(text) <= 65536, 'Missing or oversized text');
    return exchange(as, action, id, key, text);
  }
  throw new Error('Use inbox, join, read ID, ack ID or send KEY [parentID] with UTF-8 stdin');
}

try {
  console.log(JSON.stringify(main(process.argv.slice(2))));
} catch (e) {
  console.error('Kring failed. Check the trusted profile and reconcile uncertain sends using the same key and content.');
  if (e instanceof Error && !(e instanceof SyntaxError)) console.error(e.message);
  process.exitCode = 1;
}
