// The advisors' data model: three "levels" (states, metros, counties) of rows with typed fields, plus the links
// between rows and the hex map (row → highlight, cell → row). Built once from app.data (counties.json optional).
//
//   level = {id, label, noun, rows: [row], fields: [field], field(key), value(row, key),
//            highlight(rows, opts) → app.state.highlight, rowAtCell(cell) → row | null, focus(row), byKey: Map}
//   row   = {key, name, sub, level, ref, v: {fieldKey: value}}
//   field = {key, label, format, unit, higher_is, source, description, lens?, group, derived?}
import { fin, ratio } from "./util.js";
import { frameBox } from "./frame.js";
import { country } from "../../../app/country.js";
import { isMoney } from "../../../format.js";
import { t } from "../../../i18n.js";

const COUNTY_LENS = {
  density: "density", income: "income", home_value: "home", poverty: "poverty", median_age: "age", foreign_born: "foreign_born",
  bachelors: "bachelors", broadband: "broadband", commute: "commute", homeownership: "homeownership", uninsured: "uninsured",
  forest: "forest", developed: "developed",
  // county lenses: Religion Census, CDC PLACES wellbeing (id amenities), FEMA disasters, ACS veterans
  faith: "faith", faith_tradition: "faith_tradition", amenities: "amenities", disasters: "disasters", veterans_pct: "veterans",
};
// County measures we can roll up to states and metros as population-weighted means.
const ROLLUP = ["density", "poverty", "median_age", "foreign_born", "bachelors", "broadband", "commute", "homeownership", "uninsured", "faith", "amenities"];
// Rolled-up means that only approximate the area's true value (a median, a mean of rates or of an index).
const APPROX = new Set(["median_age", "commute", "faith", "amenities"]);
// County counts summed to states and metros, with their share recomputed from the implied denominators
// (count ÷ share = the county's base population), so the area's share is exact, not a mean of county shares.
const SUMS = [["veterans", "veterans_pct"], ["armed_forces", "armed_forces_pct"]];
const LAND_KEYS = ["forest", "crop", "pasture", "grass", "shrub", "wetland", "developed"];
// Read when used (i18n: the language is known once the data has loaded).
export const LAND_LABEL = Object.defineProperties({}, Object.fromEntries(LAND_KEYS.map((k) => [k, { get: () => t(`adv.land.${k}`), enumerable: true }])));
export const LAND_COLOR = {
  forest: "#3f7a3a", crop: "#d2c457", pasture: "#93b852", grass: "#b9b06a", shrub: "#c9a874", wetland: "#4f9a86", developed: "#9a8f9e",
};
export { LAND_KEYS };

