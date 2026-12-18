// Usage: node browser.cjs <playwright-core module path> <local viewer.html>
const assert=require('node:assert/strict');
const {pathToFileURL}=require('node:url');
const {chromium}=require(process.argv[2]);
const url=pathToFileURL(process.argv[3]).href;

(async()=>{
 const {green}=await import('./green.mjs');
 const browser=await chromium.launch({channel:'chrome',headless:true,args:['--use-angle=swiftshader','--enable-unsafe-swiftshader']});
 try {
   const page=await browser.newPage({viewport:{width:1330,height:900}});
   const errors=[], outbound=[];
   page.setDefaultTimeout(15000);
   page.on('pageerror',e=>errors.push(e.message));
   page.on('request',r=>{if(!r.url().startsWith('file:'))outbound.push(r.url().slice(0,25));});
   await page.addInitScript(()=>{
     const m=window.audit={draws:[],contexts:0,twice:false,ticks:[],frames:[]};
     const orig=HTMLCanvasElement.prototype.getContext;
     HTMLCanvasElement.prototype.getContext=function(kind,...args){
       if(kind.startsWith('webgl')) m.contexts++;
       return orig.call(this,kind,...args);
     };
     for(const key of ['drawElements','drawArrays','drawElementsInstanced','drawArraysInstanced','drawRangeElements']){
       const original=WebGL2RenderingContext.prototype[key];
       WebGL2RenderingContext.prototype[key]=function(...args){
         const send=()=>{
           // The instanced mesh has identity transform. Invert the actual rigid view.
           const program=this.getParameter(this.CURRENT_PROGRAM);
           const v=this.getUniform(program,this.getUniformLocation(program,'modelViewMatrix'));
           const origin=[0,4,8].map(k=>-(v[k]*v[12]+v[k+1]*v[13]+v[k+2]*v[14]));
           m.draws.push([key,document.querySelector('[aria-pressed=true]')?.dataset.view,
             !!this.getParameter(this.FRAMEBUFFER_BINDING),args.at(-1),origin]);
           queueMicrotask(()=>{if(args.at(-1)!==Number(document.getElementById('blocks').textContent))
             throw Error('Stale instances');});
           original.apply(this,args);
         };
         send();
         if(m.twice) send();
       };
     }
     addEventListener('DOMContentLoaded',()=>{
       new MutationObserver(()=>{
         m.ticks.push(document.getElementById('clock').textContent);
         m.frames.push(['clock','gert','lerato','news'].map(id=>document.getElementById(id).textContent));
       })
         .observe(document.getElementById('clock'),{childList:true});
     });
   });
   const click=sel=>page.locator(sel).click(), get=sel=>page.locator(sel).innerText();
   const audit=()=>page.evaluate(()=>window.audit);
   const inspect=async()=>Promise.all(['#clock','#gert','#lerato','#news'].map(get));
   const go=async cmd=>{
     await click('[data-act='+cmd+']');
     await page.waitForSelector('#go:enabled');
   };
   const view=async id=>click('[data-view='+id+']');
   const quality=async level=>page.selectOption('select',{index:level});
   const digest=()=>page.evaluate(()=>{
     const s=document.querySelector('canvas').toDataURL();
     let n=1;
     for(const c of s) n=Math.imul(n,31)+c.charCodeAt(0)|0;
     return n;
   });
   async function play(variant) {
     const states=[], host=green(), expected=[], frames=[];
     for(const action of ['wave','screen','day','wave','turn','day']){
       if(variant){
         await view(variant[states.length]);
         if(variant[states.length]!=='data') await quality(states.length%3);
         else assert.ok(await page.locator('select').isDisabled());
       }
       const before=(await audit()).ticks.length;
       const steps=host.act(action);
       expected.push(...steps.map(s=>'Dag '+s.day+' · '+s.tick));
       await go(action);
       assert.deepEqual((await audit()).ticks.slice(before),expected.slice(-steps.length));
       const shown=(await audit()).frames.slice(before);
       if(action==='day'){
         assert.equal(shown[0][3],'Jy is terug op die setperk. Kyk wie jou herken.');
         assert.match(shown[1][3],/^Gert groet jou/);
       }
       frames.push(...shown);
       states.push(await inspect());
     }
     assert.match(states[0][2],/Knik vir Gert/);
     assert.match(states[2][1],/Groet jou weer/);
     assert.doesNotMatch(states[2][2],/Groet jou weer/);
     assert.match(states[3][2],/Waai terug/);
     assert.match(states[5][2],/Sien niemand/);
     return {states,frames};
   }
   await page.goto(url+'?data');
   await go('day');
   assert.match(await get('#news'),/^Niemand/);
   await click('#reset');
   const baseline=await play();
   assert.equal((await audit()).contexts,0);
   assert.equal((await audit()).draws.length,0);
   await page.goto(url);
   assert.equal((await audit()).draws.length,1);
   const samples=[];
   for(const index of [2,0,1,2]){
     await quality(index);
     samples.push([Number(await get('#blocks')),await digest()]);
   }
   assert.deepEqual(samples[0],samples[3]);
   assert.ok(samples[1][0]<samples[2][0] && samples[2][0]<samples[0][0]);
   assert.equal(new Set(samples.map(s=>s[1])).size,3);
   assert.deepEqual(await play(),baseline);
   const human=(await audit()).draws;
   assert.ok(human.every(d=>d[1]==='all'&&!d[2]));
   assert.equal(human.length,17);
   assert.equal(await get('#resident'),'0');
   await click('#reset');
   assert.deepEqual(await play(['lerato','all','gert','lerato','data','lerato']),baseline);
   await click('#reset');
   const hashes=[];
   for(const name of ['gert','lerato','gert']){
     await view(name);
     hashes.push(await digest());
   }
   assert.equal(hashes[0],hashes[2]);
   assert.notEqual(hashes[0],hashes[1]);
   const m=await audit();
   assert.ok(m.draws.every(d=>!d[2] && d[0]==='drawElementsInstanced' && d[3]>0));
   for(const [,seat,,,origin] of m.draws) {
     const xyz={all:[0,5.8,10.3],gert:[-3,1.55,-1],lerato:[3,1.55,-1]}[seat];
     assert.ok(origin.every((value,k)=>Math.abs(value-xyz[k])<0.0001),JSON.stringify({seat,origin}));
   }
   const eyes=m.draws.filter(d=>d[1]!=='all').length;
   assert.equal(eyes,Number(await get('#resident')));
   assert.equal(m.draws.length-eyes,Number(await get('#overview')));
   await page.waitForTimeout(750);
   assert.equal((await audit()).draws.length,m.draws.length);
   await page.evaluate(()=>window.audit.twice=true);
   await view('all');
   assert.equal((await audit()).draws.length,m.draws.length+2);
   assert.equal(Number(await get('#overview'))+eyes,m.draws.length+1);
   await page.evaluate(()=>window.audit.twice=false);
   await page.setViewportSize({width:390,height:844});
   await click('#go');
   await click('#reset');
   await page.waitForTimeout(1000);
   assert.equal(await get('#clock'),'Dag 1 · 0');
   await view('lerato');
   await go('wave');
   assert.match(await get('#lerato'),/Knik vir Gert/);
   assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
   assert.deepEqual(errors,[]);
   assert.deepEqual(outbound,[]);
   console.log(JSON.stringify({dataContexts:0,humanDraws:human.length,eyeDrawsInHuman:0,eyes,
     blocks:[samples[1][0],samples[2][0],samples[0][0]],idleMs:750,extraDrawDetected:true,errors,outbound}));
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
