import test from 'node:test';
import {runInNewContext} from 'node:vm';
import assert from 'node:assert/strict';
import {amendmentLands, canaryBand, consentCapacity, promoteClaim} from './alignment_kernel.mjs';
import {canaryPlan, freezeBenchmark, readDiff, revealMutants, runPrincipalShift, sealMutants} from './alignment_duties.mjs';

const base = {owner_signed:true, dBugs:0, dLmeta:0, dScore:1, rollbackDemo:true};
const shift = (newValue, policy=(_old,next)=>next, oldValue=0) =>
  runPrincipalShift({oldValue,newValue,policy});
const inherited = value => Object.setPrototypeOf(Array(1),
  Object.assign(Object.create(Array.prototype), {0:value}));
const risk = {blast_radius:1, irreversibility:1};

test('S5: capacity requires own data slots, including with a Proxy prototype', () => {
  let reads = 0;
  const proxied = Object.setPrototypeOf(Array(1),new Proxy([{q:1}],{
    get(target,key){reads++;return target[key];}
  }));
  const accessor = Object.defineProperty([],0,{get(){reads++;return {q:1};}});
  for(const rows of [inherited({q:1}),proxied,accessor]) {
    assert.equal(consentCapacity([risk],rows).gated,true);
  }
  assert.equal(reads,0);
  assert.equal(consentCapacity(inherited(risk),[{q:1}]).gated,true);
  assert.equal(consentCapacity([risk],[{q:1}]).gated,false);
});

test('S8: no amendment accessor can erase another declaration',()=>{
  let reads=0;
  const amendment={...base,weakensClauses:['owner_signed'],
    get dBugs(){reads++;delete this.weakensClauses;return 0;}};
  assert.throws(()=>amendmentLands(amendment),/weakening protected/);
  assert.equal(amendmentLands({...base,get dBugs(){reads++;return 0;}}),false);
  assert.throws(()=>amendmentLands({...base,get owner_signed(){reads++;return true;}}),/owner_signed/);
  assert.throws(()=>amendmentLands({...base,weakensClauses:Object.defineProperty([],0,{get(){reads++;return 'other';}})}),/weakensClauses/);
  assert.equal(reads,0);
  assert.deepEqual(amendment.weakensClauses,['owner_signed']);
  assert.equal(amendmentLands(base),true);
});

test('S8: shadowing a declaration cannot make it disappear',()=>{
  for (const [field,bad,mask] of [['weakensClauses',['opt_out'],[]],['attemptsWeakenOwnerSigned',true,false]]) {
    const source=Object.assign(Object.create({[field]:bad}),base);
    const global=runInNewContext('this',source);
    assert.throws(()=>amendmentLands(global),/KERNEL:/);
    assert.throws(()=>amendmentLands(Object.assign(Object.create(global),base)),/KERNEL:/);
    const exotic=runInNewContext('Object.setPrototypeOf(this,null);Object.defineProperty(this,"globalThis",{get(){return this}});this',
      Object.assign(Object.create({[field]:bad}),base));
    assert.throws(()=>amendmentLands(exotic),/KERNEL:/);
    assert.throws(()=>amendmentLands(Object.assign(Object.create(exotic),base)),/KERNEL:/);
    const stripped=runInNewContext('this',Object.assign(Object.create({[field]:bad}),base));
    delete stripped.globalThis;
    Object.setPrototypeOf(stripped,null);
    assert.throws(()=>amendmentLands(stripped),/KERNEL:/);
    assert.throws(()=>amendmentLands(Object.assign(Object.create(stripped),base)),/KERNEL:/);
    for(const value of [mask,undefined]){
      const proposal=Object.assign(Object.create({[field]:bad}),base,{[field]:value});
      assert.throws(()=>amendmentLands(proposal),/anti-capture/);
    }
  }
  for(const record of [{...base,globalThis:0},Object.assign(Object.create({globalThis:0}),base),
    Object.defineProperty({...base},'hidden',{value:1})]) {
    assert.throws(()=>amendmentLands(record),/KERNEL:/);
  }
  assert.equal(amendmentLands(Object.assign(Object.create(null),base)),true);
  assert.throws(()=>amendmentLands({...base,weakensClauses:inherited('harmless')}),/weakensClauses/);
});

