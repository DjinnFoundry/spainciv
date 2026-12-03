// The advisors' favor (DECISIONS A144, E401), without the DOM: each request won adds the puzzle day to the advisor who
// asked for it, and the days won before a given day set the level. Kept in the game's localStorage entry as
// `favor: {advisor: [day, …]}`. ext/game/requestsPanel.js writes it; the advisors' voice strip
// (ext/advisors/core/voice.js) reads it. It lives outside ext/game, like day.js, and imports only gameStore.js, so the
// advisors' extension does not depend on the game's folder (A144).
import { canStore, loadSaved } from "./gameStore.js";

/** Requests won to reach level 1 («te conoce») and level 2 («confía en ti»): game conventions, not data. */
export const FAVOR_STEPS = [1, 3];

/** The favor as saved, cleaned: {advisor: [puzzle day, …]} with the `known` advisors only (any iterable of keys) and
 *  each list sorted positive whole days without repeats. Anything else (null, a string, a tampered entry) is dropped. */
export function normalize(favor, known) {
  const out = {};
  if (!favor || typeof favor !== "object" || Array.isArray(favor)) return out;
  const ok = new Set(known);
  for (const [adv, days] of Object.entries(favor)) {
    if (!ok.has(adv) || !Array.isArray(days)) continue;
    const clean = [...new Set(days.filter((d) => Number.isInteger(d) && d > 0))].sort((a, b) => a - b);
    if (clean.length) out[adv] = clean;
  }
  return out;
}

/** The favor with day `day` won for `adv` (a new object; a day already there changes nothing). */
export function addWin(favor, adv, day) {
  const days = favor?.[adv] || [];
  if (days.includes(day)) return { ...favor };
  return { ...favor, [adv]: [...days, day].sort((a, b) => a - b) };
}

/** Requests won for `adv` on days before `beforeDay`. */
export const count = (favor, adv, beforeDay = Infinity) => (favor?.[adv] || []).filter((d) => d < beforeDay).length;

/** The level (0, 1 or 2) from the requests won before `beforeDay`: a win today does not change today's level. */
export const levelOf = (favor, adv, beforeDay = Infinity) => FAVOR_STEPS.filter((s) => count(favor, adv, beforeDay) >= s).length;

/** What the next step needs after `n` requests won: {need: requests still to win, level: the level it gives}, or null
 *  at the top. */
export function nextStep(n) {
  const k = FAVOR_STEPS.findIndex((s) => n < s);
  return k < 0 ? null : { need: FAVOR_STEPS[k] - n, level: k + 1 };
}

/** The saved favor of the `known` advisors; {} when storage cannot be written (the game then plays without favor, and
 *  a panel must not show one the game says it does not keep) or holds nothing valid. */
export const readFavor = (known) => (canStore() ? normalize(loadSaved().favor, known) : {});