export function buildData(app) {
  const { cities = [], states = [], nation = {}, counties, resources, sources = [] } = app.data;
  const w = app.w;
  const grid = w.grid;
  const owner = w.raw.owner;
  const countyOf = w.raw.county || [];
  const n = grid.size;

  // --- cell indexes ---------------------------------------------------------------------------------------------
  const stateCells = new Map();
  const countyCells = new Map();
  for (let i = 0; i < n; i++) {
    const o = owner[i];
    if (!(o >= 0)) continue;
    if (!stateCells.has(o)) stateCells.set(o, []);
    stateCells.get(o).push(i);
    const c = countyOf[i];
    if (c >= 0) {
      if (!countyCells.has(c)) countyCells.set(c, []);
      countyCells.get(c).push(i);
    }
  }
  // cell → metro: footprints, smaller metros first so a bigger metro's majority wins; then every city's own cell.
  const cellMetro = new Map();
  for (let k = cities.length - 1; k >= 0; k--) for (const cell of cities[k].footprint || []) cellMetro.set(cell, cities[k]);
  for (const c of cities) if (c.cell != null) cellMetro.set(c.cell, c);

  const srcTitle = new Map(sources.map((s) => [s.id, s]));
  const nat = nation.nation || {};
  const vintage = nation.vintage || "ACS 1-year";
  const countyVintage = counties?.vintage || "ACS 5-year";
  // A field from another source than the nation's vintage (nation.json field_vintages, see docs/DATA_CONTRACTS.md).
  const vintageOf = (key) => nation.field_vintages?.[key] || vintage;
  // The source id of a field or advisor lens, where the country names one (nation.json field_sources); else the US id.
  const sourceOf = (key, usId) => nation.field_sources?.[key] || usId;

  // --- fields ---------------------------------------------------------------------------------------------------
  const F = (key, label, format, o = {}) => ({ key, label, format, unit: o.unit || null, higher_is: o.higher_is || "neutral", source: o.source || "", description: o.description || "", lens: o.lens || null, group: o.group || t("adv.group.economy"), derived: !!o.derived });
  const econFields = (src) => withSources([
    F("population", t("adv.f.population"), "int", { unit: t("adv.f.population.unit"), source: src, group: t("adv.group.people"), description: t("adv.f.population.desc", { vintage }), lens: "density" }),
    F("growth", t("adv.f.growth"), "signed", { unit: t("adv.f.growth.unit"), higher_is: "neutral", source: "pep_population", group: t("adv.group.people"), description: t("adv.f.growth.desc", { years: (nat.growth_years || []).join("–") }) }),
    F("gdp", t("adv.f.gdp"), "money", { unit: t("adv.f.gdp.unit"), source: "bea_gdp", description: t("adv.f.gdp.desc", { vintage: nation.gdp_vintage || "BEA" }) }),
    F("gdp_pc", t("adv.f.gdpPc"), "usd", { unit: t("adv.f.gdpPc.unit"), higher_is: "good", source: "bea_gdp", description: t("adv.f.gdpPc.desc") }),
    F("median_income", t("adv.f.income"), "usd", { unit: t("adv.f.income.unit"), higher_is: "good", source: src, group: t("adv.group.prosperity"), description: t("adv.f.income.desc", { vintage: vintageOf("median_income") }), lens: "income" }),
    F("median_rent", t("adv.f.rent"), "usd", { unit: t("adv.f.rent.unit"), source: src, group: t("adv.group.prosperity"), description: t("adv.f.rent.desc", { vintage: vintageOf("median_rent") }) }),
    F("home_value", t("adv.f.homeValue"), "usd", { unit: t("adv.f.homeValue.unit"), source: src, group: t("adv.group.prosperity"), description: t("adv.f.homeValue.desc", { vintage: vintageOf("home_value") }), lens: "home" }),
    F("affordability", t("adv.f.afford"), "ratio", { unit: t("adv.f.afford.unit"), higher_is: "bad", group: t("adv.group.prosperity"), description: t("adv.f.afford.desc"), derived: true }),
    F("rent_burden", t("adv.f.rentBurden"), "pct", { unit: t("adv.f.rentBurden.unit"), higher_is: "bad", source: src, group: t("adv.group.prosperity"), description: t("adv.f.rentBurden.desc") }),
    F("unemployment", t("adv.f.unemployment"), "pct", { unit: t("adv.f.unemployment.unit"), higher_is: "bad", source: src, group: t("adv.group.prosperity"), description: t("adv.f.unemployment.desc", { vintage: vintageOf("unemployment") }) }),
    F("employed", t("adv.f.employed"), "int", { unit: t("adv.f.employed.unit"), source: src, description: t("adv.f.employed.desc", { vintage: vintageOf("employed") }) }),
    ...(nation.yields || []).filter((y) => !isMoney(y.unit)).map((y) => F(`y_${y.key}`, t("adv.f.yieldWorkers", { label: y.label }), "int", { unit: t("adv.f.workers"), source: src, group: t("adv.group.yields"), description: y.description })),
  ]);
  const withSources = (fields) => fields.map((f) => ({ ...f, source: sourceOf(f.key, f.source) }));
  const rollupFields = () => counties ? [...ROLLUP.map((k) => {
    const f = counties.fields.find((x) => x.key === k);
    if (!f) return null;
    const approx = APPROX.has(k);
    return F(k, f.label + (approx ? " ≈" : ""), f.format, {
      unit: f.unit, higher_is: f.higher_is, source: f.source || "acs_5yr", group: groupOf(k), lens: COUNTY_LENS[k],
      description: k === "density" ? `Residents ÷ land area, summed over member counties (${countyVintage}).`
        : `${f.description} Rolled up from counties as a population-weighted mean${approx ? " (an approximation: not the area's own figure)" : ""}${f.source === "acs_5yr" || !f.source ? ` (${countyVintage})` : ""}.`,
      derived: true,
    });
  }), ...SUMS.flatMap(([n, p]) => {
    const fn = counties.fields.find((x) => x.key === n), fp = counties.fields.find((x) => x.key === p);
    if (!fn || !fp) return [];
    return [
      F(n, fn.label, fn.format, { unit: fn.unit, source: fn.source, group: groupOf(n), description: `${fn.description} Summed over member counties (${countyVintage}).`, derived: true }),
      F(p, fp.label, fp.format, { unit: fp.unit, source: fp.source, group: groupOf(p), lens: COUNTY_LENS[p], description: `${fp.description} Summed counts over member counties ÷ their summed base populations (${countyVintage}).`, derived: true }),
    ];
  })].filter(Boolean) : [];

  // --- roll-ups from counties -------------------------------------------------------------------------------------
  const roll = { states: new Map(), metros: new Map() };
  const cRows = [];
  if (counties) {
    const col = Object.fromEntries(counties.columns.map((k, j) => [k, j]));
    counties.rows.forEach((r, i) => cRows.push({ r, i }));
    const add = (map, key, r) => {
      if (key == null) return;
      let a = map.get(key);
      if (!a) map.set(key, (a = { pop: 0, land: 0, s: {}, wt: {}, n: {}, d: {}, dn: {}, dp: {}, zp: {} }));
      const pop = r[col.population];
      if (fin(pop)) a.pop += pop;
      if (fin(r[col.land_km2])) a.land += r[col.land_km2];
      for (const k of ROLLUP) {
        if (k === "density") continue;
        const v = r[col[k]];
        if (fin(v) && fin(pop) && pop > 0) {
          a.s[k] = (a.s[k] || 0) + v * pop;
          a.wt[k] = (a.wt[k] || 0) + pop;
        }
      }
      for (const [n, p] of SUMS) {
        if (col[n] == null) continue;
        const c = r[col[n]], s = col[p] != null ? r[col[p]] : null;
        if (!fin(c)) continue;
        a.n[n] = (a.n[n] || 0) + c;
        // A county with a zero count (share 0) has no implied base: it is estimated from its population at the
        // base-to-population ratio of the other counties (if every county is zero the share stays null, not 0).
        if (fin(s) && s > 0) {
          a.d[n] = (a.d[n] || 0) + c / s;
          a.dn[n] = (a.dn[n] || 0) + c;
          if (fin(pop)) a.dp[n] = (a.dp[n] || 0) + pop;
        } else if (c === 0 && fin(pop)) a.zp[n] = (a.zp[n] || 0) + pop;
      }
    };
    for (const { r } of cRows) {
      add(roll.states, r[col.state], r);
      add(roll.metros, r[col.cbsa], r);
    }
  }
  const rolled = (map, key) => {
    const a = map.get(key);
    const out = {};
    if (!a) return out;
    out.density = a.land > 0 ? a.pop / a.land : null;
    out.land_km2 = a.land || null;
    for (const k of ROLLUP) if (k !== "density") out[k] = a.wt[k] ? a.s[k] / a.wt[k] : null;
    for (const [n, p] of SUMS) {
      out[n] = a.n[n] ?? null;
      const zeroBase = a.zp[n] && a.dp[n] ? (a.zp[n] * a.d[n]) / a.dp[n] : 0;
      out[p] = a.d[n] > 0 ? a.dn[n] / (a.d[n] + zeroBase) : null;
    }
    return out;
  };

  const econValues = (o) => ({
    population: o.population ?? null,
    growth: o.growth ?? null,
    gdp: o.gdp ?? o.yields?.gold ?? null,
    gdp_pc: ratio(o.gdp ?? o.yields?.gold, o.population),
    median_income: o.median_income ?? null,
    median_rent: o.median_rent ?? null,
    home_value: o.home_value ?? null,
    affordability: ratio(o.home_value, o.median_income),
    rent_burden: o.rent_burden ?? null,
    unemployment: o.unemployment ?? null,
    employed: o.employed ?? null,
    ...Object.fromEntries((nation.yields || []).filter((y) => !isMoney(y.unit)).map((y) => [`y_${y.key}`, o.yields?.[y.key] ?? null])),
  });

  // --- resources by place ---------------------------------------------------------------------------------------
  const items = resources?.items || [];
  const typeById = new Map((resources?.types || []).map((t) => [t.id, t]));
  const mwByMetro = new Map();
  items.forEach((it) => {
    if (typeById.get(it.type)?.unit !== "MW" || !fin(it.value) || !it.cbsa) return;
    mwByMetro.set(it.cbsa, (mwByMetro.get(it.cbsa) || 0) + it.value);
  });

  // --- states ---------------------------------------------------------------------------------------------------
  const stateRows = (Array.isArray(states) ? states : []).map((s, idx) => ({
    key: s.abbr, name: s.name, sub: s.abbr, level: "states", ref: idx,
    v: {
      name: s.name, abbr: s.abbr, ...econValues(s), ...rolled(roll.states, s.abbr),
      ...Object.fromEntries(LAND_KEYS.map((k) => [`land_${k}`, s.land?.[k] ?? null])),
      energy_mw: s.energy ? s.energy.total : null,
    },
  }));
  const landFields = LAND_KEYS.map((k) => F(`land_${k}`, LAND_LABEL[k], "pct", { unit: t("adv.f.landShare"), source: "nlcd", group: t("adv.group.land"), description: t("adv.f.landShare.desc", { cover: LAND_LABEL[k].toLowerCase() }), lens: k === "forest" ? "forest" : k === "developed" ? "developed" : null }));
  const energyField = F("energy_mw", t("adv.f.energy"), "mw", { unit: t("adv.f.energy.unit"), source: "eia_860m", group: t("adv.group.energy"), description: t("adv.f.energy.desc") });
  const LV = country().levels;
  const states_ = makeLevel({
    id: "states", label: LV.region.many, noun: LV.region.one.toLowerCase(),
    rows: stateRows,
    fields: [F("name", LV.region.one, "text", { group: t("adv.group.name") }), ...econFields("acs_1yr"), ...rollupFields(), F("land_km2", t("adv.f.landArea"), "km2", { unit: "km²", source: "census_gazetteer", group: t("adv.group.land"), derived: true }), ...landFields, energyField],
    highlight: (rows) => ({ states: new Set(rows.map((r) => r.ref)) }),
    rowAtCell: (cell, byKey) => (owner[cell] >= 0 ? stateRows[owner[cell]] || null : null),
    focus: (row) => app.selectState(row.ref, { fly: true }),
    cellsOf: (row) => stateCells.get(row.ref) || [],
  });

  // --- metros ---------------------------------------------------------------------------------------------------
  const metroRows = cities.map((c) => ({
    key: c.id, name: c.name, sub: (c.states || []).join("–"), level: "metros", ref: c,
    v: {
      name: c.name, states: (c.states || []).join("–"), kind: c.metro === false ? t("adv.kind.micro") : t("adv.kind.metro"),
      ...econValues(c), ...rolled(roll.metros, c.id), energy_mw: mwByMetro.get(c.id) ?? 0,
    },
  }));
  const metroByCity = new Map(metroRows.map((r) => [r.ref, r]));
  const metros = makeLevel({
    id: "metros", label: LV.metro.many, noun: LV.metro.one.toLowerCase(),
    rows: metroRows,
    fields: [F("name", LV.metro.one, "text", { group: t("adv.group.name") }), F("states", LV.region.many, "text", { group: t("adv.group.name") }), F("kind", t("adv.f.type"), "text", { group: t("adv.group.name"), description: t("adv.f.type.desc") }), ...econFields("acs_1yr"), ...rollupFields(), F("land_km2", t("adv.f.landArea"), "km2", { unit: "km²", source: "census_gazetteer", group: t("adv.group.land"), derived: true }), energyField],
    highlight: (rows, o = {}) => {
      const cells = new Set();
      for (const r of rows) for (const c of r.ref.footprint || [r.ref.cell]) cells.add(c);
      return { cells, cities: rows.length <= (o.ringMax ?? 30) ? new Set(rows.map((r) => r.key)) : undefined };
    },
    rowAtCell: (cell) => { const c = cellMetro.get(cell); return c ? metroByCity.get(c) : null; },
    focus: (row) => app.selectCity(row.ref, { fly: true }),
    cellsOf: (row) => row.ref.footprint || [row.ref.cell],
  });

  // --- counties ---------------------------------------------------------------------------------------------------
  let counties_ = null;
  if (counties) {
    const cols = counties.columns;
    const cityName = new Map(cities.map((c) => [c.id, c.name]));
    // counties.json carries the faith_tradition category id; tables and filters read better with its name.
    const tradName = new Map((app.lensById?.get("faith_tradition")?.categories || []).map((c) => [c.id, c.name]));
    const countyRows = cRows.map(({ r, i }) => {
      const v = {};
      cols.forEach((k, j) => (v[k] = r[j]));
      v.metro = v.cbsa ? cityName.get(v.cbsa) || null : null;
      if (v.faith_tradition != null) v.faith_tradition = tradName.get(v.faith_tradition) || v.faith_tradition;
      return { key: v.geoid, name: shortCounty(v.name), full: v.name, sub: v.state, level: "counties", ref: i, v };
    });
    // counties.json rows follow world.json counties; map by geoid anyway in case they ever diverge.
    const worldIdx = new Map((w.raw.counties || []).map((c, k) => [c.geoid, k]));
    for (const row of countyRows) row.ref = worldIdx.get(row.key) ?? row.ref;
    const rowByWorld = new Map(countyRows.map((r) => [r.ref, r]));
    // Counties smaller than a hex own no cell: counties.json `cell` (the hex nearest the county's centre) stands in.
    const cellsOfRow = (r) => countyCells.get(r.ref) || (Number.isInteger(r.v.cell) ? [r.v.cell] : []);
    const fields = counties.fields.filter((f) => f.key !== "cbsa" && f.key !== "geoid" && f.key !== "cell").map((f) => ({
      ...F(f.key, f.key === "name" ? LV.unit.one : f.label, f.format, { unit: f.unit, higher_is: f.higher_is, source: f.source, description: f.description, lens: COUNTY_LENS[f.key], group: groupOf(f.key) }),
    }));
    fields.splice(2, 0, F("metro", LV.metro.one, "text", { group: t("adv.group.name"), description: t("adv.f.metro.desc") }));
    counties_ = makeLevel({
      id: "counties", label: LV.unit.many, noun: LV.unit.one.toLowerCase(),
      rows: countyRows, fields,
      highlight: (rows) => {
        const cells = new Set();
        for (const r of rows) for (const c of cellsOfRow(r)) cells.add(c);
        return { cells };
      },
      rowAtCell: (cell) => (countyOf[cell] >= 0 ? rowByWorld.get(countyOf[cell]) || null : null),
      focus: (row) => {
        let cells = cellsOfRow(row);
        // A county smaller than a hex owns no cell: frame its metro instead, or open its state.
        if (!cells.length && row.v.cbsa) cells = cities.find((c) => c.id === row.v.cbsa)?.footprint || [];
        if (!cells.length) return app.selectState(row.v.state, { fly: true });
        let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
        for (const c of cells) {
          const x = grid.cx(c), y = grid.cy(c);
          x0 = Math.min(x0, x); x1 = Math.max(x1, x); y0 = Math.min(y0, y); y1 = Math.max(y1, y);
        }
        const R = grid.R * 6;
        frameBox(app, { x0: x0 - R, y0: y0 - R, x1: x1 + R, y1: y1 + R }, { pad: 24, maxScale: 2.4 });
      },
      cellsOf: (row) => cellsOfRow(row),
    });
  }

  const countiesOffMap = counties_ ? counties_.rows.filter((r) => !counties_.cellsOf(r).length).length : 0; // no hex, not even a stand-in
  return {
    app, nation, nat, vintage, vintageOf, sourceOf, countyVintage, countiesOffMap,
    levels: { states: states_, metros, counties: counties_ },
    stateCells, countyCells, cellMetro, metroByCity,
    items, typeById,
    source: (id) => srcTitle.get(id) || null,
  };
}

