// Expeditions without the DOM (tests/test_expedicion_js.py runs it in node): the URL value, the stored counter, which
// card expedition n is, the place it flies to and the words of its card: one sentence with one rounded figure, and the
// exact figures, notes and source in its «Ficha» (DECISIONS E369). The deck is expediciones.json (docs/DATA_CONTRACTS.md,
// DECISIONS E309-E363); `ctx` holds what the words read from the files the map already has:
// {lensById, raw (world: owner, county, counties, states), wonders (wonders.json), novedades (novedades.json items),
// locale}.
import { country } from "../../app/country.js";
import { t } from "../../i18n.js";
import { int, trimmed } from "../../format.js";
import { exactLensValue } from "../../ui/lenses.js";
import { approx, approxPct, deMillions } from "../../approx.js";
import { basisKey } from "../compare/model.js";
import { FEW } from "../../app/flyToCells.js";

/** The files a deal reads, as the page lists them: the deck, and wonders.json and novedades.json for the words. */
const FILES = ["expediciones", "wonders", "novedades"];

/** Load the deck and the files its words read through `app.loadData` (memoised: one request a page, whoever asks);
 *  resolves to the deck, or null when the page has none. The card and the game's diary both use it. */
export function loadDeck(app) {
  return Promise.all(FILES.filter((n) => country().data?.includes(n)).map((n) => app.loadData(n)))
    .then(([deck]) => (deck?.order?.length ? deck : null));
}

/** The `ctx` the words read, from what the page has loaded (loadDeck first). */
export const contextOf = (app) => ({ lensById: app.lensById, raw: app.w.raw, wonders: app.data.wonders,
  novedades: app.data.novedades?.items ?? [], locale: country().locale });

/** The hash value of the key `expedicion`: the expedition number (a whole number from 1) or null. */
export function parseHash(v) {
  if (v == null || !/^\d+$/.test(String(v))) return null;
  const n = Number(v);
  return n >= 1 && Number.isSafeInteger(n) ? n : null;
}

/** The expeditions this visitor has sent, stored under `key` as {n}; 0 when there is none or storage is blocked. */
export function readCounter(storage, key) {
  try {
    const n = JSON.parse(storage?.getItem(key) || "null")?.n;
    return Number.isSafeInteger(n) && n > 0 ? n : 0;
  } catch {
    return 0;
  }
}

/** Store the counter; false when storage refuses. */
export function writeCounter(storage, key, n) {
  try {
    storage.setItem(key, JSON.stringify({ n }));
    return true;
  } catch {
    return false;
  }
}

/** Expedition n's card: {n, kind, card}. The deal wraps round, so every n has one and everyone's n is the same. */
export function cardFor(deck, n) {
  const [k, i] = deck.order[(n - 1) % deck.order.length];
  const kind = deck.kinds[k];
  return { n, kind, card: deck.piles[kind][i] };
}

/** A short print of what card `card` deals (its hex, and a lens card's value and first unit), so a log that kept a
 *  card's id can tell when a rebuilt deck still has that id with another finding (the game's diary, DECISIONS A140). */
export function cardPrint(card) {
  return [card.cell, card.value ?? "", card.units?.[0] ?? ""].join("|");
}

/** The first expedition from `from` on whose card does not give away today's game (`spoils(entry)`); `from` itself
 *  when every card would (the deal has one province or so). */
export function nextTurn(deck, from, spoils = () => false) {
  for (let n = from; n < from + deck.order.length; n++) if (!spoils(cardFor(deck, n))) return n;
  return from;
}

const wonderOf = (ctx, id) => ctx.wonders?.wonders?.find((w) => w.id === id) ?? null;
const novedadOf = (ctx, id) => ctx.novedades?.find((it) => it.id === id) ?? null;

/** Where a card takes the map: {cells: Set, states: Set, lens: id|null, few}. `few`: FEW hexes or fewer, flown in
 *  closer. A lens card puts its lens on, a novedad its item's lens; a wonder none. */
export function placeOf(ctx, { kind, card }) {
  let cells = card.cells ?? [], states = card.states ?? [], lens = null;
  if (kind === "lens") lens = card.lens;
  else if (kind === "wonder") cells = wonderOf(ctx, card.id)?.cells ?? [card.cell];
  else if (kind === "novedad") {
    const it = novedadOf(ctx, card.id);
    const at = card.line == null ? it : it?.lines?.[card.line];
    cells = at?.cells ?? [];
    states = at?.states ?? [];
    lens = it?.lens ?? null;
  }
  if (!cells.length && !states.length) cells = [card.cell];
  return { cells: new Set(cells), states: new Set(states), lens, few: !states.length && cells.length <= FEW };
}

/** Every land hex of a place, its provinces' hexes included (what the game's spoiler test reads). */
export function placeCells(place, owner) {
  const out = [...place.cells];
  if (place.states.size) owner.forEach((o, c) => place.states.has(o) && out.push(c));
  return out;
}

