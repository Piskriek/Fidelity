// Optional integration check. Uses a fresh Chrome profile. Install Playwright externally.
const {chromium}=require(process.env.PLAYWRIGHT_PATH || 'playwright');
const path=require('node:path');
const assert=require('node:assert/strict');
const {pathToFileURL}=require("node:url");
const fs=require('fs');
(async()=>{
const browser=await chromium.launch({channel:'chrome',headless:true});
try{
 const context=await browser.newContext({viewport:{width:1440,height:990},acceptDownloads:true});
 const p=await context.newPage();
 const issues=[];p.on('pageerror',e=>issues.push(e.message));p.on('request',r=>{if(!r.url().startsWith('file:'))issues.push(r.url())});
 p.setDefaultTimeout(8000);
 const url=pathToFileURL(path.join(__dirname,'Fidelity-Aflewerings.html')).href;
 await p.goto(url);

 const status=()=>p.locator('#job .status').innerText();
 const field=i=>p.locator('[data-field="'+i+'"]');
 const choose=i=>p.locator('[data-ref="RP-'+i+'"]').click();
 const assertState=async(s)=>assert.equal(await status(),s);
 const change=async (i,v)=>{await field(i).selectOption(String(v));await p.waitForFunction(([i,v])=>document.querySelector('[data-field="'+i+'"]').value===v&&document.querySelector('#job .mono').textContent.includes('WEERGAWE'),[i,String(v)]);await p.waitForFunction(()=>document.querySelector('#message').textContent.includes('gestoor'));};
 assert.deepEqual(issues,[]);
 await assertState('Opheldering');
 assert.equal(await p.isDisabled('#send'),true);
 await change(0,0);
 await p.waitForSelector('#send:enabled');
 await assertState('Gereed');
 const second=await p.context().newPage();await second.goto(url);
 await p.click('#send');await p.waitForSelector('#job .SENT');
 await second.click('#send',{timeout:3000});await second.waitForFunction(()=>document.querySelector('#message').textContent.includes('intussen verander'));
 assert.match(await second.innerText('#message'),/intussen verander/);
 let staleExport=false;
 second.on('download',()=>{staleExport=true});
 await second.evaluate(()=>{document.querySelector('#message').textContent=''});
 await second.click('#download');
 await second.waitForFunction(()=>document.querySelector('#message').textContent.includes('intussen verander'));
 assert.equal(staleExport,false);
 await second.close();
 await p.reload();await assertState('Versend');assert.ok(await p.isDisabled('#send'));
 assert.ok(await field(0).isDisabled());
 const dl=p.waitForEvent('download');await p.click('#download');const d=await dl;
 const data=JSON.parse(fs.readFileSync(await d.path(),'utf8'));assert.equal(data.record.receipt,'RP-1001-R2');
 await choose(1002);await assertState('Opheldering');
 await change(1,1); await p.waitForSelector('#job .DECLINED');
 await choose(1003);await assertState('Gereed');
 await change(5,2);await p.waitForSelector('#job .PENDING');
 await change(0,1);await p.waitForSelector('#job .DECLINED');
 await choose(1004);await assertState('Geweier');
 await p.selectOption('#filter','SENT');assert.equal(await p.locator('.ticket').count(),1);
 await p.click('#create');await p.waitForSelector('[data-ref="RP-1007"]');
 await assertState('Opheldering');
 assert.equal(await p.locator('#job .attention').count(),12);
 for(let i=0;i<12;i++){
   await field(i).selectOption('0');
   await p.waitForFunction(n=>document.querySelector('#job .mono').textContent.endsWith('WEERGAWE '+n),i+2);
 }
 await assertState('Gereed');await p.click('#send');await p.waitForSelector('#job .SENT');
 await p.click('#learnTab');
 assert.match(await p.innerText('#learn'),/47\/96/);
 for(let i=0;i<4;i++){await p.click('#deskTab');await p.click('#learnTab')}
 await p.click('#back');await p.reload();
 await choose(1007);await assertState('Versend');
 await p.locator('summary').click();assert.equal(await p.locator('.log p').count(),14);
 await choose(1005);
 for(const width of [1280,1024,768,390,360]){
   await p.setViewportSize({width,height:850});assert.equal(await p.evaluate(()=>document.documentElement.scrollWidth),width);
 }
 const backup=await p.evaluate(()=>localStorage.getItem(localStorage.key(0)));
 await p.evaluate(()=>{
   const key=localStorage.key(0),list=JSON.parse(localStorage.getItem(key));
   list[3].states[0]=0; // unmodified RP-1004 had a definitive refusal
   localStorage.setItem(key,JSON.stringify(list));
 });
 await p.reload();
 assert.ok(await p.isDisabled('#create'));assert.equal(await p.locator('#send').count(),0);
 await p.evaluate(()=>localStorage.setItem(localStorage.key(0),'[{}]'));await p.reload();
 assert.ok(await p.isDisabled('#create'));assert.equal(await p.locator('#send').count(),0);
 await p.evaluate(value=>localStorage.setItem(localStorage.key(0),value),backup);
 const limited=await context.newPage();
 await limited.addInitScript(()=>{
   Storage.prototype.setItem=()=>{throw Error('Test quota')};
 });
 await limited.goto(url);
 await limited.click('#create');
 await limited.waitForFunction(()=>document.querySelector('#message').textContent.includes('Test quota'));
 assert.equal(await limited.locator('.ticket').count(),7);
 await limited.close();
 const session=await context.newPage();
 await session.addInitScript(()=>{
   Storage.prototype.getItem=()=>{throw Error('No storage')};
 });
 await session.goto(url);
 assert.match(await session.innerText('#persistence'),/Slegs hierdie sessie/);
 await session.click('#create');
 await session.waitForSelector('[data-ref="RP-1007"]');
 await session.reload();
 assert.equal(await session.locator('.ticket').count(),6);
 await session.close();
 assert.deepEqual(issues,[]);
 console.log('Chrome passed: decision, clarification, correction, refusal, restart, stale write and export, receipt, download, filter, creation, 12 revisions, tabs, log, five widths, changed seed and malformed local data, storage denial and quota, no external main page requests.');
}finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
