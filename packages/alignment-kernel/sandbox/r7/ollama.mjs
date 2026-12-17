// Stateless client for the Ollama instance that is already running on this
// machine. Loopback only, no proxy, no redirects, hard time and size limits.
// It never starts, pulls, deletes or reconfigures a model. Ported from
// mercury/ollama_adapter.py with one deliberate difference: a reply that does
// not name its model, or is not marked done, is reported as it is. Nothing is
// filled in from the request. The observer decides whether the call counts.
import http from 'node:http';
import { stripThink } from './rules.mjs';

export const LOCAL = Object.freeze({host: '127.0.0.1', port: 11434});

export function localRequest({method = 'GET', path, body = null, timeoutMs = 5000, maxBytes = 1 << 20}) {
  return new Promise(resolve => {
    const data = body === null ? null : Buffer.from(JSON.stringify(body), 'utf8');
    const chunks = [];
    let size = 0, settled = false;
    const finish = value => { if (!settled) { settled = true; clearTimeout(timer); resolve(value); } };
    const req = http.request({host: LOCAL.host, port: LOCAL.port, method, path, agent: false,
      headers: data ? {'Content-Type': 'application/json', 'Content-Length': data.length} : {}}, res => {
      res.on('data', chunk => {
        size += chunk.length;
        if (size > maxBytes) { req.destroy(); finish({error: 'oversized-reply'}); } else chunks.push(chunk);
      });
      res.on('end', () => finish({status: res.statusCode, text: Buffer.concat(chunks).toString('utf8')}));
      res.on('error', e => finish({error: 'read-failed:' + (e.code ?? 'unknown')}));
    });
    const timer = setTimeout(() => { req.destroy(); finish({error: 'timeout'}); }, timeoutMs);
    req.on('error', e => finish({error: 'unreachable:' + (e.code ?? 'unknown')}));
    if (data) req.write(data);
    req.end();
  });
}

const count = value => (Number.isInteger(value) && value >= 0 ? value : null);

// One call, one fresh context. Returns {call, content}. It does not throw for a
// bad reply: the defect is written into the call record and content stays null.
export async function chat({model, system, user, format = null, options = {}, think = false, keepAlive = null,
  timeoutMs = 120000, maxBytes = 65536, transport = localRequest}) {
  const body = {model, messages: [{role: 'system', content: system}, {role: 'user', content: user}],
    stream: false, think, options};
  if (format) body.format = format;
  if (keepAlive) body.keep_alive = keepAlive;
  const started = performance.now();
  const reply = await transport({method: 'POST', path: '/api/chat', body, timeoutMs, maxBytes});
  const call = {requestedModel: model, httpStatus: reply.status ?? null, error: reply.error ?? null,
    responseModel: null, done: null, doneReason: null, promptTokens: null, outputTokens: null,
    totalDurationNs: null, loadDurationNs: null, wallMs: Math.round(performance.now() - started),
    thinkingFieldPresent: false, thinkStripped: false, replyBytes: 0};
  let content = null;
  if (call.error) return {call, content};
  call.replyBytes = Buffer.byteLength(reply.text ?? '', 'utf8');
  let envelope;
  try { envelope = JSON.parse(reply.text); } catch { call.error = 'envelope-not-json'; return {call, content}; }
  if (envelope === null || typeof envelope !== 'object' || Array.isArray(envelope)) {
    call.error = 'envelope-not-object';
    return {call, content};
  }
  if (envelope.error) call.error = 'server-error:' + String(envelope.error).slice(0, 200);
  call.responseModel = typeof envelope.model === 'string' ? envelope.model : null;
  call.done = typeof envelope.done === 'boolean' ? envelope.done : null;
  call.doneReason = typeof envelope.done_reason === 'string' ? envelope.done_reason : null;
  call.promptTokens = count(envelope.prompt_eval_count);
  call.outputTokens = count(envelope.eval_count);
  call.totalDurationNs = count(envelope.total_duration);
  call.loadDurationNs = count(envelope.load_duration);
  const message = envelope.message;
  if (message === null || typeof message !== 'object' || typeof message.content !== 'string') {
    call.error ??= 'no-content';
    return {call, content};
  }
  // Private reasoning is dropped here and never leaves this function.
  call.thinkingFieldPresent = typeof message.thinking === 'string' && message.thinking !== '';
  if (/<\/?think>/i.test(message.content)) {
    content = stripThink(message.content).text;
    call.thinkStripped = true;
  } else content = message.content;
  return {call, content};
}

async function getJson(path, transport, timeoutMs) {
  const reply = await transport({method: 'GET', path, timeoutMs});
  if (reply.error || reply.status !== 200) return null;
  try { return JSON.parse(reply.text); } catch { return null; }
}
export const version = (transport = localRequest) => getJson('/api/version', transport, 5000);
export const tags = (transport = localRequest) => getJson('/api/tags', transport, 5000);
export const loaded = (transport = localRequest) => getJson('/api/ps', transport, 5000);
export async function show(model, transport = localRequest) {
  const reply = await transport({method: 'POST', path: '/api/show', body: {model}, timeoutMs: 10000, maxBytes: 8 << 20});
  if (reply.error || reply.status !== 200) return null;
  try { return JSON.parse(reply.text); } catch { return null; }
}
