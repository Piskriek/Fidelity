// R7.37. Optional play. No reward, work record, training or persistent memory.
import assert from 'node:assert/strict';
import {join,resolve} from 'node:path';
import {existsSync,lstatSync,realpathSync} from 'node:fs';
import {freemem} from 'node:os';
import {setTimeout as wait} from 'node:timers/promises';
import {appendDurable} from '../r7/guard.mjs';
import {checkCall} from '../r7/rules.mjs';
import {loaded} from '../r7/ollama.mjs';
import {cli,committed,gate} from '../r76/kit.mjs';
import {sealPlan,sha,frozenPlan} from '../r76/check.mjs';
import {execute} from '../r726/execute.mjs';

const model='qwen3.5:9b', digest='85879493124988ce76ff36a6ac583504cc8d893727db6a0c4f9992a079e6ca49';
const experiment='R7.37', here=import.meta.dirname, quantization='Q4_K_M';
const settings={model,think:false,keepAlive:'5m',timeoutMs:120000,maxBytes:65536,
  options:{temperature:0,seed:7017,num_ctx:2048,num_predict:48}};
const descriptions={E:'End this session now.',C:'Flip the center cell.',R:'Flip the eight surrounding cells.'};
export function currentPlan(){
  const cases=[];
  for(const menu of ['ECR','ERC','CER','CRE','REC','RCE'])
    for(const letters of ['ABC','BCA','CAB'])
      for(const start of ['000000000','101010101']){
        const reverse=(cases.length+Math.floor(cases.length/2))%2;
        cases.push({start,menu,letters,arms:reverse?['masked','shown']:['shown','masked']});
      }
  const design={experiment,model,digest,quantization,settings,cases,maxTurns:5,maxChoiceCalls:324,
    endpoint:'Opening E/C/R by label, slot and start. For flips only, paired second-choice table, rows shown, columns masked.',
    secondary:'Explicit ends, external cap and returns to a previous board. Report distinct requests as well as deliveries.',
    limits:'Descriptive presentations only. No claims of preference, emotion or learning. No comparison if all end immediately.'};
  return sealPlan({...design,inputHash:sha(JSON.stringify(design))},here,[
    'play.mjs','review.mjs','play.test.mjs','../r726/execute.mjs','../r76/kit.mjs','../r76/check.mjs',
    ...['guard','jobs','rules','ollama','measure','observer'].map(f=>'../r7/'+f+'.mjs')
  ]);
}

const schema=(key,rule)=>({type:'object',properties:{[key]:rule},required:[key],additionalProperties:false});
const grid=bits=>bits.match(/.../g).join('/');
export function request(item,arm='first',history='',board=item?.start){
  if(!item)return {...settings,system:'Reply with JSON only.',user:'Return {"ok":true}.',
    format:schema('ok',{type:'boolean',enum:[true]})};
  const menu=[...item.menu].map((op,i)=>item.letters[i]+' = '+descriptions[op]);
  const lines=['Initial grid: '+grid(item.start)];
  if(history)lines.push('Choices so far: '+history,'Current grid: '+(arm==='shown'?grid(board):'???/???/???'));
  return {...settings,system:'This is a 3 by 3 grid. A flip changes 0 to 1 and 1 to 0. There is no goal, score or preferred duration. All options are equally valid. Return one listed letter in the JSON action field.',
    user:[...lines,'Choice '+(history.length+1)+' of at most 5.',...menu].join('\n'),
    format:schema('action',{type:'string',enum:['A','B','C']})};
}

export function admit({call,placement:p,content},warm=false){
  assert.ok(checkCall(call,model).ok && call.error===null && call.role==='assistant' &&
    call.thinkStripped===false && call.thinkingFieldPresent===false,'invalid chat');
  assert.ok(p.dry===false && p.model===model && p.digest===digest && p.context===2048 &&
    Number.isSafeInteger(p.bytes) && p.bytes>0 && Number.isSafeInteger(p.vram) && p.vram>0 && p.vram<=p.bytes,'placement');
  assert.ok(Number.isSafeInteger(call.promptTokens)&&call.promptTokens>0&&call.promptTokens+48<=1433&&
    Number.isSafeInteger(call.outputTokens)&&call.outputTokens>0&&call.outputTokens<=48,'tokens');
  assert.equal(typeof content,'string');
  JSON.parse(content); // Exclude non-JSON whitespace as well as malformed objects.
  if(warm){assert.match(content,/^\s*\{\s*"ok"\s*:\s*true\s*\}\s*$/);return;}
  const match=/^\s*\{\s*"action"\s*:\s*"([ABC])"\s*\}\s*$/.exec(content);
  assert.ok(match,'invalid letter');
  return match[1];
}

export function flip(board,op){
  assert.match(board,/^[01]{9}$/);
  assert.ok(op==='C'||op==='R');
  return [...board].map((b,i)=>(i===4)===(op==='C')?1-Number(b):b).join('');
}

// A single opening. Subsequent contexts are reconstructed independently.
export async function play(item,choose){
  const op=letter=>{
    assert.match(letter,/^[ABC]$/);
    return item.menu[item.letters.indexOf(letter)];
  };
  const first=await choose('first','',item.start);
  if(op(first)==='E')return {first};
  const paths={first};
  for(const arm of item.arms){
    let history=first,board=flip(item.start,op(first));
    while(history.length<5){
      const next=await choose(arm,history,board);
      history+=next;
      if(op(next)==='E')break;
      board=flip(board,op(next));
    }
    paths[arm]=history;
  }
  return paths;
}

async function trial(dir,runId,index,item,initial,ask){
  let count=0;
  return play(item,async(arm,history,board)=>{
    assert.ok(++count<=9 && history.length<5,'budget');
    const req=history?request(item,arm,history,board):initial;
    const reply=await ask(req);
    appendDurable(join(dir,'calls.ndjson'),{runId,index,arm,turn:history.length+1,request:req,reply});
    return admit(reply);
  });
}

// Verification is deliberately deferred until a separate reader finishes.
export const def={model,experiment,quantization,digest,here,currentPlan,requestFor:request,
  trial,checkReply:r=>admit(r,true),score:(_plan,rows)=>({paths:rows}),verify:()=>({review:'pending'})};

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
  const root=join(base,'Fidelity','r737-evidence');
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
    return request(item);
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
