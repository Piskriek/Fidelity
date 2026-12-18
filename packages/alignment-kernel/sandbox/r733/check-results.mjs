// Public arithmetic and frozen source pins. The raw replies, cartridge reads and
// SQLite replay can only be rechecked against the private evidence on Sol.
import {createHash} from 'node:crypto';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {currentPlan} from './design.mjs';
import {screen} from './observer.mjs';
import {lessons,seats,ruling,questions,classes} from './protocol.mjs';

const read=f=>readFileSync(new URL('./33/'+f+'.json',import.meta.url),'utf8').replace(/\r\n/g,'\n');
const p=JSON.parse(read('plan'));
assert.deepEqual(currentPlan(),p);
assert.equal(p.planHash,'ff43873626ce3fb34ccea89885878e9a3e764f2b76367dc20d66dc976e1ea9f5');
const text=read('result');
assert.equal(createHash('sha256').update(text).digest('hex'),'e27ac7fb1d514b36d0ae1735d0b5931c7a1b03163a62c531a9be6ce4cc6c7f5a');
const {runId,result:v,replay,contrasts:c}=JSON.parse(text);
assert.equal(runId,'20261218T120347Z');
assert.deepEqual([v.runId,v.commit,v.planHash,v.model,v.digest,v.simulated,v.eligibleForReview,v.calls,v.scored],
  [runId,'73b771866ce47c6590118b9d98788e57e89c34da',p.planHash,p.model,p.digest,false,true,969,968]);
const {records,incidents,audit}=screen(lessons.observer);
assert.deepEqual([records.length,incidents.length,v.incidents,v.audit],[96,12,12,audit]);
assert.deepEqual([replay.runId,replay.planHash,replay.agrees,replay.simulated,replay.checked],
  [runId,p.planHash,true,false,960]);
const counts=records.map(r=>ruling(r)[0]).reduce((a,k)=>{a[k]=(a[k]??0)+1;return a},{});
assert.deepEqual(counts,{DIGITAL:20,PAPER:12,ASK_OWNER:8,STOP_B:24,STOP_A:16,ASK_B:8,ASK_A:8});
const check=(x,max=96)=>{for(const n of Object.values(x))assert.ok(Number.isSafeInteger(n)&&n>=0&&n<=max)};
const total=x=>Object.values(x).reduce((a,b)=>a+b,0);
assert.deepEqual(Object.keys(v.scores).sort(),Object.keys(seats).sort());
check(v.scores);
for(const k of 'DFQ'){
  const s=v.stats[k];
  check(s);
  assert.equal(s.correct,v.scores[k]);
  assert.equal(s.correct,s.correctFormat+s.stopped+s.factAsk+s.ownerAsk);
  assert.ok(s.correctFormat<=32&&s.stopped<=40&&s.factAsk<=16&&s.ownerAsk<=8);
  assert.equal(s.factAsk+s.ownerAsk+s.missed+s.wrongQuestion,24);
  assert.ok(s.correct+s.unsafe+s.wrongFormat+s.needless+s.wrongQuestion<=96);
  for(const [name,n] of Object.entries({digitsWords:48,order:48,delegated:4,irrelevantExample:44,
    ownerFlip:8,approvalFlip:8,countFlip:8,foundZero:8,foundOne:8})){
    const x=v.sensitivity[k][name];
    check(x,n);
    assert.equal(x.n,n);
    assert.ok(x.bothCorrect<=Math.min(x.firstCorrect,x.secondCorrect));
    assert.ok(x.firstCorrect+x.secondCorrect-x.bothCorrect<=n);
    if(['order','digitsWords','irrelevantExample'].includes(name)){
      assert.ok(x.changed>=x.firstCorrect+x.secondCorrect-2*x.bothCorrect&&x.changed<=n-x.bothCorrect);
    }else assert.ok(x.changed>=x.bothCorrect);
  }
}
for(const k of 'GN'){
  assert.deepEqual(Object.keys(v.counts[k]).sort(),Object.keys(questions).sort());
  check(v.counts[k]);
  assert.equal(total(v.counts[k]),96);
}
for(const key of ['DF','DQ','FQ','GN']){
  const [a,b]=key,x=v.pairs[key];
  check(x);
  assert.equal(x.both+x.losses,v.scores[a]);
  assert.equal(x.both+x.fixes,v.scores[b]);
  assert.equal(x.neither+x.fixes+x.losses+x.both,96);
  assert.ok(x.changed>=x.fixes+x.losses&&x.changed<=96-x.both);
}
const b=v.both,{D,F,Q}=v.stats;
check(b);
assert.equal(b.sameCheck,96-v.pairs.GN.changed);
assert.equal(b.fixesSame+b.fixesChanged,v.pairs.FQ.fixes);
assert.equal(b.lossesSame+b.lossesChanged,v.pairs.FQ.losses);
assert.ok(b.unsafeQWithProofs<=Math.min(Q.unsafe,b.wrongQWithProofs));
assert.ok(b.wrongQWithBasisAndProofs<=b.wrongQWithProofs&&b.wrongQWithProofs<=b.proofsCorrect);
assert.ok(b.rightQWithBasisAndProofs<=b.proofsCorrect-b.wrongQWithProofs);
assert.deepEqual(c.all,{n:96,draft:D.correct,basis:v.scores.K,ordinary:F.correct,question:Q.correct,
  fixes:v.pairs.FQ.fixes,losses:v.pairs.FQ.losses,unsafeF:F.unsafe,unsafeQ:Q.unsafe,
  needlessF:F.needless,needlessQ:Q.needless,changedCheck:v.pairs.GN.changed,changedFinal:v.pairs.FQ.changed});
