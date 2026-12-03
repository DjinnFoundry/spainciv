// «Diario de a bordo» / "Logbook", without the DOM: a dated record of what this player did in the game, kept in this
// browser only (DECISIONS A140, E393-E396). diaryPanel.js draws it, diaryCard.js draws its week as an image;
// tests/test_game_diary_js.py runs this module in node.
//
// Stored under `<product>.diario` as {v: 1, entries: [...]}, ids and numbers only (never text, so a change of language
// re-renders everything):
//   {k: "hex", day, cell, fips, won, tries, best (whole km), points, clues, mode}   the hex of the day, once over
//   {k: "req", day, id, conds: [condition ids], asker (advisor id), won, tries, cell (the winning try, or -1)}
//   {k: "xp",  day (dayNumber() when sent), n, kind (lens|wonder|novedad), id (the card's), line (novedad line or null)}
// An entry is known by "hex:day", "req:day" or "xp:n", so writing one again changes nothing. Entries of a kind this
// module does not know (a later mechanic's) are kept in storage and left out of what it reads.
//
// What the album already holds is never stored here: the new province, the complete community, the mode unlocked and
// the streaks are worked out from it on every read (days()), and an album win with no logged entry becomes a line that
// names its province only. What has no date (games, requests or expeditions from before the diary) is counted, never
// given a guessed date.
import { CLUES, MAX_GUESSES } from "./puzzle.js";
import { MODES } from "./modes.js";
import { CONDITIONS, MAX_TRIES } from "./requests.js";
import { provincesOf } from "./album.js";

/** The localStorage key's suffix: `<product>.diario`. */
export const KEY = "diario";
/** Most entries kept, about a year at four a day (a convention of the game); the oldest go first. */
export const MAX_ENTRIES = 1500;
/** The streaks of won days that get a line (a convention of the game, DECISIONS E395). */
export const STREAKS = Object.freeze([3, 7, 30]);
/** The kinds this module knows, in their order within a day. */
export const KINDS = Object.freeze(["hex", "req", "xp"]);
export const XP_KINDS = Object.freeze(["lens", "wonder", "novedad"]);

const COND_IDS = new Set(CONDITIONS.map((c) => c.id));
const ASKERS = new Set(CONDITIONS.map((c) => c.advisor));
const MODE_IDS = new Set(MODES.map((m) => m.id));
const posInt = (x) => Number.isInteger(x) && x > 0;
const natInt = (x) => Number.isInteger(x) && x >= 0;
const within = (x, lo, hi) => Number.isInteger(x) && x >= lo && x <= hi;
const shortId = (x) => typeof x === "string" && x.length > 0 && x.length <= 200;

// One stored entry, cleaned: a known kind with every field in range, an unknown kind as it is (with a string `k` and a
// day), or null.
function clean(e, fipsSet) {
  if (!e || typeof e !== "object" || Array.isArray(e) || !posInt(e.day) || !shortId(e.k)) return null;
  const { k, day } = e;
  if (k === "hex") {
    const ok = natInt(e.cell) && (e.fips === null || fipsSet.has(e.fips)) && typeof e.won === "boolean"
      && within(e.tries, 1, MAX_GUESSES) && (e.won || e.tries === MAX_GUESSES) && natInt(e.best) && within(e.points, 0, 100)
      && within(e.clues, 1, CLUES.length) && MODE_IDS.has(e.mode);
    return ok ? { k, day, cell: e.cell, fips: e.fips, won: e.won, tries: e.tries, best: e.best, points: e.points,
      clues: e.clues, mode: e.mode } : null;
  }
  if (k === "req") {
    const conds = Array.isArray(e.conds) ? e.conds : [];
    const ok = shortId(e.id) && conds.length >= 2 && conds.length <= 3 && conds.every((c) => COND_IDS.has(c))
      && new Set(conds).size === conds.length && ASKERS.has(e.asker) && typeof e.won === "boolean"
      && within(e.tries, 1, MAX_TRIES) && Number.isInteger(e.cell)
      && (e.won ? e.cell >= 0 : e.tries === MAX_TRIES && e.cell === -1);
    return ok ? { k, day, id: e.id, conds: [...conds], asker: e.asker, won: e.won, tries: e.tries, cell: e.cell } : null;
  }
  if (k === "xp") {
    const ok = posInt(e.n) && XP_KINDS.includes(e.kind) && shortId(e.id) && (e.line === null || natInt(e.line));
    return ok ? { k, day, n: e.n, kind: e.kind, id: e.id, line: e.line } : null;
  }
  return { ...e };
}

const known = (e) => KINDS.includes(e.k);
const identity = (e) => (e.k === "xp" ? `xp:${e.n}` : known(e) ? `${e.k}:${e.day}` : JSON.stringify(e));
const rank = (e) => (known(e) ? KINDS.indexOf(e.k) : KINDS.length);
const order = (a, b) => a.day - b.day || rank(a) - rank(b) || (a.n ?? 0) - (b.n ?? 0);

/** A stored document's entries, cleaned (fipsSet: the INE province codes of states.json): tampered entries dropped,
 *  one per identity (the later one wins), sorted by day, kind and number, the newest MAX_ENTRIES kept. Entries of
 *  unknown kinds stay. */
export function normalize(doc, fipsSet) {
  const list = Array.isArray(doc?.entries) ? doc.entries : [];
  const byId = new Map();
  for (const e of list) {
    const c = clean(e, fipsSet);
    if (!c) continue;
    const id = identity(c);
    byId.delete(id);
    byId.set(id, c);
  }
  return [...byId.values()].sort(order).slice(-MAX_ENTRIES);
}

