// Public offline viewer. Node >=22. No server, install or network.
import './verify.mjs'
import {writeFileSync} from 'node:fs'
import {json,read} from './audit.mjs'
import {NAMES,ACTIONS} from './world.mjs'
import {CASES,frame} from './engine.mjs'
import {offer,receive} from './exchange.mjs'
import {synchronize} from './sync.mjs'
const {events}=json('results.json')
if(events.some(e=>e.actions.includes(null)))throw Error('This viewer needs complete actions. Use verify.mjs for incomplete trials.')
const routes=[],turns=Array(156).fill(null)
for(const c of CASES)for(const green of ['away','back']){
 const i=13*c.ci+(green==='away'?0:11)
 for(const action of ACTIONS){
  turns[i]=action
  const wire=offer(c.ci,green,action), {cm,holed}=receive(wire)
  const path=Array.from({length:101},(_,t)=>frame(turns,i,t/100).ball.map(x=>Math.round(x*10000)/10000))
  routes.push({wire,id:c.ci,green,world:c.w[green],action,cm,holed,path})
 }
}
const links=synchronize(json('results.json'))
if(process.argv[2]==='--save')writeFileSync('linked.json',JSON.stringify(links,null,2)+'\n')
const data={names:NAMES,events,records:json('moments.json').records,routes,links}
const inline=s=>'<script>'+s.replaceAll('</script','<\\/script')+'</script>'
const body=inline('const DATA='+JSON.stringify(data).replaceAll('<','\\u003c')+';\n'+read('panel.js').toString())
writeFileSync('R7.79.html',read('view.tpl').toString().replace('<!--APP-->',()=>body))
