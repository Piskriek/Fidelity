// The two models behind the phone chat. No dependencies, Node 22 or newer.
// small: a small model on this computer only (Ollama, or llama.cpp when FIDELITY_SMALL=llama).
// sol:   the big model on another PC, over SSH. Off until FIDELITY_SOL_DIGEST and FIDELITY_SOL_CLOCK are set.
// One question is one call. Nothing is tried again and one model never stands in for the other.
import http from 'node:http';
import { readFileSync } from 'node:fs';
import { spawn } from 'node:child_process';

const TEXT = {
  'bad-request': 'This message could not be used.',
  'too-long': 'The conversation is too long for this model. Start a new one.',
  'not-set-up': 'This model is not set up.',
  unreachable: 'This model cannot be reached now.',
  busy: 'This model is busy now. Try again later.',
  occupied: 'Another model is in use on the big PC.',
  asleep: 'The big model is not open now.',
  uncertain: 'It is not clear whether the big PC is free, so nothing was asked.',
  timeout: 'The model took too long.',
  aborted: 'The question was stopped.',
  'cut-off': 'The answer was cut off, so it is not shown.',
  empty: 'The model gave no answer.',
  'bad-reply': 'The model gave a reply that could not be read.',
};

/** `code` is for the program, `message` is safe to show: it never holds prompts, paths or raw errors. */
export class ChatError extends Error {
  constructor(code) {
    const known = Object.hasOwn(TEXT, code) ? code : 'bad-reply';
    super(TEXT[known]);
    this.name = 'ChatError';
    this.code = known;
  }
}

const SMALL_WINDOW = 4096, SMALL_ANSWER = 900, SMALL_CHARS = 9000;
const SOL_CHARS = 72000;                       // a ceiling for the wire; the helper applies the real one for the open window
const MAX_REPLY = 1 << 20;
const REMOTE = 'python -I -B -u -c "import sys,json;exec(json.loads(sys.stdin.readline()))"';
const SSH = ['-T', '-q', '-o', 'BatchMode=yes', '-o', 'StrictHostKeyChecking=yes', '-o', 'ConnectTimeout=6', '-o', 'ServerAliveInterval=15',
  '-o', 'ServerAliveCountMax=2', '-o', 'ClearAllForwardings=yes', '-o', 'ForwardAgent=no', '-o', 'PermitLocalCommand=no'];

function clean(messages, limit) {
  if (!Array.isArray(messages) || !messages.length || messages.length > 7) throw new ChatError('bad-request');
  const out = messages.map((m) => {
    if (!m || (m.role !== 'user' && m.role !== 'assistant') || typeof m.content !== 'string') throw new ChatError('bad-request');
    return { role: m.role, content: m.content };
  });
  const last = out.at(-1);
  if (last.role !== 'user' || !last.content.trim()) throw new ChatError('bad-request');
  if (out.reduce((n, m) => n + m.content.length, 0) > limit || Buffer.byteLength(ascii(out)) > 32768) throw new ChatError('too-long');
  return out;
}

function answer(text) {
  if (typeof text !== 'string') throw new ChatError('bad-reply');
  const said = text.replace(/^\s*<think>[\s\S]*?<\/think>/, '').trim();
  if (!said) throw new ChatError('empty');
  if (said.startsWith('<think>')) throw new ChatError('cut-off');
  return said;
}

/** Runs `start(done, fail)` once, with one clock and one stop signal. `start` returns how to end the work. */
function once(ms, signal, start) {
  return new Promise((resolve, reject) => {
    if (signal?.aborted) return reject(new ChatError('aborted'));
    let end, over = false;
    const finish = (settle, value) => {
      if (over) return;
      over = true;
      clearTimeout(timer);
      signal?.removeEventListener('abort', stop);
      end?.();
      settle(value);
    };
    const fail = (code) => finish(reject, new ChatError(code));
    const stop = () => fail('aborted');
    const timer = setTimeout(fail, ms, 'timeout');
    signal?.addEventListener('abort', stop, { once: true });
    try { end = start((v) => finish(resolve, v), fail); } catch { fail('unreachable'); }
    if (over) end?.();
  });
}

function postLocal(port, path, body, ms, signal) {
  const data = Buffer.from(JSON.stringify(body));
  return once(ms, signal, (done, fail) => {
    // Its own agent and a fixed address: no proxy setting and no redirect can send this elsewhere.
    const req = http.request({ host: '127.0.0.1', port, path, method: 'POST', agent: new http.Agent({ keepAlive: false }),
      headers: { 'content-type': 'application/json', 'content-length': data.length } }, (res) => {
      if (res.statusCode !== 200) return fail(res.statusCode === 404 ? 'not-set-up' : res.statusCode === 503 ? 'busy' : 'bad-reply');
      const parts = [];
      let size = 0;
      res.on('data', (d) => { size += d.length; if (size > MAX_REPLY) fail('bad-reply'); else parts.push(d); });
      res.on('error', () => fail('bad-reply'));
      res.on('aborted', () => fail('bad-reply'));
      res.on('end', () => { try { done(JSON.parse(Buffer.concat(parts).toString('utf8'))); } catch { fail('bad-reply'); } });
    });
    req.on('error', () => fail('unreachable'));
    req.end(data);
    return () => req.destroy();
  });
}

