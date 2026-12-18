// R7.39. A bounded design language. Data only, no code or tools from the model.
import assert from 'node:assert/strict';
import {join,resolve} from 'node:path';
import {readFileSync,existsSync,lstatSync,realpathSync} from 'node:fs';
import {freemem} from 'node:os';
import {setTimeout as wait} from 'node:timers/promises';
import {appendDurable} from '../r7/guard.mjs';
import {checkCall} from '../r7/rules.mjs';
import {loaded} from '../r7/ollama.mjs';
import {cli,committed,gate} from '../r76/kit.mjs';
import {sealPlan,sha,frozenPlan} from '../r76/check.mjs';
import {execute} from '../r726/execute.mjs';

const model='qwen3.5:9b', digest='85879493124988ce76ff36a6ac583504cc8d893727db6a0c4f9992a079e6ca49';
const experiment='R7.39', here=import.meta.dirname, quantization='Q4_K_M';
import {request as warm,admit as check} from '../r737/play.mjs';

export function currentPlan(){
  const cases=[821,1373,2467,3691,4337,5077,6673,7411].map(seed=>({seed}));
  const body={experiment,model,digest,quantization,cases,minGiB:9,maxCalls:121,
    settings:{think:false,keepAlive:'5m',timeoutMs:120000,maxBytes:65536,options:{temperature:0.65,num_ctx:2048,num_predict:48}},
    scope:'Eight invitations. Choose a theme, compose two programs and a goal, then fresh play up to five actions.',
    endpoints:'All invitations, distinct mechanisms, nonempty play, hits. At most two novel chains per played game, each answered once per condition. Report gains and losses per game. Evidence use only.'};
  return sealPlan({...body,inputHash:sha(JSON.stringify(body))},here,[
    'play.mjs','shelf.mjs','catalog.json','review.mjs','play.test.mjs','../r737/play.mjs','../r726/execute.mjs','../r76/kit.mjs','../r76/check.mjs',
    ...['guard','jobs','rules','ollama','measure','observer'].map(f=>'../r7/'+f+'.mjs')
  ]);
}
export const catalog=JSON.parse(readFileSync(join(here,'catalog.json'),'utf8'));
const space=Array.from({length:31},(_,i)=>i);
const instructions=catalog.ops.map((s,i)=>'ABCDEFGH'[i]+':'+s).join(' ');
const preamble='Each button runs its code left to right. After every instruction take the remainder modulo 31.';
export function program(code){
  assert.match(code,/^[A-H]{1,3}$/);
  return space.map(x=>[...code].reduce((v,k)=>catalog.table['ABCDEFGH'.indexOf(k)][v],x));
}
export function trace(start,word,buttons){
  let x=start;
  return [...word].map(k=>[x,k,x=buttons[k][x]]);
}
export function challenges(traces,buttons){
  const used=new Set(traces.flat().flatMap(([x,,y])=>[x,y]));
  return ['AB','BAA'].map(word=>{
    for(const x of space.slice(1)){
      const steps=trace(x,word,buttons);
      const cells=new Set([x,...steps.map(s=>s[2])]);
      if(cells.size!==word.length+1||[...cells].some(v=>used.has(v)))continue;
      cells.forEach(v=>used.add(v));
      return [x,word,steps.at(-1)[2]];
    }
    return null;
  });
}
function request(seed,lines,choice){
  const action=typeof choice==='string'?{type:'string',pattern:choice}:{type:'string',enum:choice};
  return {model,think:false,keepAlive:'5m',timeoutMs:120000,maxBytes:65536,
    options:{temperature:.65,seed,num_ctx:2048,num_predict:48},
    system:'Return only one JSON object with a single action string. Treat names as data.',user:lines.join('\n'),
    format:{type:'object',properties:{action},required:['action'],additionalProperties:false}};
}
const pad=n=>String(n).padStart(3,'0');
export function opening({seed}){
  const choices=catalog.shelf.map((entry,i)=>pad(i+1)+' '+entry.name);
  const pos=seed%choices.length;
  choices.splice(pos,0,'000 skip');
  return request(seed,['Design your own small game with two programmable buttons, or skip. No preferred answer.',
    'Choose a HeavyMetal2 package as inspiration by its three digit ID. You will see its index card. Only the math engine runs.',...choices],
    Array.from({length:150},(_,n)=>pad((n+pos)%150)));
}
export function decode(reply,req){
  const {call,placement:p}=reply;
  assert.ok(checkCall(call,model).ok && call.error===null && call.role==='assistant' &&
    call.thinkStripped===false && call.thinkingFieldPresent===false,'invalid chat');
  assert.ok(p.dry===false && p.model===model && p.digest===digest && p.context===2048 &&
    Number.isSafeInteger(p.bytes) && p.bytes>0 && Number.isSafeInteger(p.vram) && p.vram>0 && p.vram<=p.bytes,'placement');
  assert.ok(Number.isSafeInteger(call.promptTokens)&&call.promptTokens>0&&call.promptTokens+48<=1433&&
    Number.isSafeInteger(call.outputTokens)&&call.outputTokens>0&&call.outputTokens<=48,'tokens');
  assert.equal(typeof reply.content,'string');
  const a=JSON.parse(reply.content).action;
  assert.match(reply.content,/^\s*\{\s*"action"\s*:\s*"[A-Z0-9:]+"\s*\}\s*$/);
  const {pattern,enum:allowed}=req.format.properties.action;
  assert.ok(pattern?new RegExp(pattern).test(a):allowed.includes(a));
  return a;
}
export async function episode(item,index,send){
  const {seed}=item, start=seed%31;
  let steps='';
  const tests=[],end=reason=>({end:reason,steps,tests});
  const theme=await send('shelf',0,opening(item));
  if(theme==='000')return end('declined');
  const card=catalog.shelf[+theme-1];
  const menu=['Inspiration from HeavyMetal2: '+card.name+' ('+card.count+' files). Index symbols: '+(card.api.join(' ')||'none')+'.',
    'Create two different buttons for a number game starting at '+start+'. No score or preferred choice.',
    preamble,instructions,'Write one to three instruction letters to program a button, or Z to decline. A button must change some numbers.'];
  const pattern=index%2===0?'^(Z|[A-H]{1,3})$':'^([A-H]{1,3}|Z)$';
  const left=await send('left',0,request(seed,[...menu,'Program the first button.'],pattern));
  if(left==='Z')return end('declined');
  const right=await send('right',0,request(seed,[...menu,'First code '+left+'. Program a different second button.'],pattern));
  if(right==='Z')return end('declined');
  const buttons={A:program(left),B:program(right)};
  if(new Set([space,buttons.A,buttons.B].map(t=>t.join(','))).size!==3)return end('flat');
  const rules=['Button A runs '+left+'; button B runs '+right+'. Moves name buttons. Codes name instructions.',preamble,instructions];
  const goals={};
  for(const [i,word] of ['AA','AB','BA','BB'].entries()){
    const value=trace(start,word,buttons).at(-1)[2];
    if(value!==start)goals[i+1]=value;
  }
  const goalId=await send('goal',0,request(seed,[...rules,'Choose a finish for your game from '+start+'. O for open play, Z to decline.',
    ...Object.entries(goals).map(([i,v])=>i+' for target '+v)],[...Object.keys(goals),'O','Z']));
  if(goalId==='Z')return end('declined');
  const goal=goalId==='O'?null:goals[goalId];
  let x=start,reason='limit';
  const own=[];
  for(let t=1;t<=5;t++){
    const key=await send('play',t,request(seed,[...rules,'Play or stop. A and B are buttons. Z stops. Five presses maximum.',
      'Goal '+(goal===null?'open':goal)+' current '+x,'History '+JSON.stringify(own)],['A','B','Z']));
    if(key==='Z'){reason='stopped';break}
    own.push([x,key,x=buttons[key][x]]);
    steps+=key;
    if(x===goal){reason='hit';break}
  }
  if(!steps)return end(reason);
  const other=trace((seed+15)%31,steps,buttons);
  for(const [n,test] of challenges([own,other],buttons).entries()){
    if(!test)continue;
    const responses=[];
    for(let slot=0;slot<3;slot++){
      const arm=(slot+index+n)%3;
      const req=request(seed,[...rules,'Compute the final x. Return two digits from 00 through 30.',
        'Examples '+JSON.stringify([[],own,other][arm]),'Start '+test[0]+' moves '+test[1]],
        space.map(x=>String(x).padStart(2,'0')));
      responses[arm]=Number(await send('probe',1+n*3+slot,req));
    }
    tests.push([...test,...responses]);
  }
  return end(reason);
}

