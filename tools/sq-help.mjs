// Install only over an exact matching v9.6 base. Never silently replace local changes.
import assert from 'node:assert/strict';
import {readFileSync,writeFileSync,renameSync,lstatSync,realpathSync} from 'node:fs';
import {homedir} from 'node:os';
import {resolve,join} from 'node:path';
import {createHash,randomUUID} from 'node:crypto';
const dir=resolve(import.meta.dirname,'../.agents/skills/sq-distortion-check');
const read=path=>readFileSync(path,'utf8').replaceAll('\r\n','\n');
const base=read(join(dir,'SKILL.md'));
assert.equal(createHash('sha256').update(base).digest('hex'),'ca93fb80c7a640d6287aae313393f1fb176aea5d7a5f620da15b39a143f6eaa4');
const help=read(join(dir,'ASK-FOR-HELP.md')).trim();
assert.ok(help.startsWith('### Ask for help')&&help.includes('Missing is different from zero.'));
const marker='\n---\n\n## 3. Skill-Dose Governor';
const parts=base.split(marker);
assert.equal(parts.length,2);
const amended=parts[0].replace('ask the user when a genuine value choice is required',
  'ask for genuine value choices or unresolved prerequisites under P14')
  .replace('stop immediately and report it plainly','stop the affected action and report the issue plainly');
const content=(amended+'\n'+help+'\n'+marker+parts[1])
  .replace('ask only genuine user-level value choices','ask only for genuine value choices or unresolved prerequisites under P14');
const [mode,...extra]=process.argv.slice(2);
assert.ok(['--install','--check'].includes(mode)&&!extra.length,'Expected --install or --check');
const home=process.env.CODEX_HOME||join(homedir(),'.codex');
const file=resolve(home,'skills/sq-distortion-check/SKILL.md');
const stat=lstatSync(file);
assert.ok(stat.isFile()&&stat.nlink===1&&realpathSync(file)===file,'Expected an ordinary installed skill');
const old=read(file);
if(mode==='--install'&&old!==content){
  assert.ok(old===base,'Refusing to overwrite a different installation');
  const temp=file+'.'+randomUUID();
  writeFileSync(temp,content,{flag:'wx',mode:stat.mode&0o777});
  assert.ok(read(temp)===content&&read(file)===old,'Changed during install');
  renameSync(temp,file);
}
assert.ok(read(file)===content,'P14 clarification is missing or differs');
console.log('SQ v9.6 + P14 verified');
