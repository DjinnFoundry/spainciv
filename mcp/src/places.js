// Places on the map and the hexes each one covers, from the files the web app loads: world.json (the grid, each
// hex's province and municipality), states.json (each province's autonomous community), cities.json (the urban
// areas and their hexes), vuelta_padron.json (each municipality's main-town hex and its Padrón residents) and
// habitantes.json (the residents of each hex). A place is {level, id, name, cells}; the BI tools (bi.js) read the
// values of its cells.
import { makeGrid } from "../../web/js/hex.js";
import { mapProjection } from "../../web/js/geo.js";
import { haversineKm } from "../../web/js/ext/game/puzzle.js";

export const LEVELS = Object.freeze(["hex", "municipality", "province", "community", "city", "spain"]);

const PREFIX = {
  hex: "hex", hexagono: "hex", "hexágono": "hex", cell: "hex",
  municipio: "municipality", municipality: "municipality", mun: "municipality",
  provincia: "province", province: "province", prov: "province",
  comunidad: "community", community: "community", ccaa: "community",
  ciudad: "city", city: "city", area: "city", "área": "city",
  "españa": "spain", espana: "spain", spain: "spain",
};

/** Lower case without accents, apostrophes or punctuation, words split by one space. */
export const fold = (s) => String(s).normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase()
  .replace(/[’'`´]/g, "").replace(/[^a-z0-9ñç]+/g, " ").trim();

/** Every spelling a name answers to: the whole name and each part of a bilingual one («Alicante/Alacant»), with an
 *  article moved back to the front («Coruña, A» → «A Coruña»). */
function spellings(name) {
  const parts = String(name).split("/").map((s) => s.trim()).filter(Boolean);
  const out = new Set([name, ...parts]);
  for (const p of parts) {
    const m = /^(.*),\s*(\S+)$/.exec(p);
    if (m) out.add(`${m[2]} ${m[1]}`);
  }
  // …and without its article, as people often say it («Coruña», «Rioja», «Palmas»).
  for (const p of [...out]) {
    const m = /^(?:a|o|as|os|el|la|los|las|les|els|es|sa|ses)\s+(.+)$/i.exec(p.trim());
    if (m) out.add(m[1]);
  }
  return [...out].map(fold);
}

const built = new WeakMap(); // site → Promise of its index

/** The index of places, built once per site from its files (a failure is forgotten, so the next call tries again). */
export function placeIndex(site) {
  if (!built.has(site)) built.set(site, buildIndex(site).catch((err) => { built.delete(site); throw err; }));
  return built.get(site);
}

async function buildIndex(site) {
  const [world, states, cities, padron, hab] = await Promise.all(
    ["world", "states", "cities", "vuelta_padron", "habitantes"].map((n) => site.data(n)));
  const grid = makeGrid(world.grid);
  const proj = mapProjection(world.country.projection);
  const { owner, county } = world;
  const land = [];
  for (let i = 0; i < grid.size; i++) if (owner[i] >= 0) land.push(i);
  const people = hab.people;

  const communities = new Map(); // code → {code, name, provinces: [state index]}
  states.forEach((s, k) => {
    const c = s.community;
    if (!c) return;
    if (!communities.has(c.code)) communities.set(c.code, { code: c.code, name: c.name, provinces: [] });
    communities.get(c.code).provinces.push(k);
  });
  const communityOf = (k) => states[k]?.community || null;

  const cellsBy = (key) => {
    const m = new Map();
    for (const i of land) { const k = key(i); if (k >= 0) (m.get(k) || m.set(k, []).get(k)).push(i); }
    return m;
  };
  const provinceCells = cellsBy((i) => owner[i]);
  const ownedBy = cellsBy((i) => county[i]); // the hexes a municipality owns (it holds most of their land)
  const muniAt = new Map(); // hex → the municipalities whose main town it holds
  padron.cell.forEach((c, m) => (muniAt.get(c) || muniAt.set(c, []).get(c)).push(m));

  const munisOfProvince = new Map(); // province index → its municipalities (by the INE code's first two digits)
  const stateByFips = new Map(world.states.map((s, k) => [s.fips, k]));
  const muniByGeoid = new Map();
  world.counties.forEach((c, m) => {
    muniByGeoid.set(c.geoid, m);
    const k = stateByFips.get(c.geoid.slice(0, 2));
    if (k != null) (munisOfProvince.get(k) || munisOfProvince.set(k, []).get(k)).push(m);
  });
  const at = (i) => proj.inverse(grid.cx(i), grid.cy(i));
  const residents = (cells) => cells.reduce((s, i) => s + (people[i] || 0), 0);

  // --- places ----------------------------------------------------------------------------------------------------
  const province = (k) => ({ level: "province", id: world.states[k].fips, name: world.states[k].name, index: k,
    cells: provinceCells.get(k) || [], munis: munisOfProvince.get(k) || [], community: communityOf(k)?.name ?? null });
  const community = (code) => {
    const c = communities.get(code);
    return c && { level: "community", id: c.code, name: c.name, cells: c.provinces.flatMap((k) => provinceCells.get(k) || []),
      munis: c.provinces.flatMap((k) => munisOfProvince.get(k) || []),
      provinces: c.provinces.map((k) => world.states[k].name) };
  };
  const provinceOfMuni = (m) => stateByFips.get(world.counties[m].geoid.slice(0, 2)) ?? -1;
  /** A municipality: its main-town hex first (the one its values are read from), then the other hexes it owns. */
  const municipality = (m) => {
    const c = world.counties[m], main = padron.cell[m];
    const k = provinceOfMuni(m);
    return { level: "municipality", id: c.geoid, name: c.name, index: m, main_cell: main,
      cells: [main, ...(ownedBy.get(m) || []).filter((i) => i !== main)], munis: [m],
      province: world.states[k]?.name ?? null, community: communityOf(k)?.name ?? null,
      residents: padron.now[m], residents_year: padron.year };
  };
  const city = (x) => ({ level: "city", id: x.id, name: x.name, cells: (x.footprint || [x.cell]).filter((i) => owner[i] >= 0),
    munis: (x.counties || []).map((g) => muniByGeoid.get(g)).filter((m) => m != null),
    population: x.population });
  const allMunis = world.counties.map((_, m) => m);
  const spain = () => ({ level: "spain", id: "ES", name: world.country.name, cells: land, munis: allMunis });
  /** A hex: its province and community, the municipality owning most of its land, and those whose main town it holds. */
  const hex = (i) => {
    if (!(i >= 0 && i < grid.size) || owner[i] < 0) return null;
    const [lon, lat] = at(i);
    const k = owner[i];
    return { level: "hex", id: String(i), name: `hex ${i}`, cells: [i], munis: muniAt.get(i) || [], lon: +lon.toFixed(4), lat: +lat.toFixed(4),
      province: world.states[k].name, community: communityOf(k)?.name ?? null,
      municipality: county[i] >= 0 ? world.counties[county[i]].name : null,
      main_towns: (muniAt.get(i) || []).map((m) => world.counties[m].name), residents: people[i] };
  };
  /** The land hex nearest to a point on the ground (the Canary Islands too: distances are on the ground, not on the
   *  inset). null more than 15 km off land. */
  const nearestHex = (lon, lat) => {
    let best = -1, km = Infinity;
    for (const i of land) { const d = haversineKm(at(i), [lon, lat]); if (d < km) { km = d; best = i; } }
    return km <= 15 ? best : null;
  };

  // --- names -----------------------------------------------------------------------------------------------------
  const named = []; // [{key: folded spelling, level, ref}]
  const add = (name, level, ref) => spellings(name).forEach((key) => named.push({ key, level, ref }));
  world.states.forEach((s, k) => add(s.name, "province", k));
  communities.forEach((c) => add(c.name, "community", c.code));
  cities.forEach((x) => add(x.name, "city", x.id));
  world.counties.forEach((c, m) => add(c.name, "municipality", m));
  const cityById = new Map(cities.map((x) => [x.id, x]));
  const make = (level, ref) => level === "province" ? province(ref) : level === "community" ? community(ref)
    : level === "city" ? city(cityById.get(ref)) : level === "municipality" ? municipality(ref) : null;
  // A bare name that is several places: the bigger level first (Cuenca the province before Cuenca the town).
  const RANK = { community: 0, province: 1, city: 2, municipality: 3 };

  /**
   * The places `query` names: {place, alternatives} or {error}. query: a name («Cuenca», «A Coruña»), a name with a
   * level before a colon («municipio:Cuenca», «province:Cuenca»), an INE code (5 digits a municipality, 2 a province;
   * «comunidad:07»), «hex:12345», «lat,lon» or «España». `level` forces one.
   */
  function resolve(query, level = null) {
    let q = String(query ?? "").trim();
    const m = /^([^:]+):\s*(.*)$/.exec(q);
    if (m && PREFIX[fold(m[1])]) { level = PREFIX[fold(m[1])]; q = m[2]; }
    if (level && !LEVELS.includes(level)) return { error: `unknown level ${level}; use one of ${LEVELS.join(", ")}` };
    if (level === "spain" || (!level && PREFIX[fold(q)] === "spain")) return { place: spain(), alternatives: [] };
    const ll = /^(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)$/.exec(q);
    if (ll && (!level || level === "hex")) {
      const i = nearestHex(Number(ll[2]), Number(ll[1]));
      return i == null ? { error: `no Spanish land hex within 15 km of lat ${ll[1]}, lon ${ll[2]}` } : { place: hex(i), alternatives: [] };
    }
    if (level === "hex") {
      const h = hex(Number(q));
      return h ? { place: h, alternatives: [] } : { error: `${q} is not a land hex (0..${grid.size - 1}, Spanish land only)` };
    }
    if (/^\d{5}$/.test(q) && (!level || level === "municipality")) {
      const k = world.counties.findIndex((c) => c.geoid === q);
      if (k >= 0) return { place: municipality(k), alternatives: [] };
    }
    if (/^\d{2}$/.test(q)) {
      if (level === "community" && communities.has(q)) return { place: community(q), alternatives: [] };
      const k = world.states.findIndex((s) => s.fips === q);
      if (k >= 0 && (!level || level === "province")) return { place: province(k), alternatives: [] };
    }
    const key = fold(q);
    if (!key) return { error: "empty place" };
    const pool = level ? named.filter((x) => x.level === level) : named;
    let hits = pool.filter((x) => x.key === key);
    if (!hits.length) hits = pool.filter((x) => x.key.startsWith(key));
    if (!hits.length) hits = pool.filter((x) => x.key.includes(key));
    if (!hits.length) return { error: `no place called «${q}»${level ? ` at level ${level}` : ""}: try its official name, an INE code, «lat,lon» or «hex:<id>»` };
    const seen = new Set();
    const uniq = hits.filter((x) => { const id = `${x.level}:${x.ref}`; return !seen.has(id) && seen.add(id); })
      .sort((a, b) => RANK[a.level] - RANK[b.level] || a.key.length - b.key.length);
    const places = uniq.slice(0, 8).map((x) => make(x.level, x.ref));
    return { place: places[0], alternatives: places.slice(1).map(brief) };
  }

  /** Every place of a level (inside `within`, a place, when given). */
  function all(level, within = null) {
    const inside = within && within.level !== "spain" ? new Set(within.cells) : null;
    const keep = (p) => !inside || p.cells.some((i) => inside.has(i));
    if (level === "province") return world.states.map((_, k) => province(k)).filter((p) => p.cells.length && keep(p));
    if (level === "community") return [...communities.keys()].map(community).filter(keep);
    if (level === "city") return cities.map(city).filter((p) => p.cells.length && keep(p));
    if (level === "spain") return [spain()];
    if (level === "hex") return (inside ? land.filter((i) => inside.has(i)) : land).map(hex);
    if (level === "municipality") {
      const out = [];
      world.counties.forEach((_, m) => { if (!inside || inside.has(padron.cell[m])) out.push(municipality(m)); });
      return out;
    }
    throw new Error(`unknown level ${level}`);
  }

  const hexKm2 = 1.5 * Math.sqrt(3) * grid.R ** 2; // a pointy-top hex of circumradius R
  return { world, states, cities, grid, proj, hexKm2, land, people, padron, residents, resolve, all, hex, spain, municipality, at,
           muniAt, nearestHex, ownedBy };
}

/** A place without its list of hexes, for answers. */
export function brief(p) {
  if (!p) return null;
  const { cells, munis, index, ...rest } = p;
  return { ...rest, hexes: cells.length };
}
