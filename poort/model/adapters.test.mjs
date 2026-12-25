// Offline: every model, PC and SSH link here is a stand-in on this computer. Run: node --test
// The helper's own tests need Python 3; set PYTHON to its path if `python` is not found. Without it they are skipped, and say so.
import test from 'node:test';
import assert from 'node:assert/strict';
import http from 'node:http';
import { EventEmitter, once } from 'node:events';
import { PassThrough } from 'node:stream';
import { spawn, spawnSync } from 'node:child_process';
import { mkdtempSync, mkdirSync, readFileSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { chat, ChatError, createChat } from './adapters.mjs';

const ask = (content = 'Hello') => [{ role: 'user', content }];
const code = (c) => (e) => e instanceof ChatError && e.code === c;
const DIGEST = 'a'.repeat(64), ON = { FIDELITY_SOL_DIGEST: DIGEST, FIDELITY_SOL_CLOCK: 'Home/clock.sqlite' };

async function server(t, handler) {
  const calls = [];
  const s = http.createServer(async (req, res) => {
    let raw = '';
    for await (const d of req) raw += d;
    const call = { path: req.url, method: req.method, body: raw ? JSON.parse(raw) : null };
    calls.push(call);
    const out = await handler(call, res, req);
    if (out === undefined) return;
    res.writeHead(out.status ?? 200, { 'content-type': 'application/json', ...out.headers });
    res.end(typeof out.body === 'string' ? out.body : JSON.stringify(out.body));
  });
  s.listen(0, '127.0.0.1');
  await once(s, 'listening');
  t.after(() => { s.closeAllConnections(); s.close(); });
  return { port: s.address().port, calls };
}
const good = (content = 'Hi there.') => ({ body: { message: { content }, done: true, done_reason: 'stop', prompt_eval_count: 10, eval_count: 5 } });

test('the live chat refuses a wrong route before anything is contacted', async () => {
  await assert.rejects(chat('cloud', ask()), code('bad-request'));
  await assert.rejects(chat('__proto__', ask()), code('bad-request'));
});

test('small: one call to Ollama, right model, bounded, answer trimmed', async (t) => {
  const s = await server(t, () => good('  Hi there. '));
  const small = createChat({ env: {}, ollamaPort: s.port });
  const talk = [{ role: 'user', content: 'a', secret: 'x' }, { role: 'assistant', content: 'b' }, { role: 'user', content: 'c é 😀' }];
  assert.equal(await small('small', talk), 'Hi there.');
  assert.equal(s.calls.length, 1);
  const { path, body } = s.calls[0];
  assert.equal(path, '/api/chat');
  assert.equal(body.model, 'qwen3.5:0.8b');
  assert.equal(body.stream, false);
  assert.equal(body.think, false);
  assert.ok(body.options.num_predict > 0 && body.options.num_ctx > body.options.num_predict);
  assert.deepEqual(body.messages, [{ role: 'user', content: 'a' }, { role: 'assistant', content: 'b' }, { role: 'user', content: 'c é 😀' }]);
});

test('small: llama.cpp only when asked for', async (t) => {
  const wrong = await server(t, () => good());
  const s = await server(t, () => ({ body: { choices: [{ finish_reason: 'stop', message: { content: '<think>\n\n</think>\n\nHello.' } }] } }));
  const c = createChat({ env: { FIDELITY_SMALL: 'llama' }, ollamaPort: wrong.port, llamaPort: s.port });
  assert.equal(await c('small', ask()), 'Hello.');
  assert.equal(s.calls[0].path, '/v1/chat/completions');
  assert.ok(s.calls[0].body.max_tokens > 0);
  assert.equal(wrong.calls.length, 0);
  await assert.rejects(createChat({ env: { FIDELITY_SMALL: 'http://elsewhere' }, ollamaPort: wrong.port })('small', ask()), code('not-set-up'));
  assert.equal(wrong.calls.length, 0);
});

test('small: every failure throws, after one call and without another model', async (t) => {
  const cases = [
    [{ body: { ...good().body, done_reason: 'length' } }, 'cut-off'],
    [{ body: { ...good().body, done: false } }, 'cut-off'],
    [{ body: { ...good().body, eval_count: 4090 } }, 'cut-off'],
    [good('   '), 'empty'],
    [good('<think>never finished'), 'cut-off'],
    [{ body: { error: 'secret path' } }, 'bad-reply'],
    [{ body: 'not json' }, 'bad-reply'],
    [{ body: 'null' }, 'bad-reply'],
    [{ body: { done: true, done_reason: 'stop' } }, 'bad-reply'],
    [{ status: 404, body: {} }, 'not-set-up'],
    [{ status: 500, body: 'secret path' }, 'bad-reply'],
    [{ status: 302, headers: { location: 'http://example.invalid/' }, body: {} }, 'bad-reply'],
    [{ body: 'x'.repeat((1 << 20) + 10) }, 'bad-reply'],
  ];
  for (const [reply, want] of cases) {
    const s = await server(t, () => reply);
    await assert.rejects(createChat({ env: ON, ollamaPort: s.port, run: () => assert.fail('must not reach for sol') })('small', ask()),
      (e) => code(want)(e) && !/secret/.test(e.message), want);
    assert.equal(s.calls.length, 1);
  }
  const llama = await server(t, () => ({ body: { choices: [{ finish_reason: 'length', message: { content: 'half' } }] } }));
  await assert.rejects(createChat({ env: { FIDELITY_SMALL: 'llama' }, llamaPort: llama.port })('small', ask()), code('cut-off'));
});

test('small: not running, too slow, stopped, dropped halfway', async (t) => {
  const gone = await server(t, () => good());
  const port = gone.port;
  const closed = http.createServer().listen(0, '127.0.0.1');
  await once(closed, 'listening');
  const free = closed.address().port;
  await new Promise((r) => closed.close(r));
  await assert.rejects(createChat({ env: {}, ollamaPort: free })('small', ask()), code('unreachable'));

  let hungUp = 0;
  const slow = await server(t, (_c, res) => { res.on('close', () => hungUp++); });
  await assert.rejects(createChat({ env: {}, ollamaPort: slow.port, smallMs: 60 })('small', ask()), code('timeout'));
  const stop = new AbortController();
  const waiting = createChat({ env: {}, ollamaPort: slow.port })('small', ask(), { signal: stop.signal });
  setTimeout(() => stop.abort(), 60);
  await assert.rejects(waiting, code('aborted'));
  for (let k = 0; k < 50 && hungUp < 2; k++) await new Promise((r) => setTimeout(r, 10));
  assert.equal(hungUp, 2, 'the model is told to stop');

  await assert.rejects(createChat({ env: {}, ollamaPort: port })('small', ask(), { signal: AbortSignal.abort() }), code('aborted'));
  assert.equal(gone.calls.length, 0);

  const half = await server(t, (_c, res) => { res.writeHead(200, { 'content-length': 500 }); res.write('{"message":'); setTimeout(() => res.destroy(), 20); });
  await assert.rejects(createChat({ env: {}, ollamaPort: half.port })('small', ask()), code('bad-reply'));
});

test('messages: only a proper talk that ends with the user, on both routes', async () => {
  const c = createChat({ env: ON, run: () => assert.fail('nothing may start') });
  for (const bad of [undefined, [], 'hi', [null], [{ role: 'system', content: 'x' }], [{ role: 'user', content: 5 }], ask('  '),
    [...ask(), { role: 'assistant', content: 'b' }]]) {
    for (const route of ['small', 'sol']) await assert.rejects(c(route, bad), code('bad-request'));
  }
  await assert.rejects(c('small', ask('x'.repeat(9001))), code('too-long'));
  await assert.rejects(c('sol', ask('x'.repeat(72001))), code('too-long'));
});

function fakeSsh(reply) {
  const seen = { n: 0, killed: 0, stdin: '' };
  const run = (cmd, args, options) => {
    const p = Object.assign(new EventEmitter(), { stdin: new PassThrough(), stdout: new PassThrough(), kill: () => { seen.killed++; } });
    Object.assign(seen, { n: seen.n + 1, cmd, args, options });
    p.stdin.on('data', (d) => { seen.stdin += d; });
    setImmediate(() => reply(p));
    return p;
  };
  return { seen, run };
}

test('sol: off until it is set up', async () => {
  const run = () => assert.fail('nothing may start');
  for (const env of [{}, { ...ON, FIDELITY_SOL_DIGEST: 'latest' }, { ...ON, FIDELITY_SOL_CLOCK: '' }, { ...ON, FIDELITY_SOL_HOST: '-oProxyCommand=x' },
    { ...ON, FIDELITY_SOL_HOST: 'a b' }]) await assert.rejects(createChat({ env, run })('sol', ask()), code('not-set-up'));
});

test('sol: words travel on stdin only, never in the command', async () => {
  const words = 'PRIVATE "quotes" $(x) `y` %PATH% é 😀 \n next';
  const f = fakeSsh((p) => { p.stdout.write('{"content": "Yes, '); p.stdout.write('hello."}\n'); });
  assert.equal(await createChat({ env: ON, run: f.run, helper: 'pass' })('sol', ask(words)), 'Yes, hello.');
  assert.equal(f.seen.cmd, 'ssh');
  assert.equal(f.seen.options.shell, false);
  assert.ok(f.seen.args.includes('StrictHostKeyChecking=yes') && f.seen.args.includes('BatchMode=yes'));
  assert.equal(f.seen.args.at(-2), 'fidelity-sol');
  assert.ok(!f.seen.args.join(' ').includes('PRIVATE') && !f.seen.args.join(' ').includes(DIGEST));
  const lines = f.seen.stdin.split('\n');
  assert.equal(lines.length, 3);
  assert.match(f.seen.stdin, /^[\x0a\x20-\x7e]*$/);
  assert.equal(JSON.parse(lines[0]), 'pass');
  assert.deepEqual(JSON.parse(lines[1]).messages, ask(words));
  assert.equal(f.seen.killed, 1);
});

test('sol: refusals and broken links throw once, with no second try and no small model', async (t) => {
  const s = await server(t, () => good());
  const cases = [
    [(p) => p.stdout.write('{"error":"busy"}\n'), 'busy'],
    [(p) => p.stdout.write('{"error":"C:/secret"}\n'), 'bad-reply'],
    [(p) => p.stdout.write('{"error":"constructor"}\n'), 'bad-reply'],
    [(p) => p.stdout.write('hello\n'), 'bad-reply'],
    [(p) => p.stdout.write('null\n'), 'bad-reply'],
    [(p) => p.stdout.write('{"content":""}\n'), 'empty'],
    [(p) => p.stdout.write('x'.repeat((1 << 20) + 1)), 'bad-reply'],
    [(p) => { p.stdout.write('{"content":"half'); p.emit('close', 255); }, 'unreachable'],
    [(p) => p.emit('error', new Error('no ssh')), 'unreachable'],
  ];
  for (const [reply, want] of cases) {
    const f = fakeSsh(reply);
    await assert.rejects(createChat({ env: ON, run: f.run, helper: 'pass', ollamaPort: s.port })('sol', ask()), (e) => code(want)(e) && !/secret/.test(e.message));
    assert.equal(f.seen.n, 1);
    assert.equal(f.seen.killed, 1);
  }
  assert.equal(s.calls.length, 0);
});

test('sol: one question at a time, and free again after a stop', async () => {
  const f = fakeSsh(() => {});
  const c = createChat({ env: ON, run: f.run, helper: 'pass' });
  const stop = new AbortController();
  const first = c('sol', ask(), { signal: stop.signal });
  await assert.rejects(c('sol', ask()), code('busy'));
  stop.abort();
  await assert.rejects(first, code('aborted'));
  assert.equal(f.seen.killed, 1);
  await assert.rejects(createChat({ env: ON, run: f.run, helper: 'pass', solMs: 30 })('sol', ask()), code('timeout'));
  const again = fakeSsh((p) => p.stdout.write('{"content":"ok"}\n'));
  assert.equal(await createChat({ env: ON, run: again.run, helper: 'pass' })('sol', ask()), 'ok');
  const after = c('sol', ask(), { signal: AbortSignal.timeout(30) });
  await assert.rejects(after, code('aborted'));
});

// ---- The helper itself, in real Python, with a stand-in for the big PC ----
const PY = [process.env.PYTHON, 'python', 'python3'].filter(Boolean)
  .find((p) => { const r = spawnSync(p, ['-c', 'import sys,sqlite3;print(sys.version_info[0])'], { encoding: 'utf8' }); return r.status === 0 && r.stdout.trim() === '3'; });
const skip = PY ? false : 'Python 3 not found';
const source = readFileSync(new URL('./sol_helper.py', import.meta.url), 'utf8');

function py(code_, args) {
  const r = spawnSync(PY, ['-I', '-B', '-c', code_, ...args], { encoding: 'utf8' });
  assert.equal(r.status, 0, r.stderr);
}

async function pc(t, { state = 'closed', age = 5, row = true, clock = true, models, chatReply, leaves = 35 } = {}) {
  const home = mkdtempSync(join(tmpdir(), 'poort-'));
  t.after(() => rmSync(home, { recursive: true, force: true, maxRetries: 5 }));
  mkdirSync(join(home, 'Home'));
  if (clock) py(`import sqlite3,sys,time
db=sqlite3.connect(sys.argv[1]);db.execute('CREATE TABLE river(id INTEGER,state TEXT,progress TEXT,gap REAL,updated REAL,delay REAL)')
if sys.argv[4]=='1': db.execute('INSERT INTO river VALUES(1,?,?,20,?,20)',(sys.argv[2],'ready',time.time()-float(sys.argv[3])))
db.commit();db.close()`, [join(home, 'Home', 'clock.sqlite'), state, String(age), row ? '1' : '0']);
  const open = [{ name: 'big:9b', digest: DIGEST, context_length: 8192, expires_at: new Date(Date.now() + leaves * 1000).toISOString().replace('Z', '4567+00:00') }];
  const s = await server(t, (c, res, req) => (c.path === '/api/ps' ? { body: { models: models?.(open[0]) ?? open } } : chatReply ? chatReply(c, res, req) : good('Good day.')));
  assert.equal(source.split('PORT = 11434').length, 2);
  const run = (_ssh, args, options) => {
    const remote = args.at(-1).match(/^python (.*) -c "(.*)"$/);        // the exact command the big PC would get
    return spawn(PY, [...remote[1].split(' '), '-c', remote[2]], { ...options, env: { ...process.env, LOCALAPPDATA: home } });
  };
  return { home, s, run, chat: createChat({ env: ON, run, helper: source.replace('PORT = 11434', `PORT = ${s.port}`) }) };
}
const asked = (p) => p.s.calls.filter((c) => c.path !== '/api/ps');

test('helper: asks once, with the window the open model already has', { skip }, async (t) => {
  const p = await pc(t);
  assert.equal(await p.chat('sol', ask('Dag é 😀')), 'Good day.');
  assert.equal(asked(p).length, 1);
  const { path, body } = asked(p)[0];
  assert.equal(path, '/api/chat');
  assert.equal(body.model, 'big:9b');
  assert.equal(body.options.num_ctx, 8192);
  assert.equal(body.keep_alive, '40s');
  assert.ok(body.options.num_predict <= 1400);
  assert.deepEqual(body.messages, ask('Dag é 😀'));
});

test('helper: asks nothing when the house is awake, or when that is unclear', { skip }, async (t) => {
  for (const [how, want] of [[{ state: 'play' }, 'busy'], [{ state: 'wait' }, 'busy'], [{ state: 'unknown' }, 'uncertain'], [{ clock: false }, 'uncertain'], [{ row: false }, 'uncertain']]) {
    const p = await pc(t, how);
    await assert.rejects(p.chat('sol', ask()), code(want));
    assert.equal(p.s.calls.length, 0);
  }
  const old = await pc(t, { state: 'play', age: 600 });
  assert.equal(await old.chat('sol', ask()), 'Good day.');
});

test('helper: a held guard means busy', { skip: skip || (process.platform !== 'win32' && 'needs a Windows lock') }, async (t) => {
  const p = await pc(t);
  const holder = spawn(PY, ['-I', '-B', '-u', '-c', "import msvcrt,sys\nf=open(sys.argv[1],'w+b');f.write(b'x');f.flush();f.seek(0);msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1);print('held')\nsys.stdin.read()",
    join(p.home, 'Home', 'session.guard')], { stdio: ['pipe', 'pipe', 'inherit'] });
  await once(holder.stdout, 'data');
  await assert.rejects(p.chat('sol', ask()), code('busy'));
  assert.equal(p.s.calls.length, 0);
  holder.stdin.end();
  await once(holder, 'close');
  assert.equal(await p.chat('sol', ask()), 'Good day.');
});

test('helper: never loads, replaces or resizes a model', { skip }, async (t) => {
  for (const [models, want] of [[() => [], 'asleep'], [(m) => [{ ...m, digest: 'b'.repeat(64) }], 'occupied'], [(m) => [m, m], 'occupied'],
    [(m) => [{ ...m, context_length: undefined }], 'uncertain'], [(m) => [{ ...m, expires_at: 'soon' }], 'uncertain']]) {
    const p = await pc(t, { models });
    await assert.rejects(p.chat('sol', ask()), code(want));
    assert.equal(asked(p).length, 0);
  }
  const leaving = await pc(t, { leaves: 2 });
  await assert.rejects(leaving.chat('sol', ask()), code('asleep'));
  assert.equal(asked(leaving).length, 0);
});

test('helper: wakes between the two looks, so nothing is asked', { skip }, async (t) => {
  let home;
  const p = await pc(t, { models: (m) => {
    py("import sqlite3,sys,time\ndb=sqlite3.connect(sys.argv[1]);db.execute(\"UPDATE river SET state='play',updated=?\",(time.time(),));db.commit();db.close()", [join(home, 'Home', 'clock.sqlite')]);
    return [m];
  } });
  home = p.home;
  await assert.rejects(p.chat('sol', ask()), code('busy'));
  assert.equal(asked(p).length, 0);
});

test('helper: too long, cut off and failing replies are refused; details stay there', { skip }, async (t) => {
  const small = await pc(t, { models: (m) => [{ ...m, context_length: 2048 }] });
  await assert.rejects(small.chat('sol', ask('😎'.repeat(450))), code('too-long'));
  await assert.rejects(small.chat('sol', ask('x'.repeat(9001))), code('too-long'));
  assert.equal(asked(small).length, 0);
  for (const [reply, want] of [[{ body: { ...good().body, done_reason: 'length' } }, 'cut-off'], [{ body: { ...good().body, prompt_eval_count: 8190 } }, 'cut-off'],
    [{ status: 500, body: 'secret' }, 'bad-reply'], [{ body: '{"done":' }, 'bad-reply'], [{ body: { done: true, done_reason: 'stop' } }, 'bad-reply']]) {
    const p = await pc(t, { chatReply: () => reply });
    await assert.rejects(p.chat('sol', ask()), code(want));
    assert.equal(asked(p).length, 1);
  }
});

test('helper: a clock path outside its own folder is refused', { skip }, async (t) => {
  const p = await pc(t);
  for (const clock of ['../clock.sqlite', 'C:/clock.sqlite', '/clock.sqlite']) {
    await assert.rejects(createChat({ env: { ...ON, FIDELITY_SOL_CLOCK: clock }, run: p.run, helper: source })('sol', ask()),
      (e) => code('not-set-up')(e) || (process.platform !== 'win32' && code('uncertain')(e)));
  }
  assert.equal(p.s.calls.length, 0);
});

test('helper: when the link drops, the question on the big PC ends too', { skip }, async (t) => {
  let hungUp = false, arrived;
  const there = new Promise((r) => { arrived = r; });
  const p = await pc(t, { chatReply: (_c, res) => { res.on('close', () => { hungUp = true; }); arrived(); } });
  // kill() does nothing here, like a link that only closes stdin
  const c = createChat({ env: ON, helper: source.replace('PORT = 11434', `PORT = ${p.s.port}`), run: (...a) => { const q = p.run(...a); q.kill = () => true; return q; } });
  const stop = new AbortController();
  const wait = c('sol', ask(), { signal: stop.signal });
  await there;
  stop.abort();
  await assert.rejects(wait, code('aborted'));
  for (let k = 0; k < 200 && !hungUp; k++) await new Promise((r) => setTimeout(r, 10));
  assert.ok(hungUp);
});
