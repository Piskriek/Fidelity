<!doctype html>
<html lang="af"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Woodhill · Hoe lyk die tweeling?</title>
<style>
*{box-sizing:border-box}body{background:#f6f5ed;color:#142e27;font:16px/1.48 "Segoe UI",sans-serif;margin:auto;max-width:1220px;padding:0 4% 54px}small,.cap,.num{font:600 12px/1.4 Consolas,monospace;letter-spacing:.075em;text-transform:uppercase}header,nav,.bar{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap}header{padding:23px 0 16px;border-bottom:1px solid #b5c6ba}header b{font-size:20px;letter-spacing:-.04em}h1,h2{font:normal clamp(30px,4.4vw,65px)/1.05 Georgia;letter-spacing:-.045em;margin:30px 0 10px}h2{font-size:clamp(27px,3.3vw,46px);margin:15px 0}p{margin:12px 0 20px;max-width:76ch;color:#3e544b}.intro{font-size:18px}section{margin-top:40px;border-top:1px solid #b5c6ba;padding-top:25px}.tag{background:#e1ecbb;color:#29442c;padding:4px 9px;border-radius:8px}button,select{font:600 14px "Segoe UI";padding:10px 14px;border:1px solid #9eb3a9;border-radius:24px;background:transparent;color:inherit;cursor:pointer}button[aria-pressed=true],button:hover,select{background:#143c31;color:white}nav{justify-content:flex-start;gap:7px;margin:14px 0}a{color:#196352;text-underline-offset:3px}.stage{position:relative;aspect-ratio:16/9;border-radius:16px;overflow:hidden;background:#263e30;isolation:isolate}.stage img{position:absolute;width:100%;inset:0}.stage label{position:absolute;inset:0;cursor:ew-resize}.stage input{opacity:0;cursor:ew-resize;width:100%;height:100%;margin:0}.stage:focus-within{outline:3px solid #b77b32}.stage span{position:absolute;top:12px;left:12px;padding:6px 10px;background:#10291ede;color:#fff;border-radius:7px;font-size:13px}.stage .right{left:auto;right:12px}#div{position:absolute;top:0;bottom:0;background:white;width:2px;left:50%;box-shadow:0 0 6px #0005}#div:after{content:'↔';position:absolute;top:55%;left:1px;transform:translate(-50%,-50%);background:white;padding:7px 12px;border-radius:40px;font-size:20px}.muted{font-size:14px;color:#50685d}figure{margin:0;min-width:0}figcaption{margin:8px 0;font-size:14px}figure b{font-size:17px;display:block}.grid{display:grid;grid-template-columns:repeat(3,1fr);gap:15px;margin:18px 0}.pic,canvas{width:100%;aspect-ratio:1;display:block;border-radius:12px;background:#dee1d3;overflow:hidden;position:relative}.pic img{position:absolute;max-width:none}table{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums}th,td{padding:10px 8px;text-align:right;border-bottom:1px solid #cad0c3}th:first-child,td:first-child{text-align:left}th{font-size:13px}tr.sel{background:#e0ecbd}.well{background:#17382f;color:#fafaf4;border-radius:16px;padding:24px;margin:24px 0}.well p{color:#cee0cf;margin-bottom:5px}.control{display:grid;gap:12px;align-content:start}.control label{display:grid;gap:4px}input[type=range]{width:100%;accent-color:#22684d}.aside{margin:20px 0;border-left:4px solid #81a177;padding:2px 16px}footer{font-size:13px;color:#41594a;margin:36px 0}#result{font-size:18px;font-weight:600}#physics{grid-template-columns:1fr 1fr 1fr}#state{background:#e7ebda;padding:16px;border-radius:12px}.num{color:#47745e}
@media(max-width:650px){.grid,#physics{grid-template-columns:1fr 1fr;gap:10px}.grid figure:nth-child(2){grid-column:2;grid-row:1}.grid figure:nth-child(3){grid-column:1/-1;display:grid;grid-template-columns:1fr 1fr;gap:10px;align-items:center}#state{grid-column:1/-1}.stage span{font-size:11px;top:6px;left:6px}.stage .right{right:6px}button,select{font-size:13px;padding:8px 10px}header b{font-size:17px}td,th{font-size:12px;padding:8px 3px}.intro{font-size:16px}figcaption,figure b{font-size:13px}small,.cap,.num{font-size:10px}.well{padding:15px}}
</style>
<header><b>◒ &nbsp;Fidelity &nbsp; / &nbsp; EMatrix</b><small>R7.66 &nbsp;·&nbsp; Woodhill &nbsp;·&nbsp; 19 Des 2026</small></header>
<h1>Hoe lyk die tweeling?</h1>
<p class="intro">Een setperk, een kamerahoek, vier graspatrone. Skuif die wit lyn oor die voorgrond om te sien wat die algoritme byvoeg.</p>
<div class="bar"><small>01 &nbsp; / &nbsp; Die 3D-proef</small><nav id="game"></nav></div>
<div class="stage"><img src="woodB/before.png" alt="Setperk met die ekstra graslaag afgeskakel"><img id="variant" src="woodB/feedback.png" alt="Dieselfde setperk met ’n berekende patroon"><div id="div"></div><span>Laag af</span><span id="tag" class="right"></span><label><input id="split" type="range" value="46" aria-label="Grens tussen die twee weergawes"></label></div>
<div class="bar muted"><span id="pixels"></span><a id="full" href="woodB/feedback.png">Maak die volle beeld oop ↗</a></div>
<p>Hierdie skermgrepe kom uit ’n toetskopie van die speletjie. Die ekstra detail is doelbewus sterk sodat ons dit kan meet. Die twee kontrolebeelde verskil met hoogstens 2 kleurvlakke. WebGL het by aanvang fout 1282 aangedui. Die sewe metings daarna het geen verdere fout aangedui nie. Die speler se weergawe bly onveranderd.</p>
<section><small>02 &nbsp; / &nbsp; Verwysings en rekonstruksies</small>
<h2>Wat dra oor na ’n nuwe voorbeeld?</h2>
<p>Die eerste beeld gee die kleur en kontras. Qwen kry syfers vir die patroon en kies drie instellings. Die middelste beeld word met wiskunde opgebou. Eers nadat die keuses vasgelê is, meet ons die derde beeld.</p>
<div class="bar"><nav id="tabs"></nav><select id="mode" aria-label="Metode"></select></div>
<div class="grid">
<figure><div class="pic" id="a"></div><figcaption><b>A · Oefenbeeld</b><a id="la"></a></figcaption></figure>
<figure><canvas width="256" height="256" id="out"></canvas><figcaption><b>Algoritmiese weergawe</b><span id="formula"></span></figcaption></figure>
<figure><div class="pic" id="b"></div><figcaption><b>B · Toetsbeeld</b><a id="lb"></a></figcaption></figure></div>
<div id="result"></div><p id="explain" class="muted"></p>
<table><thead><tr><th>Metode</th><th>Oefen A</th><th>Toets B</th><th>Ekstra toets B</th></tr></thead><tbody id="scores"></tbody></table>
<p class="muted">Laer is beter. Ons meet verskille in helderheid oor 1, 8 en 32 pixels. Die ekstra toets kyk oor 3 pixels en sluit ’n skuins rigting in. Die nabootsing van A se syfers lewer geen beeld nie en dien as vergelykingspunt.</p>
<div class="well"><small>Gemiddeld oor die ses pare</small><h2>Terugvoer het op A gehelp.</h2>
<p>Die oefenfout daal van 3,64 tot 2,26. Op B styg die fout van 5,15 tot 5,81. Blare verbeter, grond bly gelyk en vier van die ses vaar swakker. Elke onderwerp het net een toetspaar. Water en lig kom uit verskillende dele van dieselfde twee panoramas.</p></div>
</section>
<section><small>03 &nbsp; / &nbsp; ’n Node met geheue</small><h2>Wat bly ná die voetstap?</h2>
<p>Verander die dag en die weer. Die proefnode onthou ’n voetstap op dag 1 en ’n merk op die boombas op dag 3. Die gras herstel. Die merk op die bas bly. Hierdie illustrasie gebruik die numeriese grasresep en gekose toetswaardes.</p>
<div class="grid" id="physics"><canvas id="blade" width="256" height="256"></canvas>
<div class="control"><label>Dag <input id="day" type="range" min="0" max="14" value="1"></label><label>Windkrag <input id="wind" type="range" min="0" max="20" value="0"></label><label>Vog <input id="wet" type="range" value="0"></label><label>Lig <input id="sun" type="range" min="25" max="130" value="100"></label><select aria-label="Seisoen" id="season"><option value="normal">Gematig</option><option value="warm">Warm</option><option value="cool">Koel</option></select></div>
<div id="state"></div></div>
<p class="muted">Die beweging volg ’n eenvoudige massa-en-veer-model. Die verskuiwing, kleur en hersteltempo is voorbeelde om die werking te toets. Hulle is nog nie teen werklike gras gemeet nie.</p></section>
<footer>Verwysings van <a href="https://polyhaven.com/license">Poly Haven · CC0</a>. Die eerste vier pare is materiaalkaarte. Water en lig is vensters uit panoramiese foto’s met saamgeperste helderheid. Die vergelyking meet beeldpatrone. Dit kan nie bewys dat ’n toneel fotorealisties is of dat Qwen permanent geleer het nie.</footer>
<script>
/*MODEL*/
const $=id=>document.getElementById(id),num=v=>v.toFixed(2).replace('.',',')
const names={fixed:'Vaste resep',numeric:'Numeries',alone:'Qwen sonder terugvoer',feedback:'Qwen met terugvoer'}
const gameNames={fixed:'Vaste resep',numeric:'Numeries',alone:'Qwen sonder terugvoer',feedback:'Qwen met terugvoer'}
const counts={feedback:'227 733',fixed:'218 016',alone:'228 397',numeric:'240 054'}
function nav(id,items,chosen,act){
 for(const [k,label] of Object.entries(items)){
 const b=document.createElement('button');b.textContent=label
 b.onclick=()=>{for(const s of $(id).children)s.setAttribute('aria-pressed',String(s===b));act(k)}
 $(id).append(b)}
 $(id).children[Object.keys(items).indexOf(chosen)].click()
}
nav('game',gameNames,'feedback',k=>{$('variant').src=$('full').href='woodB/'+k+'.png';$('tag').textContent=gameNames[k];$('pixels').textContent=counts[k]+' pixels verskil met minstens 5 kleurvlakke in een kanaal.'})
function slider(){const v=$('split').value+'%';$('div').style.left=v;$('variant').style.clipPath='inset(0 0 0 '+v+')'}
$('split').oninput=slider;slider()
const subjectsAf={grass:'Gras',bark:'Bas',leaves:'Blare',soil:'Grond',water:'Water',light:'Lig'}
const context={grass:'Gras met blare teenoor yl gras.',bark:'Twee verskillende bruin boombasoppervlakke.',leaves:'Gevalle blare op ’n woudvloer.',soil:'Bewerkte grond teenoor droë grond.',water:'Water in twee meerlandskappe.',light:'Die lug naby die son in twee panoramas.'}
function show(id,rgb){const ctx=$(id).getContext('2d'),img=ctx.createImageData(256,256);for(let i=0;i<65536;i++){img.data.set(rgb.subarray(i*3,i*3+3),4*i);img.data[4*i+3]=255}ctx.putImageData(img,0,0)}
let current='grass'
for(const [k,n] of Object.entries(names))$('mode').add(new Option(n,k))
$('mode').value='feedback'
function update(){
 const k=current,m=$('mode').value,p=record.practice[k],r=rows[k],c=r[m].code
 show('out',render(k,p.seed,c,p.palette))
 $('formula').textContent='Resep '+c+' · breedte, hoogte, korrel'
 $('result').textContent='Fout op B vir dié resep  ·  '+num(r[m].primary)
 $('explain').textContent=context[k]
 $('scores').innerHTML=Object.entries({...names,copy:'Kopie van A se syfers'}).map(([id,name])=>'<tr class="'+(id===m?'sel':'')+'"><td>'+name+'</td>'+['practice','primary','extra'].map(t=>'<td>'+num(r[id][t])+'</td>').join('')+'</tr>').join('')
}
$('mode').onchange=update
nav('tabs',subjectsAf,'grass',k=>{current=k;refs[k].forEach(({id,x,y},i)=>{
 const slot=i?'b':'a',link=$('l'+slot),el=document.createElement('img')
 const wide=['water','light'].includes(k)
 el.alt=id;el.src='refs/'+id+'.jpg';el.style.width=(wide?3200:400)+'%';el.style.left=(-100*x/256)+'%';el.style.top=(-100*y/256)+'%'
 $(slot).replaceChildren(el);link.textContent=id.replaceAll('_',' ')+' ↗';link.href='https://polyhaven.com/a/'+id
});update()})
const capsule=withWeather(demo()),tree=restore(demo()).events.find(e=>e[2]==='bark')
const cacheSurface=surface,xyGrass=record.practice.grass.numeric.slice(0,2)
const cached=surface('grass',record.practice.grass.seed,xyGrass,256)
surface=(k,seed,xy,size)=>k==='grass'&&xy===xyGrass&&size===256&&seed===record.practice.grass.seed?cached:cacheSurface(k,seed,xy,size)
function refresh(){
 const day=+$('day').value,wind=+$('wind').value/10,wet=+$('wet').value/100,light=+$('sun').value/100,season=$('season').value
 const v=weather(capsule,day,{wind,wet,light,temperature:{normal:20,cool:8,warm:30}[season],season,frequency:2,seconds:.5})
 show('blade',v.rgb)
 $('state').innerHTML='<small>Toestand op dag '+day+'</small><h2>'+num(100*v.exposure)+'%</h2>Drukspoor op die gras<p>Merk op bas &nbsp; '+(day<tree[1]?0:tree[4]*restore(demo()).profiles.bark.response/100)+'%<br>Windkrag &nbsp; '+num(wind)+' mN<br>Graspunt &nbsp; '+num(v.tip)+' mm<br>Vog &nbsp; '+Math.round(wet*100)+'%<br>Lig &nbsp; '+Math.round(light*100)+'%</p><small>'+capsule.length+' grepe met weerprofiel</small>'
}
for(const k of ['day','wind','wet','sun','season'])$(k).oninput=refresh
refresh()
</script></html>
