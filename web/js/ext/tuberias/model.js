// The rules of the pipelines layer that need no canvas (ext/tuberias/index.js draws; tests/test_tuberias_js.py runs this
// in node): the side each kind of pipe is drawn on, the hit tests and the tooltip texts. tuberias.json is described
// in docs/DATA_CONTRACTS.md.
import { t } from "../../i18n.js";
import { esc, fixed, longDate, plain } from "../../format.js";
import { linkIndex, segDist } from "../layers/links.js";

export const GAS = 0, OIL = 1;
export const LAND = 0, SEA = 1; // the piece classes of each kind
const GAS_SIDE = -0.16, OIL_FAR = -0.3; // in hex radii; rail runs at +0.2 (render/art/improvements.js)
const NAMES = 3; // line names a tooltip lists at most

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

/** Where a link is drawn: its two hex centres shifted sideways as buildPieces shifts them (one fixed side of the
 * line, the same from either end). */
function drawnEnds(grid, it, off) {
  const ax = grid.cx(it.a), ay = grid.cy(it.a), bx = grid.cx(it.b), by = grid.cy(it.b);
  const len = Math.hypot(bx - ax, by - ay) || 1;
  let px = -(by - ay) / len, py = (bx - ax) / len;
  if (py + 0.3 * px < 0) { px = -px; py = -py; }
  const k = off(it.a, it.b);
  return [ax + k * px, ay + k * py, bx + k * px, by + k * py];
}

/** The link drawn within a few css px of (x, y) (world km), the nearest, among the links of the pointer's hex and its
 * neighbours; `off` = offsets(doc, R), `width(Rpx)` the drawn width in css px. */
export function hitPipe(index, grid, off, x, y, Rpx, width) {
  const cell = grid.cellAt(x, y);
  if (cell < 0) return null;
  const s = Rpx / grid.R, tol = (width(Rpx) / 2 + 3) / s;
  let best = null, bestD = Infinity;
  for (let d = -1; d < 6; d++) {
    const c = d < 0 ? cell : grid.neighbour(cell, d);
    for (const it of index.get(c) || []) {
      const d2 = segDist(x, y, ...drawnEnds(grid, it, it.kind === GAS ? off.gas : off.oil));
      if (d2 <= tol && d2 < bestD) { best = it; bestD = d2; }
    }
  }
  return best;
}

/** The site (terminal or connection) whose glyph holds (x, y), or null; `size(Rpx)` the glyph width in css px. */
export function hitSite(sites, x, y, Rpx, R, size) {
  const r = (size(Rpx) / 2 + 2) / (Rpx / R);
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
const isoDate = (iso) => {
  const [y, m, d] = String(iso).split("-").map(Number);
  return longDate(y, m, d);
};
const gwh = (x) => fixed(x, 1);

/** The share OSM holds of a published length, as a footer sentence; null without the figures. */
function coverageLine(doc, kind) {
  const c = doc.coverage, ref = c?.reference || [];
  if (!c) return null;
  if (kind === GAS && ref[0]) return t("tuberias.coverage.gas", { pct: Math.round((100 * c.gas_land_km) / ref[0].km), km: plain(ref[0].km) });
  if (kind === OIL && ref[2]) return t("tuberias.coverage.oil", { pct: Math.round((100 * c.oil_exolum_land_km) / ref[2].km), km: plain(ref[2].km) });
  return null;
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
  const ops = distinct(lines.map((l) => l.operator));
  if (ops.length) out.push(t("tuberias.operator", { list: ops.map(esc).join(", ") }));
  const dia = distinct(lines.map((l) => l.diameter));
  if (dia.length) out.push(t("tuberias.diameter", { list: dia.map(diameterText).join(", ") }));
  const bar = distinct(lines.map((l) => l.pressure_bar));
  if (bar.length) out.push(t("tuberias.pressure", { list: bar.map(plain).join(", ") }));
  if (lines.some((l) => l.transmission)) out.push(t("tuberias.transmission"));
  const cov = coverageLine(doc, hit.kind);
  out.push(`<span class="muted">${t("tuberias.osm")}${cov ? ` ${cov}` : ""}</span>`);
  return out.join("<br>");
}

/** The tooltip of an LNG terminal or an international connection (HTML; data escaped). */
export function siteTip(doc, it) {
  const out = [`<b>${esc(it.name)}</b>`];
  const cite = `<span class="muted">${esc(doc.vintage?.capacity || "")}</span>`;
  if (it.site === "terminal") {
    out.push(it.gwh_d == null ? t("tuberias.noCapacity")
      : t("tuberias.terminal.capacity", { gwh: gwh(it.gwh_d), since: isoDate(it.since) }));
    return [...out, cite].join("<br>");
  }
  const parts = [];
  if (it.entry_gwh_d != null) parts.push(t("tuberias.ip.entry", { gwh: gwh(it.entry_gwh_d), since: isoDate(it.entry_since) }));
  if (it.exit_gwh_d != null) parts.push(t("tuberias.ip.exit", { gwh: gwh(it.exit_gwh_d), since: isoDate(it.exit_since) }));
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