/** "Los Angeles County" → "Los Angeles Co.", "Orleans Parish" → "Orleans Par." (tables and chart labels). */
export function shortCounty(name) {
  return String(name || "").replace(/ County$/, " Co.").replace(/ Parish$/, " Par.");
}

function groupOf(k) {
  if (["population", "density", "median_age", "foreign_born", "growth"].includes(k)) return t("adv.group.people");
  if (["income", "home_value", "poverty", "homeownership", "uninsured"].includes(k)) return t("adv.group.prosperity");
  if (["bachelors", "broadband"].includes(k)) return t("adv.group.knowledge");
  if (["commute"].includes(k)) return t("adv.group.dailyLife");
  if (["forest", "crop", "pasture", "developed", "land_km2"].includes(k)) return t("adv.group.land");
  if (["name", "state", "metro"].includes(k)) return t("adv.group.name");
  if (["faith", "faith_tradition"].includes(k)) return t("adv.group.faith");
  if (["amenities", "mhlth", "loneliness"].includes(k)) return t("adv.group.wellbeing");
  if (["disasters"].includes(k)) return t("adv.group.hazards");
  if (["veterans", "veterans_pct", "armed_forces", "armed_forces_pct"].includes(k)) return t("adv.group.military");
  return t("adv.group.other");
}

