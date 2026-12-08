// TinyBit for weights: a probe on the fidelity-llm levels pilot v6, arm RC seed 1 (the compassion arm, valid ce 1.9451). Read-only on
// F:\fidelity-llm: levels_v6.mjs is loaded as a copy in memory (as the pilot's own fidelity.mjs does) and the saved weights are replaced in
// memory only. Each variant compresses every weight matrix (vectors under 1,024 numbers stay exact) and the real evaluate() measures the
// held-out cross-entropy:
//   q4       plain 4-bit rounding per block of 32 (a common baseline)
//   lowrank  TinyBit's correction layers alone: each matrix as a rank-r sketch (top singular directions)
//   seed     SeedLM-style (Apple, ICLR 2025): each block of 8 weights = a 10-bit seed of a fixed generator (8x4 basis) + 4 coefficients
//            at 4 bits + a block scale; about 3.6 bits a weight
//   seed+lr  the full TinyBit idea: seed + generator, then a rank-r correction of what it missed
//   node tinybit-weights.mjs [--rank 8]
import fs from 'node:fs';
import path from 'node:path';
const PILOT = 'F:/fidelity-llm/pilot', RES = path.join(PILOT, 'results_v6'), args = {};
process.argv.slice(2).forEach((a, i, all) => { if (a.startsWith('--')) args[a.slice(2)] = all[i + 1] && !all[i + 1].startsWith('--') ? all[i + 1] : true; });
const RANK = +(args.rank ?? 8);
let src = fs.readFileSync(path.join(PILOT, 'levels_v6.mjs'), 'utf8').split('// ---------------------------------------------------------------- main')[0];
src += '\nexport { loadData, makeNet, evaluate, CFG };\n';
const M = await import('data:text/javascript;base64,' + Buffer.from(src).toString('base64'));
const data = M.loadData(), net = M.makeNet('RC', data, 1);
const meta = JSON.parse(fs.readFileSync(path.join(RES, 'RC_s1.weights.json'), 'utf8')), buf = fs.readFileSync(path.join(RES, 'RC_s1.weights.bin'));
const all = new Float64Array(buf.buffer, buf.byteOffset, buf.byteLength / 8); let off = 0;
meta.keys.forEach((key, i) => { net.P[key].v.set(all.subarray(off, off + meta.lengths[i])); off += meta.lengths[i]; });
const orig = Object.fromEntries(Object.entries(net.P).map(([k, p]) => [k, Float64Array.from(p.v)]));
const big = Object.keys(net.P).filter(k => net.P[k].v.length >= 1024);
const evalCe = () => M.evaluate(net, data.valid, { init: meta.evalInit, poison: true }).ce;
const restore = () => { for (const [k, v] of Object.entries(orig)) net.P[k].v.set(v); };
const shapeOf = n => (n % 64 === 0 ? [64, n / 64] : n % 100 === 0 ? [100, n / 100] : [1, n]);

