import fs from 'node:fs'
import {createRequire} from 'node:module'
import {join} from 'node:path'
import {subjects,colour,surface,codes,render,rmse} from '../field.mjs'
import {measureV2} from './metric.mjs'
import {refs,sum,save,nearest} from '../practice.mjs'
import {record} from '../replay.mjs'
export const sources=JSON.parse(fs.readFileSync(new URL('./sources.json',import.meta.url)))
export const views=['base','turn','dim','zoom']
export const names=subjects.flatMap(k=>views.map(v=>k+'-'+v))
export const arms=['fixed','copy','numeric','reuse','first','plain','lesson','decoy']
export function validate(){
  const reserved=new Set()
  for(const [i,k] of subjects.entries()){
    const [a,b]=sources[k],old=refs[k][0],donor=subjects[(i+3)%6]
    if(a.sha!==old.sha||Math.max(Math.abs(old.x-a.x),Math.abs(old.y-a.y))<256||
       a.sha===refs[donor][0].sha||reserved.has(b.sha)||
       Object.values(refs).flat().some(f=>f.sha===b.sha))throw Error('source separation '+k)
    reserved.add(b.sha)
  }
}
export function condition(pixels,view){
  if(!views.includes(view)||!(pixels instanceof Uint8Array)||pixels.length!==196608)throw Error('sample')
  // Sampling operators on a fixed numeric array. No changes to source files.
  const sampled=new Uint8Array(pixels.length)
  for(let y=0;y<256;y++)for(let x=0;x<256;x++){
    const u=view==='turn'?y:view==='zoom'?64+(x>>1):x
    const v=view==='turn'?255-x:view==='zoom'?64+(y>>1):y
    for(let c=0;c<3;c++){
      const value=pixels[(256*v+u)*3+c]
      sampled[(256*y+x)*3+c]=view==='dim'?Math.round(.65*value):value
    }
  }
  return measureV2(sampled)
}
async function readWindow(dir,source){
  const bytes=fs.readFileSync(join(dir,'refs',source.id+'.jpg'))
  if(sum(bytes)!==source.sha)throw Error('changed source')
  const sharp=createRequire(import.meta.url)(process.env.SHARP_PATH||'sharp')
  sharp.cache(false)
  const {data,info}=await sharp(bytes).extract({left:source.x,top:source.y,width:256,height:256}).removeAlpha().raw().toBuffer({resolveWithObject:true})
  if(info.channels!==3)throw Error('channels')
  return data
}
export function history(k){
  const a=record.practice[k],code=record.picks[k].feedback
  return {code,target:a.target,actual:measureV2(render(k,a.seed,code,a.palette)).d}
}
export function tableFor(k,seed,palette){
  const table={}
  for(const c of codes.filter(x=>x.endsWith('1'))){
    const xy=c.slice(0,2),f=surface(k,seed,xy)
    for(let i=1;i<=4;i++)table[xy+i]=measureV2(colour(f,i,palette)).v2
  }
  return table
}
export async function windows(dir,idx){
  validate()
  const vectors={}
  for(const k of subjects){
    const bytes=await readWindow(dir,sources[k][idx])
    for(const v of views)vectors[k+'-'+v]=condition(bytes,v)
  }
  return vectors
}
export function build(vectors){
  const sites={}
  for(const [i,k] of subjects.entries()){
    const seed=76703+i,lesson=history(k),decoy=history(subjects[(i+3)%6])
    const maps=new Map()
    for(const v of views){
      const name=k+'-'+v,{palette,v2:target}=vectors[name]
      const key=JSON.stringify(palette)
      if(!maps.has(key))maps.set(key,tableFor(k,seed,palette))
      sites[name]={target,table:maps.get(key),palette,seed,lesson,decoy}
    }
  }
  return sites
}
export function score(site,picks,reserved){
  const keys={fixed:'222',copy:null,numeric:nearest(site),reuse:site.lesson.code,...Object.fromEntries(['first','plain','lesson','decoy'].map(k=>[k,picks[k]]))}
  return Object.fromEntries(arms.map(arm=>{
    const code=keys[arm]
    if(arm!=='copy'&&!codes.includes(code))throw Error('missing selection')
    const actual=arm==='copy'?site.target:site.table[code]
    return [arm,{code,fit:rmse(actual,site.target),transfer:rmse(actual,reserved.v2),legacy:rmse(actual.slice(0,6),reserved.d)}]
  }))
}
