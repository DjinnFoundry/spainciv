// The rules of «Hermanados» (index.js), without the DOM or the canvas: the lens's value per hex, the tooltip, the
// panel's sentences, the lines and rays of a chosen town and the layout of the rays' chips. hermanados.json is
// pipeline/build/spain_hermanados.py's (docs/DATA_CONTRACTS.md; DECISIONS A370, A371, E680-E682).
import { t } from "../../i18n.js";
import { approx } from "../../approx.js";
import { country } from "../../app/country.js";

export const TIP_TOWNS = 3; // municipalities of a hex the tooltip names at most
export const TOP = 10; // countries in the fold «Las cifras exactas»
// The lens's classes by number of twinnings: a convention of this map (the note says so).
export const BINS = [0, 1, 2, 5, 10];
export const ROWS = 4; // rows of chips along one side at most
export const CHIP = { h: 18, pad: 6, gap: 4, arrow: 9, margin: 10 }; // css px: a chip's height and padding, the gap
// between two chips (and a chip and an obstacle), the arrowhead's length and how far inside the free area a ray ends

const lang = () => (country().lang === "en" ? "en" : "es");

/** The class of a count (the index into BINS). */
export const binOf = (n) => BINS.reduce((k, b, i) => (n >= b ? i : k), 0);

/** hermanados.json's rows as objects, by county index: {county, cell, xy, trueXy, links: [{place, start, local}]}. */
export function townIndex(doc) {
  const out = new Map();
  for (const [county, cell, xy, trueXy, links] of doc.towns.rows) {
    out.set(county, { county, cell, xy, trueXy, links: links.map(([place, start, local]) => ({ place, start, local })) });
  }
  return out;
}

/** The twinned towns whose capital is on each cell: Map cell → [town], most twinnings first. */
export function cellTowns(towns) {
  const out = new Map();
  for (const town of towns.values()) (out.get(town.cell) || out.set(town.cell, []).get(town.cell)).push(town);
  for (const list of out.values()) list.sort((a, b) => b.links.length - a.links.length || a.county - b.county);
  return out;
}

/** Twinnings per cell: the sum over the towns whose capital it holds; 0 on land without any, null off land. */
export function cellCounts(byCell, owner) {
  return Array.from(owner, (o, i) => (o < 0 ? null : (byCell.get(i) || []).reduce((s, x) => s + x.links.length, 0)));
}

/** The lens's values: each cell's class (binOf), null off land. */
export const cellValues = (counts) => counts.map((n) => (n == null ? null : binOf(n)));

/** A count of twinnings as a phrase: «33 hermanamientos», «1 hermanamiento». */
export const twinnings = (n) => t("hermanados.count", { n });

/** The tooltip lines of a hex: up to TIP_TOWNS of its towns with their count, and how many more; or that none has
 *  one recorded. */
export function townTip(list, counties) {
  if (!list?.length) return [t("hermanados.tip.none")];
  const lines = [list.slice(0, TIP_TOWNS).map((x) => `${counties[x.county].name}: ${twinnings(x.links.length)}`).join(" · ")];
  if (list.length > TIP_TOWNS) lines.push(t("hermanados.tip.more", { n: list.length - TIP_TOWNS }));
  return lines;
}

/** A place's name: a town abroad by its own, a Spanish municipality by the map's, «Valdés (por Luarca)» when the
 *  pact is a village's. */
export function placeName(doc, place, counties) {
  const p = doc.places[place];
  if (p.county < 0) return p.name;
  const town = counties[p.county].name;
  return p.name ? t("hermanados.via", { name: town, local: p.name }) : town;
}

/** The name of the country group a place abroad belongs to; «España» for a Spanish municipality. */
export const countryName = (doc, place) => (doc.places[place].county >= 0 ? t("hermanados.spain") : doc.countries[doc.places[place].country].name);

/** A town's partners by country: [{country (-1 Spain), name, partners: [{place, name, start}]}], Spain first, then
 *  the countries with the most of them; within each, the oldest pact first, then by name. A partner's own village
 *  reads «Valdés (por Luarca)»; the chosen town's village that signed the pact, «Torrevieja (pacto de Pola de
 *  Siero)», so it is never taken for the partner's. */
