// «Los consejeros se acuerdan» / "The advisors remember" (DECISIONS A344, E653-E655), without the DOM: what an advisor
// recalls from this player's logbook (diary.js) when its panel opens, and the words for it. The voice strip
// (ext/advisors/core/voice.js) draws it above the day's first line, through the app.game.memory hook that
// ext/game/index.js sets; this module loads the first time a panel asks. tests/test_game_memory_js.py runs it in node.
//
// The choice (E653, conventions of the game): only entries of the last MEMORY_DAYS days count. The ministry's own
// events come first, newest first (a request it asked for, met or not, then a «Tres ciudades» game handed to it);
// else the newest event with a place (the hex of the day, a request met, a «Tres ciudades» founding; on the same day
// the request, then the game, then the hex); else, when the panel was last opened AWAY_DAYS or more days ago, how long
// the player stayed away. A place is named only while the cell still lies in the municipality the logbook kept
// (diary.js hexPlace), and the figure the advisor adds about it (MEASURES, E654) only then: a rebuilt grid gives the
// province alone and no figure. Nothing here is random, so a panel says the same all day until something new is logged.
//
// The visits are kept under `<product>.consejeros` = {v: 1, seen: {key: day}, before: {key: day}} (A345): the last day
// each panel was opened and the one before it, so a second opening on the same day remembers the same absence.
import { country } from "../../app/country.js";
import { t } from "../../i18n.js";
import { approx, num, numberWords } from "../../approx.js";
import { int } from "../../format.js";
import { dayNumber } from "../../day.js";
import { lensSourceParts, sourceText } from "../../ui/lenses.js";
import { cardFigure, cardValue } from "../expedicion/model.js";
import { hexPlace } from "./diary.js";
import { dateText } from "./diaryPanel.js";
import { matchLines } from "./partida.js";
import { CONDITIONS, askList } from "./requests.js";
import { ON_KM, RIVER_KM, riverReach, touchesSea } from "./shore.js";

/** How many days back an advisor remembers, today included (a convention of the game, E653). */
export const MEMORY_DAYS = 7;
/** How many days without opening a panel make its advisor say so (a convention of the game, E653). */
export const AWAY_DAYS = 7;
/** The localStorage key's suffix: `<product>.consejeros`. */
export const KEY = "consejeros";
/** What each ministry says about a remembered hex (E654): a lens of lenses.json, "shore" for the explorer (the river or
 *  the sea of shore.js, else the elevation of world.json), or null (commerce: no lens measures routes or ports by hex). */
export const MEASURES = Object.freeze({
  land: "irrigable", people: "density", prosperity: "income", knowledge: "bachelors", culture: "heritage",
  military: "castles", energy: "solar_ghi", economy: "affiliates", explorer: "shore", commerce: null,
});
/** The lenses whose figure is a count, said exactly with its own plural («un castillo», «tres castillos»). */
export const COUNTS = Object.freeze(["heritage", "castles"]);
// The sources of the explorer's sentences: the rivers and the sea of world.json, and its elevation.
const SHORE_SOURCE = "natural_earth_es", ELEV_SOURCE = "etopo_es";

const COND = new Map(CONDITIONS.map((c) => [c.id, c]));
// On the same day, the request is remembered before «Tres ciudades» and «Tres ciudades» before the hex (E653).
const RANK = { req: 0, pt: 1, hex: 2 };
const newestFirst = (a, b) => b.day - a.day || RANK[a.k] - RANK[b.k];

// A cell and its land neighbours: a founding's territory, and the area a voice line about a hex is matched against.
function around(c, cell) {
  const out = new Set([cell]);
  for (let d = 0; d < 6; d++) {
    const j = c.w.grid.neighbour(cell, d);
    if (j >= 0 && c.isLand(j)) out.add(j);
  }
  return out;
}

// The voice line about `place` (diary.js hexPlace) of `lines`, by matchLines: one about the hex and its neighbours while
// the cell is trusted, else one about its province. Null when none.
function lineAbout(lines, c, place, cell) {
  if (!place) return null;
  const trusted = !!place.cells;
  const state = trusted ? c.w.raw.owner[cell] : place.states[0];
  return matchLines(lines, trusted ? around(c, cell) : new Set(), state)[0]?.id ?? null;
}