// ---- plain 4-bit rounding (blocks of 32, scale = max |w|)
function q4(v) { const o = Float64Array.from(v); for (let b = 0; b < v.length; b += 32) { let m = 0; for (let i = b; i < Math.min(b + 32, v.length); i++) m = Math.max(m, Math.abs(v[i])); const s = m / 7 || 1; for (let i = b; i < Math.min(b + 32, v.length); i++) o[i] = Math.max(-8, Math.min(7, Math.round(v[i] / s))) * s; } return o; }
// ---- rank-r sketch by power iteration with deflation (rows x cols, row-major)
function lowrank(v, r, [R, C] = shapeOf(v.length)) {
  const A = Float64Array.from(v), out = new Float64Array(v.length), rnd = (() => { let s = 12345; return () => ((s = (s * 1103515245 + 12345) >>> 0) / 4294967296) - 0.5; })();
  for (let t = 0; t < Math.min(r, R, C); t++) {
    let x = Float64Array.from({ length: C }, rnd), u = new Float64Array(R);
    for (let it = 0; it < 30; it++) {
      for (let i = 0; i < R; i++) { let s = 0; for (let j = 0; j < C; j++) s += A[i * C + j] * x[j]; u[i] = s; }
      const y = new Float64Array(C); for (let j = 0; j < C; j++) { let s = 0; for (let i = 0; i < R; i++) s += A[i * C + j] * u[i]; y[j] = s; }
      const nrm = Math.hypot(...y) || 1; for (let j = 0; j < C; j++) x[j] = y[j] / nrm;
    }
    for (let i = 0; i < R; i++) { let s = 0; for (let j = 0; j < C; j++) s += A[i * C + j] * x[j]; u[i] = s; }
    for (let i = 0; i < R; i++) for (let j = 0; j < C; j++) { const p = u[i] * x[j]; out[i * C + j] += p; A[i * C + j] -= p; }
  }
  return out;
}
// ---- SeedLM-style: block of C=8 = basis(seed) (8x4, a fixed generator) . coefficients (4 at 4 bits, block scale)
const BS = 8, K = 4, SEEDS = 1024;
const basisOf = (() => { const cache = new Map(); return s => { if (cache.has(s)) return cache.get(s); let x = (s * 2654435761) >>> 0 || 1; const B = new Float64Array(BS * K); for (let i = 0; i < B.length; i++) { x ^= x << 13; x >>>= 0; x ^= x >>> 17; x ^= x << 5; x >>>= 0; B[i] = (x / 4294967296) * 2 - 1; } cache.set(s, B); return B; }; })();
function lsq(B, y) { // least squares for K coefficients: (B^T B) c = B^T y, K = 4
  const G = new Float64Array(K * K), b = new Float64Array(K);
  for (let p = 0; p < K; p++) { for (let q = 0; q < K; q++) { let s = 0; for (let i = 0; i < BS; i++) s += B[i * K + p] * B[i * K + q]; G[p * K + q] = s + (p === q ? 1e-9 : 0); } let s = 0; for (let i = 0; i < BS; i++) s += B[i * K + p] * y[i]; b[p] = s; }
  for (let p = 0; p < K; p++) { let piv = G[p * K + p]; for (let q = p + 1; q < K; q++) { const f = G[q * K + p] / piv; for (let r = p; r < K; r++) G[q * K + r] -= f * G[p * K + r]; b[q] -= f * b[p]; } }
  const c = new Float64Array(K); for (let p = K - 1; p >= 0; p--) { let s = b[p]; for (let q = p + 1; q < K; q++) s -= G[p * K + q] * c[q]; c[p] = s / G[p * K + p]; } return c;
}
function seedlm(v) {
  const o = new Float64Array(v.length), y = new Float64Array(BS);
  for (let b = 0; b < v.length; b += BS) {
    for (let i = 0; i < BS; i++) y[i] = b + i < v.length ? v[b + i] : 0;
    let best = null;
    for (let s = 0; s < SEEDS; s++) {
      const B = basisOf(s), c = lsq(B, y), m = Math.max(...c.map(Math.abs)) || 1, sc = m / 7, cq = c.map(z => Math.max(-8, Math.min(7, Math.round(z / sc))) * sc);
      let e = 0; for (let i = 0; i < BS; i++) { let r = 0; for (let p = 0; p < K; p++) r += B[i * K + p] * cq[p]; e += (r - y[i]) ** 2; }
      if (!best || e < best.e) best = { e, B, cq };
    }
    for (let i = 0; i < BS && b + i < v.length; i++) { let r = 0; for (let p = 0; p < K; p++) r += best.B[i * K + p] * best.cq[p]; o[b + i] = r; }
  }
  return o;
}
const rows = [], t0 = Date.now(), note = (name, bitsPerWeight) => { const ce = evalCe(); rows.push({ variant: name, ce: +ce.toFixed(4), bitsPerWeight, sec: Math.round((Date.now() - t0) / 1000) }); console.log(JSON.stringify(rows.at(-1))); restore(); };
const nBig = big.reduce((s, k) => s + net.P[k].v.length, 0);
note('original (float64)', 64);
for (const k of big) net.P[k].v.set(q4(orig[k])); note('q4: plain 4-bit rounding', 4.5);
const lrBits = big.reduce((s, k) => { const [R, C] = shapeOf(orig[k].length); return s + Math.min(RANK, R, C) * (R + C) * 16; }, 0) / nBig;
for (const k of big) net.P[k].v.set(lowrank(orig[k], RANK)); note(`lowrank r=${RANK} (correction layers alone)`, +lrBits.toFixed(2));
const seeded = Object.fromEntries(big.map(k => [k, seedlm(orig[k])])), seedBits = (10 + K * 4 + 4) / BS;
for (const k of big) net.P[k].v.set(seeded[k]); note('seed: SeedLM-style seed + generator', +seedBits.toFixed(2));
for (const k of big) { const res = orig[k].map((w, i) => w - seeded[k][i]), c = lowrank(res, RANK); net.P[k].v.set(seeded[k].map((w, i) => w + c[i])); }
note(`seed+lr: TinyBit (seed + generator + rank-${RANK} correction)`, +(seedBits + lrBits).toFixed(2));
fs.mkdirSync('F:/ClaudeTemp/tinybit', { recursive: true });
fs.writeFileSync('F:/ClaudeTemp/tinybit/v6-RC_s1.json', JSON.stringify({ arm: 'RC', seed: 1, rank: RANK, compressedNumbers: nBig, exactNumbers: Object.values(orig).reduce((s, v) => s + v.length, 0) - nBig, rows }, null, 1));
console.log('done');