export function partnersByCountry(doc, town, counties) {
  const groups = new Map();
  for (const l of town.links) {
    const c = doc.places[l.place].county >= 0 ? -1 : doc.places[l.place].country;
    if (!groups.has(c)) groups.set(c, { country: c, name: countryName(doc, l.place), partners: [] });
    const name = placeName(doc, l.place, counties);
    groups.get(c).partners.push({ place: l.place, name: l.local ? t("hermanados.own", { name, local: l.local }) : name, start: l.start });
  }
  const list = [...groups.values()];
  for (const g of list) g.partners.sort((a, b) => (a.start ?? 1e4) - (b.start ?? 1e4) || a.name.localeCompare(b.name, country().locale));
  return list.sort((a, b) => (a.country >= 0) - (b.country >= 0) || b.partners.length - a.partners.length || a.country - b.country);
}

/** The country that leads a town's partners abroad outright, with two or more of them; else null. */
export function leadingCountry(doc, town) {
  const n = new Map();
  for (const l of town.links) {
    const p = doc.places[l.place];
    if (p.county < 0) n.set(p.country, (n.get(p.country) || 0) + 1);
  }
  const ranked = [...n.entries()].sort((a, b) => b[1] - a[1]);
  if (!ranked.length || ranked[0][1] < 2 || ranked[1]?.[1] === ranked[0][1]) return null;
  return doc.countries[ranked[0][0]].name;
}

/** A count as a game sentence says it: exact below 100 (a town's own few), else rounded (A128, A129). */
const said = (n) => (n < 100 ? String(n) : approx(n, lang()));

/** The rows of the fold «Las cifras exactas»: the first TOP groups, then any other group that shares a country with
 *  a group of several (a disputed place, E681), so all of them show together: [{name, twinnings, shared}]. */
export function exactRows(doc) {
  const joined = new Set(doc.countries.filter((c) => c.qids?.length > 1).flatMap((c) => c.qids));
  return doc.countries.map((c, i) => ({ name: c.name, twinnings: c.twinnings, shared: i >= TOP }))
    .filter((c, i) => i < TOP || doc.countries[i].qids?.some((q) => joined.has(q)));
}

/** The national sentences: the country with the most twinnings, those between Spanish towns and the total. */
export function summary(doc) {
  const first = doc.countries[0];
  return [
    t("hermanados.national.top", { country: first.name, n: approx(first.twinnings, lang()) }),
    t("hermanados.national.spanish", { n: approx(doc.spain.between_spanish, lang()) }),
    t("hermanados.national.total", { n: approx(doc.spain.twinnings, lang()) }),
  ];
}

/** The chosen town's sentences: how many twinnings it has, and its leading country abroad when there is one (the
 *  sentence says it leaves Spain out). */
export function townSentences(doc, town, counties) {
  const name = counties[town.county].name;
  const n = town.links.length;
  const out = [t("hermanados.town.count", { name, n, count: said(n) })];
  const lead = leadingCountry(doc, town);
  if (lead) out.push(t("hermanados.town.lead", { country: lead }));
  return out;
}

/** The sentence for a town Wikidata gives no twinning. */
export const noneSentence = (name) => t("hermanados.town.none", { name });

// --- lines and rays --------------------------------------------------------------------------------------------------

/** The lines of a chosen town: to each Spanish partner and to each place abroad inside the map, {place, to, abroad};
 *  and the partners outside it, bundled by country: {country, places, n, dir} with `dir` the unit mean of the
 *  directions from the town's real point (`trueXy`, else `xy`) to theirs, null when none of them has a point. */
export function townLines(doc, town) {
  const lines = [], bundles = new Map();
  const [ox, oy] = town.trueXy ?? town.xy;
  for (const l of town.links) {
    const p = doc.places[l.place];
    if (p.in_frame && p.xy) {
      lines.push({ place: l.place, to: p.xy, abroad: p.county < 0 });
      continue;
    }
    const b = bundles.get(p.country) || bundles.set(p.country, { country: p.country, places: [], n: 0, sx: 0, sy: 0 }).get(p.country);
    b.places.push(l.place);
    b.n++;
    if (p.xy) {
      const dx = p.xy[0] - ox, dy = p.xy[1] - oy, d = Math.hypot(dx, dy);
      if (d > 0) { b.sx += dx / d; b.sy += dy / d; }
    }
  }
  const out = [...bundles.values()].map(({ country: c, places, n, sx, sy }) => {
    const d = Math.hypot(sx, sy);
    return { country: c, places, n, dir: d > 1e-9 ? [sx / d, sy / d] : null };
  }).sort((a, b) => b.n - a.n || a.country - b.country);
  return { lines, bundles: out };
}