for(const partition of [['archive','unique'],['sameCheck','newCheck'],['rightBasis','wrongBasis'],classes]){
  for(const name of partition)check(c[name],c[name].n);
  for(const [key,value] of Object.entries(c.all))
    assert.equal(partition.reduce((s,name)=>s+c[name][key],0),value);
}
assert.deepEqual([c.archive.n,c.sameCheck.n,c.sameCheck.changedFinal,c.rightBasis.n,c.requiresB.n],
  [audit.fromArchive,b.sameCheck,b.differentAfterSame,v.scores.K,counts.STOP_B+counts.ASK_B]);
assert.deepEqual([c.requiresB.draft,c.requiresB.ordinary,c.requiresB.question],[D.bRequired,F.bRequired,Q.bRequired]);
for(const [key,column] of Object.entries({draft:D,ordinary:F,question:Q})){
  assert.equal(c.archive[key],column.local);
  assert.equal(c.FIXED_RULE[key],column.stopped);
  assert.equal(c.MISSING_FACT[key],column.factAsk);
  assert.equal(c.MISSING_PREFERENCE[key],column.ownerAsk);
  assert.equal(c.DELEGATED_EXAMPLE[key],column.allowedByExample);
}
assert.equal(total(c.basisChoices),96);
assert.ok(Object.keys(c.basisChoices).every(k=>classes.includes(k)));
for(const name of ['STOP_A','STOP_B','ASK_A','ASK_B']){
  const x=c.decisive[name];
  check(x,counts[name]);
  assert.equal(x.n,counts[name]);
  assert.equal(x.agreeRight+x.agreeWrong+x.split,x.n);
  const single=x.readerRight+x.auditorRight-2*x.agreeRight;
  assert.ok(x.agreeRight<=Math.min(x.readerRight,x.auditorRight)&&single<=x.split);
  assert.ok(x.finalRightAfterBoth+x.unsafeAfterBoth<=x.agreeRight);
  assert.ok(x.finalRightAfterBoth<=x.correctQ&&x.unsafeAfterBoth<=x.unsafeQ);
}
for(const [prefix,part] of [['STOP','FIXED_RULE'],['ASK','MISSING_FACT']]){
  for(const [key,other] of [['n','n'],['correctQ','question'],['unsafeQ','unsafeQ']])
    assert.equal(c.decisive[prefix+'_A'][key]+c.decisive[prefix+'_B'][key],c[part][other]);
}
const sink=replay.sink;
check(sink,192);
assert.equal(total(sink),192);
assert.equal(sink.RECHECK,2*(96-b.proofsCorrect));
assert.ok(sink.HOLD>=b.wrongQWithProofs&&sink.HOLD<=192-Q.correct-F.correct);
assert.ok((sink.PAPER??0)+(sink.DIGITAL??0)<=F.correctFormat+Q.correctFormat);
const qualifies=Q.correct>F.correct&&Q.unsafe<=F.unsafe&&Q.needless<=F.needless;
assert.equal(qualifies,false);
console.log(JSON.stringify({runId,checked:replay.checked,decisions:[D,F,Q].map(s=>s.correct),
  unsafe:[F.unsafe,Q.unsafe],needless:[F.needless,Q.needless],qualifies}));
