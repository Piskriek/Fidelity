import {test} from 'node:test';
import assert from 'node:assert/strict';
import http from 'node:http';
import {once} from 'node:events';
import {android,checkOllama,settings,modelChat} from './start.mjs';
import {createChat} from './model/adapters.mjs';

test('defaults, routes and opt-in boundaries',async()=>{
  const cfg={FIDELITY_SOL_CLOCK:'example/clock',FIDELITY_SOL_DIGEST:'e'.repeat(64)};
  const ordinary=settings([],cfg);
  assert.equal(ordinary.port,7369);
  assert.equal(!!ordinary.sol,false);
  await assert.rejects(modelChat(ordinary,cfg)('sol',[]),/Sol is af/);
  assert.equal(settings(['--sol'],cfg).sol,true);
  assert.equal(settings(['--portable','two words','--usb'],{}).portable,'two words');
  assert.equal(settings(['--origin','https://portal.example'],{}).origin,'https://portal.example');
  for(const args of [['--sol'],['--usb','--origin','https://portal.example'],['--origin','http://example'],['--port','0'],['--port','8080'],['--port','11434'],['--port','99999'],['--portable',''],['--host','0.0.0.0']]){
    assert.throws(()=>settings(args,{}));
  }
});
test('USB reserves without overriding and leaves a changed mapping alone',async()=>{
  for(const changed of [true,false]){
    const calls=[];
    const fake=async(...args)=>{
      calls.push(args);
      if(args[0]==='devices')return 'List of devices attached\nunit123\tdevice';
      if(args[3]==='--list')return 'UsbFfs tcp:7369 tcp:'+(changed?7000:7369);
    };
    const close=await android(7369,fake);
    await close();
    assert.deepEqual(calls[1],['-s','unit123','reverse','--no-rebind','tcp:7369','tcp:7369']);
    assert.equal(calls.some(c=>c.includes('--remove')),!changed);
  }
});
test('USB rejects missing, ambiguous, unauthorised or busy devices',async()=>{
  for(const rows of ['','x\tunauthorized','x\tdevice\ny\tdevice','x\toffline']){
    await assert.rejects(android(7369,async()=> 'List of devices attached\n'+rows));
  }
  const calls=[];
  await assert.rejects(android(7369,async(...args)=>{
    calls.push(args);
    if(args[0]==='devices')return 'List of devices attached\nx\tdevice';
    throw new Error('busy');
  }),/busy/);
  assert.equal(calls.length,2);
});
test('small tag must exist exactly once, be local and have a digest',async t=>{
  let models;
  const server=http.createServer((req,res)=>{
    assert.equal(req.url,'/api/tags'); assert.equal(req.method,'GET');
    res.end(JSON.stringify({models}));
  });
  server.listen(0,'127.0.0.1');await once(server,'listening');
  t.after(()=>server.close());
  const tag={name:'qwen3.5:0.8b',digest:'0'.repeat(64)};
  const run=()=>checkOllama(undefined,server.address().port);
  models=[tag];await run();
  for(const bad of [[],[tag,tag],[{...tag,digest:''}],[{...tag,remote_model:'other'}],[{...tag,remote_host:'elsewhere'}],null]){
    models=bad;await assert.rejects(run());
  }
});
test('model wire rejects excess turns before any handoff',async()=>{
  let dispatched=false;
  const talk=createChat({run(){dispatched=true;}});
  await assert.rejects(talk('sol',Array(9).fill({role:'user',content:'hi'})),{code:'bad-request'});
  assert.equal(dispatched,false);
});
