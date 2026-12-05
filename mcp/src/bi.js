// The map as a data source: its lenses (lenses.json and data/lenses/<id>.json, the values the web paints) and the
// Padrón of each municipality, read at any level (hex, municipality, province, community, urban area, Spain), filtered,
// ranked, crossed with each other and compared with Spain, plus the series the data publish by year. Every answer
// carries each dataset's source, date, licence and the caveats the web shows (the lens's description and note), and
// says how a figure was put together when it is not the source's own.
import { formatLensValue } from "../../web/js/ui/lenses.js";
import { placeIndex, brief, fold, LEVELS } from "./places.js";
import * as S from "./stats.js";

// --- how a lens adds up ------------------------------------------------------------------------------------------
// Counts of things placed on a hex: a province's figure is the sum of its hexes.
const SUMS = new Set(["heritage", "museums", "castles", "bullrings", "beaches", "fiestas", "great_people", "wildfires", "renewables_mw"]);
// Lens values that measure the land, not the people: every hex counts the same (they all have the same area).
const AREA_BASES = new Set(["hexes", "hexes_land", "hexes_covered", "provinces_area"]);
// Lenses of the land whose basis is the source's own figure: an area's denominations or dishes, livestock per km², the
// irrigable share of farmland, the shares of land a plan classifies. Weighted by residents, Spain's livestock came out
// at 27.5 UGT/km² and urban land at 17.5 % against the published 32.9 and 2.3 %; by land, at 32.8 and 2.2 %.
const LAND_MEANS = new Set(["food", "dishes", "livestock", "irrigable", "suelo_urbano", "suelo_urbanizable"]);
// Figures that do not add up over places: a ratio of totals the map does not carry (reforested over burnt hectares:
// a mean of the provinces' ratios gave Spain 138 against the published 14) or an index of the whole vote (the
// effective number of parties of a province is not a mean of its hexes'). They are given at their own level only.
const OWN_LEVEL = new Set(["repoblacion", "fragmentacion"]);
// Residents now over residents in 1900: a place's figure is Σ residents ÷ Σ (residents ÷ ratio), the residents'
// harmonic mean, not the plain weighted mean (which leans to the hexes that grew most).
const RESIDENT_RATIOS = new Set(["poblacion_1900"]);
// Shares of dwellings (INE's empty and seldom-used homes): weighted by dwellings, which the map does not carry. A hex's
// dwellings are estimated as its residents over the share that is lived in, 1 − empty − seldom used: weighted by
// residents, Spain came out at 12.2 % and 11.3 % against the published 14.4 % and 13.0 %; this way, at 13.6 % and 12.0 %
// (what is left is the size of households, smaller where homes stand empty).
const DWELLING_SHARES = ["casas_vacias", "casas_semanas"];

export const METHODS = Object.freeze({
  value: "the value of the hex itself",
  main_hex: "the value of the 10 km hex that holds the municipality's main town (the map has no figure of its own for a municipality: the hex's figure covers every municipality in it)",
  sum: "the sum of the hexes' values (a count of things placed on the map: each counts in the hex it stands on)",
  land_density: "the place's residents over its land: each hex's land area is its residents over its density (a full hex where nobody lives), as Spain's published figure is worked out",
  hex_mean: "the plain mean of the hexes with a value: every hex has the same area, so it is the mean over the land",
  resident_mean: "the mean of the hexes' values weighted by their residents (INE Padrón 1 January 2025 shared among the hexes as the population lens shares it); hexes without residents do not count",
  dwelling_mean: "the mean of the hexes' values weighted by their dwellings, estimated as each hex's residents over the share of its dwellings that is lived in (1 − empty − seldom used, INE Census 2021)",
  resident_ratio: "the place's residents over its residents then: Σ residents ÷ Σ (residents ÷ the hex's ratio)",
  own_level: "a figure that does not add up over places (a ratio of totals the map does not carry, or an index of the whole): given at its own level only, as the most common figure of its hexes; above it the value is null and Spain's figure is the published one",
  distribution: "the share of residents and of hexes in each category; the value is the category with the most residents",
  municipal_sum: "the sum over the municipalities of the place (INE Padrón, each municipality whole)",
  municipal_change: "the change of the place's municipalities from the year before, over their residents then (INE Padrón)",
});

/** How lens `l` adds up over several hexes (a key of METHODS). */
export function lensMethod(l) {
  if (l.format === "category") return "distribution";
  if (SUMS.has(l.id)) return "sum";
  if (l.national_basis === "hexes_land") return "land_density";
  if (AREA_BASES.has(l.national_basis)) return "hex_mean";
  if (LAND_MEANS.has(l.id)) return "hex_mean";
  if (OWN_LEVEL.has(l.id)) return "own_level";
  if (RESIDENT_RATIOS.has(l.id)) return "resident_ratio";
  if (DWELLING_SHARES.includes(l.id)) return "dwelling_mean";
  return "resident_mean";
}

const levelOrder = { hex: 0, municipality: 1, city: 2, province: 3, community: 4, spain: 5 };