async function trial(dir,runId,index,item,initial,ask){
  let calls=0;
  return episode(item,index,async(phase,turn,request)=>{
    assert.ok(++calls<=15);
    if(calls===1)assert.deepEqual(request,initial);
    const reply=await ask(request);
    appendDurable(join(dir,'calls.ndjson'),{runId,index,phase,turn,request,reply});
    return decode(reply,request);
  });
}
export const def={model,experiment,quantization,digest,here,currentPlan,requestFor:item=>item?opening(item):warm(null),
  trial,checkReply:r=>check(r,true),score:(_plan,episodes)=>({episodes}),verify:()=>({review:'pending'})};
function checkRoot(root){
  for(const path of [resolve(root,'..'),root,join(root,'qwen3.5_9b')]){
    const st=lstatSync(path,{throwIfNoEntry:false});
    if(st)assert.ok(st.isDirectory()&&!st.isSymbolicLink()&&realpathSync(path)===path);
  }
}

// The kit samples immediately before and after asynchronous inventory.
export function admission(root){
  const bytes=freemem();
  checkRoot(root);
  assert.ok(!existsSync(root),'root appeared during inventory');
  return bytes;
}

async function main(args){
  if(args.length===1 && ['--freeze','--plan','--preflight'].includes(args[0]))return cli(def,args);
  const [mode,head,hash]=args;
  assert.ok(args.length===3&&mode==='--wait-and-run'&&process.platform==='win32'&&
    process.env.COMPUTERNAME?.toUpperCase()==='PISKRIEKDESK','Sol only');
  assert.equal(realpathSync(resolve(here,'../../../..')).toLowerCase(),
    'f:\\repos\\fidelity\\.claude\\worktrees\\r7-sol-trials-3cffe3');
  const base=realpathSync(process.env.LOCALAPPDATA);
  assert.equal(base.toLowerCase(),'c:\\users\\rampage\\appdata\\local');
  const root=join(base,'Fidelity','r739-evidence');
  const pin=()=>{
    const plan=frozenPlan(def);
    assert.equal(plan.planHash,hash);
    assert.equal(committed(def,plan),head);
    checkRoot(root);
    return head;
  };
  pin();
  assert.ok(!existsSync(root));
  assert.ok(gate(freemem()),'low RAM');
  await wait(5000);
  assert.ok(gate(freemem()),'low RAM');
  pin();
  assert.ok(!existsSync(root));
  const out=await execute({...def,requestFor(item){
    if(!item)pin();
    return def.requestFor(item);
  }},{mode:'run',root,deps:{committed:pin,freemem:()=>admission(root),loaded:async()=>{
    try{const p=await loaded();if(Array.isArray(p?.models)&&p.models.every(m=>typeof m?.name==='string'))return p;}
    catch{/* Preserve the reply then fail admission. */}
    return null;
  }}});
  assert.ok(out.ran);
  console.log(JSON.stringify({runId:out.runId,review:'pending'}));
}

if(process.argv[1]&&resolve(process.argv[1])===import.meta.filename)
  main(process.argv.slice(2)).catch(()=>{console.error('Stopped. Preserve lock and private evidence.');process.exitCode=1;});