function makeLevel(def) {
  const fieldByKey = new Map(def.fields.map((f) => [f.key, f]));
  const byKey = new Map(def.rows.map((r) => [r.key, r]));
  return {
    ...def,
    byKey,
    field: (k) => fieldByKey.get(k) || null,
    value: (row, k) => row.v[k] ?? null,
    numericFields: () => def.fields.filter((f) => f.format !== "text"),
    /** Add fields after the fact (optional files that load on demand); a key already present is skipped. */
    addFields(list) {
      for (const f of list) {
        if (fieldByKey.has(f.key)) continue;
        def.fields.push(f);
        fieldByKey.set(f.key, f);
      }
    },
  };
}

// --- fields from files that load on demand ------------------------------------------------------------------------
// extendData(data, names) loads the named files (military, districts, citizens) through app.loadData and adds their
// columns to the levels once per data model. Missing files (null) add nothing. Returns the loaded files by name.
const F4 = (key, label, format, o = {}) => ({ key, label, format, unit: o.unit || null, higher_is: o.higher_is || "neutral", source: o.source || "", description: o.description || "", lens: o.lens || null, group: o.group || "Other", derived: !!o.derived });

export async function extendData(data, names) {
  const app = data.app;
  const files = Object.fromEntries(await Promise.all(names.map(async (n) => [n, await app.loadData(n).catch(() => null)])));
  data.extended ??= new Set();
  for (const n of names) {
    if (data.extended.has(n) || !files[n]) continue;
    data.extended.add(n);
    try {
      if (n === "military") extendMilitary(data, files[n]);
      if (n === "districts") extendDistricts(data, files[n]);
      if (n === "citizens") extendCitizens(data, files[n]);
    } catch (err) {
      console.error(`advisors: could not add the ${n} columns`, err);
    }
  }
  return files;
}

