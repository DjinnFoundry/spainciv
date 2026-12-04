// «Diario de a bordo» / "Logbook", without the DOM: a dated record of what this player did in the game, kept in this
// browser only (DECISIONS A140, E393-E396). diaryPanel.js draws it, diaryCard.js draws its week as an image;
// tests/test_game_diary_js.py runs this module in node.
//
// Stored under `<product>.diario` as {v: 1, entries: [...]}, ids and numbers only (never text, so a change of language
// re-renders everything):
//   {k: "hex", day, cell, fips, muni, won, tries, best (whole km), points, clues, mode, level (levels.js; absent in an entry
//              written before the levels, which is level 1)}   the hex of the day, once over
//   {k: "req", day, id, conds: [condition ids], asker (advisor id), won, tries, cell (the winning try, or -1), fips, muni}
//   {k: "xp",  day (dayNumber() when sent), n, from (the number the button showed: n, or less when cards were skipped),
//              kind (lens|wonder|novedad), id (the card's), line (novedad line or null), fp (expedicion/model.js cardPrint:
//              the card's hex, value and first unit, so a rebuilt deck that keeps the id with another finding is told apart),
//              cronista (true, and from = n, for a card the chronicler picked: the fixed counter did not move; else absent)}
//   {k: "pt",  day, cells: [founding cell of each city, in founding order], fips: [one per cell], munis: [one per cell],
//              gov (the advisor the game was handed to, partidaBase.js ADVISORS, or null), won (the Heritage victory)}
//              a daily «Tres ciudades» game, once over (DECISIONS A343)
// `fips` and `muni` are the INE codes of the province and the municipality the cell lay in (placeIds), so a rebuilt
// grid never names the wrong place. An entry is known by "hex:day", "req:day", "pt:day" or "xp:n"; the first one written stays,
// so writing one again changes nothing. Entries of kinds this version does not know (a later version's) are kept as
// they are when it writes and ignored when it reads; a document of a later version (v > 1) is never written over.
//
// What the album already holds is never stored here: the new province, the complete community, the mode unlocked and
// the streaks are worked out from it on every read (days()), and an album win with no logged entry becomes a line that
// names its province only. Games and requests with no date are counted, never given a guessed one; expeditions with no
// date are given as the number they reached, because the counter skips cards and is no count (E394).
import { country } from "../../app/country.js";
import { dateOfDay } from "../../day.js";
import { CLUES } from "./puzzle.js";
import { MODES } from "./modes.js";
import { guessesOf, validLevel } from "./levels.js";
import { CONDITIONS, MAX_TRIES } from "./requests.js";
import { provincesOf } from "./album.js";
import { ADVISORS as GOVERNORS, CITIES } from "./partidaBase.js";

/** The localStorage key's suffix: `<product>.diario`. */
export const KEY = "diario";
/** Most entries kept of each kind, the oldest going first (a convention of the game): the hex and the request come
 *  once a day, almost three years of each; expeditions have no daily limit, so they have their own cap and never push
 *  out a day's hex or request. */
export const MAX_PER_KIND = 1000;
/** The streaks of won days that get a line (a convention of the game, DECISIONS E395). */
export const STREAKS = Object.freeze([3, 7, 30]);
/** The kinds this module knows, in their order within a day. */
export const KINDS = Object.freeze(["hex", "req", "pt", "xp"]);
export const XP_KINDS = Object.freeze(["lens", "wonder", "novedad"]);

const COND_IDS = new Set(CONDITIONS.map((c) => c.id));
const ASKERS = new Set(CONDITIONS.map((c) => c.advisor));
const MODE_IDS = new Set(MODES.map((m) => m.id));
const posInt = (x) => Number.isInteger(x) && x > 0;
const natInt = (x) => Number.isInteger(x) && x >= 0;
const within = (x, lo, hi) => Number.isInteger(x) && x >= lo && x <= hi;
const shortId = (x) => typeof x === "string" && x.length > 0 && x.length <= 200;
const codeOrNull = (x) => x === null || shortId(x);

/** The INE codes of the province (when it is one of `fipsSet`, the album's) and the municipality cell `cell` lies in
 *  now, for an entry that names it: {fips, muni}, each null when there is none (a lost request's cell is -1). */
export function placeIds(raw, cell, fipsSet) {
  const fips = raw.states[raw.owner[cell]]?.fips, muni = raw.counties[raw.county[cell]]?.geoid;
  return { fips: fipsSet.has(fips) ? fips : null, muni: muni ?? null };
}

/** A day's date as a heading writes it (diaryPanel.js, and the advisors' memories in memoria.js): «jueves, 3 de diciembre», with the year when it is not `today`'s. */
export function dateText(day, today = day, opts = { weekday: "long", day: "numeric", month: "long" }) {
  const d = dateOfDay(day), year = d.getFullYear() !== dateOfDay(today).getFullYear();
  return new Intl.DateTimeFormat(country().locale, { ...opts, ...(year ? { year: "numeric" } : {}) }).format(d);
}

