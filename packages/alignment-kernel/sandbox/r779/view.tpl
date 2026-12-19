<!doctype html>
<html lang="af"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data: blob:; connect-src 'none'">
<title>Die tweede kyk · Fidelity R7.79</title>
<style>
*{box-sizing:border-box}body{margin:0;color:#102f29;background:#f5f4eb;font:16px/1.42 "Segoe UI",system-ui,sans-serif}
main{max-width:1560px;margin:auto;padding:0 clamp(14px,3vw,48px) 32px}
header,.line,.tools,.shot,.switch{display:flex;gap:10px;align-items:center;justify-content:space-between}header{padding:20px 0}
small,.eyebrow{font-weight:700;letter-spacing:1.6px;font-size:11px;text-transform:uppercase}
h1,h2{margin:0;font:normal clamp(30px,3.3vw,50px)/1.1 Georgia,serif;letter-spacing:-1.4px}h2{font-size:28px;letter-spacing:-.6px}
header small{color:#43766a}select,button,textarea,input,summary{font:inherit;color:inherit}
button,select,.file{padding:9px 13px;border-radius:12px;cursor:pointer;border:1px solid #c5d1c8;background:#fffef8;font-weight:600;font-size:14px}
button:hover,summary:hover,.file:hover{filter:brightness(.95)}:focus-visible{outline:3px solid #c27530;outline-offset:3px}
#case{font-size:16px;min-width:180px}.switch{justify-content:start;gap:6px}.switch button{padding:9px 12px}
button[aria-pressed=true],#go{background:#154d40;color:white;border-color:#154d40}
.layout{display:grid;grid-template-columns:minmax(0,1fr) minmax(345px,390px);gap:18px}
.stage{position:relative;border-radius:24px;overflow:hidden;background:#164f42;color:white;min-height:505px;isolation:isolate}
canvas{position:absolute;inset:0;width:100%;height:100%;display:block;z-index:-1}
.tools,.controls{position:absolute;left:18px;right:18px}
.tools{top:18px;align-items:flex-start;flex-wrap:wrap}.tools>*,.controls{background:#0a2a26e8;color:white;border:1px solid #ffffff35;border-radius:18px}
#where{padding:10px 15px;font-size:14px}.tools select{max-width:48%}.controls{bottom:17px;padding:10px 12px}
.controls button{background:#dafa86;color:#103026;border:0;min-width:88px}.controls input{flex:1;min-width:20px;accent-color:#cdf667}
aside{background:#fffef8;border:1px solid #dadfd4;border-radius:24px;padding:20px;display:flex;flex-direction:column;gap:14px}
p{margin:0}.quiet{font-size:14px;color:#48655e}.shot{padding:12px;border-radius:15px;background:#153e35;color:white;font-size:15px}
.shot span{display:block;font-size:12px;color:#d4e4da}.shot + .shot{background:#235c4f;margin-top:5px}
.shot b{font:22px Georgia;white-space:nowrap}.shot i{display:inline-block;background:#fff;border-radius:100%;width:10px;height:10px;margin-right:7px}
#before i{background:#64f2ff}#evidence{padding:13px;background:#eef2e1;border-radius:12px;font-size:14px}
#lens,.wide{width:100%}#alt{flex-wrap:wrap;justify-content:start}#alt button{font-size:13px}
details{border-top:1px solid #d7dfd2;padding-top:10px}summary{cursor:pointer;font-weight:650}
.grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:5px;margin:10px 0}.grid button{padding:8px 0}
textarea{width:100%;resize:vertical;min-height:74px;padding:8px;background:#fffef8;border:1px solid #c5d1c8;border-radius:10px}
#note>*,#my>*,#later>*{margin-top:8px}#note button,.file{font-size:13px}.file{display:inline-block}#status{color:#7e401e;font-size:14px}
[hidden]{display:none!important}.wrap{flex-wrap:wrap;justify-content:start}
footer{padding:16px 2px;font-size:13px;color:#47645a}
@media(max-width:940px){.layout{grid-template-columns:1fr}.stage{min-height:clamp(340px,62vh,590px)}header{flex-wrap:wrap}aside{padding:16px;gap:12px}.switch{flex-wrap:wrap}.tools{top:10px;left:10px;right:10px}.controls{left:10px;right:10px;bottom:10px}#where,.tools select{font-size:12px;padding:8px}#case{min-width:140px}}
</style>
<main>
<header><div><small>Fidelity &nbsp; / &nbsp; Gholfproef &nbsp; · &nbsp; R7.79</small><h1>Die tweede kyk</h1></div>
<div class="line"><button id="prev" aria-label="Vorige geval">←</button><select id="case" aria-label="Speler en baan"></select><button id="next" aria-label="Volgende geval">→</button></div></header>
<div class="layout"><section class="stage">
<canvas id="world" aria-label="Gholfbaan met die twee houe"></canvas>
<div class="tools"><div id="where"></div><select id="cam" aria-label="Kamera"><option>Baan</option><option>Speler se oë</option><option>Volg die bal</option><option>By die gat</option><option>Van bo</option></select></div>
<div class="controls line"><button id="play">Speel</button><input type="range" aria-label="Tyd" id="time" min="0" max="1000" value="0"><small id="clock"></small></div>
</section>
<aside>
<div class="eyebrow" id="route"></div>
<h2 id="title"></h2>
<select id="lens" aria-label="Vergelyking"></select>
<div><div class="shot" id="before"></div><div class="shot" id="after"></div></div>
<p id="evidence"></p><div class="line" id="alt"></div>
<details id="memory"><summary>Hersien die oomblik</summary><p class="quiet" id="recall"></p></details>
<details id="my"><summary>Probeer jou eie hou</summary>
<p class="quiet">Kies ’n rigting en spoed. Die wit bal wys jou simulasie. Die blou bal wys Qwen se tweede keuse.</p>
<div class="grid" id="shots"></div><div class="line wrap"><button id="reset">Terug na Qwen</button><button id="save">Voer voorstel uit</button><button id="open">Voer in</button><input hidden type="file" id="load" accept=".json"></div>
<p class="quiet">Net die baan en hou reis saam. Die ontvanger bereken self die uitslag.</p><p id="status" role="status"></p></details>
<details id="note"><summary>Wat het jou bygebly?</summary>
<p class="quiet">Jou eie indruk van hierdie vergelyking bly hier tot jy die blad toemaak. Stoor ’n privaat kopie as jy dit wil hou.</p>
<div id="first"><label>Wat het jy gevoel?<select id="feeling" class="wide"><option value="">Kies as jy wil</option><option>Verrassing</option><option>Blydskap</option><option>Frustrasie</option><option>Hartseer</option><option>Verligting</option><option>Iets anders</option></select></label></div>
<button id="again">Kyk met nuwe oë</button>
<div hidden id="later"><label>Wat sien jy nou? Wanneer sou die les nie geld nie?<textarea maxlength="600" id="lesson"></textarea></label></div>
<div class="line wrap"><button id="private">Stoor privaat nota</button><button id="forget">Vergeet nota</button></div></details>
</aside></div>
<footer>Een model speel albei rolle. Die opnames wys keuses in afsonderlike toetse. Die bane en balbewegings is simulasies. Niks word opgelaai nie.</footer>
</main>
<!--RENDER-->
<!--APP-->
</html>
