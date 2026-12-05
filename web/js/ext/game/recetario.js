// The recetario of «Tres ciudades», without the DOM: which recipes a game's territory makes, when each one was
// first made, what a hex would add, the recipes one product short and where that product is nearest, the player's
// collection and every sentence the recetario shows. recetarioPanel.js draws it; tests/test_recetario_js.py runs it in node on Spain's data
// (DECISIONS A220-A223, E520-E523).
//
// recetario.json gives each land hex its products as one int (bit k: products[k]) and each recipe the products it
// needs; a recipe that is a protected name needs a hex of its area instead (`zone`, an index in the food lens). The
// territory only grows, so what a game has made follows from its cities and its log: nothing goes into the game code,
// and a game read back from its code makes the same recipes. Recipes score no points.
import { t } from "../../i18n.js";
import { TURNS } from "./partida.js";

export const STORE = "recetario"; // gameStore's entry: {qid: {d: puzzle day or 0, m: "d" | "l"}}
export const MISSES = 3; // near misses the section lists
export const NAMED = 4; // recipes a preview or a log line names; more say «y otras»
// The groups of the collection, in this order: a recipe's `kind` (spain_recetario.KIND_ORDER, "other",
// "registered").
export const KINDS = Object.freeze(["dish", "sweet", "cheese", "sausage", "bread", "drink", "other", "registered"]);
export const EMOJI = "🥘";

const bitCount = (x) => {
  let n = 0;
  for (; x; x &= x - 1) n++;
  return n;
};

/** The recetario's view of recetario.json for a game's data (partida.js's partidaData: its food lens gives the
 *  protected areas; its land hexes, the file's rows, A467). */
export function recetarioData(doc, data) {
  const bit = new Map(doc.products.map((p, k) => [p.id, k]));
  const at = new Map(data.cells.map((c, k) => [c, doc.masks[k]]));
  const need = (ids) => ids.reduce((m, id) => m | (1 << bit.get(id)), 0);
  const recipes = doc.recipes.map((r, index) => ({ ...r, index, need: need(r.products) }));
  return {
    doc, data, recipes, products: doc.products, bit,
    byQid: new Map(recipes.map((r) => [r.qid, r])),
    maskOf: (c) => at.get(c) || 0,
    zonesOf: (c) => data.lens("food")?.labels?.[c] || [],
    productsOf: (mask) => doc.products.filter((_, k) => mask & (1 << k)),
  };
}

/** What `cells` give: {mask, zones}. */
export function supply(rd, cells, into = { mask: 0, zones: new Set() }) {
  for (const c of cells) {
    into.mask |= rd.maskOf(c);
    for (const z of rd.zonesOf(c)) into.zones.add(z);
  }
  return into;
}

/** Whether a supply makes recipe `r`. */
export const makes = (r, s) => (r.zone != null ? s.zones.has(r.zone) : (r.need & ~s.mask) === 0);

// The territory's growth, in the order it happened: each turn its foundings (the cells a city was founded with),
// then the hexes taken at its end. [{turn, cells}]
function events(game) {
  const out = [];
  for (let turn = 0; turn < TURNS; turn++) {
    for (const c of game.cities) if (c.founded === turn) out.push({ turn, cells: c.cells.slice(0, c.start) });
    for (const e of game.log) if (e.turn === turn) out.push({ turn, cells: [e.cell] });
  }
  return out;
}

/** What the territory gives once turn `turn` is played (its foundings and the hexes taken at its end): {mask, zones}. */
export function available(rd, game, turn = TURNS) {
  const s = { mask: 0, zones: new Set() };
  for (const e of events(game)) if (e.turn <= turn) supply(rd, e.cells, s);
  return s;
}

/** The recipes a game has made, each with the turn it was first made: [{recipe, turn}] in that order. */
export function discoveries(rd, game) {
  const s = { mask: 0, zones: new Set() }, out = [], left = new Set(rd.recipes);
  for (const e of events(game)) {
    supply(rd, e.cells, s);
    for (const r of left) {
      if (!makes(r, s)) continue;
      out.push({ recipe: r, turn: e.turn });
      left.delete(r);
    }
  }
  return out;
}

/** The recipes one product short of the territory now, the biggest first, each with the hex nearest the territory
 *  that has the product (`nearest`): [{recipe, product, near}], `n` at most. */
export function nearMisses(rd, game, n = MISSES) {
  const s = available(rd, game);
  return rd.recipes
    .filter((r) => r.zone == null && bitCount(r.need & ~s.mask) === 1)
    .sort((a, b) => bitCount(b.need) - bitCount(a.need) || a.index - b.index)
    .slice(0, n)
    .map((recipe) => {
      const product = rd.productsOf(recipe.need & ~s.mask)[0];
      return { recipe, product, near: nearest(rd, game, product) };
    });
}

/** The land hex nearest the territory (fewest steps from it) whose products include `product`, or -1: where a near
 *  miss's product is. Ties go to the lower cell. */
export function nearest(rd, game, product) {
  const bit = 1 << rd.bit.get(product.id), { grid, isLand } = rd.data;
  const seen = new Set(territoryCells(game));
  let level = [...seen].sort((a, b) => a - b);
  while (level.length) {
    const hit = level.filter((c) => rd.maskOf(c) & bit);
    if (hit.length) return Math.min(...hit);
    const next = new Set();
    for (const c of level) {
      for (let d = 0; d < 6; d++) {
        const j = grid.neighbour(c, d);
        if (isLand(j) && !seen.has(j)) next.add(j);
      }
    }
    for (const j of next) seen.add(j);
    level = [...next].sort((a, b) => a - b);
  }
  return -1;
}