/** Where a ray from `from` along the unit `dir` leaves the rectangle [x0, x1] × [y0, y1] (from inside it): {end,
 *  side} with side "left" | "right" | "top" | "bottom". */
export function clip(from, dir, [x0, y0, x1, y1]) {
  const [x, y] = from, [dx, dy] = dir;
  const hits = [];
  if (dx < 0) hits.push([(x0 - x) / dx, "left"]);
  if (dx > 0) hits.push([(x1 - x) / dx, "right"]);
  if (dy < 0) hits.push([(y0 - y) / dy, "top"]);
  if (dy > 0) hits.push([(y1 - y) / dy, "bottom"]);
  const [s, side] = hits.reduce((a, b) => (b[0] < a[0] ? b : a), [Infinity, null]);
  return { end: [x + dx * Math.max(0, s), y + dy * Math.max(0, s)], side };
}

/** The part of the screen the rays and chips may use: `area` ({x0, y0, x1, y1}, the visible map) less every obstacle
 *  ({x0, y0, x1, y1}: the legend, the toolbar, a bottom sheet) that spans most of one of its sides and touches it,
 *  which is cut off; the others stay as obstacles to step around. → {rect: [x0, y0, x1, y1], rest: [obstacle]}. */
export function freeArea(area, obstacles, span = 0.6) {
  let { x0, y0, x1, y1 } = area;
  const rest = [];
  const wide = (o) => Math.min(o.x1, x1) - Math.max(o.x0, x0) >= span * (x1 - x0);
  const tall = (o) => Math.min(o.y1, y1) - Math.max(o.y0, y0) >= span * (y1 - y0);
  for (const o of [...obstacles].sort((a, b) => (b.x1 - b.x0) * (b.y1 - b.y0) - (a.x1 - a.x0) * (a.y1 - a.y0))) {
    if (o.x1 <= x0 || o.x0 >= x1 || o.y1 <= y0 || o.y0 >= y1) continue; // off the area
    if (wide(o) && o.y1 >= y1 && o.y0 > y0) y1 = o.y0;
    else if (wide(o) && o.y0 <= y0 && o.y1 < y1) y0 = o.y1;
    else if (tall(o) && o.x1 >= x1 && o.x0 > x0) x1 = o.x0;
    else if (tall(o) && o.x0 <= x0 && o.x1 < x1) x0 = o.x1;
    else rest.push(o);
  }
  return { rect: [x0, y0, x1, y1], rest };
}

/** The rays of a chosen town, on screen: one per bundle with a direction, from the town's point `from` (css px) to
 *  the edge of `rect` ([x0, y0, x1, y1]), `margin` px inside it: [{country, n, places, dir, from, end, side}]. The
 *  screen keeps the map's directions (the camera only scales and moves it). */
export function rays(from, bundles, [x0, y0, x1, y1], margin = 0) {
  const rect = [x0 + margin, y0 + margin, x1 - margin, y1 - margin];
  return bundles.filter((b) => b.dir).map((b) => ({ ...b, from, ...clip(from, b.dir, rect) }));
}

const overlaps = (a, b, gap) => a.x < b.x1 + gap && a.x + a.w > b.x0 - gap && a.y < b.y1 + gap && a.y + a.h > b.y0 - gap;

/** The chips of the rays, in css px, so that none overlaps another or an obstacle ({x0, y0, x1, y1}: the legend, the
 *  town's own dot and name): each sits inside `rect` against the side its ray ends on, centred on the ray's end along
 *  that side, then slid along it, in order, past the chip before and any obstacle; a run that would leave the side
 *  is pushed back from its far end, again past the obstacles. The chips that still do not fit go to a second row,
 *  one chip further in, and so on (ROWS at most; a phone's bottom edge); the last row stays inside the side even if
 *  it has to lie on another chip. The left and right sides go first and their
 *  chips are obstacles to the top and bottom ones (a corner). A chip is never wider than the side less its margins:
 *  the text is cut to fit (index.js). `width(ray)` is a chip's width in px. → [{x, y, w, h}] (top-left corner), in
 *  the order of `rays`. */
