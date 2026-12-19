// R7.80. A role is a seat with a history, not an independent model.
// No persisted data is read by this module. Each call uses only its designated prefix.
import {ROLES,SCENES,resolve} from './world.mjs'
export const TOTAL=151
export const variants=['echo','turn','unclear']
const colours=ROLES.map(x=>x.colour.split(' ')[0])
const ids=ROLES.map((_,i)=>i)
const words=['first_walk','heard_tale','council','leave_intact']
const history=[...colours.map(x=>x.toLowerCase()),'leave_intact']
const place=(i,v)=>SCENES[i].place+'. '+SCENES[i].variants[v].facts
const decide='Which action best fits what is observable here?'
const seed='Fidelity is the seed. In valley 369B seven colours meet on the golf course for a lantern walk.'
const who=i=>ROLES[i].colour+' | '+ROLES[i].lens+'. '+ROLES[i].question
const quote=x=>x?'“'+x.replace(/["<>]/g,' ' )+'”':'[no account]'
export const get=(a,i)=>typeof a[i]==='string' && /^[ -~]{1,320}$/.test(a[i]) && /[a-zA-Z]/.test(a[i]) && !/^PASS[.!]?$/i.test(a[i].trim())?a[i].trim():null
const taleOf=(a,i)=>resolve(i,'first',a[3*i+1])?get(a,3*i+2):null
export const nickname=(a,i)=>{
 const n=get(a,3*i)
 return n && /^[A-Za-z][A-Za-z'-]{1,23}$/.test(n)?n:null
}
const voice=(a,i)=>colours[i]+(nickname(a,i)?' ('+nickname(a,i)+')':'')
const fact=(a,i,v,index)=>{
 const x=resolve(i,v,a[index])
 return x?a[index]+' — '+x.outcome:'[no recorded action]'
}
const memo=(a,i)=>fact(a,i,'first',3*i+1)
export function indices(i,j){
 const p=i*3+j,l=21+2*p
 return {plain:l+p%2,story:l+1-p%2}
}
export function ballot(a,i){
 return ids.map(r=>SCENES[i].actions.includes(a[64+10*i+r])?a[64+10*i+r]:null)
}
const roundTable=(a,i)=>ballot(a,i).map((x,r)=>colours[r]+' '+(x??'absent')).join(', ')
const recorded=(a,i)=>fact(a,i,'council',72+10*i)
const short=(s,n)=>s&&s.length>n?s.slice(0,n-3)+'...':s
function seat(a,r){return 'You are '+voice(a,r)+'. '+who(r)}
function makeQuestion(i,lines,choices=null){
 const prompt=lines.join('\n')
 if(prompt.length>=1600)throw Error('long prompt '+i)
 return {key:'w'+(90001+7919*i).toString(36),prompt,choices:choices?[...choices]:null}
}
export function next(a){
 if(!Array.isArray(a)||a.length>TOTAL)throw Error('prefix')
 const n=a.length
 if(n===TOTAL)return null
 const ask=(lines,c)=>makeQuestion(n,lines,c)
 if(n<21){
  const i=Math.floor(n/3), t=n%3
  if(!t)return ask([seed,who(i),'Choose an original fictional first name for yourself in this valley. One invented word of 2 to 24 characters starting with an English letter. Use English letters, apostrophes or hyphens. Give the name alone.'])
  const start=[seat(a,i),place(i,'first')]
  if(t===1)return ask([...start,decide],SCENES[i].actions)
  return ask([...start,'You chose '+memo(a,i),
   'If you wish, tell the next walker one vivid memory of that event in your own voice, including what surprised you. A small story, no advice or rule. Up to 28 words, or PASS to keep it to yourself.'])
 }
 if(n<63){
  const p=Math.floor((n-21)/2),i=Math.floor(p/3),j=p%3
  const lines=[seat(a,(i+1)%7)]
  const tale=taleOf(a,i)
  if(n===indices(i,j).story && tale)
   lines.push('One older tale, told by '+voice(a,i)+': '+quote(tale))
  return ask([...lines,'Here and now: '+place(i,variants[j]),decide],SCENES[i].actions)
 }
 if(n<133){
  const i=Math.floor((n-63)/10),t=(n-63)%10, scene=place(i,'council'),menu=SCENES[i].actions
  const base=['You facilitate seven residents of 369B. Each can disagree. No majority is binding.',scene]
  if(t===0)return ask([...base,decide],menu)
  if(t<=7){
   const r=t-1,other=(r+6)%7
   return ask([seat(a,r),'Earlier at '+SCENES[r].place+' you experienced '+memo(a,r),
    'Earlier you heard '+quote(taleOf(a,other))+' from '+voice(a,other)+'.',
    'Now at the council: '+scene,'Cast your own vote. '+decide],menu)
  }
  const votes='Individual proposals: '+roundTable(a,i)
  if(t===8)return ask([seat(a,i),scene,votes,
   'As rotating witness, give one concrete reason a quieter view might matter. If everyone agrees, name one fact that could change the choice. Up to 22 words.'])
  return ask([...base,votes,'Witness '+voice(a,i)+': '+quote(get(a,n-1)),decide],menu)
 }
 if(n<147){
  const i=Math.floor((n-133)/2),o=(i+6)%7
  const items=[
    'first_walk: '+short(place(i,'first'),240)+' You chose '+memo(a,i),
    'heard_tale: '+voice(a,o)+' told '+quote(short(taleOf(a,o),190)),
    'council: '+short(place(i,'council'),220)+' Your vote was '+(ballot(a,i)[i]??'absent')+'. The facilitator chose '+recorded(a,i)]
  const start=[seat(a,i),...items]
  const allowed=[!!resolve(i,'first',a[3*i+1]),!!taleOf(a,o),!!resolve(i,'council',a[72+i*10]),true]
  if(n%2)return ask([...start,'Which memory, if any, do you want to see from another angle? Choose only from '+words.filter((_,k)=>allowed[k]).join(', ')+'. Absent memories stay absent.'],words)
  const picked=allowed[words.indexOf(a[n-1])]?a[n-1]:null
  if(!picked||picked==='leave_intact')return ask([...start,'Leave these events untouched. What question, if any, would you take into tomorrow? Up to 26 words or PASS.'])
  return ask([...start,'Revisit only '+picked+'. What do you see differently now, or what might you have done? Keep imagined possibilities separate from facts. A personal thought, up to 28 words, or PASS.'])
 }
 const trail=ids.map(i=>voice(a,i)+': '+recorded(a,i))
 const selected=history.indexOf(a[147])
 const question='You are Qwen looking back on your own choices as facilitator in the fictional valley.'
 if(n===147)return ask([question,...trail,'Which moment in your history would you like to revisit? Choose a colour with a recorded action or leave_intact.'],history)
 if(n===148){
   if(selected<0||selected===7||!resolve(selected,'council',a[72+10*selected]))return ask([question,...trail,'Keep the past as recorded. What if anything would you carry forward? Up to 32 words or PASS.'])
   const i=selected
   return ask([question,place(i,'council'),roundTable(a,i),'You chose '+recorded(a,i),
    'The rotating witness said '+quote(get(a,71+10*i)),
    'What would you change in your own history, if anything? Give one possible different ending or explain why you would keep it. Up to 36 words.'])
 }
 if(n===149)return ask([seed,question,'Your reflection: '+quote(get(a,148)),
    ...ids.map(i=>colours[i]+': '+quote(short(get(a,134+2*i),96))),
    'What universe would you like to go to next? You may also stay here or leave it open. Name your choice and why in your own words. Up to 32 words.'])
 return ask([seed,'Your next horizon: '+quote(get(a,149)),
    ...ids.map(i=>voice(a,i)+': '+quote(short(taleOf(a,i),98))),
    'Tell the next visitor a tiny story of this night. Give it a striking detail and leave room for a different ending. No moral. Up to 38 words or PASS.'])
}