function extendMilitary(data, mil) {
  if (country().id !== "us") return extendMilitaryRegions(data, mil);
  const { states, metros } = data.levels;
  const v = mil.vintage || {};
  const instBy = (k) => {
    const m = new Map();
    for (const it of mil.installations || []) if (it[k]) m.set(it[k], (m.get(it[k]) || 0) + 1);
    return m;
  };
  const byState = instBy("state"), byMetro = instBy("cbsa");
  const src = { personnel: "dmdc_personnel", spending: "oldcc_spending" };
  states.addFields([
    F4("mil_active", "Active-duty troops", "int", { unit: "people, by duty state", source: src.personnel, group: "Military", description: `Active-duty personnel of all services incl. Coast Guard, by duty state (${v.personnel || "DMDC"}). Excludes most deployed and temporary-duty personnel.` }),
    F4("mil_guard_reserve", "Guard & Reserve", "int", { unit: "people", source: src.personnel, group: "Military", description: `National Guard and Reserve members by state (${v.personnel || "DMDC"}).` }),
    F4("mil_civilian", "DoD civilians", "int", { unit: "people", source: src.personnel, group: "Military", description: `Civilian Defense Department employees by duty state (${v.personnel || "DMDC"}).` }),
    F4("def_spending", "Defense spending", "money", { unit: "$ per year", source: src.spending, group: "Military", description: `Defense contracts, grants and payroll in the state (${v.spending || "OLDCC"}). Contracts follow the place of performance, not where bases are.` }),
    F4("def_per_resident", "Defense $ per resident", "usd", { unit: "$ per resident", source: src.spending, group: "Military", description: `Defense spending ÷ residents, as published by OLDCC (${v.spending || "OLDCC"}).` }),
    F4("def_pct_gdp", "Defense share of GDP", "pct", { unit: "of state GDP", source: src.spending, group: "Military", description: `Defense spending ÷ state GDP, as published by OLDCC (${v.spending || "OLDCC"}).` }),
    F4("installations", "Installations", "int", { unit: "MIRTA sites", source: "mirta", group: "Military", description: `Active, semi-active and caretaker DoD installations in the state (${v.installations || "MIRTA"}), by the state MIRTA files them under. Sizes are not comparable: a site can be an office or a training range.` }),
  ]);
  for (const r of states.rows) {
    const s = mil.states?.[r.key];
    const p = s?.personnel, sp = s?.spending;
    Object.assign(r.v, {
      mil_active: p?.active?.total ?? null, mil_guard_reserve: p?.guard_reserve?.total ?? null, mil_civilian: p?.civilian?.total ?? null,
      def_spending: sp?.total ?? null, def_per_resident: sp?.per_resident ?? null, def_pct_gdp: sp?.pct_gdp ?? null,
      installations: s ? byState.get(r.key) || 0 : null,
    });
  }
  metros.addFields([
    F4("encampment", "Garrison", "text", { source: "mirta", group: "Military", description: `Fortress or garrison when the metro passes the Encampment rule; blank otherwise. ${mil.rules?.encampment || mil.rule || ""}` }),
    F4("installations", "Installations", "int", { unit: "MIRTA sites", source: "mirta", group: "Military", description: `DoD installations (MIRTA) whose point lies in the metro's member counties (${v.installations || "MIRTA"}). Sizes are not comparable.` }),
  ]);
  for (const r of metros.rows) {
    const c = mil.cities?.[r.key];
    r.v.encampment = c ? (c.tier === "fortress" ? "Fortress" : "Garrison") + (c.naval ? " (naval)" : "") : null;
    r.v.installations = byMetro.get(r.key) || 0;
  }
}

