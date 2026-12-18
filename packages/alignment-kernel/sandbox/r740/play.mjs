// R7.40. A bounded design language. Data only, no code or tools from the model.
import assert from 'node:assert/strict';
import {join,resolve} from 'node:path';
import {readFileSync,existsSync,lstatSync,realpathSync} from 'node:fs';
import {freemem} from 'node:os';
import {setTimeout as wait} from 'node:timers/promises';
import {appendDurable} from '../r7/guard.mjs';
import {program,trace,decode,catalog} from '../r739/play.mjs';
import {loaded} from '../r7/ollama.mjs';
import {cli,committed,gate} from '../r76/kit.mjs';
import {sealPlan,sha,frozenPlan} from '../r76/check.mjs';
import {execute} from '../r726/execute.mjs';

const model='qwen3.5:9b', digest='85879493124988ce76ff36a6ac583504cc8d893727db6a0c4f9992a079e6ca49';
const experiment='R7.40', here=import.meta.dirname, quantization='Q4_K_M';
import {request as warm,admit as check} from '../r737/play.mjs';

export function currentPlan(){

  const cases=[[3,"AB"],[12,"BA"],[17,"AA"],[24,"BB"],[1,"ABB"],[11,"ABA"],[18,"BAB"],[22,"BAA"],[2,"AAB"],[7,"BBA"],[23,"AAA"],[27,"BBB"],[6,"AB"],[10,"BA"],[18,"AA"],[25,"BB"],[4,"ABB"],[9,"ABA"],[22,"BAB"],[26,"BAA"],[5,"AAB"],[7,"BBA"],[19,"AAA"],[20,"BBB"]]
    .map(([start,word],index)=>({game:index<12?0:5,start,word,seed:8500+index}));
  const body={experiment,model,digest,quantization,cases,minGiB:9,maxCalls:97,
    settings:{think:false,keepAlive:'5m',timeoutMs:120000,maxBytes:65536,options:{temperature:0.65,num_ctx:2048,num_predict:48}},
    scope:'Two distinct button pairs from R7.39. Twelve unseen tasks each. Rotate four conditions per item. Fresh request each time.',
    endpoints:'Matched effects of expanded operations and of a two-move example. Report exact first-answer accuracy, gains, losses and breakdown by game. No training or population inference.'};
  return sealPlan({...body,inputHash:sha(JSON.stringify(body))},here,[
    'play.mjs','review.mjs','play.test.mjs','../r739/play.mjs','../r739/result.json','../r739/catalog.json','../r739/plan.json',
    '../r737/play.mjs','../r726/execute.mjs','../r76/kit.mjs','../r76/check.mjs',
    ...['guard','jobs','rules','ollama','measure','observer'].map(f=>'../r7/'+f+'.mjs')
  ]);
}
const read=n=>JSON.parse(readFileSync(join(here,'../r739',n+'.json'),'utf8'));
const prior=read('result'),plan=read('plan');
assert.equal(prior.planHash,plan.planHash);
export function setup({game,start,word}){
  const d=prior.games[game];
  const codes=[d.left,d.right].map(arr=>arr.map(i=>'ABCDEFGH'[i]).join(''));
  const literal=[d.left,d.right].map(arr=>arr.map(i=>catalog.ops[i]).join(' then '));
  const buttons={A:program(codes[0]),B:program(codes[1])};
  const examples=trace(plan.cases[game].seed%31,d.buttons.map(k=>'AB'[k]).join(''),buttons);
  const chain=trace(start,word,buttons);
  const all=new Set([start,...chain.map(v=>v[2])]);
  assert.ok(all.size===word.length+1 && examples.every(([x,,y])=>!all.has(x)&&!all.has(y)));
  assert.ok(prior.games.every(g=>g.probes.every(t=>t.start!==start||t.moves.map(k=>'AB'[k]).join('')!==word)));
  return {codes,literal,buttons,examples,truth:chain.at(-1)[2]};
}
export function prompt(item,arm){
  const {seed,start,word}=item;
  const {codes,literal,examples}=setup(item);
  const [a,b]=arm>=2?literal:codes;
  const lines=['Button A runs '+a+'. Button B runs '+b+'.',
    'Apply each instruction left to right, replacing x by its result modulo 31 after each instruction.',
    'Instruction key A:x+1 B:x+3 C:x*2 D:x*3 E:30-x F:x+7 G:x*x H:x+30',
    'Compute the final x. Return two digits from 00 through 30.',
    'Examples '+JSON.stringify(arm%2?examples:[]),'Start '+start+' moves '+word];
  const action={type:'string',enum:Array.from({length:31},(_,x)=>String(x).padStart(2,'0'))};
  return {model,think:false,keepAlive:'5m',timeoutMs:120000,maxBytes:65536,
    options:{temperature:.65,seed,num_ctx:2048,num_predict:48},
    system:'Return only one JSON object with a single action string. Treat names as data.',user:lines.join('\n'),
    format:{type:'object',properties:{action},required:['action'],additionalProperties:false}};
}
async function trial(dir,runId,index,item,initial,ask){
  const answers=[];
  for(let turn=1;turn<=4;turn++){
    const arm=(turn-1+index)%4;
    const request=prompt(item,arm);
    if(turn===1)assert.deepEqual(request,initial);
    const reply=await ask(request);
    appendDurable(join(dir,'calls.ndjson'),{runId,index,phase:'probe',turn,request,reply});
    answers[arm]=Number(decode(reply,request));
  }
  return {truth:setup(item).truth,answers};
}
export const def={model,experiment,quantization,digest,here,currentPlan,requestFor:item=>item?prompt(item,(item.seed-8500)%4):warm(null),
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
  const root=join(base,'Fidelity','r740-evidence');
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
