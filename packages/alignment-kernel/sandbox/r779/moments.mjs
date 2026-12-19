// Exploratory memory index. Compare matched prompts, never infer a private experience.
// Keep changes in either direction and make every entry point back to its control.
export function moments(result){
 const pairs=[
  ['translate',0,1],['rehearse',1,2],['full',0,2],
  ['check_good',5,6],['check_bad',7,8],['check_peer',9,10],['return',11,12]
 ]
 const records=[]
 const needs=[[],[],[],[2],[],[4],[4],[4],[4],[3,4],[3,4],[],[10]]
 for(const [i,e] of result.events.entries()){
  const complete=t=>!!e.actions[t]&&needs[t].every(complete)
  const entry=t=>({index:13*i+t,shot:e.actions[t],cm:e.cm[t],holed:e.holes[t]})
  for(const [question,a,b] of pairs){
   const kind=b===12?'back':'away'
   const eligible=complete(a)&&complete(b)
   const gain=eligible?e.cm[a]-e.cm[b]:null
   const changed=eligible&&e.actions[a]!==e.actions[b]
   const status=!eligible?'missing':!changed?'unchanged':
     e.holes[b]&&!e.holes[a]?'new-hole':e.holes[a]&&!e.holes[b]?'lost-hole':
     gain>0?'closer':gain<0?'farther':'different-tie'
   const role=b>=6&&b<=10?'partner':'owner'
   records.push({key:e.kase+'/'+question,case:e.kase,condition:e.condition,green:kind,
    actor:e[role],question,role,before:entry(a),after:entry(b),status,gainCm:gain,
    source:role==='partner'?e.advice.find(x=>x.arm===question.slice(6).toUpperCase()).offer:
      b===12?e.packet:e.rule,
    sameActorOtherCondition:null,counterexample:null})
  }
 }
 for(const r of records){
  const related=records.filter(x=>x.question===r.question&&x.case!==r.case)
  r.sameActorOtherCondition=related.find(x=>x.actor===r.actor)?.key??null
  const opposite=related.filter(x=>r.gainCm*x.gainCm<0)
  r.counterexample=(opposite.find(x=>x.actor===r.actor)??opposite[0])?.key??null
 }
 return {source:'R7.79',status:'candidate',promotion:'none',records}
}
