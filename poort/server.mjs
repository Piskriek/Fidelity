import { randomBytes, timingSafeEqual } from 'node:crypto';
import { once } from 'node:events';
import { readFile } from 'node:fs/promises';
import { createServer } from 'node:http';

const loopback = '127.0.0.1';
const maxBody = 24 * 1024; // Allows JSON escaping of all 3,600 content bytes.
const maxReply = 16 * 1024;
const chatTimeout = 120_000;
const explanations = new Map([
  ['busy', 'Die model is besig. Probeer later weer.'],
  ['occupied', 'Sol gebruik tans ’n ander model.'],
  ['asleep', 'Die groot model op Sol is nie oop nie.'],
  ['uncertain', 'Die Vallei se toestand is onseker. Niks is aan die model gestuur nie.'],
  ['too-long', 'Die teks is te lank. Begin oor met ’n korter boodskap.'],
  ['timeout', 'Die antwoord het te lank geneem.'],
  ['cut-off', 'Die model se antwoord het onvolledig aangekom.'],
  ['not-set-up', 'Die gekose model is nog nie opgestel nie.'],
  ['unreachable', 'Die gekose model is tans buite bereik.'],
]);
const assets = new Map([
  ['/', ['index.html', 'text/html']],
  ['/app.js', ['app.js', 'text/javascript']],
  ['/style.css', ['style.css', 'text/css']],
]);

function proxyOrigin(value) {
  if (value === undefined) return;
  const invalid = new TypeError('Die poort vereis ’n geldige HTTPS-oorsprong.');
  const url = typeof value === 'string' && URL.canParse(value) && new URL(value);
  if (!url || url.protocol !== 'https:' ||
      (value !== url.origin && value !== url.origin + '/')) throw invalid;
  return url;
}

function validChat(body) {
  const { route, messages } = body ?? {};
  if ((route !== 'small' && route !== 'sol') || Object.keys(body).length !== 2 ||
      !Array.isArray(messages) || messages.length > 7 || messages.length % 2 !== 1) return false;

  let total = 0;
  for (const [i, message] of messages.entries()) {
    const { role, content } = message ?? {};
    if (role !== (i % 2 ? 'assistant' : 'user') || Object.keys(message).length !== 2 ||
        typeof content !== 'string' || !content.isWellFormed() || !content.trim()) return false;
    const bytes = Buffer.byteLength(content);
    if (role === 'user' && bytes > 800) return false;
    total += bytes;
  }
  return total <= 3600;
}

function send(res, status, value) {
  if (res.destroyed || res.writableEnded) return;
  res.writeHead(status, { 'Content-Type': 'application/json; charset=utf-8' });
  res.end(JSON.stringify(value));
}

function fail(res, status, error) {
  if (!res.destroyed && !res.headersSent) res.setHeader('Connection', 'close');
  send(res, status, { error });
}

async function readChat(req, res) {
  const type = req.headersDistinct['content-type'];
  if (type?.length !== 1 || !/^application\/json(?:\s*;\s*charset=utf-8)?$/i.test(type[0]) ||
      req.headers['content-encoding'] !== undefined) {
    return fail(res, 415, 'Stuur die boodskap as JSON.');
  }
  const tooLarge = () => fail(res, 413, 'Die versoek is te groot.');
  if (Number(req.headers['content-length']) > maxBody) return tooLarge();
  const chunks = [];
  let size = 0;
  try {
    for await (const chunk of req.iterator({ destroyOnReturn: false })) {
      size += chunk.length;
      if (size > maxBody) return tooLarge();
      chunks.push(chunk);
    }
    const text = new TextDecoder('utf-8', { fatal: true }).decode(Buffer.concat(chunks));
    const body = JSON.parse(text);
    if (validChat(body)) return body;
  } catch {
    // Never reflect raw JSON, parser errors or request contents.
  }
  fail(res, 400, 'Die gesprek is ongeldig of te lank.');
}