const ascii = (x) => JSON.stringify(x).replace(/[\u007f-\uffff]/g, (c) => '\\u' + c.charCodeAt(0).toString(16).padStart(4, '0'));

function overSsh(run, host, helper, request, ms, signal) {
  return once(ms, signal, (done, fail) => {
    const p = run('ssh', [...SSH, host, REMOTE], { stdio: ['pipe', 'pipe', 'ignore'], shell: false, windowsHide: true });
    const parts = [];
    let size = 0;
    p.on('error', () => fail('unreachable'));
    p.stdin.on('error', () => {});                 // a dropped link is reported by 'close'
    p.stdout.on('data', (d) => {
      size += d.length;
      if (size > MAX_REPLY) return fail('bad-reply');
      parts.push(d);
      if (!d.includes(10)) return;
      const text = Buffer.concat(parts).toString('utf8');
      try { done(JSON.parse(text.slice(0, text.indexOf('\n')))); } catch { fail('bad-reply'); }
    });
    p.on('close', () => fail('unreachable'));
    p.stdin.write(ascii(helper) + '\n' + ascii(request) + '\n');      // stdin stays open: when it closes, the helper stops
    return () => { p.stdin.end(); p.kill(); };
  });
}

/** For tests: the same chat with other ports, clocks and a stand-in for ssh. The server uses `chat` below. */
export function createChat({ env = process.env, ollamaPort = 11434, llamaPort = 8080, run = spawn, smallMs = 120_000, solMs = 90_000, helper } = {}) {
  let solBusy = false;

  async function small(messages, signal) {
    const said = clean(messages, SMALL_CHARS), kind = env.FIDELITY_SMALL || 'ollama';
    const available = SMALL_WINDOW - 256 - said.reduce((n,m)=>n+Buffer.byteLength(m.content),0);
    if (available < 128) throw new ChatError('too-long');
    const predict = Math.min(available, SMALL_ANSWER);
    if (kind === 'llama') {
      const a = await postLocal(llamaPort, '/v1/chat/completions', { messages: said, stream: false, max_tokens: predict, temperature: 0.7,
        chat_template_kwargs: { enable_thinking: false } }, smallMs, signal);
      const c = a?.choices?.[0];
      if (!c || a.error) throw new ChatError('bad-reply');
      if (c.finish_reason !== 'stop') throw new ChatError('cut-off');
      return answer(c.message?.content);
    }
    if (kind !== 'ollama') throw new ChatError('not-set-up');
    const a = await postLocal(ollamaPort, '/api/chat', { model: 'qwen3.5:0.8b', messages: said, stream: false, think: false,
      options: { num_ctx: SMALL_WINDOW, num_predict: predict, temperature: 0.7 } }, smallMs, signal);
    if (!a || a.error) throw new ChatError('bad-reply');
    if (a.done !== true || a.done_reason !== 'stop' || (a.prompt_eval_count ?? 0) + (a.eval_count ?? 0) >= SMALL_WINDOW - 4) throw new ChatError('cut-off');
    return answer(a.message?.content);
  }

  async function sol(messages, signal) {
    const said = clean(messages, SOL_CHARS), host = env.FIDELITY_SOL_HOST || 'fidelity-sol';
    const digest = env.FIDELITY_SOL_DIGEST ?? '', clock = env.FIDELITY_SOL_CLOCK ?? '';
    if (!/^[0-9a-f]{64}$/.test(digest) || !clock || !/^[a-z0-9][a-z0-9._-]{0,62}$/i.test(host)) throw new ChatError('not-set-up');
    if (solBusy) throw new ChatError('busy');
    solBusy = true;
    try {
      helper ??= readFileSync(new URL('./sol_helper.py', import.meta.url), 'utf8');
      const a = await overSsh(run, host, helper, { digest, clock, messages: said }, solMs, signal);
      if (a?.error) throw new ChatError(a.error);
      return answer(a?.content);
    } finally {
      solBusy = false;
    }
  }

  return async function chat(route, messages, { signal } = {}) {
    if (route === 'small') return small(messages, signal);
    if (route === 'sol') return sol(messages, signal);
    throw new ChatError('bad-request');
  };
}

const live = createChat();

/** The answer as text, or a ChatError. */
export async function chat(route, messages, { signal } = {}) {
  return live(route, messages, { signal });
}
