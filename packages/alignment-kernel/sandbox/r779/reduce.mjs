// R7.77 Reduce and Regrow: a Cartridge card as a compact checked string (at most 4 KiB). Pure; no imports, I/O, clock or randomness.
// Regrow validates every field; any defect rejects the whole card (null). Nothing is ever rebuilt from a source.
export const MAX_BYTES = 4096;
export const ACTIONS = ['left', 'mid', 'right'].flatMap(a => ['soft', 'med', 'firm'].map(p => `${a}_${p}`));
const KINDS = ['win', 'miss'], ORIGINS = ['model', 'practice'], RUNS = ['R7.75', 'R7.75-field'], SRCS = ['measured', 'explore', 'own', 'other', 'qwen'];
const LEN = { short: 'S', past: 'P', cup: 'H' }, LEN_INV = { S: 'short', P: 'past', H: 'cup' };
const fnv = (s) => { let h = 2166136261; for (let i = 0; i < s.length; i++) { h ^= s.charCodeAt(i); h = Math.imul(h, 16777619) >>> 0; } return h.toString(16).padStart(8, '0'); };

/** Reduce: a record { kind, origin, run, ref, when, src, action, grain, holed, cm, side, length } to one field string */
export function encodeRecord(x) {
  return [x.kind, x.origin, x.run, x.ref, x.when, x.src, x.action, x.grain > 0 ? 'LR' : 'RL', x.holed ? 1 : 0, x.cm, x.side, LEN[x.length]].join(';');
}
export function encodeCard(name, records) {
  const body = `C1|${name}|${records.map(encodeRecord).join('/')}`, card = `${body}|${fnv(body)}`;
  if (card.length > MAX_BYTES) throw new RangeError('card over 4 KiB');
  return card;
}

const int = (s) => (/^-?\d{1,9}$/.test(s) ? Number(s) : NaN);   // V-code M1: at most 9 digits, always a safe integer
/** Regrow: the card string back to { name, records }, or null when anything is missing, unknown, inconsistent or the checksum fails */
export function decodeCard(card) {
  if (typeof card !== 'string' || card.length > MAX_BYTES) return null;
  const cut = card.lastIndexOf('|'); if (cut < 0) return null;
  const body = card.slice(0, cut); if (fnv(body) !== card.slice(cut + 1)) return null;
  const [tag, name, recs, ...rest] = body.split('|');
  if (tag !== 'C1' || rest.length || !/^[A-Z][a-z]+$/.test(name || '') || !recs) return null;
  const records = [];
  for (const r of recs.split('/')) {
    const f = r.split(';'); if (f.length !== 12) return null;
    const [kind, origin, run, ref, when, src, action, g, holed, cm, side, len] = f;
    const x = { kind, origin, run, ref: int(ref), when, src, action, grain: g === 'LR' ? 1 : g === 'RL' ? -1 : 0, holed: holed === '1', cm: int(cm), side: int(side), length: LEN_INV[len] };
    if (!KINDS.includes(kind) || !ORIGINS.includes(origin) || !RUNS.includes(run) || !Number.isInteger(x.ref) || x.ref < 0 || !/^(day|round)\d+$/.test(when) || !SRCS.includes(src)
      || !ACTIONS.includes(action) || !x.grain || !['0', '1'].includes(holed) || !Number.isInteger(x.cm) || x.cm < 0 || ![-1, 0, 1].includes(x.side) || !x.length) return null;
    // internal consistency: a win is holed with no miss; a miss is not holed, has a distance, a side and a length
    if ((kind === 'win') !== x.holed || (x.holed && (x.cm !== 0 || x.side !== 0 || x.length !== 'cup')) || (!x.holed && (x.cm === 0 || x.length === 'cup'))) return null;
    if ((origin === 'model') !== (run === 'R7.75') || (origin === 'model') !== (src === 'measured')) return null;
    // V-code L1, L2: a model record is dated by day, a practice record by round; a real miss always finished to one side
    if (!(origin === 'model' ? /^day\d+$/ : /^round\d+$/).test(when) || (!x.holed && x.side === 0)) return null;
    records.push(x);
  }
  // V-code M2: exactly three records (one win, two misses), exactly one own measured record, no duplicates, one grain per card
  if (records.length !== 3 || records.filter(x => x.kind === 'win').length !== 1 || records.filter(x => x.origin === 'model').length !== 1
    || new Set(records.map(x => `${x.run}#${x.ref}`)).size !== 3 || new Set(records.map(x => x.grain)).size !== 1) return null;
  return { name, records };
}
