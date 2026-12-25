// A single foreground portal. No background service or persistent pairing.
import { parseArgs, promisify } from 'node:util';
import http from 'node:http';
import { execFile, spawn } from 'node:child_process';
import { dirname, join, isAbsolute, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { createRequire } from 'node:module';
import { startServer } from './server.mjs';
import { startPortable } from './portable.mjs';
import { ChatError, createChat } from './model/adapters.mjs';

const usage = `Fidelity · Poort (Node 22+)
  node poort/start.mjs                         Ollama · qwen3.5:0.8b
  node poort/start.mjs --portable "MODEL_DIR"  Windows · llama.cpp + Qwen2.5
  --sol                 allow an explicit Sol turn (see README)
  --usb                 one already authorised Android device via adb
  --origin https://…    existing trusted HTTPS proxy preserving Host
  --port 7369           laptop port on 127.0.0.1
  Ctrl+C                close and invalidate the pairing link`;

export function settings(args, env) {
  let options;
  try {
    options = parseArgs({args, options: {
      help: {type: 'boolean'}, usb: {type:'boolean'}, sol: {type:'boolean'},
      origin: {type:'string'}, portable: {type:'string'}, port: {type:'string',default:'7369'},
    }}).values;
  } catch { throw new Error(usage); }
  if (options.help) return {help:true};
  const port = Number(options.port);
  if (!/^[1-9]\d{0,4}$/.test(options.port) || port < 1024 || port > 65535 ||
      port === 8080 || port === 11434 || options.portable === '' ||
      (options.usb && options.origin !== undefined)) throw new Error(usage);
  if (options.origin !== undefined) {
    const o = URL.canParse(options.origin) && new URL(options.origin);
    if (!o || o.protocol !== 'https:' || ![o.origin,o.origin+'/'].includes(options.origin)) throw new Error(usage);
  }
  if (options.sol && (!/^[a-f0-9]{64}$/.test(env.FIDELITY_SOL_DIGEST ?? '') ||
      !/^[a-z0-9][a-z0-9._-]{0,62}$/i.test(env.FIDELITY_SOL_HOST || 'fidelity-sol') ||
      !env.FIDELITY_SOL_CLOCK?.trim() || (env.FIDELITY_SSH_CONFIG && !isAbsolute(env.FIDELITY_SSH_CONFIG)))) {
    throw new Error('Stel eers die vertroude Sol-model en die Vallei se klok in. Sien README.md.');
  }
  return {...options,port};
}

// Reject a missing or cloud-backed Ollama tag before handing over any message.
export function checkOllama(signal, port=11434) {
  return new Promise((accept,reject)=>{
    const fail = ()=>reject(new ChatError('unreachable'));
    const req=http.get({
      host:'127.0.0.1',port,path:'/api/tags',signal:AbortSignal.any(
        [AbortSignal.timeout(5000),...(signal ? [signal] : [])]),
      agent:new http.Agent({keepAlive:false}),
    },res=>{
      let size=0;
      const parts=[];
      res.on('error',fail);
      if(res.statusCode!==200){res.destroy();return fail();}
      res.on('data',d=>{
        if((size+=d.length)>1048576){res.destroy();return fail();}
        parts.push(d);
      });
      res.on('end',()=>{
        try {
          const rows=JSON.parse(Buffer.concat(parts).toString()).models.filter(m=>m.name==='qwen3.5:0.8b');
          const [model]=rows;
          if(rows.length!==1 || model.remote_model || model.remote_host ||
              !/^[0-9a-f]{64}$/i.test(model.digest)) return reject(new ChatError('not-set-up'));
          accept();
        } catch { fail(); }
      });
    });
    req.on('error',fail);
  });
}

// This is a private, operator-selected SSH config, never supplied by the browser.
export function modelChat(options, env) {
  const config = env.FIDELITY_SSH_CONFIG;
  const run = (binary, argv, opts) => spawn(binary, config ? ['-F', config, ...argv] : argv, opts);
  const ask = createChat({run, env:{...env, FIDELITY_SMALL:options.portable ? 'llama' : 'ollama'}});
  return async (route, messages, opts) => {
    if (route === 'sol' && !options.sol) throw new Error('Sol is af.');
    if (route === 'small' && !options.portable) await checkOllama(opts?.signal);
    return ask(route, messages, opts);
  };
}

// Reserve one port for the entire USB session. ADB does not issue an ownership handle.
const execute = promisify(execFile);
async function adb(...args) {
  try {
    return (await execute('adb', args, {timeout:8000,windowsHide:true,maxBuffer:65536})).stdout.trim();
  } catch { throw new Error('ADB kon nie koppel nie. Kyk of een goedgekeurde Android-foon per USB gekoppel is.'); }
}
export async function android(port, run=adb) {
  const devices = (await run('devices')).split(/\r?\n/).slice(1).filter(Boolean);
  if (devices.length !== 1 || !/^[\w.-]+\s+device$/.test(devices[0])) {
    throw new Error('Koppel net een Android-foon wat reeds vir ADB goedgekeur is.');
  }
  const serial = devices[0].split(/\s/)[0];
  const reverse = (...args)=>run('-s',serial,'reverse',...args);
  const addr = 'tcp:'+port;
  await reverse('--no-rebind',addr,addr);
  return async () => {
    const ours = (await reverse('--list')).split(/\r?\n/).some(line=>line.trim().split(/\s+/).slice(-2).join(' ')===addr+' '+addr);
    if (ours) await reverse('--remove',addr);
  };
}

function printLink(url, qr) {
  console.log('Privaat koppelskakel vir hierdie sessie. Hou dit by jou.\n'+url);
  if (!qr || !process.stdout.isTTY) return;
  // Optional local renderer bundled by some Node distributions. Never send the link to a QR service.
  try {
    const lib = join(dirname(process.execPath),'node_modules/npm/node_modules/qrcode-terminal/lib/main.js');
    createRequire(import.meta.url)(lib).generate(url,{small:true},code=>console.log(code));
  } catch { console.log('Gebruik die skakel hierbo. Geen plaaslike QR-kode beskikbaar nie.'); }
}

async function main() {
  const opt = settings(process.argv.slice(2),process.env);
  if (opt.help) return console.log(usage);
  const controller = new AbortController();
  const {signal} = controller;
  for (const name of ['SIGINT','SIGTERM']) process.once(name,()=>controller.abort());
  let gateway, owned, remove;
  try {
    if (!opt.portable) {
      try { await checkOllama(signal); }
      catch { throw new Error('Klein is nie gereed nie. Begin die plaaslike Ollama met qwen3.5:0.8b of gebruik --portable. Sien README.md.'); }
    } else {
      console.log('Klein laai op die skootrekenaar…');
      owned = await startPortable(resolve(opt.portable), {signal});
      owned.exited.then(()=>{if(!signal.aborted){console.error('Die plaaslike model het gesluit.');process.exitCode=1;controller.abort();}});
    }
    signal.throwIfAborted();
    gateway = await startServer({chat:modelChat(opt,process.env),port:opt.port,origin:opt.origin,sol:!!opt.sol});
    if (opt.usb) remove = await android(opt.port);
    signal.throwIfAborted();
    console.log('Fidelity · Poort   |   Klein'+(opt.sol?' + Sol op versoek':'')+'   |   Ctrl+C sluit af');
    printLink(gateway.url, opt.usb || opt.origin);
    await new Promise(done=>signal.addEventListener('abort',done,{once:true}));
  } catch (error) {
    if (!signal.aborted) throw error;
  } finally {
    controller.abort();
    const closed = await Promise.allSettled([gateway?.close(), owned?.close(), remove?.()]);
    for (const item of closed) if (item.status === 'rejected') {
      console.error(item.reason.message);
      process.exitCode=1;
    }
  }
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  main().catch(error=>{
    console.error(error.code === 'EADDRINUSE' ? 'Daardie poort is besig. Kies ’n ander met --port.' : error.message);
    process.exitCode=1;
  });
}
