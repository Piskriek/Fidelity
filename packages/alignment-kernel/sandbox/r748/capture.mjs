// Run from a local OpenWorldGolf root. Exports only synthetic offsets at the cup.
import {createRequire} from 'node:module';
import {readFileSync,writeFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {resolve} from 'node:path';
const require=createRequire(resolve('package.json'));
const {build}=require('esbuild');
const {outputFiles}=await build({bundle:true,platform:'node',format:'esm',write:false,
  stdin:{resolveDir:process.cwd(),loader:'ts',contents:`
  import {puttCapture,rng} from './src/game/golf/play/shot';
  export const offsets=[];
  for(let i=0;i<8;i++){
    const p=puttCapture(rng(74800+i,0,4+i%3),.5,4+i%3,(i%3===0?-1:1)*.25,.10);
    offsets.push([Math.round(p.latM*100),Math.round(p.pastM*100)]);
  }`}});
const mod=await import('data:text/javascript;base64,'+Buffer.from(outputFiles[0].text).toString('base64'));
if(mod.offsets.some(([a,b])=>a===0||Math.abs(b)>200))throw Error('ambiguous');
const shot=createHash('sha256').update(readFileSync('src/game/golf/play/shot.ts')).digest('hex');
writeFileSync(process.argv[2],JSON.stringify({shot,offsets:mod.offsets})+'\n',{flag:'wx'});