/** A province of world.json by its INE code: {name, states: [index]} or null. */
export function province(raw, fips) {
  const idx = raw.states.findIndex((s) => s.fips === fips);
  return idx < 0 ? null : { name: raw.states[idx].name, states: [idx] };
}

/** A logged cell as a place: «Pájara (Las Palmas)» while the cell still lies in municipality `muni`, else province
 *  `fips` alone (a rebuilt grid moved the cell), else null. Never a place the entry did not keep. c: {w, isLand(cell),
 *  placeOf(cell)}. */
export function hexPlace(c, cell, fips, muni) {
  const at = c.isLand(cell) ? c.w.raw.counties[c.w.raw.county[cell]]?.geoid : undefined;
  if (muni != null && at === muni) return { name: c.placeOf(cell), cells: [cell] };
  return fips == null ? null : province(c.w.raw, fips);
}

// One stored entry, cleaned: a known kind with every field in range, or null.
function clean(e, fipsSet) {
  if (!e || typeof e !== "object" || Array.isArray(e) || !posInt(e.day)) return null;
  const { k, day } = e;
  const place = (cell) => natInt(cell) && (e.fips === null || fipsSet.has(e.fips)) && codeOrNull(e.muni);
  if (k === "hex") {
    const level = e.level === undefined ? 1 : validLevel(e.level), max = guessesOf(level);
    const ok = level !== null && place(e.cell) && typeof e.won === "boolean"
      && within(e.tries, 1, max) && (e.won || e.tries === max) && natInt(e.best) && within(e.points, 0, 100)
      && within(e.clues, 1, CLUES.length) && MODE_IDS.has(e.mode);
    return ok ? { k, day, cell: e.cell, fips: e.fips, muni: e.muni, won: e.won, tries: e.tries, best: e.best,
      points: e.points, clues: e.clues, mode: e.mode, ...(e.level === undefined ? {} : { level }) } : null;
  }
  if (k === "req") {
    const conds = Array.isArray(e.conds) ? e.conds : [];
    const ok = shortId(e.id) && conds.length >= 2 && conds.length <= 3 && conds.every((c) => COND_IDS.has(c))
      && new Set(conds).size === conds.length && ASKERS.has(e.asker) && typeof e.won === "boolean"
      && within(e.tries, 1, MAX_TRIES)
      && (e.won ? place(e.cell) : e.tries === MAX_TRIES && e.cell === -1 && e.fips === null && e.muni === null);
    return ok ? { k, day, id: e.id, conds: [...conds], asker: e.asker, won: e.won, tries: e.tries, cell: e.cell,
      fips: e.fips, muni: e.muni } : null;
  }
  if (k === "pt") {
    const n = Array.isArray(e.cells) ? e.cells.length : 0;
    const codes = (list, ok) => Array.isArray(list) && list.length === n && list.every((x) => x === null || ok(x));
    const ok = n >= 1 && n <= CITIES && e.cells.every(natInt) && new Set(e.cells).size === n
      && codes(e.fips, (x) => fipsSet.has(x)) && codes(e.munis, shortId)
      && (e.gov === null || GOVERNORS.includes(e.gov)) && typeof e.won === "boolean";
    return ok ? { k, day, cells: [...e.cells], fips: [...e.fips], munis: [...e.munis], gov: e.gov, won: e.won } : null;
  }
  if (k === "xp") {
    const ok = posInt(e.n) && posInt(e.from) && e.from <= e.n && XP_KINDS.includes(e.kind) && shortId(e.id)
      && (e.line === null || natInt(e.line)) && shortId(e.fp) && (e.cronista === undefined || e.cronista === true);
    return ok ? { k, day, n: e.n, from: e.from, kind: e.kind, id: e.id, line: e.line, fp: e.fp,
      ...(e.cronista ? { cronista: true } : {}) } : null;
  }
  return null;
}

const identity = (e) => (e.k === "xp" ? `xp:${e.n}` : `${e.k}:${e.day}`);
const order = (a, b) => a.day - b.day || KINDS.indexOf(a.k) - KINDS.indexOf(b.k) || (a.n ?? 0) - (b.n ?? 0);

/** A stored document's entries, cleaned (fipsSet: the INE province codes of states.json): tampered entries and unknown
 *  kinds dropped, one per identity (the first one stays), sorted by day, kind and number, the newest MAX_PER_KIND of
 *  each kind kept. */
export function normalize(doc, fipsSet) {
  const list = Array.isArray(doc?.entries) ? doc.entries : [];
  const byId = new Map();
  for (const e of list) {
    const c = clean(e, fipsSet);
    if (c && !byId.has(identity(c))) byId.set(identity(c), c);
  }
  const sorted = [...byId.values()].sort(order), kept = new Map(), out = [];
  for (let i = sorted.length - 1; i >= 0; i--) {
    const k = sorted[i].k, n = kept.get(k) ?? 0;
    kept.set(k, n + 1);
    if (n < MAX_PER_KIND) out.push(sorted[i]);
  }
  return out.reverse();
}

const parse = (storage, key) => JSON.parse(storage?.getItem(key) || "null");