// A «Tres ciudades» game's remembered city: the first whose place can be named and whose founding territory a voice line
// speaks of, else the first that can be named. Of a game handed to an advisor only the first city is surely the
// player's (the hand-over needs one), so only it is remembered. {cell, place, lineId} or null.
function ptCity(e, lines, c) {
  const n = e.gov ? 1 : e.cells.length;
  const cities = e.cells.slice(0, n).map((cell, k) => ({ cell, place: hexPlace(c, cell, e.fips[k], e.munis[k]) })).filter((x) => x.place);
  const all = cities.map((x) => ({ ...x, lineId: lineAbout(lines, c, x.place, x.cell) }));
  return all.find((x) => x.lineId) || all[0] || null;
}

// The memory an entry gives, or null when its place can no longer be named (a lost request names none: it has none).
function recallOf(key, e, lines, c) {
  const mem = (kind, at) => ({ kind, day: e.day, item: e, cell: at?.place?.cells ? at.cell : null, place: at?.place ?? null,
    lineId: at?.lineId ?? null });
  if (e.k === "req" && e.asker === key && !e.won) return mem("req", null);
  if (e.k === "pt") {
    const city = ptCity(e, lines, c);
    if (e.gov === key) return { ...mem("gov", null), lineId: city?.lineId ?? null };
    return city && mem("pt", city);
  }
  const place = hexPlace(c, e.cell, e.fips, e.muni);
  if (!place) return null;
  return mem(e.k, { cell: e.cell, place, lineId: lineAbout(lines, c, place, e.cell) });
}

/**
 * What advisor `key` remembers today, or null. o: {entries (diary.js read()), today (a day number), lastSeen (the last
 * day before today the panel was opened, or null: never), lines (the ministry's voice lines), c: {w, isLand(cell),
 * placeOf(cell)}}. → {kind: "req"|"gov"|"hex"|"pt"|"away", day, item (the entry, or null), cell (trusted, or null),
 * place ({name, cells|states} or null), lineId (a line of `lines` about the place, or null), n (days away)}.
 */
export function pick(key, { entries, today, lastSeen = null, lines = [], c }) {
  if (!(key in MEASURES)) return null; // Hacienda and any panel without a ministry of its own remember nothing
  const recent = entries.filter((e) => e.k in RANK && e.day <= today && e.day > today - MEMORY_DAYS).sort(newestFirst);
  const own = recent.filter((e) => (e.k === "req" && e.asker === key) || (e.k === "pt" && e.gov === key));
  const placed = recent.filter((e) => (e.k === "req" ? e.won : true));
  for (const e of [...own, ...placed]) {
    const m = recallOf(key, e, lines, c);
    if (m) return m;
  }
  const n = Number.isInteger(lastSeen) ? today - lastSeen : 0;
  return n >= AWAY_DAYS ? { kind: "away", day: lastSeen, item: null, cell: null, place: null, lineId: null, n } : null;
}

/** «Hoy», «Ayer», «Anteayer», «Hace tres días»: when `day` was, seen from `today`, as a sentence starts it ("Three days
 *  ago" in English, whose string opens on the number). */
export function whenText(day, today, lang) {
  const d = today - day;
  const s = d <= 2 ? t(`game.memory.when.${Math.max(0, d)}`) : t("game.memory.when.n", { n: numberWords(d, lang) });
  return s.charAt(0).toUpperCase() + s.slice(1);
}

// The memory's event, without a figure (E655).
function eventText(key, m, today, lang) {
  // A long absence is said rounded, as any figure (A129): «Hace casi 370 días».
  if (m.kind === "away") return t(`game.memory.away.${key}`, { n: approx(m.n, lang) });
  const e = m.item, when = whenText(m.day, today, lang), place = m.place?.name;
  if (m.kind === "gov") return t(`game.memory.gov.${key}`, { when });
  if (m.kind === "pt") return t("game.memory.pt", { when, place });
  if (m.kind === "hex") return t(`game.memory.hex.${e.won ? "won" : "lost"}`, { when, place, try: t(`game.diary.try.${e.tries}`) });
  const conds = askList(e.conds.map((id) => COND.get(id)));
  if (e.asker === key) return t(`game.memory.req.${e.won ? "won" : "lost"}.${key}`, { when, conds, place });
  return t("game.memory.req.other", { when, place, role: t(`adv.${e.asker}.role`) });
}

