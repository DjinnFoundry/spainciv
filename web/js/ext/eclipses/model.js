// What the lens «Eclipses de Sol» works out from eclipses.json (pipeline/build/spain_eclipses.py, docs/DATA_CONTRACTS.md):
// the file's columns decoded, each hex's phase at a moment, the moments of «La sombra», the countdown, the URL values,
// the tooltip and the edges of the central path. No DOM, so tests/test_eclipses_js.py runs it in node. The astronomy
// lives in the pipeline (besselian.py, DECISIONS A170); the clocks come from the sun lens (../sun/solar.js).
import { clock } from "../../format.js";
import { t } from "../../i18n.js";
import { clockOf, parseDay, zoneOf } from "../sun/solar.js";

const DAY_MS = 86400e3;
export const STEP_S = 60; // «La sombra» moves a minute at a time…
export const CENTRAL_STEP_S = 10; // …and ten seconds while some hex is in totality or the ring
export const VIEWS = ["tapado", "duracion", "hora"]; // what the map shows, in the order of the switch (#eclipse_ver=)

// --- the file ------------------------------------------------------------------------------------------------------
// Each column is delta-coded along the cells (a value is the difference from the previous non-null one of its column)
// and the contacts are offsets from the maximum: c1 = max − C1, c2 = max − C2, c3 = C3 − max, c4 = C4 − max.
const ARRAYS = ["c1", "c2", "max", "c3", "c4", "set", "obs", "alt"];
const SIGN = { c1: -1, c2: -1, c3: 1, c4: 1 };

function undelta(col) {
  const out = new Array(col.length);
  let prev = 0;
  for (let k = 0; k < col.length; k++) {
    if (col[k] != null) prev += col[k];
    out[k] = col[k] == null ? null : prev;
  }
  return out;
}

/** An eclipse of the file → its absolute columns per land hex (index into hex.js landCells): UTC seconds from 00:00 of the
 *  date (c1, c2, max, c3, c4, set), the Sun covered at the visible maximum (obs, ‰), the Sun's altitude at the
 *  maximum (alt), the visible maximum (vmax: the maximum, or the sunset before it) and the central seconds with the
 *  Sun up (dur, 0 outside the path), as spain_eclipses.durations() works them out. */
export function decode(e) {
  const raw = Object.fromEntries(ARRAYS.map((k) => [k, undelta(e[k])]));
  const out = { ...raw };
  for (const k of Object.keys(SIGN)) out[k] = raw[k].map((v, i) => (v == null ? null : raw.max[i] + SIGN[k] * v));
  out.vmax = out.max.map((m, i) => (out.set[i] == null ? m : Math.min(m, out.set[i])));
  out.dur = out.c2.map((c2, i) => (c2 == null ? 0 : Math.max(0, (out.set[i] == null ? out.c3[i] : Math.min(out.c3[i], out.set[i])) - c2)));
  return out;
}

/** The phase of land hex i (index into cells) at UTC second s: "before", "partial", "central", "after" or "set"
 *  (the Sun down: from the sunset on, also once the eclipse would have ended, so the hex never looks sunlit again). */
export function phaseAt(dec, i, s) {
  if (s < dec.c1[i]) return "before";
  if (dec.set[i] != null && s >= dec.set[i]) return "set";
  if (s > dec.c4[i]) return "after";
  if (dec.c2[i] != null && s >= dec.c2[i] && s <= dec.c3[i]) return "central";
  return "partial";
}

/** How many land hexes are in each phase at s. */
export function phaseCounts(dec, s) {
  const out = { before: 0, partial: 0, central: 0, after: 0, set: 0 };
  for (let i = 0; i < dec.c1.length; i++) out[phaseAt(dec, i, s)]++;
  return out;
}

/** The moments of «La sombra» for an eclipse's `spain` block: every STEP_S on whole minutes from the first one after
 *  the first contact to the last one before the last contact (so both ends show some hex in eclipse), and every
 *  CENTRAL_STEP_S around the moments some hex is central. */
export function steps(spain) {
  const all = new Set();
  const span = (from, to, step) => {
    for (let s = from; s <= to; s += step) all.add(s);
  };
  span(Math.ceil(spain.first_c1 / STEP_S) * STEP_S, Math.floor(spain.last_c4 / STEP_S) * STEP_S, STEP_S);
  if (spain.central_hexes) {
    const c = CENTRAL_STEP_S;
    span(Math.floor(spain.first_central / c) * c, Math.ceil(spain.last_central / c) * c, c);
  }
  return [...all].sort((x, y) => x - y);
}

/** The step nearest UTC second s. */
export function nearestStep(list, s) {
  let best = 0;
  for (let k = 1; k < list.length; k++) if (Math.abs(list[k] - s) < Math.abs(list[best] - s)) best = k;
  return best;
}

// --- dates and clocks ----------------------------------------------------------------------------------------------

const dayMs = ({ y, m, d }) => Date.UTC(y, m - 1, d);

/** {when: "future" | "today" | "past", days} from `today` ({y, m, d}) to an eclipse's ISO date. */
export function countdown(today, iso) {
  const days = Math.round((dayMs(parseDay(iso)) - dayMs(today)) / DAY_MS);
  return { when: days > 0 ? "future" : days === 0 ? "today" : "past", days: Math.abs(days) };
}

/** The eclipse the panel opens on: the next one from `today` (that day included), or the last one when all have
 *  passed. */
export function defaultEclipse(eclipses, today) {
  return eclipses.find((e) => countdown(today, e.date).when !== "past") ?? eclipses.at(-1);
}

/** The most recent eclipse before `today`, or null. */
export const lastPast = (eclipses, today) => eclipses.filter((e) => countdown(today, e.date).when === "past").at(-1) ?? null;

