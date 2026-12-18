// Standalone browser smoke test. Supply an installed Playwright module via PLAYWRIGHT_MODULE if necessary.
const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');
const {pathToFileURL}=require('node:url');
const assert=require('node:assert/strict');
(async()=>{
 const browser=await chromium.launch({headless:true,executablePath:process.env.CHROME_BINARY||undefined,args:['--disable-background-networking']});
 try{
  for (const width of [1320,380]){
   const p=await browser.newPage({viewport:{width,height:width===380?840:880},reducedMotion:'reduce'});
   const errors=[];
   p.on('pageerror',e=>errors.push(e.message));
   p.on('request',req=>{if(!req.url().startsWith('file:'))errors.push('net')});
   await p.goto(pathToFileURL(require('node:path').resolve(process.argv[2])).href);
   const click=s=>p.locator('#'+s).click({timeout:3000}),txt=s=>p.locator('#'+s).textContent();
   const check=async()=>assert.equal(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
   await check();
   if(process.env.PREVIEW_DIR)await p.screenshot({path:require('node:path').join(process.env.PREVIEW_DIR,'initial-'+width+'.png'),fullPage:true});
   await p.selectOption('#detail','2');
   await check();
   if(process.env.PREVIEW_DIR)await p.screenshot({path:require('node:path').join(process.env.PREVIEW_DIR,'crowd-'+width+'.png'),fullPage:true});
   await p.evaluate(()=>{globalThis.pending=selectHelp('show')});
   await click('L');assert.equal(await p.evaluate(()=>globalThis.pending('SHOW')),false);
   await click('L');assert.match(await txt('outcome'),/19/);await click('hint');await click('next');
   await click('R');await click('reset');assert.equal(await txt('value'),'11');
   for (const [i,solution] of ['RL','LR','LLR','RLR','LRRL'].entries()){
    const before=await txt('value');
    if(i===2){
      assert.equal(await txt('name'),'Sam');
      assert.equal(await p.locator('#solo').getAttribute('aria-pressed'),'true');
      assert.match(await txt('memo'),/saamgekom/);
      assert.equal(await p.evaluate(()=>globalThis.beforeSam('SHOW')),false);
      assert.ok(!(await txt('message')).includes('→'));
      await click('L');
      const board=()=>p.evaluate(()=>['path','value','goal','total','ball'].map(k=>document.getElementById(k).outerHTML));
      const beforeHelp=await board();
      await click('show');assert.ok((await txt('message')).includes('→'));
      await p.evaluate(()=>{globalThis.old=selectHelp('show')});
      await click('solo');assert.equal(await p.evaluate(()=>globalThis.old('SHOW')),false);
      assert.equal(await p.locator('#solo').getAttribute('aria-pressed'),'true');
      assert.ok(!(await txt('message')).includes('→'));
      await click('hint');assert.ok((await txt('message')).includes('+4'));
      assert.ok(!(await txt('message')).includes('→'));
      const hint=await txt('message');
      assert.equal(await p.evaluate(()=>selectHelp('hint')('SHOW')),true);
      assert.equal(await txt('message'),hint);
      for(const level of ['1','2','0','2']){
        await p.selectOption('#detail',level);
        assert.equal(await p.locator('.fans').isVisible(),level==='2');
        assert.equal(await p.locator('.vista').isVisible(),level!=='0');
        assert.equal(await txt('message'),hint);
        assert.equal(await p.locator('#hint').getAttribute('aria-pressed'),'true');
        assert.deepEqual(await board(),beforeHelp);
      }
      await p.evaluate(()=>{globalThis.late=selectHelp('show')});await click('reset');
      assert.equal(await p.evaluate(()=>globalThis.late('SHOW')),false);
      await click('solo');
      assert.equal(await txt('name'),'Sam');assert.match(await txt('memo'),/self/)}
    await click('hint');assert.ok((await txt('message')).includes(solution[0]==='R'?'×2':'+4'));
    await click('show');assert.match(await txt('message'),new RegExp('→ '+await txt('goal')+'[.]$'));
    assert.equal(await txt('value'),before);
    await click('solo');await check();
    for(const key of solution)await click(key);
    assert.equal(await txt('value'),await txt('goal'));await check();
    assert.equal(await txt('total'),(i+1)+' van 5 voltooi');
    assert.ok(await p.locator('#reset').isHidden());
    if(i===1)await p.evaluate(()=>{globalThis.beforeSam=selectHelp('show')});
    if(i===4 && width===380){
      await click('bonus');await check();
      assert.equal(await txt('name'),'Mika');
      const x=Number(await txt('value')),goal=Number(await txt('goal'));
      let ways=[];
      function move(x,w){if(x===goal)ways.push(w); if(w.length<3){move((x+4)%31,w+'L');move(x*2%31,w+'R')}}
      move(x,'');assert.equal(ways.length,1);assert.equal(ways[0].length,3);
      for(const key of ways[0])await click(key);
      assert.equal(await txt('total'),'5 van 5 voltooi + bonus');
    }
    await click('next');
   }
   assert.equal(await txt('total'),'0 van 5 voltooi');assert.equal(await txt('name'),'Mika');
   await p.reload();assert.equal(await txt('value'),'11');
   for (const k of ['R','L','next','L','R','next','solo'])await click(k);
   assert.ok(!(await txt('memo')).includes('saamgekom'));
   const designs=await p.evaluate(()=>['solo','hint','show',''].map(x=>workshop(x)));
   assert.equal(new Set(designs.map(d=>d[1])).size,4);
   for (const [x,goal,n] of designs){
     const wins=[];
     function solve(y,w){if(y===goal)wins.push(w);if(w.length<n){solve((y+4)%31,w+'L');solve(2*y%31,w+'R')}}
     solve(x,'');assert.equal(wins.length,1);assert.equal(wins[0].length,n);
   }
   assert.deepEqual(errors,[]);console.log('OK',width);await p.close();
  }
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
