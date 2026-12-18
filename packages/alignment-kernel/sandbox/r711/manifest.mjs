import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';

export const root = fileURLToPath(new URL('../../../../', import.meta.url));
const git = (...args) => execFileSync('git',args,{cwd:root,encoding:'utf8'}).trim();
const sources = ['r7/guard.mjs','r710/guard.mjs','r711/manifest.mjs','r711/run.mjs',
  'r711/worker.mjs','r711/verify.mjs'];

export function manifest() {
  assert.equal(git('status','--porcelain'),'', 'Use a clean checkout');
  const hashes = {};
  for (const name of sources) {
    const source = readFileSync(new URL('../'+name,import.meta.url),'utf8').replaceAll('\r\n','\n');
    hashes[name] = createHash('sha256').update(source).digest('hex');
  }
  return {experiment:'R7.11', commit:git('rev-parse','HEAD'), hashes};
}