export async function startServer({ chat, port = 0, sol = false, small = true, origin } = {}) {
  if (typeof chat !== 'function' || typeof sol !== 'boolean' || typeof small !== 'boolean' ||
      !Number.isInteger(port) || port < 0 || port > 65535) {
    throw new TypeError('Ongeldige poortinstellings.');
  }
  const routes = { sol, small };
  const token = randomBytes(32).toString('base64url');
  const expected = Buffer.from('Bearer ' + token);
  let site = proxyOrigin(origin);
  let active;

  async function handle(req, res) {
    res.setHeader('Cache-Control', 'no-store');
    res.setHeader('Referrer-Policy', 'no-referrer');
    res.setHeader('X-Content-Type-Options', 'nosniff');
    res.setHeader('Cross-Origin-Resource-Policy', 'same-origin');
    res.setHeader('Content-Security-Policy', "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'");

    const { host, origin, authorization } = req.headersDistinct;
    // Browsers can omit Origin for same-origin GETs. Never trust forwarded headers.
    if (host?.length !== 1 || host[0] !== site.host ||
        ((origin || req.method !== 'GET') && (origin?.length !== 1 || origin[0] !== site.origin))) {
      return fail(res, 403, 'Toegang geweier.');
    }
    const asset = assets.get(req.url);
    if (req.method === 'GET' && asset) {
      const [file, type] = asset;
      const content = await readFile(new URL('./web/' + file, import.meta.url));
      res.writeHead(200, { 'Content-Type': type + '; charset=utf-8' });
      return res.end(content);
    }
    const status = req.method === 'GET' && req.url === '/api/status';
    const submit = req.method === 'POST' && req.url === '/api/chat';
    if (!status && !submit) return fail(res, 404, 'Nie gevind nie.');

    const auth = Buffer.from(authorization?.length === 1 ? authorization[0] : '');
    if (auth.length !== expected.length || !timingSafeEqual(auth, expected)) {
      return fail(res, 401, 'Maak die jongste skakel oop.');
    }
    if (status) return send(res, 200, routes);
    if (active) return fail(res, 429, 'Wag vir die vorige antwoord.');

    const controller = new AbortController();
    active = controller;
    const abort = () => controller.abort();
    res.once('close', abort);
    let timer;
    try {
      const body = await readChat(req, res);
      if (!body || controller.signal.aborted) return;
      const { route, messages } = body;
      if (!routes[route]) return fail(res, 503, 'Dié model is nie beskikbaar nie.');
      timer = setTimeout(() => {
        abort();
        fail(res, 504, 'Die antwoord het te lank geneem.');
      }, chatTimeout).unref();
      const answer = await chat(route, messages, { signal: controller.signal });
      if (controller.signal.aborted) return;
      if (typeof answer !== 'string' || Buffer.byteLength(answer) > maxReply ||
          !answer.isWellFormed() || !answer.trim()) {
        return fail(res, 502, 'Geen geldige antwoord ontvang nie.');
      }
      send(res, 200, { answer, route });
    } catch (err) {
      if (!controller.signal.aborted) fail(res, 502, explanations.get(err?.code) ?? 'Kon nie ’n antwoord kry nie.');
    } finally {
      // A cancelled provider must settle before admitting another model call.
      clearTimeout(timer);
      res.off('close', abort);
      active = undefined;
    }
  }

  const server = createServer({
    headersTimeout: 10_000,
    requestTimeout: 15_000,
    connectionsCheckingInterval: 1000,
  }, (req, res) => {
    handle(req, res).catch(() => fail(res, 500, 'Die poort kon nie die versoek voltooi nie.'));
  });
  server.listen(port, loopback);
  await once(server, 'listening');
  site ??= new URL('http://' + loopback + ':' + server.address().port);
  const url = site.origin + '/#k=' + token;
  async function close() {
    active?.abort();
    await new Promise(resolve => {
      server.close(resolve);
      server.closeAllConnections();
    });
  }
  return { server, url, close };
}