const parse = (storage, key) => JSON.parse(storage?.getItem(key) || "null");

/** The entries of the kinds this module knows, from `storage` (none when it is blocked or unreadable). */
export function read(storage, key, fipsSet) {
  try {
    return normalize(parse(storage, key), fipsSet).filter(known);
  } catch {
    return [];
  }
}

/** Write `entry` over what is stored now (another tab's entries are kept). False when storage refuses. */
export function record(storage, key, entry, fipsSet) {
  try {
    let stored = [];
    try {
      stored = parse(storage, key)?.entries ?? [];
    } catch {
      stored = []; // unreadable: start again
    }
    const entries = normalize({ entries: [...(Array.isArray(stored) ? stored : []), entry] }, fipsSet);
    storage.setItem(key, JSON.stringify({ v: 1, entries }));
    return true;
  } catch {
    return false;
  }
}

// The order of a day's lines (E393): the hex (or the album's win), the album's milestones, the request, the expeditions.
const LINE_ORDER = ["hex", "album", "new", "community", "mode", "streak", "req", "xp"];

/**
 * The diary as it is read: logged entries and what the album gives, grouped by day, newest first.
 * {entries: read()'s, view: album.js albumView (or null without an album), stats (the game's), requestStats, expeditions
 * (the expedition counter)}. Returns {days: [{day, items}], undated: {games, requests, expeditions}, first (the oldest
 * day, or null), logged: {hex, req, xp}}. Items are the entries themselves and {k: "album", fips} (a win the album
 * holds and the diary does not), {k: "new", fips}, {k: "community", code}, {k: "mode", id}, {k: "streak", n}.
 */
export function days({ entries, view = null, stats = null, requestStats = null, expeditions = 0 }) {
  const byDay = new Map();
  const add = (day, item) => (byDay.get(day) ?? byDay.set(day, []).get(day)).push(item);
  entries.forEach((e) => add(e.day, e));
  const of = (k) => entries.filter((e) => e.k === k);
  const hexDays = new Set(of("hex").map((e) => e.day));

  const provinces = view ? provincesOf(view) : [];
  let albumOnly = 0;
  for (const p of provinces) {
    for (const d of p.days) {
      if (hexDays.has(d)) continue;
      add(d, { k: "album", fips: p.fips });
      hexDays.add(d);
      albumOnly++;
    }
    if (p.days.length) add(p.days[0], { k: "new", fips: p.fips });
  }
  for (const c of view?.communities ?? []) {
    if (c.complete) add(Math.max(...c.provinces.map((p) => p.days[0])), { k: "community", code: c.code });
  }
  const won = [...new Set(provinces.flatMap((p) => p.days))].sort((a, b) => a - b);
  // A mode opens on its wins-th win: dated only when every win the stats count is a day in the album.
  if (view && won.length === Math.max(0, stats?.won | 0)) {
    for (const m of MODES) if (m.wins > 0 && won.length >= m.wins) add(won[m.wins - 1], { k: "mode", id: m.id });
  }
  let run = 0;
  won.forEach((d, i) => {
    run = i && won[i - 1] === d - 1 ? run + 1 : 1;
    if (STREAKS.includes(run)) add(d, { k: "streak", n: run });
  });

  const sortItems = (items) => items.sort((a, b) => LINE_ORDER.indexOf(a.k) - LINE_ORDER.indexOf(b.k) || (a.n ?? 0) - (b.n ?? 0));
  const list = [...byDay.entries()].sort((a, b) => b[0] - a[0]).map(([day, items]) => ({ day, items: sortItems(items) }));
  const sent = Math.max(0, expeditions | 0);
  const logged = { hex: of("hex").length, req: of("req").length, xp: of("xp").filter((e) => e.n <= sent).length };
  return {
    days: list,
    first: list.length ? list[list.length - 1].day : null,
    logged,
    undated: {
      games: Math.max(0, (stats?.played | 0) - logged.hex - albumOnly),
      requests: Math.max(0, (requestStats?.played | 0) - logged.req),
      expeditions: Math.max(0, sent - logged.xp),
    },
  };
}

/** How many days the week card shows. */
export const WEEK = 7;

/**
 * The week card's rows (DECISIONS A141), from days()'s list: the WEEK puzzle days up to `today`, oldest first. Each
 * {day, today, hex: {won} or null, req: {won} or null, xp: expeditions sent that day, cell, fips, fresh}. `cell` (a
 * logged hex) and `fips` (its province, or the album's) name the day's place on past days only: today's row never
 * carries one, so the image cannot give today's hex or request away (E246). `fresh`: the province entered the album
 * that day. Expeditions are counted, never placed.
 */
export function weekRows(list, today) {
  const byDay = new Map(list.map((d) => [d.day, d.items]));
  const rows = [];
  for (let day = today - WEEK + 1; day <= today; day++) {
    const items = byDay.get(day) ?? [];
    const hex = items.find((x) => x.k === "hex"), album = items.find((x) => x.k === "album");
    const req = items.find((x) => x.k === "req"), fresh = items.find((x) => x.k === "new");
    const past = day < today;
    rows.push({
      day, today: !past,
      hex: hex ? { won: hex.won } : album ? { won: true } : null,
      req: req ? { won: req.won } : null,
      xp: items.filter((x) => x.k === "xp").length,
      cell: past && hex ? hex.cell : null,
      fips: past ? (fresh?.fips ?? hex?.fips ?? album?.fips ?? null) : null,
      fresh: past && !!fresh,
    });
  }
  return rows;
}
