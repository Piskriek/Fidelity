// Offline source adapter. Run from a local, trusted HeavyMetal2 mirror with Node 22.23+.
// Only the compiler pinned by this revision is imported. Game choices never enter git arguments.
import {execFileSync} from 'node:child_process';
import {mkdtempSync,writeFileSync,unlinkSync,rmdirSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {pathToFileURL} from 'node:url';
import {join} from 'node:path';
import assert from 'node:assert/strict';
const pin='e185a7af106bcfebdfba40218d2d0c71eb72c111';
const git=(...args)=>execFileSync('git',args,{maxBuffer:32000000,encoding:'utf8'});
const list=git('ls-tree','-r','--name-only',pin,'packages').trim().split('\n');
const names=[...new Set(list.map(s=>s.split('/')[1]))].sort();
assert.equal(names.length,149);
const [what,where,page='0']=process.argv.slice(2);
if(what==='build'){
 const dir=mkdtempSync(join(tmpdir(),'hm-calc-')),file=join(dir,'expr.ts');
 try{
  writeFileSync(file,git('show',pin+':packages/kernel/src/expr.ts'),{flag:'wx'});
  const {compileExpression}=await import(pathToFileURL(file));
  const ops=['x+1','x+3','x*2','x*3','30-x','x+7','x*x','x+30'];
  const table=ops.map(op=>{
   const tree=compileExpression('('+op+')%31');
   assert.ok(tree.ok&&!tree.reads.length);
   return Array.from({length:31},(_,x)=>tree.evaluate({x}));
  });
  const shelf=names.map(name=>{
   const files=list.filter(f=>f.startsWith('packages/'+name+'/'));
   const src=files.find(f=>f.endsWith('/src/index.ts'))??files.find(f=>f.endsWith('.ts'));
   const api=src?[...git('show',pin+':'+src).matchAll(/^export (?:declare )?(?:async )?(?:class|const|interface|function|type|enum) ([a-zA-Z][a-zA-Z0-9_]{0,39})\b/gm)].slice(0,5).map(m=>m[1]):[];
   return {name,count:files.length,api};
  });
  console.log(JSON.stringify({pin,ops,table,shelf}));
 }finally{unlinkSync(file);rmdirSync(dir)}
}else if(what==='read'){
 assert.match(where,/^\d{1,4}$/);assert.match(page,/^\d{1,5}$/);
 const name=list[Number(where)];
 assert.ok(name&&!/\.(wad|png)$/.test(name));
 const text=git('show',pin+':'+name);
 console.log(JSON.stringify({name,page:Number(page),pages:Math.ceil(text.length/1600),data:text.slice(+page*1600,(+page+1)*1600)}));
}else if(what==='index'){
 console.log(JSON.stringify(list.map((file,i)=>({file,i})).filter(x=>!where||x.file.split('/')[1]===where)));
}else throw Error('Use build, index [package] or read <file index> [page].');
