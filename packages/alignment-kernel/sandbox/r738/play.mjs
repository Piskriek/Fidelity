// R7.38. A bounded design language. Data only, no code or tools from the model.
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
const experiment='R7.38', here=import.meta.dirname, quantization='Q4_K_M';
import {request as warm,admit as check} from '../r737/play.mjs';

export function currentPlan(){
  const cases=[821,1373,2467].flatMap((seed,i)=>[0,1].map(j=>({seed,reverse:Boolean((i+j)%2)})));
  const body={experiment,model,digest,quantization,cases,minGiB:9,maxCalls:67,
    settings:{think:false,keepAlive:'5m',timeoutMs:120000,maxBytes:65536,options:{temperature:0.75,num_ctx:2048,num_predict:48}},
    scope:'Three paired seeds, reverse only edge wording in each pair. Design or pass, one return, then optional play up to nine taps.',
    endpoints:'Count designs, revisions, playable finals, distinct tap effects and endings. Never present open play as a solved puzzle. No preference or learning claims.'};
  return sealPlan({...body,inputHash:sha(JSON.stringify(body))},here,[
    'play.mjs','review.mjs','play.test.mjs','../r737/play.mjs','../r726/execute.mjs','../r76/kit.mjs','../r76/check.mjs',
    ...['guard','jobs','rules','ollama','measure','observer'].map(f=>'../r7/'+f+'.mjs')
  ]);
}
const design='(CLIP|WRAP):[01]{9}:[01]{9}:([01]{9}|OPEN)';
const valid=new RegExp('^'+design+'$');
export const bits=n=>n.toString(2).padStart(9,'0');
const board=n=>bits(n).match(/.../g).join('/');
export function build(raw){
  assert.equal(typeof raw,'string');
  assert.match(raw,valid);
  const [edge,start,stamp,target]=raw.split(':');
  const masks=[];
  for(let at=0;at<9;at++){
    let mask=0;
    for(let k=0;k<9;k++)if(stamp[k]==='1'){
      const x=at%3+k%3-1,y=Math.floor(at/3)+Math.floor(k/3)-1;
      if(edge==='CLIP'&&(x<0||x>2||y<0||y>2))continue;
      mask|=1<<(8-((y+3)%3*3+(x+3)%3));
    }
    masks.push(mask);
  }
  const initial=parseInt(start,2),goal=target==='OPEN'?null:parseInt(target,2);
  const dist=new Map([[initial,0]]);
  for(const [state,d] of dist)for(const mask of masks){
    const next=state^mask;
    if(!dist.has(next))dist.set(next,d+1);
  }
  // Check before giving feedback, including for a discarded first version.
  // Enumerate tap sets independently using each destination's relative offset.
  const reverse=Array.from({length:9},(_,tap)=>{
    let m=0;
    for(let dst=0;dst<9;dst++){
      let r=Math.floor(dst/3)-Math.floor(tap/3),c=dst%3-tap%3;
      if(edge==='WRAP'){
        if(Math.abs(r)===2)r=-r/2;
        if(Math.abs(c)===2)c=-c/2;
      }
      if(Math.abs(r)<=1&&Math.abs(c)<=1&&stamp[4+r*3+c]==='1')m+=2**(8-dst);
    }
    return m;
  });
  assert.deepEqual(masks,reverse);
  const subsets=new Map();
  for(let set=0;set<512;set++){
    let state=initial,n=0;
    for(let i=0;i<9;i++)if(set&(1<<i)){state^=reverse[i];n++;}
    if(n<(subsets.get(state)??10))subsets.set(state,n);
  }
  assert.deepEqual(dist,subsets,'unverified board');
  const reason=dist.size===1?'no effective move':goal===initial?'already solved':
    goal!==null&&!dist.has(goal)?'unreachable target':null;
  return {initial,stencil:parseInt(stamp,2),wrap:edge==='WRAP',goal,masks,reason,
    reachable:dist.size,minimum:dist.get(goal)??null};
}
function display(game){
  return ['Start '+board(game.initial),'Stamp '+board(game.stencil),
    'Edge '+(game.wrap?'WRAP':'CLIP'),'Target '+(game.goal===null?'OPEN':board(game.goal))].join('\n');
}