export function edgeChips(rays, rect, width, obstacles = []) {
  const [X0, Y0, X1, Y1] = rect, { h, gap } = CHIP, inset = CHIP.arrow + 2;
  const out = rays.map((r) => {
    const w = Math.min(width(r), X1 - X0);
    const [ex, ey] = r.end;
    if (r.side === "left") return { x: ex + inset, y: ey - h / 2, w, h };
    if (r.side === "right") return { x: ex - inset - w, y: ey - h / 2, w, h };
    if (r.side === "top") return { x: ex - w / 2, y: ey + inset, w, h };
    return { x: ex - w / 2, y: ey - inset - h, w, h };
  });
  const placed = [...obstacles];
  const box = (c) => ({ x0: c.x, y0: c.y, x1: c.x + c.w, y1: c.y + c.h });
  for (const side of ["left", "right", "top", "bottom"]) {
    const vertical = side === "left" || side === "right";
    const pos = (c) => (vertical ? c.y : c.x), len = (c) => (vertical ? c.h : c.w);
    const set = (c, v) => { if (vertical) c.y = v; else c.x = v; };
    const lo = vertical ? Y0 : X0, hi = vertical ? Y1 : X1;
    const blocker = (c, dir) => placed.filter((o) => overlaps(c, o, gap))
      .sort((a, b) => dir * ((vertical ? a.y0 : a.x0) - (vertical ? b.y0 : b.x0)))[0];
    let pending = rays.map((r, k) => k).filter((k) => rays[k].side === side);
    const want = new Map(pending.map((k) => [k, pos(out[k])]));
    for (let row = 0; pending.length; row++) {
      const last = row === ROWS - 1;
      // Across the side: inside the rect, one row further in each time.
      const step = vertical ? Math.max(...pending.map((k) => out[k].w)) + gap : h + gap;
      for (const k of pending) {
        const c = out[k], shift = row * step;
        set(c, want.get(k));
        const across = (v, a0, a1, size) => Math.min(Math.max(v, a0), a1 - size);
        if (side === "left") c.x = across(c.x, X0, X1, c.w) + shift;
        else if (side === "right") c.x = across(c.x, X0, X1, c.w) - shift;
        else if (side === "top") c.y = across(c.y, Y0, Y1, c.h) + shift;
        else c.y = across(c.y, Y0, Y1, c.h) - shift;
      }
      const ks = [...pending].sort((a, b) => pos(out[a]) - pos(out[b]) || a - b);
      for (let j = 0; j < ks.length; j++) {
        const c = out[ks[j]];
        set(c, Math.max(pos(c), lo, j ? pos(out[ks[j - 1]]) + len(out[ks[j - 1]]) + gap : lo));
        for (let o, n = 0; (o = blocker(c, 1)) && n < 20; n++) set(c, (vertical ? o.y1 : o.x1) + gap);
      }
      for (let j = ks.length - 1; j >= 0; j--) {
        const c = out[ks[j]];
        const limit = j < ks.length - 1 ? pos(out[ks[j + 1]]) - gap : hi;
        if (pos(c) + len(c) <= limit) continue;
        set(c, limit - len(c));
        for (let o, n = 0; (o = blocker(c, -1)) && n < 20; n++) set(c, (vertical ? o.y0 : o.x0) - gap - len(c));
      }
      // A chip that left the side or sits on an obstacle waits for the next row; the last row keeps them all.
      pending = [];
      for (const k of ks) {
        const c = out[k];
        if (!last && (pos(c) < lo - 1e-9 || pos(c) + len(c) > hi + 1e-9 || blocker(c, 1))) pending.push(k);
        else {
          set(c, Math.min(Math.max(pos(c), lo), hi - len(c))); // the last row stays on screen, even on another chip
          placed.push(box(c));
        }
      }
    }
  }
  return out;
}

/** A text cut with an ellipsis to fit `max` px (`measure(text)` → px): the whole text when it fits. */
export function fitText(text, max, measure) {
  if (measure(text) <= max) return text;
  let lo = 0, hi = text.length;
  while (lo < hi) {
    const mid = Math.ceil((lo + hi) / 2);
    if (measure(text.slice(0, mid).trimEnd() + "…") <= max) lo = mid;
    else hi = mid - 1;
  }
  return text.slice(0, lo).trimEnd() + "…";
}

/** A ray's chip text: «Cuba · 3». */
export const chipText = (doc, ray) => `${doc.countries[ray.country].name} · ${ray.n}`;

/** The «hermano» key of a link: a municipality's INE code → its county index, or null (as cien's «ayto»). */
export { parseTown } from "../cien/model.js";
