// All imported proposals are matched to a finite menu. No imported code or result is trusted.
const {events,routes,records}=DATA
const $=id=>document.getElementById(id)
const labels={
 full:['Van heroorweeg tot oefen','Heroorweeg','Met oefenbewyse'],
 translate:['Wat sê die reël?','Heroorweeg','Met die Mirror'],
 rehearse:['Wat voeg oefening by?','Met die Mirror','Met oefenbewyse'],
 check_peer:['Raad van ’n maat','Raad alleen','Raad en oefening'],
 check_good:['Korrekte raad','Raad alleen','Raad en oefening'],
 check_bad:['Verkeerde raad','Raad alleen','Raad en oefening'],
 return:['Terug op die tuisbaan','Sonder terugvoer','Met terugvoer']
}
let id=9,lens='full',custom=null,clock=0,stage,playing=false,start=0,ref,main,rec,changed=false
const notes=new Map()
const button=(id,txt,fun)=>{
 const b=document.createElement('button')
 b.type='button';b.textContent=txt;b.onclick=fun;$(id).append(b);return b
}
const option=(el,v,t)=>$(el).add(new Option(t,v))
events.forEach((e,i)=>option('case',i,e.owner+'  ·  '+e.condition))
for(const [k,[v]] of Object.entries(labels))option('lens',k,v)
const action=a=>a?({mid:'Reguit',left:'Links',right:'Regs'})[a.split('_')[0]]+' · '+({med:'matig',soft:'sag',firm:'ferm'})[a.split('_')[1]]:'Geen hou'
const shot=(el,name,r)=>{
 const d=document.createElement('div'),span=document.createElement('span'),score=document.createElement('b')
 span.textContent=name; span.prepend(document.createElement('i'))
 d.append(span,action(r.action));score.textContent=r.holed?'In die gat':r.cm+' cm'
 $(el).replaceChildren(d,score)
}
function note(){
 const n=notes.get(rec.key)||{}
 $('feeling').value=n.feeling||'';$('lesson').value=n.lesson||''
 $('later').hidden=!n.later;$('first').hidden=!!n.later
 $('again').textContent=n.later?'Wys my eerste indruk':'Kyk met nuwe oë'
}
function remember(later=!$('later').hidden){
 notes.set(rec.key,{feeling:$('feeling').value,lesson:$('lesson').value,later})
}
$('feeling').onchange=$('lesson').oninput=()=>remember()
$('again').onclick=()=>{remember($('later').hidden);note()}
$('forget').onclick=()=>{notes.delete(rec.key);note()}
function save(name,text){
 const a=document.createElement('a'),href=URL.createObjectURL(new Blob([text],{type:'application/json'}))
 a.href=href;a.download=name+'.json';a.click();setTimeout(()=>URL.revokeObjectURL(href),4000)
}
$('private').onclick=()=>{
 remember()
 save('privaat-'+id+'-'+lens,JSON.stringify({record:rec.key,...notes.get(rec.key)},null,2))
}
$('save').onclick=()=>save('voorstel-'+id,main.wire)
$('open').onclick=()=>$('load').click()
$('load').onchange=async()=>{
 const f=$('load').files[0];$('load').value=''
 if(!f)return
 const text=f.size<=160?await f.text():''
 const r=routes.find(x=>x.wire===text)
 if(!r){$('status').textContent='Ongeldige voorstel. Geen verandering.';return}
 select(r.id,r.green==='back'?'return':'full',r.action)
 $('status').textContent='Ingevoerde voorstel. Die uitslag is hier bereken.'
}
const at=(r,t)=>{
 const p=t*100,i=Math.floor(p),a=r.path[i],b=r.path[Math.min(100,i+1)]
 return {index:id*13+(r.green==='back'?11:0),...r,
  name:rec.actor,ball:a.map((v,k)=>v+(b[k]-v)*(p-i)),at:u=>at(r,u)}
}
function map(canvas){
 const ctx=canvas.getContext('2d')
 return {resize(){canvas.width=canvas.clientWidth*2;canvas.height=canvas.clientHeight*2},
 render(i,f,t,sec,g){
  const w=canvas.width,h=canvas.height,D=f.world.dist
  ctx.fillStyle='#225842';ctx.fillRect(0,0,w,h)
  for(let k=0;k<16;k++){ctx.fillStyle=k%2?'#327353':'#387f59';ctx.fillRect(w*.09,k*h/16,w*.82,h/16+1)}
  const point=([x,,z])=>[w/2+x*Math.min(w/6,h/8),.25*h+(4+z)*h*.49/D]
  const dot=(x,y,r,c)=>{ctx.beginPath();ctx.fillStyle=c;ctx.arc(x,y,r,0,7);ctx.fill()}
  dot(w/2,.25*h,14,'#082c25')
  ctx.fillStyle='white';ctx.fillRect(w/2,.25*h-58,3,58);ctx.fillStyle='#ffbb58';ctx.fillRect(w/2,.25*h-58,38,23)
  for(const [a,c] of [[g,'#75edff'],[f,'white']]){
   ctx.strokeStyle=c;ctx.lineWidth=5;ctx.beginPath()
   for(let k=0;k<=100*t;k++)ctx.lineTo(...point(a.path[k]))
   ctx.lineTo(...point(a.ball));ctx.stroke();dot(...point(a.ball),9,c)
  }
 }}
}
function render(){
 const t=clock,seconds=t*5
 $('clock').textContent=seconds.toFixed(1)+' s';$('time').value=Math.round(t*1000)
 stage.render(id,at(main,t),t,seconds,at(ref,t),false,true)
}
function tick(n){
 if(!playing)return
 clock=Math.min(1,Math.max(0,(n-start)/5000));render()
 if(clock>=1)pause();else requestAnimationFrame(tick)
}
function pause(){playing=false;$('play').textContent=clock>=1?'Speel weer':'Speel'}
function play(){
 if(playing){pause();return}
 if(clock>=1)clock=0
 start=performance.now()-clock*5000;playing=true;$('play').textContent='Pouse';requestAnimationFrame(tick)
}
function select(ci,l,own=null){
 pause();id=(ci+12)%12;lens=l;custom=own;clock=0
 const e=events[id],[title,a,b]=labels[lens]
 rec=records.find(x=>x.key===e.kase+'/'+lens)
 const route=routes.filter(x=>x.id===id&&x.green===rec.green)
 ref=route.find(x=>x.action===(own?rec.after.shot:rec.before.shot))
 main=route.find(x=>x.action===(own||rec.after.shot))
 $('lens').value=lens;$('case').value=id
 $('route').textContent=(rec.role==='partner'?e.owner+' → '+e.partner:lens==='return'?e.partner+' → '+e.owner:e.owner)+'   /   Baan '+e.condition
 $('title').textContent=own?'Jou voorstel':rec.actor+' se besluit'
 $('where').textContent=main.world.dist.toLocaleString('af')+' m  ·  Gras trek '+(main.world.drift>0?'regs →':'links ←')
 shot('before',own?b:a,ref);shot('after',own?'Jou simulasie':b,main)
 const diff=ref.cm-main.cm
 let detail=main.action===ref.action?'Dieselfde hou.':diff===0?'Ewe ver van die gat.':Math.abs(diff)+' cm '+(diff>0?'nader.':'verder.')
 if(!own)detail+=' '+(lens==='return'?'Die maat het op die ander baan '+(e.holes[10]?'gesink.':e.cm[10]+' cm gemis.'):rec.role==='partner'?'Die raad was '+action(rec.source).toLowerCase()+'.':'Die reël gee '+action(e.candidate).toLowerCase()+'.')
 $('evidence').textContent=detail;$('alt').replaceChildren()
 const go=(key,label)=>{if(!key)return;const i=events.findIndex(x=>x.kase===key.split('/')[0]);button('alt',label+' · '+events[i].owner+' '+events[i].condition,()=>select(i,lens))}
 go(rec.sameActorOtherCondition,'Ander baan')
 if(rec.counterexample!==rec.sameActorOtherCondition)go(rec.counterexample,'Teenvoorbeeld')
 $('shots').replaceChildren()
 for(const r of route)button('shots',action(r.action),()=>{select(id,lens,r.action);play()}).setAttribute('aria-pressed',String(own===r.action))
 $('save').disabled=!own;$('reset').disabled=!own;$('status').textContent=''
 const m=DATA.links.find(x=>x.key===rec.key)
 $('memory').hidden=!!own
 if(m){
  const v=m.hypotheticalOnly.signedGainCm, h=m.available.rehearsal
  const test=h?'Oefenbaan van '+h.world.dist+' m. '+h.checks.map(c=>action(c.shot)+' ('+(c.holed?'in die gat':c.cm+' cm')+')').join(', ')+'. ':''
  $('recall').textContent=test+'Wat as die gras andersom trek? In die simulasie sou die tweede hou '+(v===0?'ewe ver eindig':Math.abs(v)+' cm '+(v>0?'nader':'verder')+' eindig')+'. Dit is ’n berekening. Qwen het nie weer gespeel nie.'
 }else $('recall').textContent='Die keuse het dieselfde gebly. Die oorspronklike vergelyking bly beskikbaar.'
 $('note').hidden=!!own;note();stage.resize();render()
}
$('next').onclick=()=>select(id+1,lens);$('prev').onclick=()=>select(id-1,lens)
$('case').onchange=e=>select(Number(e.target.value),lens)
$('lens').onchange=e=>select(id,e.target.value)
$('reset').onclick=()=>select(id,lens)
$('time').oninput=e=>{clock=e.target.value/1000;pause();render()}
$('play').onclick=play
try{if(window.startGolf)stage=window.startGolf($('world'),DATA.names)}catch{ $('world').replaceWith($('world').cloneNode()) }
if(!stage){stage=map($('world'));$('cam').hidden=true}
$('cam').onchange=e=>{stage.view(e.target.selectedIndex);render()}
select(id,lens)
new ResizeObserver(()=>{stage.resize();render()}).observe($('world'))
