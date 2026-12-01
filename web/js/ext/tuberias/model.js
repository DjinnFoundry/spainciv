// The rules of the pipelines layer that need no canvas (ext/tuberias/index.js draws; tests/test_tuberias_js.py runs this
// in node): the side each kind of pipe is drawn on, the hit tests against the pieces as drawn, the tooltip texts and the
// method note under the switch. tuberias.json is described
// in docs/DATA_CONTRACTS.md.
import { t } from "../../i18n.js";
import { esc, fixed, longDate, plain } from "../../format.js";
import { cellPieces, linkShift } from "../../render/art/improvements.js";
import { linkIndex, segDist } from "../layers/links.js";

export const GAS = 0, OIL = 1;
export const LAND = 0, SEA = 1; // the piece classes of each kind
const GAS_SIDE = -0.16, OIL_FAR = -0.3; // in hex radii; rail runs at +0.2 (render/art/improvements.js)
const NAMES = 3; // line names a tooltip lists at most
const CURVE_STEPS = 8; // straight steps a through-pipe's curve is measured in by the hit test
export const SLOP_PX = { fine: 3, coarse: 12 }; // css px a hit reaches past the drawn line: mouse, finger

const key = (a, b) => (a < b ? `${a},${b}` : `${b},${a}`);

/** The sideways shift of each kind on a link, in km (buildPieces' offsetOf): gas a sixth of a hex to the side
 * opposite the rail; oil as far when it runs alone and further out where gas shares its link. */
export function offsets(doc, R) {
  const gas = new Set((doc.links || []).filter((l) => l[2] === GAS).map(([a, b]) => key(a, b)));
  return {
    gas: () => GAS_SIDE * R,
    oil: (a, b) => (gas.has(key(a, b)) ? OIL_FAR : GAS_SIDE) * R,
  };
}

/** The links of one kind as buildPieces wants them: [[a, b, LAND | SEA]]. */
export const pieces = (doc, kind) => (doc.links || []).filter((l) => l[2] === kind).map(([a, b, , , sea]) => [a, b, sea ? SEA : LAND]);

/** {cell: [items]} of the links, item = {a, b, kind, line, sea}. */
export const byCell = (doc) => linkIndex((doc.links || []).map(([a, b, kind, line, sea]) => ({ a, b, kind, line, sea })));

/** The pieces drawn in one hex, as buildPieces draws them: [{it, pts}], each a polyline in world km. A kind and class
 * with two pieces in the hex is one quadratic curve through the hub (its first half belongs to the first link, the
 * second half to the other); any other number, straight spokes from the hub to the shifted edge midpoints. */
export function drawnPieces(grid, index, off, cell) {
  const items = index.get(cell) || [], out = [];
  for (const kind of [GAS, OIL]) {
    const shift = kind === GAS ? off.gas : off.oil;
    for (const cls of [LAND, SEA]) {
      const mine = items.filter((it) => it.kind === kind && (it.sea ? SEA : LAND) === cls);
      if (!mine.length) continue;
      const pcs = mine.map((it) => {
        const sh = linkShift(grid, it.a, it.b, shift(it.a, it.b));
        return { ...sh, d: it.a === cell ? sh.d : (sh.d + 3) % 6 };
      });
      const { ends, hx, hy } = cellPieces(grid, cell, pcs);
      if (mine.length === 2) {
        const [[x0, y0], [x1, y1]] = ends;
        const pts = Array.from({ length: CURVE_STEPS + 1 }, (_, k) => {
          const u = k / CURVE_STEPS, v = 1 - u;
          return [v * v * x0 + 2 * v * u * hx + u * u * x1, v * v * y0 + 2 * v * u * hy + u * u * y1];
        });
        out.push({ it: mine[0], pts: pts.slice(0, CURVE_STEPS / 2 + 1) }, { it: mine[1], pts: pts.slice(CURVE_STEPS / 2) });
      } else mine.forEach((it, k) => out.push({ it, pts: [[hx, hy], ends[k]] }));
    }
  }
  return out;
}

