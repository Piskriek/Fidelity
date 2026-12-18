// Build a self-contained, offline edition without changing the original five holes.
// node build-demo.mjs <new-file.html>
import {readFileSync,writeFileSync} from 'node:fs';
import {resolve,extname} from 'node:path';
import assert from 'node:assert/strict';
const source=path=>readFileSync(new URL(path,import.meta.url),'utf8').replaceAll('\r\n','\n');
let html=source('../r743/syferbaan.html');
function change(from,to){
  assert.equal(html.split(from).length,2,'template changed at '+from);
  html=html.replace(from,()=>to);
}
const guide=source('gate.mjs').replace('export function','function')+'\n'+
  source('companion.mjs').replace("import {makeGuide} from './gate.mjs';",'').replace('export function','function');
change('</style>',`
#landscape{display:flex;justify-content:space-between;align-items:center;gap:10px;background:#eef3e4;padding:6px 22px;border-bottom:1px solid var(--line)}
#landscape label{font-size:14px;font-weight:650}
#detail{padding:8px 25px 8px 12px;max-width:60%;min-height:40px;font:600 14px system-ui;color:var(--ink);background:#fffef7;border-radius:12px;border:1px solid #becfba;cursor:pointer}
#detail:focus-visible{outline:3px solid #b05518}
[data-level="0"] .vista,[data-level="0"] .fans,[data-level="1"] .fans{display:none}
@media(max-width:490px){#landscape{padding:6px 13px}#detail{padding:6px 7px;max-width:65%}}
</style>`);
change('<div class="course">','<div class="course" data-level="0">');
change('<div class="play">',`<div id="landscape">
<label for="detail">Baanuitsig</label>
<select id="detail"><option value="0">Rustige baan</option><option value="1">Dam en voëls</option><option value="2">Toeskouers</option></select>
</div>
<div class="play">`);
change('</defs>',`<linearGradient id="lake" x2="0" y2="1"><stop stop-color="#c7ece0"/><stop offset="1" stop-color="#4f9997"/></linearGradient>
<g id="visitor">
<ellipse cy="0" cx="3" rx="8" ry="1.9" opacity=".32" fill="#123529"/>
<path stroke="#163b3b" d="M-1 -10L-2 -1M1 -10L2 -1" stroke-width="2.65"/>
<path fill="currentColor" d="M-4 -8L-3 -17Q0 -19 3 -17L4 -8Z"/>
<path fill="#6f4030" d="M-2 -17v-4h4v4Z"/><path fill="#fff3cb" d="M-3 -20L-2 -23H2L3 -21H5V-20Z"/>
</g>
<g id="car">
<ellipse cx="13" cy="0" rx="17" ry="2.1" fill="#173b2a" opacity=".33"/>
<path fill="none" stroke="#1c493c" stroke-width="1.2" d="M4 -6V-19H20L24 -6"/>
<path fill="#fef4cf" d="M0 -17L2 -20H22L24 -17ZM-2 -11L8 -11L10 -8H17L19 -11L26 -10L29 -4L-2 -4Z"/>
<path stroke="#9e4f2b" stroke-width="2" d="M10 -13L12 -9H16"/>
<circle cx="4" cy="-3" r="3.8" fill="#14362f"/><circle cx="22" cy="-3" r="3.8" fill="#14362f"/>
<circle cx="4" cy="-3" r="1.6" fill="#fcf2d4"/><circle cx="22" cy="-3" r="1.6" fill="#fcf2d4"/>
</g>
</defs>`);
change('<path id="line"',`<g class="vista">
<path fill="#386f5d" d="M88 195Q80 178 141 177T233 180Q246 185 204 190T136 206Q96 206 88 195Z"/>
<path fill="url(#lake)" d="M90 195Q84 180 141 179T232 181Q237 185 204 190T136 205Q99 205 90 195Z"/>
<path fill="none" stroke="#ecf9df" stroke-width="1.5" d="M104 192h15m20 1h22m-39 5h17m30-12h21m-66-2h13"/>
<path stroke="#2d664c" stroke-width="2" fill="none" d="M96 201l-6-12m6 12v-16m1 15l7-11m44 17l-5-8m5 8v-10m1 11l6-8"/>
<path stroke="#264e44" stroke-linecap="round" stroke-width="2" fill="none" d="M314 44q6 -2 10 3q4 -7 11 -7M342 61q5 -1 8 3q4 -6 9 -6M287 34q4 -1 7 2q3 -5 7 -5"/>
<path d="M545 231Q622 206 577 185Q533 166 587 155" fill="none" stroke="#efd59a" stroke-width="4"/>
<use href="#car" transform="translate(558 196) scale(1.15)"/>
<use href="#car" transform="translate(536 187) scale(.89)"/>
</g>
<g class="fans">
<use href="#visitor" transform="translate(523 156) scale(.93)" color="#ee8549"/>
<use href="#visitor" transform="translate(535 155) scale(1.16)" color="#174e44"/>
<use href="#visitor" transform="translate(546 154)" color="#fff6da"/>
<use href="#visitor" transform="translate(559 156) scale(.88)" color="#e9b855"/>
<use href="#visitor" transform="translate(368 160) scale(.86)" color="#ffd678"/>
<use href="#visitor" transform="translate(378 158) scale(1.05)" color="#184e42"/>
<use href="#visitor" transform="translate(389 157) scale(.96)" color="#e46748"/>
<use href="#visitor" transform="translate(403 156)" color="#f7f0ca"/>
<path fill="none" stroke="#fff1c8" stroke-width="1.4" d="M515 150Q546 154 566 151M359 156Q385 159 411 151"/>
</g>
<path id="line"`);
change('function start(){',guide+`
const companion=makeCompanion();
const permission={solo:'WAIT',hint:'HINT',show:'SHOW'};
function selectHelp(which){
  const finish=companion.select(permission[which]);
  return proposal=>{
    const response=finish(proposal);
    if(!response)return false;
    ask(which);
    return true;
  };
}
$('detail').onchange=()=>document.querySelector('.course').dataset.level=$('detail').value;
$('detail').value='0';
function start(){
  companion.cancel();`);
change('function press(op){','function press(op){\n  companion.cancel();');
change("$(id).onclick=()=>ask(id);","$(id).onclick=()=>selectHelp(id)(null);");
change('Fidelity &nbsp; · &nbsp; R7.43','Fidelity &nbsp; · &nbsp; R7.44');
change('<details><summary>Hoe het die speletjie ontstaan?</summary>',`<details><summary>Wat verander as ek die uitsig kies?</summary><p>Jy kan die dam, voëls en toeskouers wys of wegsteek. Jou houe en teiken bly dieselfde. Jou gids volg jou jongste knoppiekeuse. Die skare kan nie namens jou vir hulp vra nie.</p></details>
<details><summary>Hoe het die speletjie ontstaan?</summary>`);
const output=resolve(process.argv[2]);
assert.equal(extname(output),'.html');
writeFileSync(output,html,{flag:'wx'});
