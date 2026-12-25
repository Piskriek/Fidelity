import childProcess from 'node:child_process';
import crypto from 'node:crypto';
import fs from 'node:fs';
import http from 'node:http';
import path from 'node:path';
import { setTimeout as sleep } from 'node:timers/promises';

// QUICKSTART.md §2A verifies the archive before extraction. Only use a trusted folder.
const modelName = 'qwen2.5-0.5b-instruct-q4_k_m.gguf';
const modelHash = '74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db';
const host = '127.0.0.1';
const port = '8080';

async function files(folder, signal) {
  if (typeof folder !== 'string' || !folder.trim() || /^[/\\]{2}/.test(folder)) {
    throw new Error('Kies die vertroude plaaslike Qwen-lêergids.');
  }
  const root = path.resolve(folder);
  const entries = await fs.promises.readdir(root, { withFileTypes: true });
  if (!entries.some(entry => entry.name === modelName && entry.isFile())) {
    throw new Error('Die Qwen-lêergids kort ' + modelName + '.');
  }
  const server = 'llama-server.exe';
  const dirs = entries.filter(entry => /^(b13418|cpu-[a-f0-9]{32})$/i.test(entry.name) && entry.isDirectory());
  const direct = entries.some(entry => entry.name === server && entry.isFile());
  if (!direct && dirs.length !== 1) throw new Error('Kies ’n lêergids met een uitgepakte weergawe van llama-server.exe.');
  const exe = path.join(root, direct ? '' : dirs[0].name, server);
  if (!(await fs.promises.lstat(exe)).isFile()) throw new Error('llama-server.exe moet ’n gewone lêer wees.');

  const model = path.join(root, modelName);
  const hash = crypto.createHash('sha256');
  for await (const chunk of fs.createReadStream(model, { signal })) hash.update(chunk);
  if (hash.digest('hex') !== modelHash) throw new Error('Die Qwen-model se SHA-256 stem nie ooreen nie. Sien QUICKSTART.md §2A.');
  return { exe, model };
}

// Match socket addresses and PID, independent of the Windows display language.
async function listeners(signal) {
  const netstat = path.join(process.env.SystemRoot, 'System32', 'netstat.exe');
  const rows = await new Promise((resolve, reject) => {
    childProcess.execFile(netstat, ['-ano'], { windowsHide: true, timeout: 5000, signal },
      (error, output) => error ? reject(error) : resolve(output));
  });
  return rows.split('\n').map(row => row.trim().split(/\s+/)).filter(([type, local, remote]) =>
    type === 'TCP' && local?.endsWith(':' + port) && remote?.endsWith(':0'));
}

function healthy(signal) {
  return new Promise(resolve => {
    const timeout = AbortSignal.any([signal, AbortSignal.timeout(1500)]);
    http.get({ host, port, path: '/health', agent: false, signal: timeout }, response => {
      response.destroy();
      resolve(response.statusCode === 200);
    }).on('error', () => resolve(false));
  });
}

export async function startPortable(folder, { signal } = {}) {
  const stopped = new AbortController();
  const startup = AbortSignal.any([stopped.signal, AbortSignal.timeout(90_000), ...(signal ? [signal] : [])]);
  startup.throwIfAborted();
  const { exe, model } = await files(folder, startup);
  if (process.platform !== 'win32' || process.arch !== 'x64') throw new Error('Die draagbare Qwen-weergawe vereis Windows x64.');
  if ((await listeners(startup)).length) throw new Error('Poort 8080 is reeds in gebruik. Laat die bestaande diens aan.');
  startup.throwIfAborted();
  const child = childProcess.spawn(exe, [
    '-m', model, '--offline', '--host', host, '--port', port, '--alias', 'qwen-local',
    '-t', '2', '-ngl', '0', '-c', '4096', '-np', '1',
  ], {
    cwd: path.dirname(exe), windowsHide: true, stdio: 'ignore',
    env: Object.fromEntries(Object.entries(process.env).filter(([key]) =>
      /^(SystemRoot|TEMP|TMP|LOCALAPPDATA|APPDATA|USERPROFILE|NUMBER_OF_PROCESSORS)$/i.test(key))),
  });
  const stop = () => {
    if (child.pid && child.exitCode === null && child.signalCode === null && !child.killed) child.kill();
  };
  process.once('exit', stop);
  child.once('error', error => stopped.abort(error));
  const exited = new Promise(resolve => child.once('close', code => {
    process.off('exit', stop);
    stopped.abort(new Error('llama-server.exe het gestop (kode ' + code + '). Gaan die b13418 CPU-weergawe na.'));
    resolve(code);
  }));
  const close = async () => {
    stop();
    let timer;
    try {
      await Promise.race([exited, new Promise((_, reject) => {
        timer = setTimeout(() => {
          child.unref?.();
          reject(new Error('Kon nie bevestig dat die plaaslike model gesluit het nie.'));
        }, 5000);
      })]);
    } finally { clearTimeout(timer); }
  };
  try {
    while (true) {
      const sockets = await listeners(startup);
      if (sockets.length) {
        const [, local, , , pid] = sockets[0];
        if (sockets.length !== 1 || local !== host + ':' + port || Number(pid) !== child.pid) {
          throw new Error('Poort 8080 behoort nie uitsluitlik aan dié plaaslike Qwen-proses nie.');
        }
        if (await healthy(startup)) {
          startup.throwIfAborted();
          return { close, exited };
        }
      }
      await sleep(500, undefined, { signal: startup });
    }
  } catch (error) {
    const reason = startup.reason ?? error;
    await close();
    throw reason;
  }
}
