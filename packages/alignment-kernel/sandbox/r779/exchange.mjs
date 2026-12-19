// Local exchange of suggestions only. Every score comes from the recipient's own simulation.
import {ACTIONS,rollW,worldsOf} from './world.mjs'
const cases=['0A','1B','2A','3B','4A','5B','0B','1A','2B','3A','4B','5A']

export function offer(id,green,action){
  if(!Number.isInteger(id)||id<0||id>=cases.length||!['away','back'].includes(green)
    ||!ACTIONS.includes(action)) throw Error('Unknown case, green or action')
  return JSON.stringify({type:'r779.proposal',id,green,action})
}

export function receive(text){
  if(typeof text!=='string'||text.length>160) throw Error('Invalid size')
  const {id,green,action}=JSON.parse(text)
  // Exact canonical wire representation rejects duplicate fields and additional claims.
  if(offer(id,green,action)!==text) throw Error('Noncanonical proposal')
  const [owner,cond]=cases[id]
  const world=worldsOf(Number(owner),cond)[green]
  const {holed,cm}=rollW(action,world)
  return Object.freeze({id,green,action,holed,cm,source:'unverified'})
}
