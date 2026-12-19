import fs from 'node:fs'
import {resolve,join} from 'node:path'
import {pathToFileURL} from 'node:url'
import {subjects,measure,render,rmse,codes} from './field.mjs'
import {refs,sample,sum,save,nearest} from './practice.mjs'

export const arms=Object.freeze(['fixed','copy','numeric','alone','feedback'])
const score=(a,b)=>({primary:rmse(a.d,b.d),extra:rmse(a.extra,b.extra),colour:rmse(a.palette,b.palette)})
export function evaluate(k,plan,site,picks,b){
  if(Object.keys(plan).some(key=>!['seed','palette','fixed','numeric','extra','target'].includes(key))||
    !['alone','feedback'].every(key=>Object.hasOwn(picks,key)))throw Error('unexpected selection data')
  const {palette,extra,seed,fixed,numeric}=plan
  if(fixed!=='222'||numeric!==nearest(site))throw Error('selection')
  const a={d:site.target,palette,extra},results={}
  for(const arm of arms){
    const code=arm==='copy'?null:arm==='fixed'?fixed:arm==='numeric'?numeric:picks[arm]
    if(arm!=='copy'&&!codes.includes(code))throw Error('no valid selection')
    const actual=code?measure(render(k,seed,code,palette)):a
    if(code&&rmse(actual.d,site.table[code])>1e-8)throw Error('renderer drift')
    results[arm]={code,practice:rmse(actual.d,a.d),...score(actual,b)}
  }
  return results
}
export function aggregate(rows){
  const out={}
  for(const arm of arms){
    out[arm]={}
    for(const field of ['practice','primary','extra','colour']){
      out[arm][field]=subjects.reduce((sum,k)=>sum+rows[k][arm][field],0)/subjects.length
    }
  }
  return out
}
export async function run(dir){
  const read=name=>fs.readFileSync(join(dir,name+'.json'))
  const summary=JSON.parse(read('summary')),plan=JSON.parse(read('plan')),sites=JSON.parse(read('sites'))
  if(sum(read('sites'))!==summary.sites||summary.sql!=='ok'||summary.count!==18)throw Error('receipt')
  const rows={},reserved={}
  for(const k of subjects){
    const b=await sample(dir,refs[k][1])
    reserved[k]=b
    rows[k]=evaluate(k,plan[k],sites[k],summary.picks[k],b)
  }
  const results={rows,mean:aggregate(rows),reserved,commitments:['sites','plan','summary'].map(f=>sum(read(f)))}
  save(dir,'transfer.json',results)
  return results
}
if(process.argv[1]&&import.meta.url===pathToFileURL(resolve(process.argv[1])).href)console.table((await run(process.argv[2])).mean)
