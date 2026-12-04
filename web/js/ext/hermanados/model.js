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
export const CHIP = { h: 18, pad: 6, gap: 4, arrow: 9, margin: 10 }; // css px: a chip's height and padding, the gap
// between two chips, the arrowhead's length and how far inside the map's edge a ray ends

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
 *  the countries with the most of them; within each, the oldest pact first, then by name. */
export function partnersByCountry(doc, town, counties) {
  const groups = new Map();
  for (const l of town.links) {
    const c = doc.places[l.place].county >= 0 ? -1 : doc.places[l.place].country;
    if (!groups.has(c)) groups.set(c, { country: c, name: countryName(doc, l.place), partners: [] });
    const name = placeName(doc, l.place, counties);
    groups.get(c).partners.push({ place: l.place, name: l.local ? t("hermanados.via", { name, local: l.local }) : name, start: l.start });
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

/** The national sentences: the country with the most twinnings, those between Spanish towns and the total. */
export function summary(doc) {
  const first = doc.countries[0];
  return [
    t("hermanados.national.top", { country: first.name, n: approx(first.twinnings, lang()) }),
    t("hermanados.national.spanish", { n: approx(doc.spain.between_spanish, lang()) }),
    t("hermanados.national.total", { n: approx(doc.spain.twinnings, lang()) }),
  ];
}

/** The chosen town's sentences: how many twinnings it has, and its leading country when there is one. */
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

/** The rays of a chosen town: one per bundle with a direction, from the town's drawn point to the map's edge
 *  (`frame` = [width, height] in km), `margin` km inside it: [{country, n, from, dir, end, side}]. */
export function rays(town, bundles, frame, margin = 0) {
  const [w, h] = frame, rect = [margin, margin, w - margin, h - margin];
  return bundles.filter((b) => b.dir).map((b) => ({ ...b, from: town.xy, ...clip(town.xy, b.dir, rect) }));
}

/** The chips of the rays, at `kmPerPx` (1 / the camera scale), so that none overlaps another: each sits inside the
 *  map against the side its ray ends on, centred on the ray's end along that side, then slid along it, in order,
 *  until it clears the one before (and, on the top or bottom, the chips of the left and right sides in its corner); a
 *  run that would leave the side is pushed back from its far end. `width(ray)` is
 *  a chip's width in css px. → [{x, y, w, h}] in km (top-left corner), in the order of `rays`. */
export function edgeChips(rays, kmPerPx, frame, width, margin = 0) {
  const [W, H] = frame;
  const h = CHIP.h * kmPerPx, gap = CHIP.gap * kmPerPx, inset = (CHIP.arrow + 2) * kmPerPx;
  const out = rays.map((r) => {
    const w = width(r) * kmPerPx;
    const [ex, ey] = r.end;
    if (r.side === "left") return { x: ex + inset, y: ey - h / 2, w, h };
    if (r.side === "right") return { x: ex - inset - w, y: ey - h / 2, w, h };
    if (r.side === "top") return { x: ex - w / 2, y: ey + inset, w, h };
    return { x: ex - w / 2, y: ey - inset - h, w, h };
  });
  // The left and right sides first; a chip on the top or bottom then also steps past those in its band (a corner).
  for (const side of ["left", "right", "top", "bottom"]) {
    const vertical = side === "left" || side === "right";
    const ks = rays.map((r, k) => k).filter((k) => rays[k].side === side);
    const pos = (c) => (vertical ? c.y : c.x), len = (c) => (vertical ? c.h : c.w);
    const set = (c, v) => { if (vertical) c.y = v; else c.x = v; };
    const lo = margin, hi = (vertical ? H : W) - margin;
    const blocked = vertical ? [] : out.filter((c, k) => ["left", "right"].includes(rays[k].side))
      .filter((c) => (side === "top" ? c.y < margin + 2 * h : c.y + c.h > H - margin - 2 * h)).map((c) => [c.x, c.x + c.w]);
    const clear = (c) => {
      for (const [a, b] of blocked.sort((u, v) => u[0] - v[0])) if (pos(c) < b + gap && pos(c) + len(c) > a - gap) set(c, b + gap);
    };
    ks.sort((a, b) => pos(out[a]) - pos(out[b]) || a - b);
    for (let j = 0; j < ks.length; j++) {
      const c = out[ks[j]];
      set(c, Math.max(pos(c), lo, j ? pos(out[ks[j - 1]]) + len(out[ks[j - 1]]) + gap : lo));
      clear(c);
    }
    for (let j = ks.length - 1; j >= 0; j--) {
      const c = out[ks[j]];
      const limit = j < ks.length - 1 ? pos(out[ks[j + 1]]) - gap : hi;
      if (pos(c) + len(c) > limit) set(c, limit - len(c));
    }
    // Inside the map across the side too.
    for (const k of ks) {
      const c = out[k];
      if (vertical) c.x = Math.min(Math.max(c.x, margin), W - margin - c.w);
      else c.y = Math.min(Math.max(c.y, margin), H - margin - c.h);
    }
  }
  return out;
}

/** A ray's chip text: «Cuba · 3». */
export const chipText = (doc, ray) => `${doc.countries[ray.country].name} · ${ray.n}`;

/** The «hermano» key of a link: a municipality's INE code → its county index, or null (as cien's «ayto»). */
export { parseTown } from "../cien/model.js";