// --- the catalogue -------------------------------------------------------------------------------------------------
function sourceOf(sources, id) {
  const s = sources.get(id);
  return s ? { id, title: s.title, publisher: s.publisher, license: s.license, vintage: s.vintage, homepage: s.homepage }
    : { id };
}

/** The Padrón's own municipal datasets, beside the lenses. */
function padronDatasets(padron, hab, lang) {
  const es = lang === "es";
  return [
    { id: "residents", kind: "padron", name: es ? "Habitantes" : "Residents", group: "people",
      unit: es ? "habitantes" : "residents", format: "int", source: "ine_padron", native_level: "municipality",
      method: "municipal_sum", years: [padron.previous, padron.year],
      description: es ? `Residentes a 1 de enero de ${padron.year} de cada municipio, de la revisión del Padrón municipal (INE, tabla 29005). Una provincia, comunidad, área urbana o España es la suma de sus municipios; un hexágono, la de los municipios cuyo núcleo principal cae en él.`
        : `Residents on 1 January ${padron.year} of each municipality, from the revision of the municipal register (INE, table 29005). A province, community, urban area or Spain is the sum of its municipalities; a hex, that of the municipalities whose main town lies in it.` },
    { id: "residents_change", kind: "padron", name: es ? "Cambio de habitantes" : "Change in residents", group: "people",
      unit: es ? `cambio de ${padron.previous} a ${padron.year}` : `change from ${padron.previous} to ${padron.year}`, format: "signed_pct",
      source: "ine_padron", native_level: "municipality", method: "municipal_change", years: [padron.previous, padron.year],
      description: es ? `Cambio de residentes del Padrón de ${padron.previous} al de ${padron.year}, sobre los de ${padron.previous}.`
        : `Change in residents from the ${padron.previous} Padrón to the ${padron.year} one, over those of ${padron.previous}.` },
  ].map((d) => ({ ...d, note: hab.vintage }));
}

/** Every dataset of the site: the lenses of lenses.json and the Padrón's, by id. */
async function catalogue(site) {
  const [lenses, groups, sourcesDoc, padron, hab] = await Promise.all([site.lenses(), site.groups(), site.data("sources"),
    site.data("vuelta_padron"), site.data("habitantes")]);
  const sources = new Map(sourcesDoc.map((s) => [s.id, s]));
  const groupName = new Map(groups.map((g) => [g.id, g.name]));
  const out = new Map();
  for (const l of lenses.values()) {
    out.set(l.id, { id: l.id, kind: "lens", lens: l, name: l.heading || l.name, group: l.group, group_name: groupName.get(l.group),
      unit: l.unit, format: l.format, method: lensMethod(l), native_level: l.values_by === "state" ? "province" : null,
      source: sourceOf(sources, l.source), also_sources: (l.also_sources || []).map((id) => sourceOf(sources, id)),
      description: l.description, note: l.note ?? null, national: l.national ?? null, national_basis: l.national_basis ?? null,
      categories: l.categories?.map((c) => c.name) ?? null });
  }
  for (const d of padronDatasets(padron, hab, site.lang)) out.set(d.id, { ...d, group_name: groupName.get(d.group), source: sourceOf(sources, d.source) });
  return out;
}

/** A dataset's entry for an answer: what it is, where it comes from and what the web says to keep in mind. */
function card(ds, full = false) {
  const { lens, kind, values, weights, ...rest } = ds;
  const out = { ...rest, method_text: METHODS[ds.method] };
  if (!full) { delete out.description; delete out.also_sources; delete out.categories; }
  for (const k of Object.keys(out)) if (out[k] == null) delete out[k];
  return out;
}

// --- the engine ----------------------------------------------------------------------------------------------------
/**
 * The BI engine over one site (one language). Everything heavy (the place index, each lens's values, its native
 * level) is worked out once per site.
 */