const sizes = new WeakMap();
/** Land hexes per province of `owner`, counted once per array. */
function provinceSizes(owner) {
  let out = sizes.get(owner);
  if (!out) {
    out = new Map();
    for (const o of owner) if (o >= 0) out.set(o, (out.get(o) ?? 0) + 1);
    sizes.set(owner, out);
  }
  return out;
}

/** The provinces a place covers, the one with most of its hexes (as `placeCells` counts them) first: the chronicler
 *  weighs their fog. A province of the place counts its size, so no card walks `owner`. */
export function placeProvinces(place, owner) {
  const hexes = new Map(), size = provinceSizes(owner);
  const add = (p, n) => p >= 0 && n > 0 && hexes.set(p, (hexes.get(p) ?? 0) + n);
  for (const c of place.cells) add(owner[c], 1);
  for (const p of place.states) add(p, size.get(p) ?? 0);
  return [...hexes.keys()].sort((a, b) => hexes.get(b) - hexes.get(a) || a - b);
}

const list = (ctx, items) => new Intl.ListFormat(ctx.locale, { type: "conjunction" }).format(items);
const muniOf = (ctx, cell) => ctx.raw.counties[ctx.raw.county[cell]]?.name ?? "";
const provOf = (ctx, cell) => ctx.raw.states[ctx.raw.owner[cell]]?.name ?? "";
const provByFips = (ctx, fips) => ctx.raw.states.find((s) => s.fips === fips)?.name ?? fips;

/** The hexes a hex-lens card names: «el hexágono de Pájara (Las Palmas)», «los hexágonos de Barcelona (Barcelona)», «la
 *  provincia de Madrid» (a tie of whole provinces). */
export function placeText(ctx, card) {
  if (card.states?.length) {
    return t("expedicion.place.provinces", { n: card.states.length, provs: list(ctx, card.states.map((s) => ctx.raw.states[s]?.name ?? "")) });
  }
  if (card.cells.length === 1) return t("expedicion.place.hex", { muni: muniOf(ctx, card.cell), prov: provOf(ctx, card.cell) });
  const seen = new Map();
  for (const c of card.cells) seen.set(ctx.raw.county[c], `${muniOf(ctx, c)} (${provOf(ctx, c)})`);
  return t("expedicion.place.hexes", { munis: list(ctx, [...seen.values()]) });
}

/** The names of the units a unit-lens card names: «Pozuelo de Alarcón (Madrid)», «Guadalajara», «la Comunidad de
 *  Madrid», «La Litera (Huesca)». */
export function unitNames(ctx, card) {
  if (card.level === "comarca") return card.names;
  if (card.level === "community") return card.units.map((code) => t(`expedicion.community.${code}`));
  if (card.level === "province") return card.units.map((fips) => provByFips(ctx, fips));
  const byGeoid = (ctx.countyByGeoid ||= new Map(ctx.raw.counties.map((m) => [m.geoid, m.name])));
  return card.units.map((g) => {
    const name = byGeoid.get(g) ?? g, prov = provByFips(ctx, g.slice(0, 2));
    return name === prov ? name : `${name} (${prov})`;
  });
}

/** Where a lens card's finding is, as its sentence says it: «Galende (Zamora)», «la provincia de Guadalajara», «la
 *  comarca agraria de La Litera (Huesca)», «la Comunidad de Madrid», «el hexágono de Pájara (Las Palmas)». */
export function cardPlace(ctx, card) {
  if (card.level === "hex") return placeText(ctx, card);
  const names = unitNames(ctx, card);
  if (card.level === "province" || card.level === "comarca") {
    return t(`expedicion.place.${card.level}`, { n: names.length, names: list(ctx, names) });
  }
  return list(ctx, names);
}

// Lenses whose sentence counts a feminine noun («unas 21.000 personas», «unas siete viviendas turísticas», «unas 70
// afiliaciones»).
const FEMININE = new Set(["density", "tourist_homes", "livestock", "affiliates"]);

/** A lens value as the finding says it: one rounded figure with the word that keeps it true («casi el 100 %», «unos
 *  85», «más de 21.000»). A share is a percentage; a lens whose unit starts with «%» is one already in points. */
export function cardFigure(lens, v, lang) {
  if (lens.format === "pct") return approxPct(v, lang);
  if (String(lens.unit || "").startsWith("%")) return approxPct(v / 100, lang);
  return approx(v, lang, { feminine: FEMININE.has(lens.id) });
}

/** A value as the card's sentence writes it: in full (never «1,4 mil»), with what it counts when the lens's format
 *  leaves the unit out («32.612 € (renta neta por persona)», «21.220 habitantes / km²»): the fact file's figures.
 *  `what: false` leaves that out (Spain's line, under the place's line that already says it). */
export function cardValue(lens, v, what = true) {
  const unit = lens.unit || "";
  if (lens.format === "int") return `${int(v)}${unit ? ` ${Math.round(v) === 1 && lens.unit_one ? lens.unit_one : unit}` : ""}`;
  if (lens.format === "float" && lens.decimals == null && lens.max_decimals == null) return `${trimmed(v, 2)}${unit ? ` ${unit}` : ""}`;
  const s = exactLensValue(lens, v);
  const counts = unit.replace(/,\s*[€$](\s*\/\s*m²)?$/, "").trim();
  return what && (lens.format === "eur" || lens.format === "usd" || lens.format === "pct") && counts && !lens.unit_in_value
    && !s.includes(counts) ? `${s} (${counts})` : s;
}

