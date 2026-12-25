import assert from 'node:assert/strict';
import childProcess from 'node:child_process';
import crypto from 'node:crypto';
import { EventEmitter } from 'node:events';
import fs from 'node:fs';
import http from 'node:http';
import path from 'node:path';
import { Readable } from 'node:stream';
import test from 'node:test';
import { startPortable } from './portable.mjs';

const root = path.resolve('Qwen folder');
const model = 'qwen2.5-0.5b-instruct-q4_k_m.gguf';
const listener = '  TCP    127.0.0.1:8080    0.0.0.0:0    LISTENING    1234\r\n';
const windows = { skip: process.platform !== 'win32' || process.arch !== 'x64' };

// Never open user files, launch a binary or contact an existing listener.
function fixture(t, { build = 'b13418', corrupt = false, before = '', after = listener, status = 200, probe } = {}) {
  t.mock.method(fs.promises, 'readdir', async () => [
    { name: model, isFile: () => true },
    build ? { name: build, isDirectory: () => true } : { name: 'llama-server.exe', isFile: () => true },
  ]);
  t.mock.method(fs.promises, 'lstat', async () => ({ isFile: () => true }));
  t.mock.method(fs, 'createReadStream', () => Readable.from(['fixture']));
  if (!corrupt) t.mock.method(crypto, 'createHash', algorithm => {
    assert.equal(algorithm, 'sha256');
    return { update() {}, digest: () => '74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db' };
  });
  const child = Object.assign(new EventEmitter(), { pid: 1234, exitCode: null, signalCode: null });
  child.kill = t.mock.fn(() => {
    child.killed = true;
    queueMicrotask(() => child.emit('close', null));
    return true;
  });
  const spawn = t.mock.method(childProcess, 'spawn', () => child);
  t.mock.method(childProcess, 'execFile', (exe, args, options, done) => {
    assert.equal(path.basename(exe), 'netstat.exe');
    done(null, spawn.mock.callCount() ? after : before);
  });
  const get = t.mock.method(http, 'get', (options, receive) => {
    receive({ statusCode: status, destroy() {} });
    probe?.(child);
    return new EventEmitter();
  });
  return { child, spawn, get };
}

test('refuses empty or network paths, and hashes a corrupt model before spawning', async t => {
  const { spawn } = fixture(t, { corrupt: true });
  for (const invalid of [undefined, '', '  ', '\\\\share\\Qwen']) await assert.rejects(startPortable(invalid), /Qwen/);
  await assert.rejects(startPortable(root), /SHA-256/);
  assert.equal(spawn.mock.callCount(), 0);
});

test('an existing listener is left alone', windows, async t => {
  const { spawn, get } = fixture(t, { before: listener.replace('127.0.0.1', '0.0.0.0') });
  await assert.rejects(startPortable(root), /8080/);
  assert.equal(spawn.mock.callCount(), 0);
  assert.equal(get.mock.callCount(), 0);
});

test('a different PID winning the bind race receives no requests', windows, async t => {
  const { child, get } = fixture(t, { after: listener.replace('1234', '9999') });
  await assert.rejects(startPortable(root), /8080/);
  assert.equal(get.mock.callCount(), 0);
  assert.equal(child.kill.mock.callCount(), 1);
});

test('aborting during model loading reaps the child', windows, async t => {
  const controller = new AbortController();
  const { child, get } = fixture(t, { status: 503, probe: () => controller.abort() });
  await assert.rejects(startPortable(root, { signal: controller.signal }), { name: 'AbortError' });
  assert.equal(get.mock.callCount(), 1);
  assert.equal(child.kill.mock.callCount(), 1);
});

test('an early exit beats an apparently healthy response', windows, async t => {
  const { child } = fixture(t, {
    probe(server) {
      server.exitCode = 7;
      server.emit('close', 7);
    },
  });
  await assert.rejects(startPortable(root), /kode 7/);
  assert.equal(child.kill.mock.callCount(), 0);
});

test('a wildcard binding fails even with the correct PID', windows, async t => {
  const { child, get } = fixture(t, { after: listener.replace('127.0.0.1', '0.0.0.0') });
  await assert.rejects(startPortable(root), /8080/);
  assert.equal(get.mock.callCount(), 0);
  assert.equal(child.kill.mock.callCount(), 1);
});

for (const build of ['', 'b13418', 'cpu-' + 'a'.repeat(32)]) {
  test('starts offline and closes exactly once with ' + (build || 'side-by-side files'), windows, async t => {
    const { child, spawn, get } = fixture(t, { build });
    const portable = await startPortable(root);
    const [exe, args, options] = spawn.mock.calls[0].arguments;
    assert.equal(exe, path.join(root, build, 'llama-server.exe'));
    assert.deepEqual(args, [
      '-m', path.join(root, model), '--offline', '--host', '127.0.0.1', '--port', '8080', '--alias', 'qwen-local',
      '-t', '2', '-ngl', '0', '-c', '4096', '-np', '1',
    ]);
    assert.equal(options.windowsHide, true);
    const [{ host, port, path: route, agent }] = get.mock.calls[0].arguments;
    assert.deepEqual([host, port, route, agent], ['127.0.0.1', '8080', '/health', false]);
    await Promise.all([portable.close(), portable.close(), portable.exited]);
    assert.equal(child.kill.mock.callCount(), 1);
  });
}
