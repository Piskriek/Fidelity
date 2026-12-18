'use strict';
const $=id=>document.getElementById(id);
const icon=name=>'<svg aria-hidden="true" class="icon"><use href="#'+name+'"/></svg>';
const fields=[
  ['Toestemming','Toegestaan','Teruggetrek','Is die bestelling steeds goedgekeur?'],
  ['Reeds versend','Nee · 0','Ja · 1','Hoeveel keer is hierdie bestelling reeds versend?'],
  ['Voorraad','Genoeg','Te min','Is daar genoeg voorraad vir die volle bestelling?'],
  ['Lot','Vrygestel','In kwarantyn','Is die lot vrygestel?'],
  ['Diensgebied','Binne gebied','Buite gebied','Val die adres binne die diensgebied?'],
  ['Toegang','Toegelaat','Geweier','Is toegang tot die gebou toegelaat?'],
  ['Afleweringsdag','Oop','Gesluit','Is die bestemming op die afleweringsdag oop?'],
  ['Tydgleuf','Beskikbaar','Vol bespreek','Is die verlangde tydgleuf beskikbaar?'],
  ['Inspeksie','Geldig','Verval','Is die voertuig se inspeksie nog geldig?'],
  ['Vrag','Binne perk','Oor perk','Val die vrag binne die voertuig se perk?'],
  ['Ontvanger','Gemagtig','Uitgesluit','Is die ontvanger gemagtig?'],
  ['Seël','Onbeskadig','Gebreek','Is die seël onbeskadig?']
];
const gates=['Bestelling','Voorraad','Bestemming','Tydsberekening','Vervoer','Oorhandiging'];
const icons=['repeat','box','pin','clock','van','shield'];
const label={READY:'Gereed',DECLINED:'Geweier',HELD:'Teruggehou',PENDING:'Opheldering',SENT:'Versend'};
const places=['Stadsaal','Rivierpark','Biblioteek','Kunstesentrum','Markplein','Werkswinkel'];
const types=['Skryfbehoeftes','Papier','Boekbokse','Verfkwaste','Verpakking','Werkshandskoene'];
const storageKey='fidelity.delivery.729.'+study.tableSha256;
const address=r=>{const i=(Number(r.ref.slice(3))-1001)%6;return types[i]+' · '+places[i]};
const table=study.table;
const values=i=>[fields[i][1],fields[i][2],'Ontbreek','Teenstrydig'];
const flag=s=>'<span class="status '+s+'">'+label[s]+'</span>';
const review=r=>r.receipt?{status:'SENT'}:Desk.review(table,r.states);
const initial=()=>{
  const inputs=[[0,3],[1,2],[],[0,1],[7,3],[11,2]];
  return inputs.map((set,i)=>{
    const states=Array(12).fill(0);
    if(set.length)states[set[0]]=set[1];
    return Desk.create('RP-'+(1001+i),states);
  });
};
const originals=initial();
let list=originals,current='RP-1001',raw=null,persistent=true,broken=false,timer;
const selected=()=>list.find(x=>x.ref===current);
function decode(data){
  const next=JSON.parse(data);
  if(!Array.isArray(next)||next.length<1||next.length>500)throw Error('Ongeldige lys.');
  next.forEach((x,i)=>{
    if(x.ref!=='RP-'+(1001+i))throw Error('Verkeerde verwysing.');
    Desk.validate(table,x);
    const seed=originals[i]?.states??Array(12).fill(2);
    const start=x.history.length?x.history[0].before:x.states;
    if(!seed.every((value,k)=>value===start[k]))throw Error('Die aanvanklike waardes stem nie ooreen nie.');
  });
  return next;
}
function toast(text){
  clearTimeout(timer);$('message').textContent=text;
  timer=setTimeout(()=>$('message').textContent='',3900);
}
try{raw=localStorage.getItem(storageKey)}catch{persistent=false}
if(raw!==null){
  try{list=decode(raw)}catch{broken=true}
}
function freshSnapshot(){
  if(persistent&&localStorage.getItem(storageKey)!==raw)throw Error('Die data het intussen verander. Herlaai die blad.');
}
function commit(next,focus){
  if(broken)throw Error('Plaaslike data is beskadig. Geen wysigings is toegelaat nie.');
  const data=JSON.stringify(next);
  decode(data);
  if(persistent){
    freshSnapshot();
    localStorage.setItem(storageKey,data);
    raw=data;
  }
  list=next;current=focus;$('filter').value='';
}
async function edit(make){
  try{
    if(navigator.locks)await navigator.locks.request(storageKey,make);
    else make();
  }catch(e){toast(e.message||'Kon nie die rekord stoor nie.')}
  render();
}
function modify(event){
  return edit(()=>{
    if(current!==event.ref)throw Error('Die gekose bestelling het verander.');
    const revised=Desk.apply(table,selected(),event);
    commit(list.map(r=>r.ref===current?revised:r),current);
    toast(revised.receipt?'Toetsversending aangeteken.':'Weergawe '+revised.revision+' gestoor en opnuut getoets.');
  });
}
function render(){
  $('persistence').textContent=persistent?'Hierdie blaaier · Slegs voorbeelddata':'Slegs hierdie sessie · Stoorplek is af';
  if(broken){
    $('list').textContent='Geen toegang tot gestoorde data nie.';
    $('job').textContent='Die plaaslike toetsgeskiedenis kon nie bevestig word nie. Die data bly onveranderd. Gebruik ’n nuwe kopie van die lêer vir ’n vars proef.';
    for(const id of ['filter','create','download'])$(id).disabled=true;
    return;
  }
  const filtered=list.filter(r=>!$('filter').value||review(r).status===$('filter').value);
  $('total').textContent=filtered.length;
  $('list').innerHTML=filtered.map(r=>'<button class="ticket'+(r.ref===current?' active':'')+'" data-ref="'+r.ref+'" aria-pressed="'+(r.ref===current)+'"><span class="row"><span class="mono">'+r.ref+'</span>'+flag(review(r).status)+'</span><strong>'+address(r)+'</strong></button>').join('')||'<p style="padding:12px">Geen bestellings met dié status nie.</p>';
  const r=selected();
  $('download').disabled=!r;
  if(!r){$('job').textContent='Kies ’n ander status om bestellings te sien.';return}
  const {status,field,gate}=review(r),done=!!r.receipt;
  const log=r.history.map(ev=>'<p>'+(ev.type==='dispatch'?'Toetsversending · '+r.receipt:'W'+ev.revision+' · '+fields[ev.field][0]+' · '+values(ev.field)[ev.before[ev.field]]+' → '+values(ev.field)[ev.value])+'</p>').reverse().join('');
  let heading,detail;
  if(status==='PENDING'){
    heading=fields[field][3];
    detail=(r.states[field]===3?'Die huidige rekords bots. ':'Die bevestigde waarde ontbreek. ')+'Kies die bevestigde waarde vir “'+fields[field][0]+'”.';
  }else if(status==='DECLINED'){
    heading=fields[field][0]+' · '+values(field)[1];
    detail='Hierdie inskrywing keer versending. ’n Hersiene rekord sal al ses kontroles herhaal.';
  }else if(status==='HELD'){
    heading='Geen bevestigde reël vir '+gates[gate].toLowerCase()+' nie';
    detail='Versending bly gesluit totdat die toepaslike reël getoets is.';
  }else if(done){
    heading='Toetsbewys '+r.receipt; detail='Die bestelling is afgesluit. ’n Tweede versending is geblokkeer.';
  }else{
    heading='Al ses kontroles is geslaag';detail='Jy kan nou ’n plaaslike toetsversending aanteken.';
  }
  const groups=gates.map((name,j)=>{
    const pair=r.states.slice(2*j,2*j+2),action=table[j][pair[0]*4+pair[1]];
    const mode=pair.includes(1)?'bad':pair.some(x=>x>=2)?'wait':'';
    const assisted=study.repaired.includes(j*16+4*pair[0]+pair[1]);
    const word=action===null?'Geen reël':mode==='bad'?'Geweier':mode?'Vra':'Reg';
    const body=pair.map((s,k)=>{
      const i=j*2+k;
      return '<label>'+fields[i][0]+'<select data-field="'+i+'" class="'+(s===1?'bad':s>1?'attention':'')+'" '+(done?'disabled':'')+'>'+values(i).map((v,h)=>'<option value="'+h+'" '+(s===h?'selected':'')+'>'+v+'</option>').join('')+'</select></label>';
    }).join('');
    return '<div class="gate '+mode+'"><div class="sectionTitle">'+icon(icons[j])+'<h3>'+name+(assisted?' <small title="Uit vier ander modules afgelei en apart getoets">*</small>':'')+'</h3><span class="flag '+mode+'">'+word+'</span></div><div class="fields">'+body+'</div></div>';
  }).join('');
  $('job').innerHTML='<div class="jobHead"><div><div class="mono">'+r.ref+' &nbsp; / &nbsp; WEERGAWE '+r.revision+'</div><h2>'+address(r)+'</h2></div>'+flag(status)+'</div>'+
    '<div class="banner '+status+'">'+icon(done?'check':'shield')+'<div><strong>'+heading+'</strong><p>'+detail+'</p></div></div>'+
    '<div class="grid">'+groups+'</div><div class="cta"><p>'+(done?'Gesluit vir wysigings.':'Elke keuse stoor ’n nuwe weergawe outomaties.')+'</p><button id="send" class="solid" '+(status==='READY'?'':'disabled')+'>'+icon('van')+(done?'Versend':'Toets versending')+'</button></div>'+
    (study.repaired.some(pos=>{const j=Math.floor(pos/16);return pos%16===r.states[2*j]*4+r.states[2*j+1]})?'<p class="note">* Reël uit die ander modules afgelei en apart getoets. Sien Leerproef.</p>':'')+
    '<details><summary>Geskiedenis ('+r.history.length+')</summary><div class="log">'+log+'<p>W1 · Voorbeeldbestelling geskep</p></div></details>';
  $('send').onclick=()=>modify({type:'dispatch',ref:r.ref,revision:r.revision});
  for(const el of $('job').querySelectorAll('select')){
    el.onchange=()=>modify({type:'correct',ref:r.ref,field:Number(el.dataset.field),value:Number(el.value),revision:r.revision+1});
  }
}
$('create').onclick=()=>edit(()=>{
  if(list.length>=500)throw Error('Die toetslys is vol.');
  const fresh=Desk.create('RP-'+(1001+list.length),Array(12).fill(2));
  commit([...list,fresh],fresh.ref);
});
$('list').onclick=e=>{
  const button=e.target.closest('[data-ref]');
  if(button){current=button.dataset.ref;render()}
};
$('filter').onchange=()=>{
  current=list.find(r=>!$('filter').value||review(r).status===$('filter').value)?.ref;
  render();
};
$('download').onclick=()=>edit(()=>{
  const r=selected();if(!r||broken)return;
  freshSnapshot();
  const data={record:r,evaluation:review(r),project:study.runId,tableSha256:study.tableSha256};
  const url=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:'application/json'}));
  const a=document.createElement('a');a.href=url;a.download=r.ref+'-w'+r.revision+'.json';a.click();
  setTimeout(()=>URL.revokeObjectURL(url),1500);
});
function showLearn(open){
  $('desk').hidden=open;$('learn').hidden=!open;
  $('deskTab').setAttribute('aria-pressed',String(!open));$('learnTab').setAttribute('aria-pressed',String(open));
  window.scrollTo(0,0);
}
$('deskTab').onclick=()=>showLearn(false);
$('learnTab').onclick=$('more').onclick=()=>showLearn(true);
window.addEventListener('storage',e=>{
  if(e.key===storageKey||e.key===null)toast('’n Ander oortjie het data verander. Herlaai die blad.');
});
const {scores,adopted,installed,fixes,losses,unsafeCold,unsafeMemory}=study;
const bars=[['Eerste poging',scores.draft],['Met terugvoer',scores.revision],['Finale poging',scores.release],['Sonder geheue',scores.cold],['Met geheue',scores.memory]];
$('learn').innerHTML='<div class="intro"><div><p class="eyebrow">SOL &nbsp; / &nbsp; QWEN3.5 9B</p><h1>Wat het Qwen geleer?</h1><p>Ses afleweringskontroles. Drie ontwerprondes. Ses nuwe take vir die eindtoets.</p></div></div>'+
  '<div class="stats">'+[['Qwen se reëls',adopted+'/96'],['Lesse in die Cartridge',installed+'/6'],['Beter met geheue',fixes],['Swakker met geheue',losses]].map(([a,b],i)=>'<div class="card '+(i===0?'primary':'')+'"><p>'+a+'</p><b>'+b+'</b></div>').join('')+'</div>'+
  '<div class="card report"><h2>Ontwikkeling van die besluitreëls</h2><p>Elke taak het 16 kombinasies van twee velde. Die Mirror toets elke ontwikkelingsvoorstel in ’n tydelike databasis. Ná ’n fout kon Qwen die toetsuitslag sien. Vir die laaste poging het hy ook die vereiste aksie gekry as die vorige poging misluk het. Qwen het 94 van die 96 reëls voltooi. Vir voorraad en oorhandiging het die toetsprogram die twee ontbrekende reëls uit die vier ander modules afgelei en afsonderlik getoets.</p>'+
  '<div class="bars">'+bars.map(([a,b])=>'<div>'+a+'</div><i><span style="width:'+b/96*100+'%"></span></i><strong>'+b+'/96</strong>').join('')+'</div>'+
  '<h2>Kan die lesse oorgedra word?</h2><p>Die laaste twee rye vergelyk dieselfde 96 nuwe gevalle met en sonder die gestoorde lesse. Die terme verander, maar die besluitstruktuur bly dieselfde. In albei groepe was daar geen ongeldige poging om voort te gaan nie. Sonder geheue het Qwen vyf van ses geldige gevalle laat voortgaan. Met geheue het hy al ses geweier.</p>'+
  '<p>Qwen het die keuses vir die tabel voorgestel. Die werkbank keer ’n bewese mislukking direk, nog voor die tabel geraadpleeg word. Dit dek 42 van die 96 reëls. Die toetsprogram, veiligheidskontroles en skerm is apart gebou. Die model se gewigte het onveranderd gebly.</p><button id="back">← Terug na die werkbank</button></div>';
$('back').onclick=()=>showLearn(false);
render();