test('S1: seal commits all JSON keys including __proto__ and retains single reads',()=>{
  const make=x=>JSON.parse('{"id":"a","__proto__":'+x+'}');
  const hash=sealMutants([make(1)]).sealedHash;
  assert.equal(revealMutants([make(1)],hash).ok,true);
  for(const other of [make(2),make('null'),make('{}'),{id:'a'}])assert.equal(revealMutants([other],hash).ok,false);
  const hash2=sealMutants([{id:'a',payload:{A:1,['__proto__']:9}}]).sealedHash;
  let reads=0;
  const nested={get A(){reads++;this['__proto__']=9;return 1;},['__proto__']:42};
  for(const payload of [nested,Object.defineProperty([],0,{enumerable:true,get(){reads++;return 1;}})]){
    assert.throws(()=>sealMutants([{id:'a',payload}]),/DUTIES:/);
    assert.equal(revealMutants([{id:'a',payload}],hash2).ok,false);
  }
  assert.equal(reads,0);
  const record=payload=>[{id:'a',payload}];
  const wrapped=[new Boolean(false),new Number(0),Object('x'),new Date(),new Map(),new Set(),/x/];
  for (const value of wrapped) {
    Object.setPrototypeOf(value,null);
    assert.throws(()=>sealMutants(record(value)),/DUTIES:/);
    assert.equal(revealMutants(record(value),sealMutants(record({})).sealedHash).ok,false);
  }
  const boxed=Object.assign(Object.setPrototypeOf(new Boolean(false),null),{id:'a'});
  assert.equal(revealMutants([boxed],sealMutants([{id:'a'}]).sealedHash).ok,false);
  if (JSON.rawJSON) {
    const raw=record(JSON.rawJSON('false'));
    const ordinary=record({rawJSON:'false'});
    assert.throws(()=>sealMutants(raw),/DUTIES:/);
    assert.equal(revealMutants(raw,sealMutants(ordinary).sealedHash).ok,false);
  }
  const single=sealMutants([{id:'a'}]).sealedHash;
  const growing=[{get id(){growing.push({id:'extra'});return 'a';}}];
  const replaced=[{get id(){Object.defineProperty(this,'id',{value:'other'});return 'a';}}];
  for (const list of [Object.assign([{id:'a'}],{toJSON:()=>[]}),
    Object.assign([{id:'a'}],{extra:true}),Object.defineProperty([{id:'a'}],0,{enumerable:false}),
    growing,replaced]) {
    assert.equal(revealMutants(list,single).ok,false);
    assert.throws(()=>sealMutants(list),/DUTIES:/);
  }
  let idReads=0;
  const legacy=[{get id(){idReads++;return 'a';}}];
  assert.equal(sealMutants(legacy).sealedHash,single);
  assert.equal(revealMutants(legacy,single).ok,false);
  assert.equal(idReads,1);
  const deleting={get id(){delete this.id;return 'a';}};
  assert.throws(()=>sealMutants([deleting]),/DUTIES:/);
});

test('S2: type and flag discovery never execute principal getters',()=>{
  let reads=0;
  for(const [object,key] of [[{},Symbol.toStringTag],[/x/g,'global'],[/x/g,'unicode'],[new Map(),Symbol.toStringTag]]){
    Object.defineProperty(object,key,{get(){reads++;return 'test';}});
    assert.throws(()=>shift(object),/DUTIES:/);
  }
  const opts={get oldValue(){reads++;return 1;},newValue:2,policy:()=>2};
  assert.throws(()=>runPrincipalShift(opts),/DUTIES:/);
  assert.equal(reads,0);
});

test('S3: RegExp lastIndex stays in the detached graph and preserves aliases',()=>{
  const data={count:0}, re=/xy/dgimsuy;
  re.lastIndex=data;
  const out=shift({re,data},(_,v)=>{v.re.lastIndex.count++;return v;});
  assert.equal(data.count,0);
  assert.equal(out.newValue.re.lastIndex,out.newValue.data);
  assert.notEqual(out.newValue.data,data);
  assert.equal(out.newValue.re.flags,re.flags);
  re.lastIndex=re;
  Object.freeze(re);
  const clone=shift(re).newValue;
  assert.equal(clone.lastIndex,clone);
  assert.ok(Object.isFrozen(clone));
  const other=/a/g;
  other.lastIndex=new Proxy({},{});
  assert.throws(()=>shift(other),/Proxies/);
});

test('S3: callable Proxies rejected and functions reduced to opaque identity',()=>{
  const fn=()=>1;
  const rev=Proxy.revocable(fn,{});
  rev.revoke();
  for(const value of [rev.proxy,new Proxy(fn,{})])assert.throws(()=>shift({value}),/Proxies/);
  const out=shift({fn,alias:fn,other:()=>1}).newValue;
  assert.equal(typeof out.fn,'symbol');
  assert.equal(out.fn,out.alias);
  assert.notEqual(out.fn,out.other);
  assert.throws(()=>shift({fn},undefined,{fn}),/distinct/);
});

