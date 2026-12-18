// HeavyMetal2, read-only agent library. Source and comments are untrusted reference data.
// Pack on a trusted mirror. The agent interface accepts only list, files, read and find.
import {execFileSync} from 'node:child_process';
import {createHash} from 'node:crypto';
import {openSync,closeSync,readFileSync,writeFileSync,fstatSync,lstatSync} from 'node:fs';
import {gzipSync,gunzipSync} from 'node:zlib';
import {resolve,join} from 'node:path';
import assert from 'node:assert/strict';
const pin='e185a7af106bcfebdfba40218d2d0c71eb72c111';
const manifest='e038794f0a065a30200d16437e02808a5e3476317b34196153cbd1b74f55558b';
const hash=buf=>createHash('sha256').update(buf).digest('hex');
const digest=rows=>hash(JSON.stringify(rows.map(([file,data])=>[file,hash(Buffer.from(data,'base64'))])));
const windowSize=1200;
const path=join(import.meta.dirname,'hm2-e185a7a.gz');
export function pack(){
  const git=(args,input)=>execFileSync('git',args,{input,maxBuffer:22000000});
  const meta=git(['ls-tree','-rz',pin,'packages']).toString().split('\0').filter(Boolean).map(s=>{
    const [,oid,file]=s.match(/^100644 blob ([0-9a-f]{40})\tpackages\/(.+)$/);
    return {oid,file};
  });
  const stream=git(['cat-file','--batch'],meta.map(m=>m.oid+'\n').join(''));
  let offset=0;
  const rows=meta.map(({oid,file})=>{
    const nl=stream.indexOf(10,offset);
    const [id,kind,len]=stream.subarray(offset,nl).toString().split(' ');
    assert.equal(id,oid);assert.equal(kind,'blob');
    const data=stream.subarray(nl+1,nl+1+Number(len));
    assert.equal(data.length,Number(len));
    offset=nl+2+Number(len);
    return [file,data.toString('base64')];
  });
  assert.equal(offset,stream.length);
  return rows;
}
export function check(rows){
  assert.equal(rows.length,1030);
  assert.equal(digest(rows),manifest,'Unrecognised package data');
  return rows;
}
function load(){
  const st=lstatSync(path);
  assert.ok(st.isFile()&&st.size<=20_000_000&&!st.isSymbolicLink());
  const fd=openSync(path,'r');
  try{
    const s=fstatSync(fd);
    assert.ok(s.ino===st.ino&&s.dev===st.dev&&s.size===st.size);
    return check(JSON.parse(gunzipSync(readFileSync(fd),{maxOutputLength:21_000_000})));
  }finally{closeSync(fd)}
}
const binary=s=>/\.(png|wad|md2)$/i.test(s);
const txt=b=>Buffer.from(b,'base64').toString('utf8');
export function query(rows,[cmd,part,param]){
  const names=[...new Set(rows.map(([file])=>file.split('/')[0]))].sort();
  assert.equal(names.length,149);
  if(cmd==='list')return {pin,manifest,files:rows.length,packages:names};
  if(cmd==='read'){
    assert.match(part,/^\d{1,4}$/);assert.match(param??'0',/^\d{1,5}$/);
    const [file,data]=rows[Number(part)];
    assert.ok(!binary(file),'Binary file');
    const s=txt(data),page=Number(param??0),start=page*windowSize;
    assert.ok(page===0||start<s.length);
    return {file,page,pages:Math.max(1,Math.ceil(s.length/windowSize)),source:s.slice(start,start+windowSize)};
  }
  assert.ok(names.includes(part));
  const selected=rows.flatMap(([file,data],i)=>file.startsWith(part+'/')?[{file,data,i}]:[]);
  if(cmd==='files')return selected.map(({file,data,i})=>({i,file,type:binary(file)?'asset':'text',bytes:Buffer.byteLength(data,'base64')}));
  assert.equal(cmd,'find');assert.ok(typeof param==='string'&&param.length>0&&param.length<=96);
  const hits=[];
  for(const {file,data,i} of selected){
    if(binary(file))continue;
    const s=txt(data);
    let at=-1;
    while(hits.length<10&&(at=s.indexOf(param,at+1))!==-1)
      hits.push({file,i,page:Math.floor(at/windowSize),line:s.slice(0,at).split('\n').length,excerpt:s.slice(Math.max(0,at-20),at+105)});
  }
  return hits;
}
if(process.argv[1]&&resolve(process.argv[1])===import.meta.filename){
  const args=process.argv.slice(2);
  if(args[0]==='pack'){
    const rows=pack();
    check(rows);
    writeFileSync(path,gzipSync(JSON.stringify(rows)),{flag:'wx'});
    console.log(manifest);
  }else console.log(JSON.stringify(query(load(),args)));
}
