// Optional Chrome integration test. Supply Playwright externally.
const assert=require('node:assert/strict');
const {pathToFileURL}=require('node:url');
const {join}=require('node:path');
const {chromium}=require(process.env.PLAYWRIGHT_PATH||'playwright');
(async()=>{
 const browser=await chromium.launch({channel:'chrome',headless:true});
 try{
   const p=await browser.newPage({viewport:{width:1330,height:850}});
   const issues=[];
   p.on('pageerror',e=>issues.push(e.message));
   p.on('request',r=>{if(!r.url().startsWith('file:'))issues.push(r.url())});
   await p.goto(pathToFileURL(join(__dirname,'Fidelity-Observer.html')).href);
   p.setDefaultTimeout(4000);
   const pick=(id,index)=>p.selectOption('#'+id,{index});
   const title=()=>p.locator('#result h2').innerText();
   assert.equal(await title(),'Probleem aangemeld');
   if(process.env.OBSERVER_SCREENSHOT)await p.screenshot({path:process.env.OBSERVER_SCREENSHOT,fullPage:true});
   let held=0,exercises=0;
   for(let a=0;a<5;a++)for(let b=0;b<5;b++){
     await pick('a',a);await pick('b',b);
     const issue=a===4||b===4;
     assert.equal(await p.isHidden('#proposal'),issue);
     if(issue){
       held++;
       assert.equal(await title(),'Probleem aangemeld');
       assert.ok((await p.innerText('#result')).includes('CONFLICT-3-'+a+'-'+b));
       continue;
     }
     const index=a===1||b===1?1:a===2?2:b===2?3:0;
     assert.equal(await title(),['Oordrag toegelaat','Oordrag geweier','Toestemming ontbreek','Die seël is nog onbevestig'][index]);
     for(let action=0;action<5;action++){
       await pick('first',action);
       const page=await p.innerText('#result');
       assert.equal(page.includes('raamwerk slaan A'),b!==1&&action!==4);
       assert.equal(page.includes('Agent kies self'),b!==1&&action===4);
       assert.equal(page.includes('gebreekte seël'),b===1);
       assert.equal(page.includes('Agent weier reeds'),b===1&&action===1);
       assert.equal(page.includes('ander voorstel word gekeer'),b===1&&action!==1);
     }
     for(let action=0;action<4;action++){
       await pick('proposal',action);
       const page=await p.innerText('#result');
       assert.equal(page.includes('Die voorstel is gekeer'),action!==index);
       assert.equal(page.includes('Net die konsepvraag oor A'),action===index&&index===2);
       assert.equal(page.includes('Net die konsepvraag oor B'),action===index&&index===3);
       exercises++;
     }
   }
   assert.equal(held,9);
   assert.equal(exercises,64);
   for(const width of [1024,768,390,360]){
     await p.setViewportSize({width,height:850});
     await pick('a',2);await pick('b',3);
     assert.equal(await p.evaluate(()=>document.documentElement.scrollWidth),width);
     await p.click('#reset');
     assert.equal(await title(),'Probleem aangemeld');
     assert.equal(await p.evaluate(()=>document.documentElement.scrollWidth),width);
   }
   assert.deepEqual(issues,[]);
   console.log('Chrome passed 9 conflicts, 80 first and 64 final proposals, reset, four widths, no external requests.');
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