const polyDist = (x, y, pts) => {
  let d = Infinity;
  for (let k = 1; k < pts.length; k++) d = Math.min(d, segDist(x, y, ...pts[k - 1], ...pts[k]));
  return d;
};

/** The link drawn within `slop` css px of (x, y) (world km) past its edge, the nearest, among the pieces drawn in the
 * pointer's hex and its neighbours; `off` = offsets(doc, R), `width(Rpx)` the drawn width in css px. */
export function hitPipe(index, grid, off, x, y, Rpx, width, slop = SLOP_PX.fine) {
  const cell = grid.cellAt(x, y);
  if (cell < 0) return null;
  const s = Rpx / grid.R, tol = (width(Rpx) / 2 + slop) / s;
  let best = null, bestD = Infinity;
  for (let d = -1; d < 6; d++) {
    const c = d < 0 ? cell : grid.neighbour(cell, d);
    if (c < 0) continue;
    for (const { it, pts } of drawnPieces(grid, index, off, c)) {
      const d2 = polyDist(x, y, pts);
      if (d2 <= tol && d2 < bestD) { best = it; bestD = d2; }
    }
  }
  return best;
}

/** The site (terminal or connection) whose glyph holds (x, y), or lies within `slop` css px of it, or null;
 * `size(Rpx)` the glyph width in css px. */
export function hitSite(sites, x, y, Rpx, R, size, slop = 2) {
  const r = (size(Rpx) / 2 + slop) / (Rpx / R);
  let best = null, bestD = Infinity;
  for (const it of sites) {
    const d = Math.hypot(it.x - x, it.y - y);
    if (d <= r && d < bestD) { best = it; bestD = d; }
  }
  return best;
}

