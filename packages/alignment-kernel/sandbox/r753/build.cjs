// Local offline build. Paths: HeavyMetal2 root, EMatrix_Math.lua, output directory.
const fs=require('node:fs'), path=require('node:path'), {execFileSync}=require('node:child_process');
const [hm,math,out]=process.argv.slice(2).map(s=>path.resolve(s));
const cli=path.resolve(__dirname,'../../../../node_modules/fengari-node-cli/src/lua-cli.js');
const run=(script,...args)=>execFileSync(process.execPath,[script,...args],{encoding:'utf8'});
console.log(run(path.join(__dirname,'parity.mjs'),math).trim());
const bases=run(cli,path.join(__dirname,'eyes.lua'),math,'bases').trim().split(/\r?\n/).map(r=>r.split(/\s+/).map(Number));
if(bases.length!==4 || bases.some(b=>b.length!==13 || !b.every(Number.isFinite))) throw Error('bad camera');
const home=path.join(hm,'node_modules');
const alias=Object.fromEntries(['batcher','fidelity','matstack','primitives'].map(k=>
  ['@hm/'+k,path.join(hm,'packages',k,'src','index.ts')]));
const es=require(path.join(home,'esbuild'));
const js=es.buildSync({entryPoints:[path.join(__dirname,'viewer.mjs')],bundle:true,
  define:{EMATRIX_BASES:JSON.stringify(bases)},nodePaths:[home],alias,
  platform:'browser',target:'es2022',write:false,minify:true,legalComments:'inline'}).outputFiles[0].text;
const html=fs.readFileSync(path.join(__dirname,'template.html'),'utf8');
fs.mkdirSync(out,{recursive:true});
fs.writeFileSync(path.join(out,'Syferbaan-53.html'),html.replace('/*BUNDLE*/',()=>js.replace(/<\/script/gi,'<\\/script')));
