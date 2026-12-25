import assert from 'node:assert/strict';
import { request } from 'node:http';
import test from 'node:test';
import { startServer } from './server.mjs';

const user = content => ({ role: 'user', content });
const assistant = content => ({ role: 'assistant', content });
const question = { route: 'small', messages: [user('Haai!')] };

// Exercise the real socket, including Host and duplicate headers, without DNS or TLS.
async function open(t, options = {}) {
  const { server, url, close } = await startServer({ chat: () => 'Hallo!', ...options });
  t.after(close);
  const { address, port } = server.address();
  assert.equal(address, '127.0.0.1');
  const site = new URL(url);
  assert.ok(/^#k=[A-Za-z0-9_-]{32,}$/.test(site.hash));
  assert.equal(site.search, '');
  const token = site.hash.slice(3);

  function call(path = '/api/status', { method = 'GET', headers, raw, signal, anonymous } = {}) {
    return new Promise((resolve, reject) => {
      const req = request({
        host: address, port, path, method, signal,
        headers: {
          host: site.host,
          ...(!anonymous && { authorization: 'Bearer ' + token }),
          ...headers,
        },
      }, res => {
        let text = '';
        res.setEncoding('utf8');
        res.on('data', chunk => { text += chunk; });
        res.on('error', reject);
        res.on('end', () => resolve({ status: res.statusCode, headers: res.headers, text }));
      });
      req.on('error', reject);
      req.end(raw);
    }).then(({ status, headers, text }) => {
      assert.equal(headers['cache-control'], 'no-store');
      assert.equal(headers['referrer-policy'], 'no-referrer');
      assert.match(headers['content-security-policy'], /frame-ancestors 'none'/);
      assert.equal(headers['access-control-allow-origin'], undefined);
      assert.equal(headers['set-cookie'], undefined);
      assert.ok(!text.includes(token));
      const body = JSON.parse(text);
      if (status !== 200) {
        assert.deepEqual(Object.keys(body), ['error']);
        assert.equal(typeof body.error, 'string');
      }
      return { status, body };
    });
  }
  function post(body = question, headers = {}, signal) {
    return call('/api/chat', {
      method: 'POST', raw: JSON.stringify(body), signal,
      headers: { origin: site.origin, 'content-type': 'application/json', ...headers },
    });
  }
  return { call, post, close, port, origin: site.origin };
}

test('status, bearer and strict request authority', async t => {
  const { call, post, origin, port } = await open(t);
  assert.equal(origin, 'http://127.0.0.1:' + port);
  assert.deepEqual(await call(), { status: 200, body: { small: true, sol: false } });
  assert.equal((await call(undefined, { anonymous: true })).status, 401);
  assert.equal((await post(question, { authorization: 'Bearer ' + 'a'.repeat(43) })).status, 401);
  assert.equal((await call('/api/chat', { method: 'POST' })).status, 403);
  for (const headers of [{ host: 'wrong.invalid' }, { origin: 'null' },
    { origin: [origin, origin] }, { origin: origin + '.invalid' }]) {
    assert.equal((await call(undefined, { headers })).status, 403);
    assert.equal((await post(question, headers)).status, 403);
  }
  for (const path of ['/server.mjs', '/../server.mjs', '/web/app.js', '/api/status?k=x', '/api/chat']) {
    assert.equal((await call(path)).status, 404);
  }
  assert.equal((await call('/api/chat', { method: 'OPTIONS', headers: { origin } })).status, 404);
});

test('only the explicit HTTPS proxy authority can replace the loopback origin', async t => {
  for (const origin of ['http://test.invalid', 'https://a@test.invalid', 'https://test.invalid/path',
    'https://test.invalid?query', 'https://test.invalid/#fragment', '', null]) {
    await assert.rejects(() => open(t, { origin }), TypeError);
  }
  const origin = 'https://phone.invalid:8443';
  const { call, post, port } = await open(t, { origin: origin + '/', sol: true, small: false });
  assert.deepEqual((await call()).body, { small: false, sol: true });
  assert.equal((await post()).status, 503);
  const sol = { ...question, route: 'sol' };
  assert.deepEqual((await post(sol)).body, { answer: 'Hallo!', route: 'sol' });
  assert.equal((await post(sol, { origin: 'http://127.0.0.1:' + port })).status, 403);
  assert.equal((await post(sol, {
    host: '127.0.0.1:' + port, 'x-forwarded-host': 'phone.invalid:8443',
  })).status, 403);
});

test('exact UTF-8 limits, alternation and route selection', async t => {
  const calls = [];
  const { post } = await open(t, {
    chat(route, messages, { signal }) {
      calls.push({ route, messages, aborted: signal.aborted });
      return 'Goeiedag!';
    },
  });
  const full = user('🙂'.repeat(200));
  const part = assistant('ê'.repeat(100));
  const messages = [full, part, full, assistant('x'.repeat(100)), full, assistant('y'.repeat(100)), full];
  const valid = { route: 'small', messages };
  assert.deepEqual(await post(valid), { status: 200, body: { answer: 'Goeiedag!', route: 'small' } });
  assert.equal((await post({ ...question, route: 'sol' })).status, 503);
  for (const list of [[], [null], [user(0)], [user(' ')], [user('\ud800')], [assistant('x')],
    [full, part], [full, full, full], [full, part, part], [{ ...full, name: 'x' }],
    [user(full.content + '!')], [full, assistant('x'.repeat(2001)), full],
    Array.from({ length: 9 }, (_, i) => i % 2 ? assistant('x') : user('y'))]) {
    assert.equal((await post({ route: 'small', messages: list })).status, 400);
  }
  for (const body of [null, {}, { ...question, extra: 1 }, { ...question, route: 'remote' }]) {
    assert.equal((await post(body)).status, 400);
  }
  assert.deepEqual(calls, [{ ...valid, aborted: false }]);
});

test('wire size measured with and without Content-Length, malformed JSON and UTF-8', async t => {
  const { call, origin } = await open(t);
  const rawPost = (raw, headers) => call('/api/chat', {
    method: 'POST', raw, headers: { origin, 'content-type': 'application/json; charset=utf-8', ...headers },
  });
  const limit = JSON.stringify(question).padEnd(24 * 1024);
  assert.equal((await rawPost(limit)).status, 200);
  assert.equal((await rawPost(limit + ' ')).status, 413);
  assert.equal((await rawPost(limit + ' ', { 'transfer-encoding': 'chunked' })).status, 413);
  assert.equal((await rawPost('not json')).status, 400);
  const bad = Buffer.from(JSON.stringify(question));
  bad[bad.indexOf('Haai')] = 0xff;
  assert.equal((await rawPost(bad)).status, 400);
  assert.equal((await rawPost(limit, { 'content-type': 'text/plain' })).status, 415);
});

test('no retries or error details and bounded model replies', async t => {
  const limit = 'ê'.repeat(8192);
  const answers = [limit, limit + '!', ' ', null, {}];
  let calls = 0;
  const { post } = await open(t, {
    chat() {
      if (++calls > answers.length) throw new Error('private provider details');
      return answers[calls - 1];
    },
  });
  assert.equal((await post()).body.answer, limit);
  for (let i = 0; i < answers.length; i++) {
    const { status, body } = await post();
    assert.equal(status, 502);
    assert.doesNotMatch(body.error, /private provider details/);
  }
  assert.equal(calls, answers.length + 1);
});

test('disconnect aborts generation but keeps the slot until the adapter settles', { timeout: 5000 }, async t => {
  const started = Promise.withResolvers();
  const pending = Promise.withResolvers();
  const stopped = Promise.withResolvers();
  const { call, post } = await open(t, {
    chat(route, messages, { signal }) {
      signal.addEventListener('abort', stopped.resolve, { once: true });
      started.resolve();
      return pending.promise;
    },
  });
  const client = new AbortController();
  const first = assert.rejects(post(question, {}, client.signal), { name: 'AbortError' });
  await started.promise;
  assert.equal((await call()).status, 200);
  assert.equal((await post()).status, 429);
  client.abort();
  await Promise.all([first, stopped.promise]);
  assert.equal((await post()).status, 429);
  pending.resolve('Gestop.');
  assert.equal((await post()).status, 200);
});

test('deadline aborts a pending call and discards any late answer', { timeout: 5000 }, async t => {
  const timeout = globalThis.setTimeout;
  t.mock.method(globalThis, 'setTimeout', (fn, ms, ...args) =>
    timeout(fn, ms === 120_000 ? 10 : ms, ...args));
  let signal;
  const { post } = await open(t, {
    chat(route, messages, options) {
      signal = options.signal;
      return new Promise(resolve => signal.addEventListener('abort', () => resolve('Te laat.')));
    },
  });
  assert.equal((await post()).status, 504);
  assert.equal(signal.aborted, true);
});