// A military.json without the US blocks (Spain): installations and military land by region, installations by metro.
function extendMilitaryRegions(data, mil) {
  const { states, metros } = data.levels;
  const G = t("adv.group.military"), src = (mil.sources || [])[0] || "";
  const vintage = mil.vintage?.installations || "";
  const region = country().levels.region.one.toLowerCase();
  states.addFields([
    F4("installations", t("adv.mil.installations"), "int", { source: src, group: G, description: t("adv.f.milInst.desc", { region, vintage }) }),
    F4("mil_land", t("adv.mil.m.land"), "float", { unit: "km²", source: src, group: G, description: t("adv.f.milLand.desc", { region, vintage }) }),
  ]);
  for (const r of states.rows) {
    const s = mil.states?.[r.key];
    r.v.installations = s ? s.installations : null;
    r.v.mil_land = s ? s.area_km2 : null;
  }
  const byMetro = new Map();
  for (const it of mil.installations || []) if (it.cbsa) byMetro.set(it.cbsa, (byMetro.get(it.cbsa) || 0) + 1);
  metros.addFields([
    F4("installations", t("adv.mil.installations"), "int", { source: src, group: G, description: t("adv.f.milInstMetro.desc", { vintage }) }),
  ]);
  for (const r of metros.rows) r.v.installations = byMetro.get(r.key) || 0;
}

