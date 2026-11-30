// The warnings lens's rules, without the DOM (ext/avisos/index.js draws them; tests/test_avisos_js.py runs them in
// node): which year, phenomenon and level a link names, the hex values for a choice, a zone's tooltip figures, the
// panel's summary, bars and top zones. avisos.json (pipeline/build/spain_avisos.py) has, for each phenomenon group and
// year, [orange-or-red days, red days] per zone; a group paints the land zones, but the coastal group paints the
// coastal zones (on the shore hexes of their land twin).

export const ALL = "todos";
export const LEVELS = ["naranja", "rojo"]; // "naranja" = orange or red (the default), "rojo" = red only
const DEFAULT_LEVEL = "naranja";

const col = (level) => (level === "rojo" ? 1 : 0);

/** The group ids, «todos» first. */
export const groupIds = (doc) => [ALL, ...doc.phenomena.map((p) => p.id)];

/** Does `group` paint zone `k`? The coastal group paints the coastal zones, every other group the land zones. */
export const paints = (doc, group, k) => (group === doc.coastal_group) === !!doc.zones[k].coastal;

/** A link's year, phenomenon or level, or null for anything the file does not have. */
export function parseYear(v, doc) {
  if (typeof v !== "string" || !/^\d{4}$/.test(v)) return null;
  return doc.years.includes(+v) ? +v : null;
}
export const parseGroup = (v, doc) => (groupIds(doc).includes(v) ? v : null);
export const parseLevel = (v) => (LEVELS.includes(v) ? v : null);

/** The hash values of a choice: null for each default (the file's default year, «todos», orange or red). */
export function hashOf(doc, { year, group, level }) {
  return { year: year === doc.default_year ? null : String(year), group: group === ALL ? null : group,
           level: level === DEFAULT_LEVEL ? null : level };
}

/** The groups that have at least one day in some year in the zones they paint («todos» always). */
export function shownGroups(doc) {
  return groupIds(doc).filter((g) => g === ALL || Object.values(doc.counts[g]).some(
    (row) => row.some((v, k) => v[0] > 0 && paints(doc, g, k))));
}

/** The value of every cell for a choice: the days of the zone it belongs to (null where the group paints no zone).
 *  Always a fresh array, so a switch replaces the lens's `values`. */
export function values(doc, { year, group, level }, n) {
  const out = new Array(n).fill(null), row = doc.counts[group]?.[year];
  if (!row) return out;
  doc.zones.forEach((z, k) => {
    if (!paints(doc, group, k)) return;
    const v = row[k][col(level)];
    for (const c of z.cells) out[c] = v;
  });
  return out;
}

/** cell → the zone index a group paints there, -1 for none. */
export function zoneIndex(doc, group, n) {
  const out = new Int32Array(n).fill(-1);
  doc.zones.forEach((z, k) => { if (paints(doc, group, k)) for (const c of z.cells) out[c] = k; });
  return out;
}

/** A zone's tooltip figures for a year: its days in orange or red and in red («todos» or the group), and the groups
 *  with days, most first (for «todos»; one group shows only itself). */
export function zoneFigures(doc, k, year, group) {
  const [o, r] = doc.counts[group][year][k];
  const by = group !== ALL ? [] : doc.phenomena.filter((p) => paints(doc, p.id, k))
    .map((p) => ({ id: p.id, name: p.name, o: doc.counts[p.id][year][k][0] })).filter((x) => x.o > 0)
    .sort((a, b) => b.o - a.o);
  return { code: doc.zones[k].code, name: doc.zones[k].name, o, r, by };
}

/** The panel's figures for a choice: zones with at least one day of the level (of those the group paints), their
 *  zone-days and how many red, and Spain's days with at least one zone (any level, and red). */
export function summary(doc, { year, group, level }) {
  const row = doc.counts[group][year];
  let zones = 0, of = 0, zoneDays = 0, red = 0;
  row.forEach((v, k) => {
    if (!paints(doc, group, k)) return;
    of++;
    if (v[col(level)] > 0) zones++;
    zoneDays += v[0];
    red += v[1];
  });
  const [spainAny, spainRed] = doc.spain[group][year];
  return { zones, of, zoneDays, red, spainAny, spainRed };
}

/** Spain's zone-days of the level each year, with whether the year is partial: [{year, v, partial}]. */
export function bars(doc, { group, level }) {
  return doc.years.map((y) => ({
    year: y, partial: !!doc.partial[y],
    v: doc.counts[group][y].reduce((s, v, k) => s + (paints(doc, group, k) ? v[col(level)] : 0), 0),
  }));
}

/** The `n` zones with the most days of the level (ties: more red, then code), with at least one. */
export function topZones(doc, { year, group, level }, n = 10) {
  const row = doc.counts[group][year];
  return row.map((v, k) => ({ k, o: v[0], r: v[1], v: v[col(level)] }))
    .filter((x) => x.v > 0 && paints(doc, group, x.k))
    .sort((a, b) => b.v - a.v || b.r - a.r || doc.zones[a.k].code.localeCompare(doc.zones[b.k].code))
    .slice(0, n);
}

/** The dates of the year with most zones of the group at the level (the build ranks them): [{date, zones_o, zones_r,
 *  zones}], `zones` being those at the level. */
export const topDays = (doc, { year, group, level }) => doc.top_days?.[group]?.[level === "rojo" ? "r" : "o"]?.[year] ?? [];

/** The zones with no hex that the group paints, with their days of the year: [{k, o, r}]. */
export function unplaced(doc, { year, group }) {
  return doc.unplaced.filter((k) => paints(doc, group, k)).map((k) => ({ k, o: doc.counts[group][year][k][0],
                                                                          r: doc.counts[group][year][k][1] }));
}

/** The years play steps through: from the one after `from` to the last, or from the first when at the last. */
export function playOrder(years, from) {
  const i = years.indexOf(from), start = i >= years.length - 1 ? 0 : i + 1;
  return years.slice(start);
}
