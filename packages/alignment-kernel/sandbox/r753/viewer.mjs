import {green,residents} from './green.mjs';
import {packet,createView} from './scene.mjs';
const $=id=>document.getElementById(id);
const views=document.querySelectorAll('[data-view]'), buttons=document.querySelectorAll('[data-act]');
const names={gert:'Gert',lerato:'Lerato',player:'Jy'};
const poses={wave:'Waai',rest:'Wag',nod:'Knik vir Gert',return:'Waai terug',welcome:'Groet jou weer',arrive:'Terug'};
let game=green(), frame=game.read(), mode=location.search==='?data'?'data':'all',renderer;
let overview=0,resident=0,timer;
function describe(id){
  const seat=frame.seats[id];
  const seen=seat.sight.map(o=>o.id==='player'?'jou':names[o.id]);
  const memory=seat.today && seat.yesterday?'Jou groet vandag en gister':seat.today?'Jou groet vandag':seat.yesterday?'Jou groet gister':'Geen groet van jou nie';
  $(id).innerHTML='<div class="who"><b>'+names[id]+'</b><em>'+poses[frame.bodies[id].pose]+'</em></div>'+
    '<p>'+(seen.length?'Sien '+seen.join(' en ')+'.':'Sien niemand nie.')+'</p><p class="eye">Onthou · '+memory+'</p>';
}
function news(){
  const {player,gert,lerato}=frame.bodies;
  if(player.pose==='arrive'){
    const who=residents.filter(id=>frame.bodies[id].pose==='welcome').map(id=>names[id]);
    if(!who.length && residents.some(id=>frame.seats[id].yesterday &&
      frame.seats[id].sight.some(o=>o.id==='player')))
      return 'Jy is terug op die setperk. Kyk wie jou herken.';
    return who.length?who.join(' en ')+' groet jou omdat julle mekaar gister gesien waai het.':'Niemand wat jou nou sien, onthou ’n groet van gister nie.';
  }
  if(player.pose==='wave'){
    if(gert.pose==='rest') return 'Jy waai. Elke inwoner kyk vanuit ’n eie plek op die setperk.';
    if(lerato.pose==='return') return 'Albei sien jou en waai terug. Elkeen onthou jou groet afsonderlik.';
    if(lerato.pose==='nod') return 'Gert waai terug. Lerato sien net vir Gert en knik vir hom. Sy onthou geen nuwe groet van jou nie.';
    return 'Gert waai terug. Lerato kan jou nie sien nie.';
  }
  if(lerato.yaw===0) return 'Lerato kyk weg van die groep. Draai haar terug of toets wie op jou groet reageer.';
  return frame.shut?'Die skerm keer dat Lerato jou sien. Sy kan steeds sien wat Gert doen.':'Die skerm is weg. Albei kan jou sien. Vroeëre herinneringe bly dieselfde.';
}
function draw(){
  views.forEach(b=>b.setAttribute('aria-pressed',String(mode===b.dataset.view)));
  $('quality').disabled=mode==='data';
  $('labels').replaceChildren();
  $('clock').textContent='Dag '+frame.day+' · '+frame.tick;
  $('screen').textContent=frame.shut?'Skuif skerm weg':'Sit skerm terug';
  $('turn').textContent=frame.bodies.lerato.yaw===0?'Draai haar terug':'Draai Lerato om';
  residents.forEach(describe);
  $('news').textContent=news();
  $('data').hidden=mode!=='data';
  if(mode==='data'){
    $('blocks').textContent=$('calls').textContent='0';
    $('data').textContent='SIGLYNE  /  GEEN NUWE BEELD\n'+residents.map(id=>
      '\n'+names[id].toUpperCase()+'\n'+(frame.seats[id].sight.map(o=>
        (o.id==='player'?'Jy':names[o.id])+' · '+Math.abs(o.rightCm)+' cm '+(o.rightCm<0?'links':'regs')+
        ' · '+o.forwardCm+' cm voor').join('\n')||'Niemand in sig')).join('\n');
    return;
  }
  if(!renderer){
    try{renderer=createView(document.querySelector('canvas'));}
    catch(e){mode='data';draw();$('news').textContent='WebGL kon nie begin nie. Die dataproef werk steeds.';return;}
  }
  const out=renderer.draw(packet(frame,mode),$('quality').selectedIndex);
  if(mode==='all') overview++; else resident++;
  for(const k of ['blocks','calls']) $(k).textContent=out[k];
  $('resident').textContent=resident;
  $('overview').textContent=overview;
  for(const p of out.points){
    const tag=document.createElement('span');
    tag.style.left=Math.min(91,Math.max(9,p.x))+'%';
    tag.style.top=Math.max(11,p.y-(mode==='all'?10:13))+'%';
    tag.textContent=names[p.name];
    $('labels').append(tag);
  }
}
function lock(v){buttons.forEach(b=>b.disabled=v);}
for(const btn of buttons) btn.onclick=()=>{
  lock(true);
  const frames=game.act(btn.dataset.act);
  function show(){
    frame=frames.shift();
    draw();
    if(frames.length) timer=setTimeout(show,420);
    else lock(false);
  }
  show();
};
for(const btn of views) btn.onclick=()=>{if(mode!==btn.dataset.view){mode=btn.dataset.view;draw();}};
$('quality').onchange=draw;
$('reset').onclick=()=>{
  clearTimeout(timer);
  game=green();
  frame=game.read();
  lock(false);
  draw();
};
draw();
