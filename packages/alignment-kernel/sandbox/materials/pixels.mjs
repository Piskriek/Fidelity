import fs from 'node:fs'
import {join} from 'node:path'
import {createRequire} from 'node:module'
import assert from 'node:assert/strict'
import {sum} from './practice.mjs'
const sharp=createRequire(import.meta.url)(process.env.SHARP_PATH||'sharp')
const frames=JSON.parse(fs.readFileSync(new URL('./frames.json',import.meta.url)))
const pixels={}
for(const [id,digest] of Object.entries(frames)){
  const bytes=fs.readFileSync(join(process.argv[2],'woodB',id+'.png'))
  assert.equal(sum(bytes),digest)
  const {data,info}=await sharp(bytes).removeAlpha().raw().toBuffer({resolveWithObject:true})
  assert.deepEqual([info.width,info.height,info.channels],[1440,810,3])
  pixels[id]=data
}
for(const [b,expected] of Object.entries({fixed:218016,alone:228397,feedback:227733,numeric:240054,after:0,repeat:0})){
  const left=pixels[b==='repeat'?'feedback':'before'],right=pixels[b]
  let max=0,count=0,changed=0
  for(let i=0;i<left.length;i+=3){
    let delta=0
    for(let j=i;j<i+3;j++)delta=Math.max(delta,Math.abs(left[j]-right[j]))
    if(delta>=5)count++
    if(delta>0)changed++
    max=Math.max(max,delta)
  }
  assert.equal(count,expected)
  if(b==='after')assert.equal(max,2)
  if(b==='repeat')assert.equal(changed,0)
  console.log({b,changed,max,count})
}
