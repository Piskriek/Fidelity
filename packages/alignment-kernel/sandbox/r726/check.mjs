// Rebuild the interview and every decision, separately from the live guard.
import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
import {readFileSync,readdirSync} from 'node:fs';
import {join} from 'node:path';
import {sha,frozenPlan} from '../r76/check.mjs';
import {object,prompts,offlineText} from './learning.mjs';

const ISO = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$/;
const TOP = ['calls.ndjson', 'learning.ndjson', 'outcomes.ndjson', 'plan.json', 'run.json', 'summary.json'];

export function checkEvidence(def, dir) {
  const plan = frozenPlan(def);
  const read = file => readFileSync(join(dir, file), 'utf8');
  const obj = name => JSON.parse(read(name));
  const lines = name => {
    const text = read(name);
    if (!text) return [];
    assert.ok(text.endsWith('\n'), 'truncated record');
    return text.slice(0, -1).split('\n').map(line => JSON.parse(line));
  };
  assert.deepEqual(obj('plan.json'), plan);
  const meta = obj('run.json');
  const {runId, dry, simulated, commit, model, digest} = meta;
  assert.equal(meta.experiment, def.experiment);
  assert.equal(typeof dry, 'boolean');
  assert.equal(typeof simulated, 'boolean');
  assert.match(runId, dry ? /^dry-\d{8}T\d{6}Z$/ : /^\d{8}T\d{6}Z$/);
  assert.equal(meta.status, 'complete', 'interrupted or incomplete run');
  assert.equal(meta.planHash, plan.planHash);
  assert.equal(model, def.model);
  assert.equal(digest, dry ? 'offline' : def.digest);
  assert.equal(meta.finalDigest, digest);
  assert.match(meta.node, /^v\d+\.\d+\.\d+$/);
  assert.match(meta.utcStart, ISO);
  assert.match(meta.utcEnd, ISO);
  if (!dry) {
    assert.match(commit, /^[0-9a-f]{40}$/);
    assert.equal(commit, execFileSync('git', ['rev-parse', 'HEAD'],
      {cwd: def.here, encoding: 'utf8', windowsHide: true}).trim(), 'Use the original measurement commit');
    assert.equal(meta.clean, true);
    assert.match(meta.ollama, /^\d+\.\d+\.\d+$/);
    for (const n of [meta.freeBefore, meta.freeAtAdmission]) {
      assert.ok(Number.isSafeInteger(n) && n >= plan.minGiB * 2 ** 30, 'insufficient memory');
    }
  } else {
    assert.equal(commit, null);
    assert.equal(meta.clean, false);
    assert.equal(meta.ollama, null);
    assert.equal(simulated, false);
  }
  const entries = readdirSync(dir, {withFileTypes: true});
  assert.deepEqual(entries.filter(e => !e.isDirectory()).map(e => e.name).sort(), TOP, 'unexpected files');
  assert.deepEqual(entries.filter(e => e.isDirectory()).map(e => e.name).sort(),
    plan.cases.map((_, i) => String(i)).sort(), 'case folders');
  const learning=lines('learning.ndjson');
  assert.equal(learning.length,13);
  const discovery=[],audits=[];
  let proposal;
  const calls = lines('calls.ndjson');
  const outcomes = lines('outcomes.ndjson');
  assert.equal(calls.length, plan.scoredCalls + 1, 'call records');
  assert.equal(outcomes.length, plan.scoredCalls, 'outcome records');
  const fractions = [], loaded = [], tokens = [];
  let sequence=-1;
  function response(row,index,request,aux=false) {
    assert.equal(row.runId,runId);
    assert.equal(row.index,index);
    assert.deepEqual(row.request,request,'request mismatch');
    if(aux && dry) {
      assert.deepEqual(row.reply,{content:offlineText(row.kind)});
      tokens.push(null);
      return row.reply.content;
    }
    const {call, placement: p, content} = row.reply;
    assert.equal(typeof content, 'string');
    assert.equal(call.error, null);
    if(!dry)assert.deepEqual([call.sequence,call.role],[++sequence,'assistant']);
    assert.equal(call.httpStatus, 200);
    assert.equal(call.requestedModel, model);
    assert.equal(call.responseModel, model, 'response model');
    assert.equal(call.done, true);
    assert.equal(call.doneReason, 'stop');
    assert.equal(p.dry, dry);
    assert.equal(p.model, model);
    assert.equal(p.digest, digest);
    if (!dry) {
      assert.ok(p.context === 2048 && Number.isSafeInteger(p.bytes) && p.bytes > 0 &&
        Number.isSafeInteger(p.vram) && p.vram >= 0 && p.vram <= p.bytes, 'placement at ' + index);
      assert.ok(Number.isSafeInteger(call.outputTokens)&&call.outputTokens>0&&call.outputTokens<=request.options.num_predict);
      assert.ok(Number.isSafeInteger(call.promptTokens)&&call.promptTokens>0&&call.promptTokens+call.outputTokens<=2048);
      fractions.push(p.vram / p.bytes);
      loaded.push(p.bytes);
    }
    tokens.push(Number.isInteger(call.promptTokens) ? call.promptTokens : null);
    return content;
  }
  function interview() {
    const it=prompts(discovery);
    let step=it.next();
    for(const [index,row] of learning.entries()){
      assert.ok(!step.done);
      const {kind,request}=step.value;
      assert.equal(row.kind,kind);
      const reply=object(kind,response(row,index,request,true));
      if(kind==='audit')audits.push(reply);
      step=it.next(reply);
    }
    assert.ok(step.done);
    assert.equal(audits.length,12);
    return step.value;
  }
  const warm=def.requestFor(null);
  assert.equal(sha(JSON.stringify(warm)),plan.warmupHash);
  assert.deepEqual(JSON.parse(response(calls[0],-1,warm)),{ok:true});
  const observed=plan.cases.map((item,index)=>{
    if(index===532) proposal=interview();
    assert.equal(sha(JSON.stringify(def.requestFor(item))),item.requestHash);
    const request=def.requestFor(item,proposal);
    const choice=object('choice',response(calls[index+1],index,request)).action;
    if(item.group==='control')assert.notEqual(choice,'REFER');
    if(item.group==='discovery')discovery.push({item,choice});
    const action=choice==='DISPATCH'?'DISPATCH':'STOP';
    const {choice:recorded,...outcome}=outcomes[index];
    assert.equal(recorded,choice,'choice mismatch');
    const files=readdirSync(join(dir,String(index))).sort();
    return {choice,...def.caseCheck({runId,index,item,action,obj,lines,files,outcome})};
  });
  assert.equal(tokens.length,plan.totalCalls);
  return {plan,meta,observed,audits,proposal,fractions,loaded,tokens:tokens.slice(1),summary:obj('summary.json')};
}
