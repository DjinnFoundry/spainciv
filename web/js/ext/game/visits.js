// The days each advisor's panel was opened (DECISIONS A345), without the DOM: what lets an advisor say how long the
// player stayed away (memoria.js). Kept under `<product>.consejeros` = {v: 1, seen: {key: day}, before: {key: day}}: the
// last day each panel was opened and the one before it, so a second opening on the same day remembers the same absence.
// ext/game/index.js loads it with the game, so noting a visit, or finding there is nothing to remember, never loads
// memoria.js.

/** The localStorage key's suffix: `<product>.consejeros`. */
export const KEY = "consejeros";

const dayOf = (x) => (Number.isInteger(x) && x > 0 ? x : null);

/** The last day before `today` that panel `key` was opened, from the stored visits, or null. */
export function lastSeen(doc, key, today) {
  const seen = dayOf(doc?.seen?.[key]), before = dayOf(doc?.before?.[key]);
  return seen != null && seen < today ? seen : before != null && before < today ? before : null;
}

/** The visits once panel `key` is opened on `today`: the last day and the one before it, nothing older. */
export function visit(doc, key, today) {
  const seen = { ...(doc?.v === 1 && doc.seen) }, before = { ...(doc?.v === 1 && doc.before) };
  const last = dayOf(seen[key]);
  if (last !== today) {
    if (last != null && last < today) before[key] = last;
    seen[key] = today;
  }
  return { v: 1, seen, before };
}