function extendDistricts(data, d) {
  const { metros, counties } = data.levels;
  const cat = new Map((d.catalog || []).map((c) => [c.id, c]));
  const vint = d.vintage || "BLS QCEW";
  const lb = (x) => (x?.lower_bound ? t("adv.atLeast") : "");
  const G = t("adv.group.districts");
  metros.addFields([
    F4("city_type", t("adv.f.cityType"), "text", { source: "bls_qcew", group: G, description: t("adv.f.cityType.desc", { vintage: vint }) }),
    F4("districts", t("adv.f.districts"), "text", { source: "bls_qcew", group: G, description: t("adv.f.districts.desc", { rule: d.rule?.text || "" }) }),
    F4("n_districts", t("adv.f.nDistricts"), "int", { source: "bls_qcew", group: G, description: t("adv.f.nDistricts.desc") }),
    F4("qcew_jobs", t("adv.f.jobs"), "int", { unit: t("adv.f.jobs.unit"), source: "bls_qcew", group: G, description: t("adv.f.jobs.desc", { vintage: vint }) }),
    F4("qcew_pay", t("adv.f.pay"), "usd", { unit: t("adv.f.pay.unit"), source: "bls_qcew", group: G, description: t("adv.f.pay.desc", { vintage: vint }) }),
    F4("top_industry", t("adv.f.topIndustry"), "text", { source: "bls_qcew", group: G, description: t("adv.f.topIndustry.desc") }),
    F4("top_lq", t("adv.f.topLq"), "lq", { unit: t("adv.f.topLq.unit"), source: "bls_qcew", group: G, description: t("adv.f.topLq.desc") }),
  ]);
  for (const r of metros.rows) {
    const c = d.cities?.[r.key];
    const top = c?.top?.[0];
    Object.assign(r.v, {
      city_type: c?.badge?.label ?? null,
      districts: c ? (c.districts || []).map((x) => cat.get(x.id)?.name || x.id).join(", ") || null : null,
      n_districts: c ? (c.districts || []).length : null,
      qcew_jobs: c?.emp ?? null, qcew_pay: c?.avg_pay ?? null,
      top_industry: top ? `${d.industries?.[top.naics]?.title || top.naics}${lb(top)}` : null,
      top_lq: top?.lq ?? null,
    });
  }
  if (counties && d.counties) {
    counties.addFields([
      F4("districts", t("adv.f.districts"), "text", { source: "bls_qcew", group: G, description: t("adv.f.countyDistricts.desc", { vintage: vint, note: d.rule?.county_note || "" }) }),
      F4("qcew_jobs", t("adv.f.jobs"), "int", { unit: t("adv.f.jobs.unit"), source: "bls_qcew", group: G, description: t("adv.f.countyJobs.desc", { vintage: vint }) }),
    ]);
    for (const r of counties.rows) {
      const c = d.counties[r.key];
      r.v.districts = c ? (c.districts || []).map((x) => cat.get(x[0])?.name || x[0]).join(", ") || null : null;
      r.v.qcew_jobs = c?.emp ?? null;
    }
  }
}

