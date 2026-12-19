import fs from 'node:fs'
import {createHash} from 'node:crypto'
import {createRequire} from 'node:module'
import {join,resolve} from 'node:path'
import {pathToFileURL} from 'node:url'
import {subjects,candidates,measure,rmse,codes} from './field.mjs'
export const refs=JSON.parse(fs.readFileSync(new URL('./sources.json',import.meta.url)))
export function sum(bytes){return createHash('sha256').update(bytes).digest('hex')}
export function save(dir,name,data){
  fs.writeFileSync(join(dir,name),JSON.stringify(data)+'\n',{flag:'wx'})
}
export async function sample(folder,ref){
  const sharp=createRequire(import.meta.url)(process.env.SHARP_PATH||'sharp')
  const bytes=fs.readFileSync(join(folder,'refs',ref.id+'.jpg'))
  if(sum(bytes)!==ref.sha)throw Error(ref.id+' source changed')
  const {data,info}=await sharp(bytes).extract({left:ref.x,top:ref.y,width:256,height:256}).removeAlpha().raw().toBuffer({resolveWithObject:true})
  if(info.channels!==3)throw Error('RGB required')
  return measure(data)
}
export function nearest({target,table}){
  return codes.reduce((a,b)=>rmse(target,table[b])<rmse(target,table[a])?b:a)
}
export async function train(dir){
  const sites={},plan={}
  for(const [i,k] of subjects.entries()){
    const a=await sample(dir,refs[k][0]),seed=6673+i
    const table=candidates(k,seed,a.palette)
    sites[k]={target:a.d,table}
    plan[k]={seed,palette:a.palette,fixed:'222',numeric:nearest(sites[k]),extra:a.extra}
  }
  save(dir,'sites.json',sites)
  save(dir,'plan.json',plan)
}
if(process.argv[1]&&import.meta.url===pathToFileURL(resolve(process.argv[1])).href)await train(process.argv[2])
