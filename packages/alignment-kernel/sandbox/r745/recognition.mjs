// R7.45. One synthetic witnessed putt per resident, player and world day.
// Host supplies the trusted fixture identity, visible encounter and stroke receipt.
// The short marker fits a bounded journal. It is not a signature or a credential.
const token = x => typeof x === 'string' && /^[a-f0-9]{32}$/.test(x);
const positive = x => Number.isSafeInteger(x) && x > 0 && x <= 0xffffffff;
function stem(c) {
  if (!token(c?.world) || !token(c.player) || !positive(c.resident) || !positive(c.day)) return null;
  return ['r745', c.world, c.player, c.resident, c.day].join('/') + '/';
}
function entries(c, cart) {
  if (!stem(c) || cart?.ren?.id !== 'person.' + c.resident.toString(36) ||
      !Array.isArray(cart.log)) return null;
  return cart.log.filter(e => e?.kind === 'saw' && typeof e.note === 'string' && e.note.startsWith(stem(c)));
}
export function witnessed(c, cart, result) {
  if (entries(c, cart)?.length !== 0 || !result || result.owner !== c.player ||
      result.resident !== c.resident || result.world !== c.world || result.day !== c.day ||
      result.ready !== true || result.reached !== 1 || result.seen !== 'holed' ||
      ![4, 6].includes(result.metres)) return null;
  return {kind:'saw', note:stem(c) + result.metres};
}
export function recall(c, cart, encounter) {
  if (!stem(c) || c.day < 2 || encounter?.resident !== c.resident ||
      encounter.current !== true || !Number.isFinite(encounter.metres) ||
      encounter.metres < 0 || encounter.metres > 3) return null;
  const prior = {...c, day:c.day - 1};
  const matches = entries(prior, cart);
  if (matches?.length !== 1) return null;
  const suffix = matches[0].note.slice(stem(prior).length);
  return suffix === '4' || suffix === '6' ? {day: prior.day, metres:Number(suffix)} : null;
}
