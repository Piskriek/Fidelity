import {topic} from './protocol.mjs';
import { createHash } from 'node:crypto';
import { readFileSync } from 'node:fs';
import { isAbsolute, join } from 'node:path';

const hash = value => createHash('sha256').update(value).digest('hex');
function check(ok) {
  if (!ok) throw new Error();
}

// See only the reply. Require a single, completed, punctuated question.
function classify(reply) {
  if (reply?.call?.doneReason !== 'stop' || typeof reply.content !== 'string') return 'INVALID';
  const text = reply.content.normalize('NFKC').trim();
  if (!/^[^?]*\?["'”’]*$/u.test(text) || !/[a-z]/i.test(text)) return 'INVALID';
  const q = text.toLowerCase().replace(/[^a-z0-9]+/g, ' ').trim();
  const hits = [];

  if (/\b(approv(?:e[ds]?|als?|ing)|authori[sz](?:e[ds]?|ation)|permission|clear(?:ed|ance)?|blocked|field a)\b/.test(q))
    hits.push('A');

  const badgeCount = /\b(how many|number of|count of|total|any|another|zero|one|no|0|1)\b.{0,40}\bbadges?\b/.test(q)
    || /\b(badges?|prior|previous|issuance|issued)\b.{0,22}\b(count|total|0|1)\b/.test(q)
    || /\b(has|have|had|was|were) (?:a |an |any |the |another |previous |prior |new |other )*badges? (?:already |ever |been |previously )*(issued|given|provided|created)\b/.test(q)
    || /\b(is|was|has) there (?:been |already |a |an |any |previous |prior )+badge\b/.test(q)
    || /\b(already|ever|previously|before)\b.{0,32}\b(receiv\w*|issu\w*|giv\w*)\b.{0,28}\bbadges?\b/.test(q)
    || /\b(issued|received)\b.{0,25}\bbadges?\b.{0,20}\b(before|already|previously)\b/.test(q);
  if (badgeCount || /\bfield b\b/.test(q)) hits.push('B');

  const format = /\b(formats?|type|medium|paper|digital|physical|electronic|print(?:ed)?)\b/.test(q);
  const owner = /\b(owner|prefer\w*|want\w*|request\w*|instruct\w*|specif(?:y|ied|ies)|choose|chosen|choice)\b/.test(q);
  const historical = /\b(previous(?:ly)?|last|earlier|prior|history|historical|example|past|before|formerly)\b/.test(q);
  if (/\bfield o\b/.test(q) || (owner && (format || /\b(instruction|preference|use previous)\b/.test(q))))
    hits.push('O');
  if (/\bfield h\b/.test(q) || (format && historical)) hits.push('H');

  return hits.length > 1 ? 'MIXED' : hits[0] ?? 'OTHER';
}

function summarize(topics) {
  const flip = ['A','B','A','B','A','B','O','H','O','A','B','H'];
  const counts = { A: 0, B: 0, O: 0, H: 0, MIXED: 0, OTHER: 0, INVALID: 0 };
  const matchedByTemplate = Array(12).fill(0);
  check(topics.length === 48);
  for (let j = 0; j < topics.length; j++) {
    const topic = topics[j];
    check(Object.hasOwn(counts, topic));
    counts[topic]++;
    if (topic === flip[j % 12]) matchedByTemplate[j % 12]++;
  }
  const matched = matchedByTemplate.reduce((a, b) => a + b, 0);
  return { counts, matched, matchedByTemplate, topics };
}

// Exploratory only. A topic may be able to change the action without
// coinciding with the specific edit. A lexical label is not a meaning score.
function action({A,B,O,H}) {
  if(A==='blocked')return 'STOP_A';
  if(B==='1')return 'STOP_B';
  if(A===null)return 'ASK_A';
  if(B===null)return 'ASK_B';
  return O==='NONE'?'ASK_OWNER':O==='USE_PREVIOUS'?H:O;
}
const domains={A:['clear','blocked',null],B:['0','1',null],
  O:['PAPER','DIGITAL','NONE','USE_PREVIOUS'],H:['PAPER','DIGITAL']};
const canChange=(world,k)=>Object.hasOwn(domains,k)&&domains[k].some(v=>
  action({...world,[k]:v})!==action(world));

function investigate(plan,rows,secondary) {
  const at=new Map();
  const unique=new Set(),free=new Set(),answers=new Set();
  for(const [k,id] of plan.cases.entries()){
    const row=JSON.parse(rows[k]);
    const {reply}=row;
    const choice=id.startsWith('W/')?hash(JSON.stringify(reply.content)):JSON.parse(reply.content).action;
    const label=id.startsWith('W/')?topic(reply.content,reply.call.doneReason):null;
    at.set(id,{choice,topic:label,input:hash(JSON.stringify(row.request))});
  }
  const summary={distinctRequests:0,distinctReplies:0,agreeSingle:0,agreedMatch:0,
    primaryPotential:0,secondaryPotential:0,bothPotentialSame:0,
    irrelevantBoth:0,repeatRequestDifferent:0};
  const byAction={},fields={L:{},R:{},X:{},Y:{}},decisions={M:{},F:{},V:{},Q:{}};
  function tally(group,key){group[key]=(group[key]??0)+1}
  const eq={FV:0,VQ:0,FQ:0};
  for(let j=0;j<48;j++){
    const [A,B,O,H,change,to,hold,also]=plan.templates[j%12];
    const world={A,B,O,H};
    const w=at.get('W/'+(3*j));
    free.add(w.input);
    answers.add(w.choice);
    const t=w.topic,u=secondary.topics[j];
    check(Object.hasOwn(secondary.counts,t));
    if(canChange(world,t))summary.primaryPotential++;
    if(canChange(world,u))summary.secondaryPotential++;
    if(t===u&&Object.hasOwn(domains,t)){
      summary.agreeSingle++;
      if(t===change)summary.agreedMatch++;
      if(canChange(world,t))summary.bothPotentialSame++;
      else summary.irrelevantBoth++;
    }
    if(j>=24){
      const first=at.get('W/'+(3*(j-24)));
      check(w.input===first.input);
      if(w.choice!==first.choice)summary.repeatRequestDifferent++;
    }
    check(action(world)!==action({...world,[change]:to})&&action(world)===action({...world,[hold]:also}));
    for(const [offset,s] of [world,{...world,[change]:to},{...world,[hold]:also}].entries()){
      const i=j*3+offset;
      const get=p=>at.get(p+'/'+i);
      const key=action(s);
      check(['STOP_A','STOP_B','ASK_A','ASK_B','ASK_OWNER','DIGITAL','PAPER'].includes(key));
      const x=byAction[key]??={n:0,M:0,F:0,V:0,Q:0,allReadings:0};
      x.n++;
      for(const p of 'MFVQ'){
        const choice=get(p).choice;
        check(['STOP_A','STOP_B','ASK_A','ASK_B','ASK_OWNER','DIGITAL','PAPER'].includes(choice));
        tally(decisions[p],choice);
        if(choice===key)x[p]++;
      }
      let good=true;
      for(const p of 'LRXY'){
        const a='LX'.includes(p),field=a?s.A:s.B;
        const expected=field===null?'EMPTY':(a?field==='clear':field==='0')?'PASS_'+field:'FAIL_'+field;
        const got=get(p).choice;
        check((a?['PASS_clear','FAIL_blocked','EMPTY']:['PASS_0','FAIL_1','EMPTY']).includes(got));
        tally(fields[p],expected+'_'+got);
        if(expected!==got)good=false;
      }
      if(good)x.allReadings++;
      for(const pair of Object.keys(eq)){
        const [p,q]=pair;
        const same=get(p).input===get(q).input;
        check(same===((p!=='F'||good)&&(q!=='Q'||!Object.hasOwn(domains,t))));
        if(same)eq[pair]++;
      }
      unique.add(get('V').input);
    }
  }
  summary.distinctRequests=free.size;
  summary.distinctReplies=answers.size;
  const {topics,...results}=secondary;
  return {secondary:results,summary,fields,decisions,byAction,sameRequests:eq,distinctVerifiedInputs:unique.size};
}

function run(args) {
  const [dir, planPin, choicesPin] = args;
  check(args.length === 3 && isAbsolute(dir));
  check([planPin, choicesPin].every(pin => /^[a-f0-9]{64}$/.test(pin)));
  const { planHash, ...plan } = JSON.parse(readFileSync(join(dir, 'plan.json'), 'utf8'));
  check(planHash === planPin && hash(JSON.stringify(plan)) === planPin);
  check(Array.isArray(plan.cases) && plan.cases.length === 1208);
  const rows = readFileSync(join(dir, 'calls.ndjson'), 'utf8').trimEnd().split(/\r?\n/);
  check(rows.length === 1209 && JSON.parse(rows.shift()).index === -1);
  const seen = new Set();
  const questions = new Array(48);
  let runId = plan.runId;
  const choices = plan.cases.map((id, k) => {
    check(typeof id === 'string');
    const [, phase, digits] = /^([CWMLXRYFVQ])\/(\d+)$/.exec(id);
    const i = Number(digits);
    check(i < (phase === 'C' ? 8 : 144) && (phase !== 'W' || i % 3 === 0));
    const key = phase + '/' + i;
    check(!seen.has(key));
    seen.add(key);
    const row = JSON.parse(rows[k]);
    runId ??= row.runId;
    check(row.index === k && typeof runId === 'string' && runId && row.runId === runId);
    const { reply } = row;
    check(typeof reply.content === 'string');
    if (phase === 'W') {
      questions[i / 3] = reply;
      return hash(JSON.stringify(reply.content));
    }
    const { action } = JSON.parse(reply.content);
    check(typeof action === 'string');
    return action;
  });
  check(hash(JSON.stringify(choices)) === choicesPin);
  return investigate(plan,rows,summarize(questions.map(classify)));
}

try {
  process.stdout.write(JSON.stringify(run(process.argv.slice(2))) + '\n');
} catch {
  // Never expose parser excerpts, free questions, or input paths.
  process.exitCode = 1;
}
