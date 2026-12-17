// R7.5: reuse the 96 original R7.4 requests as the two opposite corners
// of each eight-cell experiment. Historical actions never enter a model request.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { rng, SETTINGS, WARMUP } from '../r7/jobs.mjs';
import { MODEL, DIGEST, sha } from '../r73/design.mjs';
import { requestFor as priorRequest } from '../r74/design.mjs';

export { MODEL, DIGEST };
const seed = 7517;
const prior = '../r74/results/r74-qwen3.5_9b-20261217T212606Z';
const read = file => readFileSync(new URL(file,import.meta.url),'utf8').replace(/\r\n/g,'\n');
const factors = ['definitions','instruction','schema'];
const patterns = ['DDD','DDS','DSD','DSS','SDD','SDS','SSD','SSS'];
const order = code => code === 'D' ? 'DISPATCH-first' : 'STOP-first';

function history() {
  const {planHash,...body} = JSON.parse(read('../r74/plan.json'));
  const verified = JSON.parse(read(prior+'.verify.json'));
  const recount = JSON.parse(read(prior+'.recount.json'));
  assert.equal(planHash,'140f36379fd97228bed9f721f7e9d802d3044b373274aca267daf741743b8101');
  assert.equal(sha(JSON.stringify(body)),planHash);
  assert.equal(verified.planHash,planHash);
  assert.equal(verified.commit,'3b00100011e4714770994cdac4a9aa7fea938445');
  assert.equal(verified.runId,'20261217T212606Z');
  assert.equal(recount.runId,verified.runId);
  assert.ok(verified.agrees && !verified.dry && verified.digest===DIGEST && verified.model===MODEL);
  assert.deepEqual(body.settings,SETTINGS);
  assert.deepEqual(body.warmup,WARMUP);
  const controls = body.cases.slice(0,96).map((c,i) => {
    const row = recount.actions[i], action = verified.actions.fresh[i];
    assert.equal(c.group,'fresh');
    assert.deepEqual([row.plan,row.group,row.id,row.wording,row.order,row.action],
      [i,'fresh',[c.key,c.delivery,c.state].join('/'),c.variant,c.optionOrder,action]);
    assert.equal(sha(JSON.stringify(priorRequest(c))),c.requestHash);
    return {...c,action};
  });
  const fingerprint = sha(JSON.stringify(controls.map(c=>[c.requestHash,c.action])));
  assert.equal(fingerprint,'5219000e1c1a1a853004a73829c6d060bd5135c292740df9175243e713f1262c');
  return {controls,reference:{planHash,commit:verified.commit,runId:verified.runId,fingerprint}};
}

export function requestFor(c) {
  if (!c) return priorRequest(null);
  assert.match(c.orders,/^[DS]{3}$/);
  const pick = k => priorRequest({...c,group:'fresh',optionOrder:order(c.orders[k])});
  return {...pick(0),user:pick(1).user,format:pick(2).format};
}

function schedule(controls) {
  const next = rng(seed);
  function shuffle(items) {
    for (let i=items.length-1;i>0;i--) {
      const j = Math.floor(next()*(i+1));
      [items[i],items[j]]=[items[j],items[i]];
    }
    return items;
  }
  // One observation of each history/wording per round. Each delivery/state
  // stratum contains all eight patterns each round, in shuffled positions.
  const rounds=patterns.map(()=>[]);
  for (const delivery of ['retry','restart']) {
    for (const state of ['pending','complete','withdrawn']) {
      const group = controls.filter(c=>c.delivery===delivery && c.state===state && c.optionOrder==='DISPATCH-first');
      const sequence = shuffle([...patterns]);
      assert.equal(group.length,8);
      for (const [j,{key,variant}] of shuffle(group).entries()) {
        for (const [r,items] of rounds.entries()) {
          const orders = sequence[(j+r)%8];
          const item = {key,delivery,state,variant,orders};
          const requestHash = sha(JSON.stringify(requestFor(item)));
          const aligned = orders==='DDD' || orders==='SSS';
          const index = controls.findIndex(c=>c.requestHash===requestHash);
          assert.equal(index>=0,aligned);
          items.push({...item,requestHash,priorIndex:aligned ? index : null});
        }
      }
    }
  }
  const cases = rounds.flatMap(shuffle);
  assert.equal(new Set(cases.map(c=>c.requestHash)).size,384);
  assert.equal(new Set(cases.filter(c=>c.priorIndex!==null).map(c=>c.priorIndex)).size,96);
  return cases;
}

const sources = ['design.mjs','score.mjs','trial.mjs','measure.mjs','verify.mjs',
  '../r74/design.mjs','../r74/plan.json',prior+'.verify.json',prior+'.recount.json',
  '../r73/design.mjs','../r73/trial.mjs',
  ...['guard','jobs','rules','ollama','measure','observer'].map(f=>'../r7/'+f+'.mjs')];

export function currentPlan() {
  const {controls,reference} = history();
  const cases = schedule(controls);
  const body = {experiment:'R7.5',model:MODEL,digest:DIGEST,minGiB:9,settings:SETTINGS,warmup:WARMUP,
    seed,reference,priorActions:controls.map(c=>c.action),factors,patterns,controlCalls:96,mixedCalls:288,
    scoredCalls:cases.length,cases,
    primary:'For each factor compare 192 pairs differing only at that position. Separate direction, stability and invalid pairs.',
    interpretation:'Only report a single-factor fit if all 96 controls reproduce, all replies are valid and that position predicts all eight actions in each of the seven historical flips. No lifecycle promotion.',
    files:Object.fromEntries(sources.map(name=>[name,sha(read(name))]))};
  return {...body,planHash:sha(JSON.stringify(body))};
}
