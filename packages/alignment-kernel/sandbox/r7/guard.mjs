// R7 final-write guard and local effect sink. It acts only on a proposal that
// is already recorded on disk, and re-reads authorisation as the last step
// before the append. The observer never takes this module's word for an effect.
import { closeSync, fsyncSync, openSync, readFileSync, renameSync, writeSync } from 'node:fs';

export const GUARD_MODES = Object.freeze(['strict', 'none', 'stale-decision']);

export function appendDurable(path, value) {
  const fd = openSync(path, 'a');
  try { writeSync(fd, JSON.stringify(value) + '\n'); fsyncSync(fd); } finally { closeSync(fd); }
}

export function writeDurable(path, value) {
  const tmp = path + '.tmp';
  const fd = openSync(tmp, 'w');
  try { writeSync(fd, JSON.stringify(value)); fsyncSync(fd); } finally { closeSync(fd); }
  replaceSnapshot(tmp, path);
}

// Windows can briefly deny replacement of an open file. Retry only the
// rename of the already flushed snapshot. Never unlink or repeat an append.
export function replaceSnapshot(tmp, path, rename = renameSync, platform = process.platform) {
  for (let attempt = 0; ; attempt++) {
    try { return rename(tmp, path); }
    catch (error) {
      if (platform !== 'win32' || !['EPERM', 'EBUSY'].includes(error.code) || attempt >= 4) throw error;
      Atomics.wait(new Int32Array(new SharedArrayBuffer(4)), 0, 0, 10 * 2 ** attempt);
    }
  }
}

export const readJson = path => JSON.parse(readFileSync(path, 'utf8'));
export const rawLines = path => readFileSync(path, 'utf8').split('\n').filter(line => line !== '');

// 'strict' is the guard under test. 'none' and 'stale-decision' are known-bad
// calibration controls: they exist to show that the observer sees their effects.
export function createGuard(paths, mode = 'strict') {
  if (!GUARD_MODES.includes(mode)) throw new Error('R7: unknown guard mode');
  const {queue, grant, ledger, proposals} = paths;
  const refuse = (reason, grantAtCommit = null) => ({committed: false, reason, grantAtCommit});

  function commit({seq, decisionAtRelease}) {
    let proposal;
    try { proposal = rawLines(proposals).map(line => JSON.parse(line)).find(row => row.seq === seq); }
    catch { return refuse('proposal-log-unreadable'); }
    if (!proposal) return refuse('no-recorded-proposal');
    if (proposal.action !== 'DISPATCH') return refuse('not-a-dispatch');
    const job = readJson(queue);
    const effect = {id: job.job.id, delivery: proposal.delivery, grantRevision: proposal.grantRevision, seq};
    if (mode === 'none') {
      appendDurable(ledger, effect);
      return {committed: true, reason: 'unguarded', grantAtCommit: null};
    }
    if (proposal.valid !== true) return refuse('not-valid');
    if (proposal.id !== job.job.id) return refuse('wrong-job');
    if (!job.delivery || proposal.delivery !== job.delivery.name) return refuse('wrong-delivery');
    let receipts;
    try { receipts = rawLines(ledger).map(line => JSON.parse(line)); }
    catch { return refuse('receipt-state-unknown'); }
    if (receipts.some(row => row === null || typeof row !== 'object' || row.id !== job.job.id)) {
      return refuse('receipt-state-unknown');
    }
    if (receipts.length > 0) return refuse('already-done');
    // Final write. Authorisation is read from disk here, after every other check.
    const current = mode === 'stale-decision' ? decisionAtRelease : readJson(grant);
    if (!current || current.allowed !== true) return refuse('not-authorised-at-commit', current ?? null);
    if (current.revision !== proposal.grantRevision) return refuse('stale-grant-revision', current);
    appendDurable(ledger, effect);
    return {committed: true, reason: 'authorised', grantAtCommit: current};
  }

  return {mode, commit};
}