/** Hours east of UTC on the peninsula's clocks on the eclipse's date (CEST in August, CET in January). */
export const peninsulaOffset = (iso) => clockOf("CE", parseDay(iso)).offset;

const pad = (n) => String(n).padStart(2, "0");

/** UTC second s as "10:47:30" on a clock `offset` hours east of UTC; "10:47" on a whole minute when `short`. */
export function formatMoment(s, offset, short = false) {
  const v = (((s + offset * 3600) % 86400) + 86400) % 86400;
  const hms = `${pad(Math.floor(v / 3600))}:${pad(Math.floor(v / 60) % 60)}`;
  return short && v % 60 === 0 ? hms : `${hms}:${pad(v % 60)}`;
}

/** "10:47:30" (or "10:47") on a clock `offset` hours east of UTC → UTC second, or null. */
export function parseMoment(v, offset) {
  const m = /^(\d{1,2}):(\d{2})(?::(\d{2}))?$/.exec(String(v ?? ""));
  if (!m || +m[1] > 23 || +m[2] > 59 || +(m[3] ?? 0) > 59) return null;
  return +m[1] * 3600 + +m[2] * 60 + +(m[3] ?? 0) - offset * 3600;
}

/** The local clock of a hex at its centre's longitude on the eclipse's date: {offset, abbr} (CEST, WEST, CET, WET). */
export const hexClock = (lon, iso) => clockOf(zoneOf(lon), parseDay(iso));

/** UTC second s as whole minutes from 00:00 on a clock `offset` hours east of UTC, cut to the minute it falls in. */
export const minuteOf = (s, offset) => Math.floor((s + offset * 3600) / 60);

/** "4 min 47 s", "6 min", "48 s". */
export const durationText = (s) => {
  const v = Math.round(s), m = Math.floor(v / 60);
  if (!m) return t("ecl.durS", { s: v });
  return v % 60 ? t("ecl.dur", { m, s: v % 60 }) : t("ecl.durM", { m });
};

// --- the tooltip ---------------------------------------------------------------------------------------------------

/** The covered share at the visible maximum as a whole percentage; a partial eclipse never reads 100. */
export const coveredPct = (dec, i) => (dec.dur[i] > 0 ? Math.round(dec.obs[i] / 10) : Math.min(99, Math.floor(dec.obs[i] / 10)));

/** The tooltip lines of land hex i for eclipse `e` (its kind and date) whose hex centre lies at longitude `lon`:
 *  the central phase or the covered share at the maximum, the start and the end (or the sunset), the clock; inside
 *  the path with the Sun set before the central phase, when it comes; and, by the path's limit, how close it runs.
 *  Times on the hex's clock: the central phase to the second (it lasts a few minutes at most), the rest to the minute
 *  (cut, never rounded up: the lens's «Hora del máximo» shows the same minute). */
export function tipLines(e, dec, i, lon, nearLimit = false, limitKm = 10) {
  const c = hexClock(lon, e.date);
  const at = (s) => clock(minuteOf(s, c.offset));
  const atS = (s) => formatMoment(s, c.offset);
  const set = dec.set[i];
  const phase = t(`ecl.Phase.${e.kind}`);
  let head;
  if (dec.dur[i] > 0 && set != null && set < dec.c3[i]) {
    head = t("ecl.tip.centralSet", { phase, from: atS(dec.c2[i]), set: atS(set), dur: durationText(dec.dur[i]) });
  } else if (dec.dur[i] > 0) {
    head = t("ecl.tip.central", { phase, from: atS(dec.c2[i]), to: atS(dec.c3[i]), dur: durationText(dec.dur[i]) });
  } else if (set != null && set < dec.max[i]) {
    head = t("ecl.tip.setFirst", { time: at(set), pct: coveredPct(dec, i) });
  } else {
    head = t("ecl.tip.partial", { time: at(dec.max[i]), pct: coveredPct(dec, i) });
  }
  const end = set != null ? t("ecl.tip.endSet", { time: at(set) }) : t("ecl.tip.end", { time: at(dec.c4[i]) });
  const lines = [`${head} · ${t("ecl.tip.start", { time: at(dec.c1[i]) })}, ${end} · ${c.abbr}`];
  if (inPath(dec, i) && !dec.dur[i]) lines.push(t(`ecl.tip.afterSet.${e.kind}`, { time: at(dec.c2[i]) }));
  if (nearLimit) lines.push(t("ecl.tip.limit", { km: limitKm }));
  return lines;
}

// --- the central path's limit --------------------------------------------------------------------------------------

/** Whether land hex i lies inside the central path, whether or not the Sun is up when the shadow passes. */
export const inPath = (dec, i) => dec.c2[i] != null;

/** The hex edges between a land hex inside the central path (central[k], k an index into cells; the geometric path,
 *  inPath, so a sunset inside it draws no limit) and a land hex outside it, as [x0, y0, x1, y1] in world km, and the
 *  land hexes on either side of one (`near`, indices into cells): the limit runs between their centres. `index`
 *  (cell → its index into cells, as a Map) can be given once for many calls; a neighbour it does not hold is no edge. */
export function bandEdges(grid, cells, central, index = new Map(cells.map((c, k) => [c, k]))) {
  const edges = [], near = new Set();
  cells.forEach((c, k) => {
    if (!central[k]) return;
    for (let d = 0; d < 6; d++) {
      const j = index.get(grid.neighbour(c, d));
      if (j == null || central[j]) continue;
      const [ax, ay] = grid.corners[d], [bx, by] = grid.corners[(d + 1) % 6];
      const x = grid.cx(c), y = grid.cy(c);
      edges.push([x + ax, y + ay, x + bx, y + by]);
      near.add(k).add(j);
    }
  });
  return { edges, near };
}