// The explorer's sentence about a hex: the great river beside it (the puzzle's «Junto al …», shore.js), else the sea,
// else its elevation. {text, exact: [], source} or null.
function shoreWords(cell, place, c, lang) {
  const { grid, raw, water } = c.w;
  const river = riverReach(raw, grid, c.isLand, { minKm: RIVER_KM })(cell);
  if (river && river.km <= ON_KM) {
    return { text: t("game.memory.river", { river: river.name }), source: SHORE_SOURCE,
      exact: [t("game.memory.exact.river", { river: river.name, km: num(river.km, river.km < 1 ? 1 : null, lang) })] };
  }
  if (touchesSea(grid, water, cell)) return { text: t("game.memory.sea"), exact: [], source: SHORE_SOURCE };
  const elev = raw.elev?.[cell];
  if (!(elev >= 1)) return null;
  return { text: t("game.memory.elev", { fig: approx(elev, lang) }), source: ELEV_SOURCE,
    exact: [t("game.memory.exact", { place: place.name, value: `${int(elev)} m` })] };
}

// A lens's sentence about a hex: one rounded figure (E655), the exact one in the fold. {text, exact, source} or null when
// the hex has no value (nothing is filled in).
function lensWords(lens, values, cell, place, lang) {
  const v = values?.[cell];
  if (!lens || !Number.isFinite(v) || v < 0) return null;
  const count = COUNTS.includes(lens.id);
  if (!count && v === 0) return null; // a share or a rate of nothing is not said in a rounded figure
  const text = count ? t(`game.memory.measure.${lens.id}${v === 0 ? ".zero" : ""}`, { n: v })
    : t(`game.memory.measure.${lens.id}`, { fig: cardFigure(lens, v, lang) });
  const exact = [t("game.memory.exact", { place: place.name, value: cardValue(lens, v) })];
  if (Number.isFinite(lens.national)) exact.push(t("expedicion.national", { value: cardValue(lens, lens.national, false) }));
  if (lens.heading) exact.push(lens.heading); // a lens of a month (the affiliations) says which one is on the map
  if (lens.note) exact.push(lens.note);
  return { text, exact, source: lens };
}

/**
 * The memory's words. o: {lens (MEASURES' lens of the ministry, or null), values (its values), c (as pick), lang, today,
 * sourceOf(lens | source id) → text}. → {kind, text (the event, then the figure's sentence when there is one), sentences
 * (the two apart), exact:
 * [lines for the fold], source (text, or null), place (the place named, for the map button, or null), lineId, day, date
 * (the entry's date, or the last visit's)}.
 */
export function words(m, key, { lens = null, values = null, c, lang, today, sourceOf = () => null }) {
  const event = eventText(key, m, today, lang);
  const named = m.kind === "away" || m.kind === "gov" || (m.kind === "req" && !m.item.won) ? null : m.place;
  const measure = m.cell == null || !named ? null
    : MEASURES[key] === "shore" ? shoreWords(m.cell, named, c, lang) : lensWords(lens, values, m.cell, named, lang);
  return {
    kind: m.kind, text: measure ? `${event} ${measure.text}` : event, sentences: measure ? [event, measure.text] : [event],
    exact: measure?.exact ?? [],
    source: measure ? sourceOf(measure.source) : null, place: named, lineId: m.lineId, day: m.day,
    date: dateText(m.day, today),
  };
}

// --- the visits (A345) ----------------------------------------------------------------------------------------------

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

/**
 * What app.game.memory resolves to: the memory of advisor `key` for its voice file `doc`, in words, or null. env: {c,
 * entries (the diary), visits (the stored visits), today}. Only the panel's own file remembers (doc.advisor === key, as
 * for the favor, E403). The lens the ministry comments on loads only when there is a hex to say it about.
 */
export async function recall(app, key, doc, { c, entries, visits, today = dayNumber() }) {
  if (doc?.advisor !== key) return null;
  const m = pick(key, { entries, today, lastSeen: lastSeen(visits, key, today), lines: doc.lines || [], c });
  if (!m) return null;
  const id = MEASURES[key], lens = m.cell != null && id && id !== "shore" ? app.lensById?.get(id) ?? null : null;
  const values = lens ? await app.lensValues(lens) : null;
  const sources = app.data?.sources || [], parts = lensSourceParts(app.data?.lenses, sources);
  const sourceOf = (x) => {
    if (typeof x !== "string") return sourceText(parts(x));
    const s = sources.find((y) => y.id === x);
    return sourceText([{ name: s?.title || x, vintage: s?.vintage || "" }]);
  };
  return words(m, key, { lens, values, c, lang: country().lang, today, sourceOf });
}