// Citizens: a few telling shares of each ACS row (the City View draws the whole mix as person icons).
const CZ = [
  ["workforce", "executive", "Executives & managers"], ["workforce", "engineer", "Engineers & scientists"], ["workforce", "healer", "Health workers"],
  ["workforce", "service", "Service workers"], ["workforce", "farmer", "Farmers & foresters"], ["workforce", "builder", "Builders & repairers"],
  ["workforce", "maker", "Factory & transport workers"],
  ["age", "child", "Children"], ["age", "young", "Young adults"], ["age", "elder", "Elders 65+"],
  ["commute", "drove_alone", "Drive alone"], ["commute", "transit", "Public transit"], ["commute", "walk", "Walk to work"], ["commute", "home", "Work from home"],
  ["education", "graduate", "Graduate degrees"],
  ["nativity", "born_in_state", "Born in the state"], ["nativity", "foreign_born", "Born abroad (1-yr)"],
];
function extendCitizens(data, cz) {
  const { metros } = data.levels;
  const vint = cz.vintage || "ACS 1-year";
  const label = new Map(Object.entries(cz.groups || {}).flatMap(([row, list]) => list.map((g) => [`${row}.${g.key}`, g.label])));
  const rowDesc = cz.rows || {};
  const grp = { workforce: "Citizens: work", age: "Citizens: age", commute: "Citizens: commute", education: "Citizens: education", nativity: "Citizens: origin" };
  metros.addFields([
    ...CZ.map(([row, key, lbl]) => F4(`cz_${key}`, lbl, "pct", {
      unit: `share of ${(rowDesc[row] || row).toLowerCase()}`, source: "acs_1yr", group: grp[row],
      description: `${label.get(`${row}.${key}`) || lbl}: share of ${(rowDesc[row] || row).toLowerCase()} (${vint}). Blank where Census left the area out of that table.${row === "commute" ? " Shares of workers, not of all residents." : ""}`,
    })),
    F4("cz_median_age", "Median age (1-yr)", "years", { unit: "years", source: "acs_1yr", group: grp.age, description: `Median age of residents, ACS B01002 (${vint}): the area's own median, unlike the county roll-up.` }),
    F4("cz_degree", "Bachelor's or more (1-yr)", "pct", { unit: "of adults 25+", source: "acs_1yr", group: grp.education, description: `Adults 25+ with a bachelor's degree or higher (${vint}, C15003).` }),
    F4("cz_specialist", "Most over-represented citizen", "text", { source: "acs_1yr", group: "Citizens", description: `The category most over-represented against the national share (at least 1.5×). ${cz.rule?.text || ""}` }),
  ]);
  for (const r of metros.rows) {
    const c = cz.cities?.[r.key];
    for (const [row, key] of CZ) r.v[`cz_${key}`] = c?.[row]?.shares?.[key] ?? null;
    r.v.cz_median_age = c?.age?.median ?? null;
    r.v.cz_degree = c?.education?.bachelors_plus ?? null;
    const sp = (c?.specialists || []).find((s) => s.ratio >= 1);
    r.v.cz_specialist = sp ? `${label.get(`${sp.row}.${sp.key}`) || sp.key} ×${sp.ratio.toFixed(1)}${c.reliable === false ? " (micro: rough)" : ""}` : null;
  }
}

/** The highlight for a set of rows of one level, with defaults (gold outline, other land dimmed when asked). */
export function rowsHighlight(level, rows, opts = {}) {
  if (!level || !rows || !rows.length) return null;
  const one = rows.length === 1 ? rows[0] : null;
  const label = opts.label ?? (one ? (one.level === "states" ? one.name : `${one.full || one.name}${one.sub ? `, ${one.sub}` : ""}`) : "");
  return { ...level.highlight(rows, opts), dimOthers: !!opts.dim, color: opts.color, label };
}