const territoryCells = (game) => events(game).flatMap((e) => e.cells);

/** What `cells` (a site's ring or a border hex) would add to the territory now: {products, recipes}, the recipes of
 *  the cells' provinces (gastronomia_es) and protected areas first. */
export function hexBrings(rd, game, cells) {
  const now = available(rd, game);
  const after = supply(rd, cells, { mask: now.mask, zones: new Set(now.zones) });
  const here = new Set(cells.map((c) => rd.data.provinceOf(c)?.fips));
  const away = (r) => (r.zone != null || r.provinces.some((f) => here.has(f)) ? 0 : 1);
  return {
    products: rd.productsOf(after.mask & ~now.mask),
    recipes: rd.recipes.filter((r) => !makes(r, now) && makes(r, after)).sort((a, b) => away(a) - away(b) || a.index - b.index),
  };
}

// --- the collection ---------------------------------------------------------------------------------------------------

/** The collection as saved, cleaned: known QIDs only, each {d: whole day ≥ 0, m: "d" | "l"}. Anything else (null, a
 *  string, a tampered entry) is dropped. */
export function normalize(saved, rd) {
  const out = {};
  if (!saved || typeof saved !== "object" || Array.isArray(saved)) return out;
  for (const [q, e] of Object.entries(saved)) {
    if (!rd.byQid.has(q) || !e || typeof e !== "object") continue;
    if (!Number.isInteger(e.d) || e.d < 0 || (e.m !== "d" && e.m !== "l")) continue;
    out[q] = { d: e.d, m: e.m };
  }
  return out;
}

/** The collection with a game's recipes added (a new object): a recipe already there keeps its first entry. */
export function addDiscoveries(saved, game, found) {
  const out = { ...saved };
  const entry = game.mode === "daily" ? { d: game.day, m: "d" } : { d: 0, m: "l" };
  for (const { recipe } of found) out[recipe.qid] ||= { ...entry };
  return out;
}

/** What the collection shows: {groups: [{kind, cards: [{recipe, got}], got, total}], got, total, outside}. */
export function collectionView(rd, saved) {
  const groups = KINDS.map((kind) => ({ kind, cards: [] }));
  const byKind = new Map(groups.map((g) => [g.kind, g]));
  for (const r of rd.recipes) (byKind.get(r.kind) || byKind.get("other")).cards.push({ recipe: r, got: saved[r.qid] || null });
  const shown = groups.filter((g) => g.cards.length).map((g) => ({ ...g, got: g.cards.filter((c) => c.got).length, total: g.cards.length }));
  return { groups: shown, got: shown.reduce((n, g) => n + g.got, 0), total: rd.recipes.length, outside: rd.doc.outside };
}

// --- what the recetario says ------------------------------------------------------------------------------------------

/** A product as a chip writes it. */
export const productText = (p) => `${p.emoji} ${p.name}`;

// NAMED recipes' names, and the key of the sentence with or without «y otras».
const named = (recipes, key) => t(recipes.length > NAMED ? `${key}More` : key, { list: recipes.slice(0, NAMED).map((r) => r.name).join(" · ") });

/** The log's lines of the recipes made: one for each turn that made any, naming NAMED of them: [{turn, text}]. The
 *  hexes taken keep their place in the log; the section lists every recipe. */
export function logLines(found) {
  const byTurn = new Map();
  for (const { recipe, turn } of found) byTurn.set(turn, [...(byTurn.get(turn) || []), recipe]);
  return [...byTurn].map(([turn, rs]) => ({ turn, text: rs.length === 1 ? t("game.rc.log", { name: rs[0].name }) : named(rs, "game.rc.logMany") }));
}

/** A near miss's line, naming the hex nearest the territory that has the product, when there is one. */
export function missLine(rd, m) {
  const args = { name: m.recipe.name, what: m.product.name };
  return m.near < 0 ? t("game.rc.miss", args) : t("game.rc.missNear", { ...args, place: rd.data.nameOf(m.near) });
}

/** A preview's lines: what the hex adds and the recipes it would make (none when it adds nothing). */
export function bringsLines(b) {
  const out = [];
  if (b.products.length) out.push(t("game.rc.brings", { list: b.products.map((p) => p.name).join(" · ") }));
  if (b.recipes.length) out.push(named(b.recipes, "game.rc.makes"));
  return out;
}

/** The rules paragraph, sentence by sentence: the conventions, from recetario.json's notes. */
export const rules = (rd) => ["rules", "coast", "pantry", "wikidata"]
  .flatMap((k) => rd.doc.notes[k].split(/(?<=\.)\s+(?=\p{Lu})/u));

/** Every sentence of running prose the recetario shows for a game (A132's copy rules): its log lines, its near
 *  misses and the rules. */
export function prose(rd, game) {
  return [...logLines(discoveries(rd, game)).map((l) => l.text), ...nearMisses(rd, game).map((m) => missLine(rd, m)), ...rules(rd)];
}

/** The share text's line: the recipes a game made, no place in it (E246); null when it made none. */
export function shareLine(rd, game) {
  const n = discoveries(rd, game).length;
  return n ? `${EMOJI} ${t(n === 1 ? "game.rc.share1" : "game.rc.share", { n })}` : null;
}
