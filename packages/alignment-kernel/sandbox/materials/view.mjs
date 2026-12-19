// Generate the local illustrated report from the R7.66 reference and Woodhill screenshot folders.
import {readFileSync,writeFileSync} from 'node:fs'
import {join} from 'node:path'
import {refs,sum} from './practice.mjs'
import {record,replay,demo} from './replay.mjs'
const dir=process.argv[2]
if(!dir)throw Error('provide local report directory with refs and woodB')
for(const ref of Object.values(refs).flat()){
  if(sum(readFileSync(join(dir,'refs',ref.id+'.jpg')))!==ref.sha)throw Error(ref.id)
}
const frames=JSON.parse(readFileSync(new URL('./frames.json',import.meta.url)))
for(const [id,digest] of Object.entries(frames)){
  if(sum(readFileSync(join(dir,'woodB',id+'.png')))!==digest)throw Error(id+' frame')
}
const source=f=>readFileSync(new URL('./'+f,import.meta.url),'utf8')
const code=['field.mjs','memory.mjs','dynamics.mjs'].map(f=>source(f).replace(/^import .*$/gm,'').replaceAll('export ','')).join('\n')
const {rows}=await replay()
const data=JSON.stringify({record,refs,rows}).replaceAll('<','\\u003c')
const html=source('index.tpl').replace('/*MODEL*/',()=>code+'\nconst {record,refs,rows}='+data+';\n'+demo.toString())
writeFileSync(join(dir,'Wêreldproef.html'),html,{flag:'wx'})