export function createBI(site) {
  let idx, cat, loading = null;
  /** The place index and the catalogue, built once (a failure is forgotten, so the next call tries again). */
  const ready = () => (loading ||= Promise.all([placeIndex(site), catalogue(site)])
    .then(([i, c]) => { idx = i; cat = c; return { idx, cat }; })
    .catch((err) => { loading = null; throw err; }));
  const natives = new Map();
  let dwellingWeights = null;
  /** Each hex's dwellings, up to a constant: its residents over the share lived in (DWELLING_SHARES). */
  const dwellings = () => (dwellingWeights ||= site.lensValues(DWELLING_SHARES).then(([empty, seldom]) =>
    idx.people.map((w, i) => {
      const lived = 1 - (empty[i] ?? 0) - (seldom[i] ?? 0);
      return w > 0 && lived > 0.05 ? w / lived : 0;
    })).catch((err) => { dwellingWeights = null; throw err; }));

  async function get(id) {
    const { cat } = await ready();
    const ds = cat.get(id);
    if (!ds) {
      const like = [...cat.values()].filter((d) => d.id.includes(id) || String(d.name).toLowerCase().includes(String(id).toLowerCase())).slice(0, 8);
      throw new Error(`no dataset «${id}». ${like.length ? `Similar: ${like.map((d) => `${d.id} (${d.name})`).join(", ")}.` : "List them with list_datasets."}`);
    }
    if (ds.kind === "lens" && !ds.values) {
      [ds.values] = await site.lensValues([id]);
      ds.native_level = nativeLevel(ds);
      if (ds.method === "dwelling_mean") ds.weights = await dwellings();
    }
    return ds;
  }

  /** The coarsest level at which the lens's values are those of each place: "province" or "community" when the
   *  source gives one figure per province or community, else "hex" (often built from municipal figures; the
   *  description says how). */
  function nativeLevel(ds) {
    if (natives.has(ds.id)) return natives.get(ds.id);
    // One figure per place of a level: at least 80 % of the hexes carry their place's most common value (a hex on a
    // border may blend two provinces, «la media ponderada por población si toca dos»).
    const constant = (key) => {
      const counts = new Map();
      let n = 0;
      for (const i of idx.land) {
        const v = ds.values[i];
        if (v == null) continue;
        n++;
        const k = key(i);
        const m = counts.get(k) || counts.set(k, new Map()).get(k);
        m.set(v, (m.get(v) || 0) + 1);
      }
      let modal = 0;
      const modes = new Set();
      for (const m of counts.values()) {
        const top = Math.max(...m.values());
        modal += top;
        modes.add([...m].find(([, c]) => c === top)[0]);
      }
      // …and the places differ: a sparse count (beaches, the lynx) is 0 on most hexes of every province.
      return n > 0 && modal >= 0.8 * n && modes.size >= 0.5 * counts.size;
    };
    const owner = idx.world.owner;
    // A province lens (values_by "state") may still be one figure per community (the nursery-school rate).
    let level = ds.lens.values_by === "state" ? "province" : "hex";
    if (constant((i) => idx.states[owner[i]]?.community?.code)) level = "community";
    else if (level === "hex" && constant((i) => owner[i])) level = "province";
    natives.set(ds.id, level);
    return level;
  }

  /** {value, n, of, residents_share?, distribution?} of dataset `ds` at place `p`. */
  function measure(ds, p) {
    if (ds.kind === "padron") {
      const { now, change } = idx.padron;
      let a = 0, b = 0, n = 0;
      for (const m of p.munis) {
        if (now[m] == null) continue;
        n++;
        a += now[m];
        b += change[m] ?? 0;
      }
      if (!n) return { value: null, n: 0, of: p.munis.length };
      return { value: ds.method === "municipal_sum" ? a : (a - b > 0 ? b / (a - b) : null), n, of: p.munis.length };
    }
    const v = ds.values, people = idx.people;
    if (p.level === "hex") return { value: v[p.cells[0]] ?? null, n: v[p.cells[0]] == null ? 0 : 1, of: 1 };
    if (p.level === "municipality") return { value: v[p.main_cell] ?? null, n: v[p.main_cell] == null ? 0 : 1, of: 1 };
    const xs = [], ws = [], weight = ds.weights || people;
    let covered = 0, total = 0;
    for (const i of p.cells) {
      total += people[i] || 0;
      if (v[i] == null) continue;
      xs.push(v[i]); ws.push(weight[i] || 0); covered += people[i] || 0;
    }
    const base = { n: xs.length, of: p.cells.length, residents_share: total ? S.round(covered / total, 3) : null };
    if (!xs.length) return { value: null, ...base };
    if (ds.method === "sum") return { value: S.round(S.sum(xs), 6), ...base };
    if (ds.method === "hex_mean") return { value: S.mean(xs), ...base };
    if (ds.method === "land_density") {
      let area = 0;
      xs.forEach((x, k) => { area += ws[k] > 0 && x > 0 ? ws[k] / x : idx.hexKm2; });
      return { value: area ? S.sum(ws) / area : null, ...base };
    }
    if (ds.method === "resident_mean" || ds.method === "dwelling_mean") return { value: S.weightedMean(xs, ws), ...base };
    if (ds.method === "resident_ratio") {
      let now = 0, then = 0;
      xs.forEach((x, k) => { if (ws[k] > 0 && x > 0) { now += ws[k]; then += ws[k] / x; } });
      return { value: then ? now / then : null, ...base };
    }
    if (ds.method === "own_level") {
      if (levelOrder[p.level] > levelOrder[ds.native_level]) return { value: null, ...base, n: 0, not_additive: true };
      return { value: S.mode(xs), ...base };
    }
    // distribution
    const cats = ds.lens.categories;
    const res = new Array(cats.length).fill(0), hexes = new Array(cats.length).fill(0);
    xs.forEach((x, k) => { const c = Math.round(x); res[c] += ws[k]; hexes[c]++; });
    const tr = S.sum(res), th = S.sum(hexes);
    const distribution = cats.map((c, k) => ({ category: c.name, residents_share: tr ? S.round(res[k] / tr, 3) : null,
      hexes_share: S.round(hexes[k] / th, 3) })).filter((d) => d.hexes_share > 0).sort((a, b) => (b.residents_share ?? 0) - (a.residents_share ?? 0) || b.hexes_share - a.hexes_share);
    const top = tr ? res.indexOf(Math.max(...res)) : hexes.indexOf(Math.max(...hexes));
    return { value: top, distribution, ...base };
  }

  /** Refuses ranking or crossing `ds` at a level it does not have: finer than its source's, or (a figure that does
   *  not add up) coarser than its own. */
  function refuseLevel(ds, level) {
    if (ds.kind !== "lens") return;
    if (levelOrder[level] < levelOrder[ds.native_level])
      throw new Error(`${ds.id} is given by ${ds.native_level}: at level ${level} every ${level} would repeat its ${ds.native_level}'s figure. Use level ${ds.native_level} or coarser.`);
    if (ds.method === "own_level" && levelOrder[level] > levelOrder[ds.native_level] && level !== "municipality")
      throw new Error(`${ds.id} does not add up over places (${METHODS.own_level}). Use level ${ds.native_level}${ds.native_level === "hex" ? " or municipality" : ""}.`);
  }

  /** Refuses a `where` condition that cannot mean anything for its dataset, before any place is read. */
  function checkCondition(w, ds) {
    const cat = ds.format === "category";
    if (cat && w.op !== "in" && w.op !== "not_in") throw new Error(`${ds.id} is categorical: use op «in» or «not_in» with category names (${ds.lens.categories.slice(0, 6).map((c) => c.name).join(", ")}...)`);
    if (!cat && (w.op === "in" || w.op === "not_in")) throw new Error(`${ds.id} is numeric: «in» and «not_in» take category names; use «between» with [min, max]`);
    if (!cat && w.op === "between" && !(Array.isArray(w.value) && w.value.length === 2 && w.value.every((x) => typeof x === "number")))
      throw new Error(`«between» takes [min, max] as two numbers (${ds.id})`);
    if (!cat && w.op !== "between" && typeof w.value !== "number") throw new Error(`«${w.op}» takes a number (${ds.id}), in the dataset's own unit: ${ds.unit}`);
  }

  const methodAt = (ds, p) => (ds.kind === "padron" ? ds.method : p.level === "hex" ? "value" : p.level === "municipality" ? "main_hex" : ds.method);

  /** A value as the web writes it (the lens's own format), in the site's language. */
  function display(ds, value) {
    if (value == null) return null;
    if (ds.kind === "padron") return ds.method === "municipal_sum" ? Math.round(value).toLocaleString(site.lang === "es" ? "es-ES" : "en-IE")
      : `${value >= 0 ? "+" : "−"}${(Math.abs(value) * 100).toFixed(2)} %`;
    return formatLensValue(ds.lens, value);
  }

  /** Why a figure at `level` is not what it seems, when the dataset's own level is coarser or finer. */
  function levelWarning(ds, level) {
    const native = ds.native_level;
    if (ds.kind === "padron") return null;
    if (levelOrder[level] < levelOrder[native]) {
      return `${ds.id} is given by ${native}: every hex of a ${native} carries the ${native}'s figure, so at level ${level} you get the ${native}'s figure again, not one of the ${level}'s own.`;
    }
    if (level === "municipality") return `At level municipality, a figure is ${METHODS.main_hex}.`;
    return null;
  }

  /** The row of one place: its figures for `list` (datasets), formatted, with how each was made. */
  function row(list, p, speakNow, { method = true } = {}) {
    speakNow();
    const values = {};
    for (const ds of list) {
      const m = measure(ds, p);
      const v = m.value;
      const out = { value: ds.format === "category" ? (v == null ? null : ds.lens.categories[v]?.name) : S.round(v, 5), display: display(ds, v) };
      if (method) out.method = methodAt(ds, p);
      if (m.distribution) out.distribution = m.distribution.slice(0, 6);
      if (p.level !== "hex" && p.level !== "municipality") out.coverage = { hexes_with_value: m.n, hexes: m.of, residents_share: m.residents_share };
      if (ds.kind === "padron") out.coverage = { municipalities_with_value: m.n, municipalities: m.of };
      if (v == null) out.why_null = m.not_additive ? `${ds.id} does not add up over places: it is given at level ${ds.native_level} and finer` : ds.lens?.null_label ?? "no data for this place in the source";
      values[ds.id] = out;
    }
    return values;
  }

  const numeric = (ds, p) => {
    const v = measure(ds, p).value;
    return ds.format === "category" ? null : v;
  };

  /** The place a tool names: {place} or an Error with the alternatives. */
  async function place(query, level) {
    const { idx } = await ready();
    const r = idx.resolve(query, level);
    if (r.error) throw new Error(r.error);
    return r;
  }

  async function datasetsFor(ids) {
    const list = [];
    for (const id of ids) list.push(await get(id));
    return list;
  }

  // --- tools -----------------------------------------------------------------------------------------------------
  return {
    ready, get, place,

    /** The catalogue: every dataset with its unit, source, licence, date and how it adds up. */
    async listDatasets({ group = null, search = null } = {}) {
      const { cat } = await ready();
      // Every word of the search starts a word of the dataset's id, name, unit, description or source («edad» finds
      // «edad media», not «propiedad»).
      const words = search ? fold(search).split(" ").filter(Boolean) : [];
      const matches = (d) => {
        const text = ` ${fold([d.id.replace(/_/g, " "), d.name, d.unit, d.description, d.source?.title].filter(Boolean).join(" "))}`;
        return words.every((w) => text.includes(` ${w}`));
      };
      // One line per dataset and each source once, by title and date: the licence, the link and the dataset's notes
      // come with describe_dataset and with every figure.
      const sources = {};
      const rows = [...cat.values()].filter((d) => (!group || d.group === group) && matches(d))
        .map((d) => {
          const { method_text, note, group_name, format, also_sources, national_basis, source, ...c } = card(d);
          sources[source.id] = { title: source.title, publisher: source.publisher, vintage: source.vintage };
          return { ...c, source: source.id };
        });
      return { count: rows.length, groups: (await site.groups()).map((g) => ({ id: g.id, name: g.name })), methods: METHODS, datasets: rows, sources,
        series: SERIES.map((s) => ({ id: s.id, name: s.name[site.lang], levels: s.levels })) };
    },

    /** One dataset in full: description, note, categories, Spain's figure, native level and the spread of its values. */
    async describeDataset(id) {
      const ds = await get(id);
      const out = card(ds, true);
      if (ds.kind === "lens") {
        const xs = idx.land.map((i) => ds.values[i]).filter((v) => v != null);
        out.hex_values = ds.format === "category" ? { n: xs.length } : roundAll(S.summary(xs));
        out.land_hexes = idx.land.length;
        if (ds.national != null) { (await site.speak())(); out.spain_published = { value: ds.national, display: display(ds, ds.national), basis: ds.national_basis }; }
      }
      return out;
    },

    /** The places a text names. */
    async findPlace(query, level = null) {
      const r = await place(query, level);
      return { place: brief(r.place), alternatives: r.alternatives };
    },

    /** The figures of `datasets` for each of `places`, with Spain's and where each place stands among its peers. */
    async getValues({ places, datasets, level = null }) {
      const list = await datasetsFor(datasets);
      const speakNow = await site.speak();
      const spain = idx.spain();
      const spainRow = row(list, spain, speakNow);
      const peersCache = new Map();
      const out = [], notes = new Set();
      for (const q of places) {
        const { place: p, alternatives } = await place(q, level);
        const values = row(list, p, speakNow);
        for (const ds of list) {
          const v = values[ds.id];
          const w = levelWarning(ds, p.level);
          if (w) notes.add(w);
          if (ds.format !== "category" && p.level !== "spain" && v.value != null) {
            const key = `${ds.id}|${p.level}`;
            if (!peersCache.has(key)) peersCache.set(key, idx.all(p.level).map((x) => numeric(ds, x)).filter((x) => x != null));
            const peers = peersCache.get(key);
            const sv = spainRow[ds.id].value;
            v.percentile_among_peers = S.round(S.percentileOf(peers, measure(ds, p).value), 3);
            v.peers = `${peers.length} ${p.level === "city" ? "urban areas" : p.level === "hex" ? "hexes" : p.level === "municipality" ? "municipalities" : p.level === "province" ? "provinces" : "communities"} with a value`;
            if (sv != null && sv !== 0 && ds.method !== "sum" && ds.method !== "municipal_sum") v.ratio_to_spain = S.round(measure(ds, p).value / sv, 3);
          }
        }
        out.push({ place: brief(p), alternatives: alternatives.length ? alternatives : undefined, values });
      }
      return { spain: { values: spainRow, published: Object.fromEntries(list.filter((d) => d.national != null).map((d) => [d.id, { value: d.national, display: display(d, d.national), basis: d.national_basis }])) },
        places: out, notes: notes.size ? [...notes] : undefined, datasets: Object.fromEntries(list.map((d) => [d.id, card(d)])) };
    },

    /**
     * The places of `level` (inside `within`) with the figures of `datasets`, kept by `where` and sorted by
     * `order_by`: filter, rank and aggregate in one.
     */
    async queryPlaces({ level, datasets, where = [], order_by = null, order = "desc", within = null, limit = 20 }) {
      if (!LEVELS.includes(level)) throw new Error(`level must be one of ${LEVELS.join(", ")}`);
      const ids = [...new Set([...datasets, ...where.map((w) => w.dataset), ...(order_by ? [order_by] : [])])];
      const list = await datasetsFor(ids);
      for (const ds of list) refuseLevel(ds, level);
      const byId = new Map(list.map((d) => [d.id, d]));
      for (const w of where) checkCondition(w, byId.get(w.dataset));
      if (order_by && byId.get(order_by).format === "category") throw new Error(`${order_by} is categorical: it has no order. Rank by a numeric dataset, or keep its categories with where {op: "in"}.`);
      const inside = within ? (await place(within)).place : null;
      const speakNow = await site.speak();
      const test = (w, v) => {
        if (v == null) return false;
        const ds = byId.get(w.dataset);
        if (ds.format === "category") {
          const name = ds.lens.categories[v]?.name;
          const want = [].concat(w.value).map((x) => String(x).toLowerCase());
          return w.op === "not_in" ? !want.includes(String(name).toLowerCase()) : want.includes(String(name).toLowerCase());
        }
        const x = Number(w.value);
        switch (w.op) {
          case ">": return v > x;
          case ">=": return v >= x;
          case "<": return v < x;
          case "<=": return v <= x;
          case "=": return v === x;
          case "between": return v >= w.value[0] && v <= w.value[1];
          default: throw new Error(`unknown op ${w.op}`);
        }
      };
      const places = idx.all(level, inside);
      const kept = [];
      for (const p of places) {
        const raw = Object.fromEntries(list.map((d) => [d.id, measure(d, p).value]));
        if (where.every((w) => test(w, raw[w.dataset]))) kept.push({ p, raw });
      }
      if (order_by) {
        const sign = order === "asc" ? 1 : -1;
        kept.sort((a, b) => (a.raw[order_by] == null) - (b.raw[order_by] == null) || sign * (a.raw[order_by] - b.raw[order_by]));
      }
      const rows = kept.slice(0, Math.min(limit, 200)).map(({ p }, k) => ({ rank: order_by ? k + 1 : undefined, place: brief(p), values: row(list, p, speakNow, { method: false }) }));
      const notes = list.map((d) => levelWarning(d, level)).filter(Boolean);
      if (level === "municipality") notes.push(`At level municipality, ${idx.muniAt.size} hexes hold the main towns of ${idx.world.counties.length} municipalities: municipalities sharing a hex share its figure, so ties are common. The Padrón datasets (residents, residents_change) are the only ones given by municipality.`);
      const sample = places[0];
      return { level, within: inside ? brief(inside) : null, matched: kept.length, of: places.length,
        method: sample ? Object.fromEntries(list.map((d) => [d.id, methodAt(d, sample)])) : {}, rows,
        notes: [...new Set(notes)], datasets: Object.fromEntries(list.map((d) => [d.id, card(d)])) };
    },

    /**
     * Two or more datasets joined at one level: their spread, how they move together (Pearson and Spearman), a line
     * and its outliers for the first pair, how the places fall in the quadrants around the medians, and the places
     * that are most extreme in the directions asked («high» or «low» for each).
     */
    async crossDatasets({ datasets, level = "province", within = null, directions = null, limit = 10 }) {
      if (datasets.length < 2) throw new Error("give two datasets or more");
      if (!LEVELS.includes(level) || level === "spain") throw new Error("level must be hex, municipality, city, province or community");
      const list = await datasetsFor(datasets);
      for (const ds of list) {
        if (ds.format === "category") throw new Error(`${ds.id} is categorical: filter by its categories with query_places instead`);
        refuseLevel(ds, level);
      }
      const inside = within ? (await place(within)).place : null;
      const places = idx.all(level, inside);
      const rows = [];
      for (const p of places) {
        const xs = list.map((d) => measure(d, p).value);
        if (xs.every((x) => x != null && Number.isFinite(x))) rows.push({ p, xs });
      }
      if (rows.length < 5) throw new Error(`only ${rows.length} places have every dataset at level ${level}: too few to cross`);
      const col = (k) => rows.map((r) => r.xs[k]);
      const matrix = {};
      for (let a = 0; a < list.length; a++) for (let b = a + 1; b < list.length; b++) {
        matrix[`${list[a].id} × ${list[b].id}`] = { pearson: S.round(S.pearson(col(a), col(b)), 3), spearman: S.round(S.spearman(col(a), col(b)), 3) };
      }
      // The first pair: a line, its biggest misses, and the quadrants around the medians.
      const x = col(0), y = col(1);
      const fit = S.linearFit(x, y);
      const mx = S.quantile([...x].sort((a, b) => a - b), 0.5), my = S.quantile([...y].sort((a, b) => a - b), 0.5);
      const quadrants = { high_high: 0, high_low: 0, low_high: 0, low_low: 0 };
      rows.forEach((r) => { quadrants[`${r.xs[0] >= mx ? "high" : "low"}_${r.xs[1] >= my ? "high" : "low"}`]++; });
      const sd = (() => {
        if (!fit) return null;
        const res = rows.map((r) => r.xs[1] - (fit.intercept + fit.slope * r.xs[0]));
        return Math.sqrt(S.mean(res.map((e) => e * e)));
      })();
      const outliers = fit && sd ? rows.map((r) => ({ r, z: (r.xs[1] - (fit.intercept + fit.slope * r.xs[0])) / sd }))
        .sort((a, b) => Math.abs(b.z) - Math.abs(a.z)).slice(0, limit)
        .map(({ r, z }) => ({ place: brief(r.p), [list[0].id]: S.round(r.xs[0]), [list[1].id]: S.round(r.xs[1]), residual_sd: S.round(z, 3),
          reads: z > 0 ? `more ${list[1].id} than the line predicts from its ${list[0].id}` : `less ${list[1].id} than the line predicts from its ${list[0].id}` })) : [];
      // The extremes in the directions asked: the mean of each place's percentiles (1 - percentile for «low»).
      const dirs = directions || list.map(() => "high");
      if (dirs.length !== list.length || dirs.some((d) => d !== "high" && d !== "low")) throw new Error("directions: one «high» or «low» per dataset");
      const pct = list.map((_, k) => { const r = S.ranks(col(k)); return r.map((v) => (v - 0.5) / rows.length); });
      const extremes = rows.map((r, k) => ({ r, s: S.mean(dirs.map((d, j) => (d === "high" ? pct[j][k] : 1 - pct[j][k]))) }))
        .sort((a, b) => b.s - a.s).slice(0, limit)
        .map(({ r, s }) => ({ place: brief(r.p), score: S.round(s, 3), values: Object.fromEntries(list.map((d, j) => [d.id, S.round(r.xs[j])])),
          percentiles: Object.fromEntries(list.map((d, j) => [d.id, S.round(pct[j][rows.indexOf(r)], 3)])) }));
      return {
        level, within: inside ? brief(inside) : null, places_joined: rows.length, places_dropped: places.length - rows.length,
        weight: "every place counts once, whatever its size, in the summaries and the correlations",
        summaries: Object.fromEntries(list.map((d, k) => [d.id, roundAll(S.summary(col(k)))])),
        correlation: matrix,
        first_pair: { x: list[0].id, y: list[1].id, line: fit && roundAll(fit), median_x: S.round(mx), median_y: S.round(my), quadrants, outliers },
        extremes: { directions: Object.fromEntries(list.map((d, k) => [d.id, dirs[k]])), how: "places ordered by the mean of their percentiles (for «low», 1 − percentile) among the joined places", places: extremes },
        caveats: [
          "A correlation between places is not a relation between people (ecological fallacy), and neither is proof of cause.",
          level === "hex" ? "Neighbouring hexes share sources (a municipality's figure is spread over its hexes; a province's over all of them), so hex values are not independent and the correlations overstate the evidence." : null,
          level === "municipality" ? `Municipalities sharing a hex repeat its figure (${idx.muniAt.size} hexes hold the main towns of ${idx.world.counties.length} municipalities), so the joined places are fewer than they look and the correlations overstate the evidence; the Padrón datasets are the only ones of each municipality's own.` : null,
          ...list.map((d) => levelWarning(d, level)).filter(Boolean),
        ].filter(Boolean),
        datasets: Object.fromEntries(list.map((d) => [d.id, card(d)])),
      };
    },

    /** A series by year at a place. */
    async timeseries({ series, place: q, level = null }) {
      const s = SERIES.find((x) => x.id === series);
      if (!s) throw new Error(`no series «${series}»: ${SERIES.map((x) => x.id).join(", ")}`);
      const { place: p } = await place(q, level);
      if (!s.levels.includes(p.level)) throw new Error(`${series} is published for ${s.levels.join(", ")}; ${p.name} is a ${p.level}. ${s.why[site.lang]}`);
      const { idx } = await ready();
      const got = await s.read(site, idx, p);
      const sourcesDoc = await site.data("sources");
      return { series: s.id, name: s.name[site.lang], place: brief(p), ...got,
        sources: s.sources.map((id) => sourceOf(new Map(sourcesDoc.map((x) => [x.id, x])), id)) };
    },
  };
}

