// The site's day count, shared by the daily game (ext/game) and the advisors' voices (ext/advisors/core/voice.js):
// a small module of its own, so an extension that needs the day does not load another extension to get it.

export const EPOCH = Date.UTC(2026, 10, 27); // day 1

/** The day number of a date's local calendar day: 1 on 27 November 2026 (the daily puzzle's number). */
export function dayNumber(date = new Date()) {
  return Math.floor((Date.UTC(date.getFullYear(), date.getMonth(), date.getDate()) - EPOCH) / 864e5) + 1;
}

/** The local calendar day of day number `n` (midnight local time): dayNumber's inverse, dayNumber(dateOfDay(n)) === n
 *  in every time zone. The game's diary dates its entries with it. */
export function dateOfDay(n) {
  const e = new Date(EPOCH);
  return new Date(e.getUTCFullYear(), e.getUTCMonth(), e.getUTCDate() + n - 1);
}