/** OSM's diameter tag as the map shows it: `26"` → 26″ (660 mm); a bare number is mm, OSM's default unit. */
export function diameterText(tag) {
  const s = String(tag ?? "").trim();
  let m = s.match(/^(\d+(?:[.,]\d+)?)\s*(?:"|″|in)$/);
  if (m) {
    const inches = Number(m[1].replace(",", "."));
    return `${plain(inches)}″ (${plain(Math.round(inches * 25.4))} mm)`;
  }
  m = s.match(/^(\d+(?:[.,]\d+)?)\s*(?:mm)?$/);
  return m ? `${plain(Number(m[1].replace(",", ".")))} mm` : esc(s);
}

const distinct = (xs) => [...new Set(xs.filter((x) => x != null && x !== ""))];
/** Operators once each, whatever OSM's spelling: "Enagas", "ENAGAS" and "Enagás; Enagas" are one, shown as first
 * written. */
export function operators(list) {
  const seen = new Map();
  for (const op of list) {
    for (const name of String(op ?? "").split(";").map((x) => x.trim()).filter(Boolean)) {
      const k = name.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();
      if (!seen.has(k)) seen.set(k, name);
    }
  }
  return [...seen.values()];
}
const isoDate = (iso) => {
  const [y, m, d] = String(iso).split("-").map(Number);
  return longDate(y, m, d);
};
const gwh = (x) => fixed(x, 1);
/** "since 1 July 2022", or "from … to …" for a capacity with an end date. */
const period = (since, until) => (until ? t("tuberias.period", { since: isoDate(since), until: isoDate(until) })
  : t("tuberias.since", { date: isoDate(since) }));

/** The most OSM holds of a published length on land, as a footer sentence with its source; null without the figures
 * (OSM's lines include distribution and private ones, so the share is an upper bound). */
function coverageLine(doc, kind) {
  const c = doc.coverage, ref = c?.reference || [];
  if (!c) return null;
  const [have, r, key] = kind === GAS ? [c.gas_land_km, ref[0], "gas"] : [c.oil_exolum_land_km, ref[2], "oil"];
  if (!r) return null;
  return t(`tuberias.coverage.${key}`, { pct: Math.round((100 * have) / r.km), km: plain(r.km), source: esc(r.source) });
}

/** The tooltip of a pipe: the hit link's kind, and the lines of that kind on the pointer's hex (`cell`), as OSM maps
 * them (HTML; data escaped). */
export function pipeTip(doc, index, hit, cell) {
  const same = [hit, ...(index.get(cell) || []).filter((it) => it.kind === hit.kind && it !== hit)];
  const lines = distinct(same.map((it) => it.line)).map((k) => doc.lines[k]);
  const kind = hit.kind === GAS ? "gas" : "oil";
  const out = [`<b>${t(`tuberias.${kind}${hit.sea ? ".sea" : ""}`)}</b>`];
  const names = distinct(lines.map((l) => l.name));
  out.push(...names.slice(0, NAMES).map(esc));
  if (names.length > NAMES) out.push(t("tuberias.more", { n: names.length - NAMES }));
  const ops = operators(lines.map((l) => l.operator));
  if (ops.length) out.push(t("tuberias.operator", { list: ops.map(esc).join(", ") }));
  const dia = distinct(lines.map((l) => l.diameter));
  if (dia.length) out.push(t("tuberias.diameter", { list: dia.map(diameterText).join(", ") }));
  const bar = distinct(lines.map((l) => l.pressure_bar));
  if (bar.length) out.push(t("tuberias.pressure", { list: bar.map(plain).join(", ") }));
  if (lines.some((l) => l.transmission)) out.push(t("tuberias.transmission"));
  const cov = hit.sea ? null : coverageLine(doc, hit.kind); // the published totals are of the network on land
  out.push(`<span class="muted">${t("tuberias.osm")}${cov ? ` ${cov}` : ""}</span>`);
  return out.join("<br>");
}

/** The tooltip of an LNG terminal or an international connection (HTML; data escaped). */
export function siteTip(doc, it) {
  const out = [`<b>${esc(it.name)}</b>`];
  const cite = `<span class="muted">${esc(doc.vintage?.capacity || "")}</span>`;
  if (it.site === "terminal") {
    out.push(it.gwh_d == null ? t("tuberias.noCapacity")
      : t("tuberias.terminal.capacity", { gwh: gwh(it.gwh_d), period: period(it.since, it.until) }));
    return [...out, cite].join("<br>");
  }
  const parts = [];
  for (const dir of ["entry", "exit"]) {
    if (it[`${dir}_gwh_d`] != null) {
      parts.push(t(`tuberias.ip.${dir}`, { gwh: gwh(it[`${dir}_gwh_d`]), period: period(it[`${dir}_since`], it[`${dir}_until`]) }));
    }
  }
  if (!parts.length) out.push(t("tuberias.noCapacity"));
  else if (it.vip) {
    const others = it.vip.with.map((id) => doc.interconnections.find((x) => x.id === id)?.place).filter(Boolean);
    out.push(t("tuberias.ip.vip", { vip: esc(it.vip.name), with: others.map(esc).join(", "), list: parts.join(" · ") }));
  } else out.push(t("tuberias.ip.own", { list: parts.join(" · ") }));
  return [...out, cite].join("<br>");
}

/** The terminals and connections as one list of sites for drawing and hit tests: {site, …the data item}. */
export const sites = (doc) => [...(doc.terminals || []).map((x) => ({ site: "terminal", ...x })),
                               ...(doc.interconnections || []).map((x) => ({ site: "ip", ...x }))];

/** How the layer is made, for the note under its switch (HTML; data escaped): the rules of tuberias.json and the
 * published lengths OSM is measured against, each with a link to its document. */
export function howHtml(doc) {
  const rules = ["pipes", "capacity", "coverage"].map((k) => doc.rules?.[k]).filter(Boolean);
  const refs = (doc.coverage?.reference || []).map((r) => `<li>${esc(r.what)}: ${plain(r.km)} km. `
    + `<a href="${esc(r.url)}" target="_blank" rel="noopener">${esc(r.source)}</a></li>`);
  return rules.map((x) => `<p>${esc(x)}</p>`).join("") + (refs.length ? `<ul>${refs.join("")}</ul>` : "");
}