const roundAll = (o) => Object.fromEntries(Object.entries(o || {}).map(([k, v]) => [k, typeof v === "number" ? S.round(v) : v]));

// --- series by year --------------------------------------------------------------------------------------------------
const AREA = ["province", "community", "spain"];
const provincesOf = (idx, p) => (p.level === "spain" ? idx.world.states.map((_, k) => k) : p.level === "community"
  ? idx.world.states.flatMap((s, k) => (idx.states[k]?.community?.code === p.id ? [k] : [])) : [p.index]);

export const SERIES = [
  {
    id: "residents", levels: ["hex", "city", "province", "community", "spain"],
    name: { es: "Habitantes por año (Padrón)", en: "Residents by year (Padrón)" },
    why: { es: "Por municipio solo hay dos años (el dataset residents_change); la serie va por hexágonos.", en: "By municipality there are only two years (dataset residents_change); the series goes by hexes." },
    sources: ["ine_padron"],
    async read(site, idx, p) {
      const [part, hab] = await Promise.all([site.data("partida"), site.data("habitantes")]);
      const pos = new Map(idx.land.map((c, k) => [c, k])); // partida.json's rows: the land hexes (A467)
      const years = [...part.years];
      const values = years.map((y) => {
        if (String(y) === "2025" || !part.pop[y]) return p.cells.reduce((s, i) => s + (hab.people[i] || 0), 0);
        return p.cells.reduce((s, i) => s + (pos.has(i) ? part.pop[y][pos.get(i)] : 0), 0);
      });
      const out = { years, values, unit: "residents on 1 January",
        how: "Each year's Padrón shared among the hexes as the population lens shares it (merged and split municipalities filled), summed over the place's hexes.",
        vintage: part.vintage.padron };
      if (p.level !== "hex") {
        // The same year by municipalities, to say how far the hexes' sum is from the place's own figure.
        const own = p.munis.reduce((s, m) => s + (idx.padron.now[m] || 0), 0);
        const last = values.at(-1);
        out.municipal_padron = { year: idx.padron.year, value: own, hex_sum_differs_by: own ? S.round((last - own) / own, 3) : null,
          why: "A hex belongs to the province holding most of its land, so hexes on a border carry residents of the neighbouring province's municipalities (and miss some of its own). The change from year to year is the reliable part." };
      }
      return out;
    },
  },
  {
    id: "gdp_per_capita", levels: AREA,
    name: { es: "PIB por habitante (€)", en: "GDP per resident (€)" },
    why: { es: "El INE publica el PIB por provincia, no por debajo.", en: "INE publishes GDP by province, not below." },
    sources: ["ine_pib", "ine_padron"],
    async read(site, idx, p) {
      const part = await site.data("partida");
      const ks = provincesOf(idx, p);
      const pos = new Map(idx.land.map((c, k) => [c, k])); // partida.json's rows: the land hexes (A467)
      const hab = await site.data("habitantes");
      const years = Object.keys(part.gdp_pc[idx.world.states[ks[0]].fips] || {}).sort();
      const pop = (k, y) => idx.land.filter((i) => idx.world.owner[i] === k)
        .reduce((s, i) => s + (y === "2025" ? hab.people[i] || 0 : part.pop[y]?.[pos.get(i)] || 0), 0);
      const values = years.map((y) => {
        let gdp = 0, people = 0;
        for (const k of ks) {
          const pc = part.gdp_pc[idx.world.states[k].fips]?.[y];
          if (pc == null) return null;
          const n = pop(k, y);
          gdp += pc * n; people += n;
        }
        return people ? Math.round(gdp / people) : null;
      });
      return { years: years.map(Number), values, unit: "€ per resident, current prices",
        how: ks.length === 1 ? "INE's provincial GDP over the Padrón residents of the same year (partida.json gdp_pc)."
          : "Each province's GDP (its GDP per resident × its residents of the year) summed, over the residents: the provinces' own figures put together, not INE's community table.",
        stage: part.gdp_stage ?? null, vintage: part.vintage.gdp };
    },
  },
  {
    id: "strike_days", levels: AREA,
    name: { es: "Días de huelga por 1.000 asalariados", en: "Strike days per 1,000 employees" },
    why: { es: "El Ministerio de Trabajo publica las huelgas por provincia.", en: "The Ministry of Labour publishes strikes by province." },
    sources: ["mites_huelgas", "ss_afiliados_regimenes"],
    async read(site, idx, p) {
      const h = await site.data("huelgas");
      const rows = p.level === "spain" ? [h.spain] : provincesOf(idx, p).map((k) => h.provinces[idx.world.states[k].fips]).filter(Boolean);
      const values = h.years.map((_, j) => {
        const d = S.sum(rows.map((r) => r.days[j])), e = S.sum(rows.map((r) => r.employees[j]));
        return rows.length === 1 ? rows[0].rate[j] : e ? S.round((1000 * d) / e, 4) : null;
      });
      return { years: h.years, values, days: h.years.map((_, j) => S.sum(rows.map((r) => r.days[j]))), unit: "days not worked per 1,000 employees",
        how: rows.length === 1 ? "The file's own rate." : "Σ days ÷ Σ mean employees × 1000 over the community's provinces (employees are rounded in the file).",
        partial: h.partial, provisional: h.provisional, notes: h.notes, vintage: h.vintage };
    },
  },
  {
    id: "population_projection", levels: AREA,
    name: { es: "Proyección de población (INE)", en: "Population projection (INE)" },
    why: { es: "El INE no proyecta por debajo de la provincia.", en: "INE projects nothing below the province." },
    sources: ["ine_proyecciones"],
    async read(site, idx, p) {
      const pr = await site.data("proyecciones");
      const rows = p.level === "spain" ? [pr.nation] : provincesOf(idx, p).map((k) => pr.provinces[k]);
      const total = pr.years.map((_, j) => S.sum(rows.map((r) => r.total[j])));
      const old65 = pr.years.map((_, j) => S.round(S.sum(rows.map((r) => r.old65[j] * r.total[j])) / total[j], 4));
      return { years: pr.years, values: total, old65_share: old65, unit: "residents on 1 January (projected)",
        how: "INE's projection if current demographic trends hold; a scenario, not a forecast. A community is the sum of its provinces.",
        base_note: pr.base_note, vintage: pr.vintage };
    },
  },
];