// UNESCO's selection criteria (i) to (vi) are cultural, (vii) to (x) natural (Operational Guidelines, paragraph 77):
// the finding says which of the two a site was inscribed for, the fact file its number on the list.
const NATURAL = new Set(["(vii)", "(viii)", "(ix)", "(x)"]);
function heritageKind(criteria) {
  const natural = criteria.filter((c) => NATURAL.has(c)).length;
  return t(`expedicion.kind.${natural === criteria.length ? "natural" : natural ? "mixed" : "cultural"}`);
}

/** The park's sentence: its visitors, and whether no other park had more or fewer. */
function parkKey(ctx, w) {
  const visits = (ctx.wonders.wonders || []).filter((x) => x.rule === "national_park").map((x) => x.metrics?.visits ?? 0);
  const v = w.metrics?.visits;
  if (v === Math.max(...visits) && visits.filter((x) => x === v).length === 1) return "expedicion.wonder.national_park.max";
  if (v === Math.min(...visits) && visits.filter((x) => x === v).length === 1) return "expedicion.wonder.national_park.min";
  return "expedicion.wonder.national_park";
}

/**
 * The card's words: {finding (one sentence, one rounded figure), ficha: [lines] (the exact figures and notes), source
 * (what lensSourceLine reads: a lens, or {source}), novedad (its id, for «Abrir en Novedades»)}. Text only; index.js
 * escapes it. `floor` is the deck's floor ({residents, year}).
 */
export function cardText(ctx, { kind, card }, floor = null) {
  const out = { finding: "", ficha: [], source: null, novedad: null };
  const lang = String(ctx.locale || "es").slice(0, 2);
  if (kind === "lens") {
    const lens = ctx.lensById.get(card.lens);
    if (!lens) return out;
    const hex = card.level === "hex";
    const place = cardPlace(ctx, card);
    out.finding = t(`expedicion.say.${card.lens}.${card.ext}`, {
      place, of: t(`expedicion.of.${card.scope}`), fig: cardFigure(lens, card.value, lang) });
    out.ficha.push(t("expedicion.exact", { place: hex ? placeText(ctx, card) : list(ctx, unitNames(ctx, card)),
      value: cardValue(lens, card.value) }));
    if (Number.isFinite(lens.national)) {
      const basis = basisKey(lens);
      out.ficha.push(t("expedicion.national", { value: cardValue(lens, lens.national, false) }) + (basis ? ` (${t(basis)})` : ""));
    }
    if (hex && card.cells?.length) out.ficha.push(t("expedicion.hexValue"));
    if (card.floor && floor) out.ficha.push(t("expedicion.floor", { n: int(floor.residents), year: floor.year }));
    out.source = lens;
  } else if (kind === "wonder") {
    const w = wonderOf(ctx, card.id);
    if (!w) return out;
    const m = w.metrics || {}, nat = ctx.wonders.national || {};
    const rule = ctx.wonders.rules?.find((r) => r.id === w.rule);
    if (w.rule === "world_heritage") {
      out.finding = t("expedicion.wonder.world_heritage", { name: w.name, kind: heritageKind(m.criteria || []) });
      if (m.unesco_id) out.ficha.push(t("expedicion.wonder.unesco", { id: m.unesco_id }));
      if (m.components) out.ficha.push(t("expedicion.wonder.wikidata", { n: m.components }));
    } else if (w.rule === "national_park") {
      out.finding = t(parkKey(ctx, w), { name: w.name, fig: approx(m.visits, lang) });
      out.ficha.push(t("expedicion.wonder.park_visits", { visits: int(m.visits), year: m.year, total: int(nat.park_visits) }));
    } else if (w.rule === "great_university") {
      out.finding = t("expedicion.wonder.great_university", { name: w.name, fig: approx(m.students, lang, { feminine: true }) });
      out.ficha.push(t("expedicion.wonder.students", { students: int(m.students), year: m.students_year }));
    } else if (w.rule === "cathedral") {
      out.finding = t("expedicion.wonder.cathedral", { name: w.name, muni: muniOf(ctx, w.cell), prov: provOf(ctx, w.cell) });
      out.ficha.push(t("expedicion.wonder.cathedrals", { n: nat.cathedrals }));
    } else out.finding = w.name;
    out.source = rule?.source ? { source: rule.source } : null;
  } else if (kind === "novedad") {
    const it = novedadOf(ctx, card.id);
    if (!it) return out;
    out.finding = t("expedicion.novedad", { title: it.title });
    if (card.line != null && it.lines?.[card.line]) out.ficha.push(t("expedicion.novedad.line", { line: it.lines[card.line].text }));
    out.novedad = it.id;
    out.source = { source: it.source };
  }
  if (lang === "es") out.finding = deMillions(out.finding);
  out.ficha = out.ficha.map((f) => f[0].toLocaleUpperCase(ctx.locale) + f.slice(1));
  return out;
}