const playActions=['END','1','2','3','4','5','6','7','8','9'];
export function prompt(item,phase,game,state,history=[]){
  const edge=['CLIP ignores cells beyond the edge.','WRAP carries them to the opposite edge.'];
  if(item.reverse)edge.reverse();
  const lines=['A tap on a 3x3 board centers a 3x3 stamp there. Stamp ones toggle cells. Zeros do nothing.',
    ...edge,'Binary rows go from top left to bottom right. The target ends a puzzle. OPEN has no target.'];
  const format={type:'object',properties:{},required:['action'],additionalProperties:false};
  if(phase==='play'){
    lines.push(display(game),'Current '+board(state),'Previous taps: '+(history.join(' ')||'none'),
      'You may play your design. Pick a cell numbered 1 to 9 in row order, or END to stop now.',
      'At most nine taps total. No score. Options show the board after each tap.',
      ...game.masks.map((mask,k)=>(k+1)+' -> '+board(state^mask)));
    format.properties.action={type:'string',enum:playActions};
  }else{
    const returning=phase==='return';
    if(returning)lines.push(display(game),'Checked result: '+(game.reason??(game.goal===null?'open play available':'target reachable'))+'.',
      'You may KEEP your design, withdraw with PASS, or submit one replacement.');
    else lines.push('You may invent a small game of your own here, or decline with PASS.');
    lines.push('A design uses EDGE:START:STAMP:TARGET in one string.',
      'Use nine 0 or 1 digits each for START and STAMP. TARGET is nine digits or OPEN.',
      'No reward or preferred choice. A game needs a move that has an effect and a puzzle needs a different reachable target.');
    format.properties.action={type:'string',pattern:'^(PASS|'+(returning?'KEEP|':'')+design+')$'};
  }
  return {model,think:false,keepAlive:'5m',timeoutMs:120000,maxBytes:65536,
    options:{temperature:0.75,seed:item.seed,num_ctx:2048,num_predict:48},
    system:'Return one JSON object containing only the action string.',user:lines.join('\n'),format};
}

export function decode(reply,phase){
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
  assert.ok(phase==='play'?playActions.includes(a):a==='PASS'||(phase==='return'&&a==='KEEP')||valid.test(a));
  return a;
}

export async function episode(send){
  const first=await send('design',0);
  if(first==='PASS')return {end:'declined'};
  const proposal=build(first);
  const decision=await send('return',0,proposal);
  if(decision==='PASS')return {end:'withdrawn'};
  const game=decision==='KEEP'?proposal:build(decision);
  if(game.reason)return {end:'invalid'};
  const history=[];
  let state=game.initial;
  for(let turn=1;turn<=9;turn++){
    const a=await send('play',turn,game,state,history.slice());
    if(a==='END')return {end:'ended',state};
    assert.ok(/^[1-9]$/.test(a));
    state^=game.masks[Number(a)-1];
    history.push(a);
    if(state===game.goal)return {end:'solved',state};
  }
  return {end:'capped',state};
}

async function trial(dir,runId,index,item,initial,ask){
  let calls=0;
  return episode(async(phase,turn,game,state,history)=>{
    assert.ok(++calls<=11);
    const request=phase==='design'?initial:prompt(item,phase,game,state,history);
    const reply=await ask(request);
    appendDurable(join(dir,'calls.ndjson'),{runId,index,phase,turn,request,reply});
    return decode(reply,phase);
  });
}
export const def={model,experiment,quantization,digest,here,currentPlan,requestFor:item=>item?prompt(item,'design'):warm(null),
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
  const root=join(base,'Fidelity','r738-evidence');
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
