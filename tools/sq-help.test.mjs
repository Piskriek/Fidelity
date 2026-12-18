// All installation writes are confined to a disposable Codex home.
import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,readFileSync,writeFileSync,mkdirSync,rmSync} from 'node:fs';
import {spawnSync} from 'node:child_process';
import {join,resolve} from 'node:path';
import {tmpdir} from 'node:os';
import {briefFor} from './council.mjs';

const base=resolve(import.meta.dirname,'../.agents/skills/sq-distortion-check');
const read=f=>readFileSync(f,'utf8').replaceAll('\r\n','\n');
const original=read(join(base,'SKILL.md'));
const clarification=read(join(base,'ASK-FOR-HELP.md')).trim();
function fixture(t){
  const home=mkdtempSync(join(tmpdir(),'SQ help '));
  t.after(()=>rmSync(home,{recursive:true,maxRetries:3}));
  const dir=join(home,'skills/sq-distortion-check');
  mkdirSync(dir,{recursive:true});
  const path=join(dir,'SKILL.md');
  const run=mode=>spawnSync(process.execPath,[join(import.meta.dirname,'sq-help.mjs'),mode],{
    env:{...process.env,CODEX_HOME:home},encoding:'utf8',timeout:10000,windowsHide:true
  }).status;
  return {path,run};
}
test('v9.6 with Windows line endings gains a single P14 clarification',t=>{
  const {path,run}=fixture(t);
  writeFileSync(path,original.replaceAll('\n','\r\n'));
  assert.equal(run('--check'),1);
  assert.equal(read(path),original);
  assert.equal(run('--install'),0);
  const installed=read(path);
  assert.equal(installed.split(clarification).length,2);
  assert.ok(installed.includes('unresolved prerequisites under P14'));
  assert.ok(!installed.includes('ask only genuine user-level value choices'));
  assert.equal(run('--install'),0);
  assert.equal(run('--check'),0);
  assert.equal(read(path),installed);
});
test('custom installation is preserved even when explicitly asked to install',t=>{
  const {path,run}=fixture(t),custom=original+'\nPersonal instruction.\n';
  writeFileSync(path,custom);
  assert.equal(run('--install'),1);
  assert.equal(read(path),custom);
});
test('both kinds of council briefs reference the base and clarification',()=>{
  for(const side of ['builder','opposer']){
    const text=briefFor({side,lens:'review',id:'A'},{target:'test'});
    for(const file of ['SKILL.md','ASK-FOR-HELP.md'])assert.ok(text.includes('sq-distortion-check/'+file));
  }
});
