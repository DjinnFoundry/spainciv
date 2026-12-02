// Expeditions without the DOM (tests/test_expedicion_js.py runs it in node): the URL value, the stored counter, which
// card expedition n is, the place it flies to and the sentences of its card. The deck is expediciones.json
// (docs/DATA_CONTRACTS.md, DECISIONS E309-E363); `ctx` holds what the sentences read from the files the map already has:
// {lensById, raw (world: owner, county, counties, states), wonders (wonders.json), novedades (novedades.json items),
// locale}.
import { t } from "../../i18n.js";
import { int, trimmed } from "../../format.js";
import { exactLensValue } from "../../ui/lenses.js";
import { basisKey } from "../compare/model.js";
import { FEW } from "../../app/flyToCells.js";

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

/** A value as the card's sentence writes it: in full (never «1,4 mil»), with what it counts when the lens's format
 *  leaves the unit out («32.612 € (renta neta por persona)», «21.220 habitantes / km²»); `what: false` leaves that
 *  out (Spain's line, under the finding that already says it). */
export function cardValue(lens, v, what = true) {
  const unit = lens.unit || "";
  if (lens.format === "int") return `${int(v)}${unit ? ` ${Math.round(v) === 1 && lens.unit_one ? lens.unit_one : unit}` : ""}`;
  if (lens.format === "float" && lens.decimals == null && lens.max_decimals == null) return `${trimmed(v, 2)}${unit ? ` ${unit}` : ""}`;
  const s = exactLensValue(lens, v);
  const counts = unit.replace(/,\s*[€$](\s*\/\s*m²)?$/, "").trim();
  return what && (lens.format === "eur" || lens.format === "usd" || lens.format === "pct") && counts && !lens.unit_in_value
    && !s.includes(counts) ? `${s} (${counts})` : s;
}

// UNESCO's selection criteria (i) to (vi) are cultural, (vii) to (x) natural (Operational Guidelines, paragraph 77).
const NATURAL = new Set(["(vii)", "(viii)", "(ix)", "(x)"]);
function criteriaText(ctx, criteria) {
  const n = criteria.length, natural = criteria.filter((c) => NATURAL.has(c)).length;
  const kind = natural === n ? "natural" : natural ? "mixed" : "cultural";
  return t("expedicion.criteria", { n, list: list(ctx, criteria), kind: t(`expedicion.criteria.${kind}`, { n }) });
}

/**
 * The card's words: {finding, spain, fine: [lines], source (what lensSourceLine reads: a lens, or {source}),
 * line (a novedad's line on the map), novedad (its id, for «Abrir en Novedades")}. Text only; index.js escapes it.
 * `floor` is the deck's floor ({residents, year}).
 */
export function cardText(ctx, { kind, card }, floor = null) {
  const out = { finding: "", spain: null, fine: [], source: null, line: null, novedad: null };
  if (kind === "lens") {
    const lens = ctx.lensById.get(card.lens);
    if (!lens) return out;
    const hex = card.level === "hex";
    const names = hex ? null : unitNames(ctx, card);
    out.finding = t(`expedicion.lens.${card.ext}.${card.level}`, {
      n: names?.length ?? 1, lens: lens.name, of: t(`expedicion.of.${card.scope}`),
      place: hex ? placeText(ctx, card) : list(ctx, names), value: cardValue(lens, card.value) });
    if (Number.isFinite(lens.national)) {
      const basis = basisKey(lens);
      out.spain = t("expedicion.national", { value: cardValue(lens, lens.national, false) }) + (basis ? ` (${t(basis)})` : "");
    }
    if (hex && card.cells?.length) out.fine.push(t("expedicion.hexValue"));
    if (card.floor && floor) out.fine.push(t("expedicion.floor", { n: int(floor.residents), year: floor.year }));
    out.source = lens;
  } else if (kind === "wonder") {
    const w = wonderOf(ctx, card.id);
    if (!w) return out;
    const m = w.metrics || {}, nat = ctx.wonders.national || {};
    const rule = ctx.wonders.rules?.find((r) => r.id === w.rule);
    const by = {
      world_heritage: () => t("expedicion.wonder.world_heritage", { name: w.name, id: m.unesco_id, criteria: criteriaText(ctx, m.criteria || []) }),
      national_park: () => t("expedicion.wonder.national_park", {
        name: w.name, visits: int(m.visits), year: m.year, total: int(nat.park_visits) }),
      great_university: () => t("expedicion.wonder.great_university", { name: w.name, students: int(m.students), year: m.students_year }),
      cathedral: () => t("expedicion.wonder.cathedral", { name: w.name, muni: muniOf(ctx, w.cell), prov: provOf(ctx, w.cell), n: nat.cathedrals }),
    };
    out.finding = by[w.rule]?.() ?? w.name;
    if (w.rule === "world_heritage" && m.components) out.fine.push(t("expedicion.wonder.wikidata", { n: m.components }));
    out.source = rule?.source ? { source: rule.source } : null;
  } else if (kind === "novedad") {
    const it = novedadOf(ctx, card.id);
    if (!it) return out;
    out.finding = t("expedicion.novedad", { title: it.title });
    if (card.line != null && it.lines?.[card.line]) out.line = t("expedicion.novedad.line", { line: it.lines[card.line].text });
    out.novedad = it.id;
    out.source = { source: it.source };
  }
  return out;
}