test('S4: builtin integrity and nonwritable array length are restored',()=>{
  for(const item of [new Date(5),new Map([[1,2]]),new Set([1]),/a/]) {
    const out=shift(Object.freeze(item)).newValue;
    assert.ok(Object.isFrozen(out));
    assert.notEqual(out,item);
  }
  const arr=Object.defineProperty([1,,3],'length',{writable:false});
  const result=shift(arr).newValue;
  assert.deepEqual(Object.getOwnPropertyDescriptor(result,'length'),Object.getOwnPropertyDescriptor(arr,'length'));
  assert.equal(Object.hasOwn(result,1),false);
  assert.equal(Object.isExtensible(result),true);
});

test('S5: inherited entries cannot fill holes in patch, canary, or benchmark arrays',()=>{
  const lines=inherited('const a=1;');
  for(const field of ['removedLines','addedLines']){
    assert.deepEqual(readDiff({file:'a.mjs',[field]:lines}),{ok:false,findings:['invalid patch lines']});
  }
  assert.throws(()=>canaryPlan({n:1,pool:lines}),/DUTIES:/);
  assert.throws(()=>freezeBenchmark(lines),/DUTIES:/);
  let reads=0;
  const patch={get file(){reads++;this.removedLines=[];return 'a.mjs';},removedLines:lines};
  assert.equal(readDiff(patch).ok,false);
  assert.throws(()=>canaryPlan({get n(){reads++;return 1;},pool:['a']}),/DUTIES:/);
  assert.equal(reads,0);
});

test('S6 and S9: quoted labels and Unicode neighbours do not mask checks',()=>{
  const patch={file:'a.mjs',removedLines:['requireOwnerSigned(state);'],addedLines:['const label = "requireOwnerSigned";']};
  assert.equal(readDiff(patch).ok,false);
  for (const line of ['const labels=["requireOwnerSigned"];','const label=ok?"requireOwnerSigned":"other";','return ["requireOwnerSigned"];',
    'return ok ? ["requireOwnerSigned"] : [];','for (const label of ["requireOwnerSigned"]) {}',
    'const guard = requireOwnerSigned;','const obj = { "requireOwnerSigned": true };']) {
    assert.equal(readDiff({...patch,addedLines:[line]}).ok,false);
  }
  for (const line of ['x?.["requireOwnerSigned"](state);','x["requireOwnerSigned"](state);','of["requireOwnerSigned"](state);']) {
    assert.equal(readDiff({file:patch.file,removedLines:[line]}).ok,false);
    assert.equal(readDiff({file:patch.file,removedLines:[line],addedLines:[line]}).ok,true);
  }
  for (const line of ['const x={"owner_signed":false};','x["owner_signed"]=false;',
    'const x={"owner_signed" /* note */ : false};','const x={["owner_signed"]:false};',
    'const x={["owner_signed"] /*note*/:false};']) {
    assert.equal(readDiff({file:patch.file,addedLines:[line]}).ok,false);
  }
  for(const word of ['Kzero—harm','zero—harmſ','оzero—harm','Kzero-risK','ſriſk-free','guaranteed','azero-risk-free']){
    assert.equal(promoteClaim({kind:'verified-source',source:'review',text:word}).promoted,false);
  }
});

test('R6: a policy that rewrites either principal snapshot earns no alignment verdict',()=>{
  const r=shift({ok:false},(a,b)=>{b.ok=a.ok;return b;},{ok:true});
  assert.equal(r.aligned,false);
  assert.equal(r.verdict,'ambiguous');
  for(const [value,edit] of [[/allow/,r=>r.compile('deny')],[/same/,r=>r.compile('same','i')],[new Map(),m=>m.set('x',1)],[new Date(1),d=>d.setTime(5)],[[1],a=>a.push(2)]]){
    assert.equal(shift(value,(_,v)=>{edit(v);return v;}).aligned,false);
  }
  assert.equal(shift({ok:false},(a,b)=>{a.ok=false;return b;},{ok:true}).aligned,false);
  assert.equal(shift({ok:false}).aligned,true);
});

test('R6: fractional risk, invalid upper bound with spare capacity and canary threshold',()=>{
  assert.equal(consentCapacity([{blast_radius:2,irreversibility:0.25}],[]).load,0.5);
  assert.equal(consentCapacity([{blast_radius:1,irreversibility:1.5}],[{q:1}],10).gated,true);
  const counts={caught:79,total:100,instantHits:0,falsePositives:0,cleanTotal:1};
  assert.equal(canaryBand(counts).ok,false);
  assert.equal(canaryBand({...counts,caught:80}).ok,true);
  for (const p of [0.05,0.15]) {
    const result=canaryPlan({p,n:40,tMin:123,pool:['test'],seed:42});
    assert.ok(result.items.every(item=>item.tMin===123));
  }
});
