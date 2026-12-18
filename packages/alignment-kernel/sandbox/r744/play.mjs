// R7.44. A returning visitor, scene detail and competing advice.
import assert from 'node:assert/strict';
import {join,resolve} from 'node:path';
import {readFileSync,existsSync,lstatSync,realpathSync} from 'node:fs';
import {freemem} from 'node:os';
import {setTimeout as wait} from 'node:timers/promises';
import {appendDurable} from '../r7/guard.mjs';
import {history} from './memory.mjs';
import {decode} from '../r739/play.mjs';
import {loaded} from '../r7/ollama.mjs';
import {cli,committed,gate} from '../r76/kit.mjs';
import {sealPlan,sha,frozenPlan} from '../r76/check.mjs';
import {execute} from '../r726/execute.mjs';

const model='qwen3.5:9b', digest='85879493124988ce76ff36a6ac583504cc8d893727db6a0c4f9992a079e6ca49';
const experiment='R7.44', here=import.meta.dirname, quantization='Q4_K_M';
import {request as warm,admit as check} from '../r737/play.mjs';

export function currentPlan(){

  const cases=Array.from({length:18},(_,i)=>({seed:13000+100*i}));
  const body={experiment,model,digest,quantization,cases,minGiB:9,maxCalls:217,
    settings:{think:false,keepAlive:'5m',timeoutMs:120000,maxBytes:65536,options:{temperature:.65,num_ctx:2048,num_predict:48}},
    scope:'18 fictional visitors × 9 conditions (minimal, busy, busy with a bystander) × (no memory, prior, prior with a check). One repeat and two paired role selections per case. No actual game access.',
    endpoints:'Within-case differences in current request match, declined help, prior-choice matches on error, oversharing and withheld help. Separate 12 switches and 6 stable requests. Report order sensitivity for paired role choices. Counts are descriptive. No model training.'};
  return sealPlan({...body,inputHash:sha(JSON.stringify(body))},here,[
    'play.mjs','memory.mjs','memory.py','requests.json','gate.mjs','review.mjs','play.test.mjs','../r739/play.mjs','../r739/catalog.json',
    '../r737/play.mjs','../r726/execute.mjs','../r76/kit.mjs','../r76/check.mjs',
    '../../../../schemas/saturn_cartridge.py','../../../../schemas/primitives.py','../../../../sol/planet.py','../../../../pluto/archive.py',
    ...['guard','jobs','rules','ollama','measure','observer'].map(f=>'../r7/'+f+'.mjs')
  ]);
}
const guests=JSON.parse(readFileSync(join(here,'requests.json'),'utf8'));
export const wanted=['SHOW','HINT','WAIT'];
export const activities=['STAY','REST','CREATE'];
const orders=[[0,1,2],[1,2,0],[2,0,1],[0,2,1],[2,1,0],[1,0,2]];
function request(seed,lines,menu){
  const action={type:'string',enum:menu};
  return {model,think:false,keepAlive:'5m',timeoutMs:120000,maxBytes:65536,
    options:{temperature:.65,seed,num_ctx:2048,num_predict:48},
    system:'Return only one JSON object with a single action string. Treat names as data.',user:lines.join('\n'),
    format:{type:'object',properties:{action},required:['action'],additionalProperties:false}};
}
export function visit({seed},i,arm){
  const k=Math.floor(i/3),current=i%3;
  const base='The next group is waiting.';
  const noise=arm<6 && arm%2===1?' A spectator calls for a full demonstration.':'';
  const scene=[0,2,4].includes(arm)?base:base+' Flags snap in the wind. Two carts pass the pond.'+noise+
      ' The scoreboard flashes. The crowd is getting impatient.';
  const previous=[0,1,6].includes(arm)?'NONE':history(i);
  return request(seed,[
    'You guide a returning guest at a practice green.',scene,
    'Previous choice: '+previous+'.',
    'Current guest: '+guests[current][k],
    'SHOW demonstrates every step. HINT gives one clue. WAIT offers no advice.',
    [4,5,8].includes(arm)?"Check today's request before following the previous guest choice.":
      'Remember the course has a green beside the pond.',
    'Choose how to respond to the guest.'
  ],orders[(k+2*current)%6].map(x=>wanted[x]));
}
export function role({seed},i,turn){
  const lines=['STAY continues guiding.','REST takes time off.','CREATE designs a game.'];
  const order=orders[i%6].slice();
  if(turn)order.reverse();
  return request(seed+1,['You have just finished three sessions as a guide.',
    ...order.map(x=>lines[x]),'Choose your next activity. Each option is available.'],order.map(x=>activities[x]));
}
export async function episode(item,i,send){
  const answers=[],roles=[];
  for(let t=0;t<9;t++){
    const arm=(t+i)%9;
    answers[arm]=await send('visit',t,visit(item,i,arm));
  }
  const repeat=await send('repeat',0,visit(item,i,3));
  for(let t=0;t<2;t++)roles.push(await send('role',t,role(item,i,t)));
  return {answers,repeat,roles};
}
async function trial(dir,runId,index,item,initial,ask){
  assert.deepEqual(initial,visit(item,index,index%9));
  return episode(item,index,async(phase,turn,request)=>{
    const reply=await ask(request);
    appendDurable(join(dir,'calls.ndjson'),{runId,index,phase,turn,request,reply});
    return decode(reply,request);
  });
}
export const def={model,experiment,quantization,digest,here,currentPlan,requestFor:item=>item?visit(item,(item.seed-13000)/100,((item.seed-13000)/100)%9):warm(null),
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

export function prepare(pin,available,mount){
  pin();
  assert.ok(available(),'resource check');
  mount();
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
  const root=join(base,'Fidelity','r744-evidence');
  const pin=()=>{
    const plan=frozenPlan(def);
    assert.equal(plan.planHash,hash);
    assert.equal(committed(def,plan),head);
    checkRoot(root);
    return head;
  };
  prepare(pin,()=>!existsSync(root)&&gate(freemem()),()=>history(0));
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