/** The entries stored under `key` (none when storage is blocked or unreadable). */
export function read(storage, key, fipsSet) {
  try {
    return normalize(parse(storage, key), fipsSet);
  } catch {
    return [];
  }
}

/** The version this module writes; a stored document of a later one is read as far as it can be, never written over. */
export const VERSION = 1;
/** Largest stored entry of an unknown kind that is carried over, in characters of JSON (a convention of the game). */
const MAX_FOREIGN = 2000;

// The entries of kinds this version does not know, kept as they are when it writes (a later version's, from another
// tab): objects with a kind and a day, each small, the newest MAX_PER_KIND in all.
function foreign(list) {
  const keep = list.filter((e) => e && typeof e === "object" && !Array.isArray(e) && shortId(e.k) && !KINDS.includes(e.k)
    && posInt(e.day) && JSON.stringify(e).length <= MAX_FOREIGN);
  return keep.slice(-MAX_PER_KIND);
}

/** Write `entry` with what is stored now (another tab's entries are kept, and an entry already there stays as it was).
 *  False when storage refuses, or when what is stored is a later version's. */
export function record(storage, key, entry, fipsSet) {
  try {
    let doc = null;
    try {
      doc = parse(storage, key);
    } catch {
      doc = null; // unreadable: start again
    }
    if (Number(doc?.v) > VERSION) return false;
    const stored = Array.isArray(doc?.entries) ? doc.entries : [];
    const entries = normalize({ entries: [...stored, entry] }, fipsSet);
    storage.setItem(key, JSON.stringify({ v: VERSION, entries: [...entries, ...foreign(stored)] }));
    return true;
  } catch {
    return false;
  }
}

// The order of a day's lines (E393): the hex (or the album's win), the album's milestones, the request, «Tres ciudades»,
// the expeditions.
const LINE_ORDER = ["hex", "album", "new", "community", "mode", "streak", "req", "pt", "xp"];

/**
 * The diary as it is read: logged entries and what the album gives, grouped by day, newest first.
 * {entries: read()'s, view: album.js albumView (or null without an album), stats (the game's), requestStats, expeditions
 * (the expedition counter)}. Returns {days: [{day, items}], undated: {games, requests, upTo}, first (the oldest day, or
 * null), dated: {hex (logged or from the album), req, pt, xp}}. `undated.upTo` is a number, never a count: the expeditions up
 * to it have no date (the counter before the first logged one, which the button may have moved past skipped cards, or
 * the counter itself when none is logged). Items are the entries themselves and {k: "album", fips} (a win the album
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
  // The chronicler's cards leave the fixed counter alone, so only the fixed order's say where the undated ones end.
  const xp = of("xp"), firstXp = xp.filter((e) => !e.cronista).reduce((a, e) => (!a || e.n < a.n ? e : a), null);
  const dated = { hex: of("hex").length + albumOnly, req: of("req").length, pt: of("pt").length, xp: xp.length };
  return {
    days: list,
    first: list.length ? list[list.length - 1].day : null,
    dated,
    undated: {
      games: Math.max(0, (stats?.played | 0) - dated.hex),
      requests: Math.max(0, (requestStats?.played | 0) - dated.req),
      upTo: firstXp ? firstXp.from - 1 : Math.max(0, expeditions | 0),
    },
  };
}

/** How many days the week card shows. */
export const WEEK = 7;

/**
 * The week card's rows (DECISIONS A141), from days()'s list: the WEEK puzzle days up to `today`, oldest first. Each
 * {day, today, yesterday, hex: {won} or null, req: {won} or null, pt: {won} (the daily «Tres ciudades», won with
 * the Heritage victory) or null, xp: expeditions sent that day, cell, fips, muni, fresh}. `cell` and `muni` (a logged hex) and `fips` (its province, or the album's) name the day's place from two days
 * back only: today's and yesterday's rows never carry one, so the image cannot give the hex away to someone whose clock
 * is still on yesterday (Canarias, America) (E246). `fresh`: the province entered the album that day. Expeditions are
 * counted, never placed.
 */
export function weekRows(list, today) {
  const byDay = new Map(list.map((d) => [d.day, d.items]));
  const rows = [];
  for (let day = today - WEEK + 1; day <= today; day++) {
    const items = byDay.get(day) ?? [];
    const hex = items.find((x) => x.k === "hex"), album = items.find((x) => x.k === "album");
    const req = items.find((x) => x.k === "req"), pt = items.find((x) => x.k === "pt");
    const fresh = items.find((x) => x.k === "new");
    const past = day < today - 1;
    rows.push({
      day, today: day === today, yesterday: day === today - 1,
      hex: hex ? { won: hex.won } : album ? { won: true } : null,
      req: req ? { won: req.won } : null,
      pt: pt ? { won: pt.won } : null,
      xp: items.filter((x) => x.k === "xp").length,
      cell: past && hex ? hex.cell : null,
      muni: past && hex ? hex.muni : null,
      fips: past ? (fresh?.fips ?? hex?.fips ?? album?.fips ?? null) : null,
      fresh: past && !!fresh,
    });
  }
  return rows;
}
