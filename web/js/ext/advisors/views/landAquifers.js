// Land advisor, "Groundwater" section (Spain; acuiferos.json from pipeline/build/spain_acuiferos.py, DECISIONS
// E386): the groundwater bodies in poor quantitative and chemical status, each district's share of bodies in poor
// quantitative status, and a table of those bodies with the plans' deadline and confidence. The same file feeds the
// lens's tooltip (A136), so opening both costs one request. Nothing shows on a map without the file.
import { esc } from "../core/util.js";
import { pct, int } from "../core/fmt.js";
import { barList } from "../core/charts.js";
import { createTable } from "../core/table.js";
import { section, tiles, lensButton, sourcesHtml } from "../core/view.js";
import { t, lang } from "../../../i18n.js";
import { country } from "../../../app/country.js";

const FILE = "acuiferos";
const LENS = "acuiferos";
const SOURCE = "miteco_masas_subterraneas";
const POOR = "malo";

const quantPoor = (b) => b.quant === POOR;

/** Bar rows of the districts by their bodies in poor quantitative status (n of the district's bodies), most first;
 *  ties by share, then name. */
export function districtRows(doc) {
  const by = new Map();
  for (const b of doc?.bodies || []) {
    const d = by.get(b.district) || { poor: 0, of: 0 };
    d.of += 1;
    if (quantPoor(b)) d.poor += 1;
    by.set(b.district, d);
  }
  return [...by].map(([code, d]) => ({
    key: code, label: doc.districts?.[code] ?? code, value: d.poor, poor: d.poor, of: d.of, share: d.poor / d.of,
    text: t("adv.land.aquifers.ofBodies", { n: int(d.poor), of: int(d.of) }),
  })).sort((a, b) => b.poor - a.poor || b.share - a.share || String(a.label).localeCompare(String(b.label)));
}

/** The cells where each body counts (index of `bodies` → [cell]), from the file's labels. */
export function bodyCells(doc) {
  const cells = new Map();
  (doc?.labels || []).forEach((ls, c) => { for (const i of ls || []) (cells.get(i) || cells.set(i, []).get(i)).push(c); });
  return cells;
}

/** Table rows of the bodies in poor quantitative status, largest first: name, district (`sub`), chemical status, the plan's
 *  deadline for good quantitative status, the confidence of the assessment, km² and the hexes where it counts. */
export function bodyRows(doc) {
  const cells = bodyCells(doc);
  return (doc?.bodies || []).flatMap((b, i) => (quantPoor(b) ? [{
    key: b.code, name: b.name, sub: doc.districts?.[b.district] ?? b.district,
    chem: t(`adv.land.aquifers.status.${b.chem}`), target: t(`adv.land.aquifers.target.${b.quant_target}`),
    conf: b.quant_conf, confText: t(`adv.land.aquifers.conf.${b.quant_conf}`), km2: b.km2, cells: cells.get(i) || [],
  }] : [])).sort((a, b) => b.km2 - a.km2 || a.name.localeCompare(b.name));
}

/** The headline figures: bodies in poor quantitative and chemical status of all bodies, and the land hexes whose
 *  category has poor quantitative status (2 or 3), of the land hexes (`owner` ≥ 0). */
export function headline(doc, owner) {
  const bodies = doc?.bodies || [];
  const land = (owner || []).filter((o) => o >= 0).length;
  const quantHexes = (doc?.labels || []).filter((ls, c) => owner?.[c] >= 0 && ls?.some((i) => quantPoor(bodies[i]))).length;
  return {
    quant: bodies.filter(quantPoor).length, chem: bodies.filter((b) => b.chem === POOR).length, of: bodies.length,
    quantHexes, land, share: land ? quantHexes / land : null,
  };
}

export async function mountAquifers(ctx) {
  const { app, el } = ctx;
  if (!country().data?.includes(FILE)) return; // only maps with the file
  const host = document.createElement("div"); // keeps the section's place while the file loads
  el.appendChild(host);
  const doc = await app.loadData(FILE).catch(() => null);
  try {
    if (!Array.isArray(doc?.bodies) || !Array.isArray(doc?.labels)) throw new Error(`${FILE}.json without bodies or labels`);
    render(ctx, host, doc);
  } catch (e) {
    console.warn("land advisor: no groundwater section", e);
    host.remove();
  }
}

function render({ app, data, link }, host, doc) {
  const lens = app.lensById?.get(LENS);
  const color = (id) => lens?.categories?.find((c) => c.id === id)?.color;
  const h = headline(doc, app.w.raw.owner);
  const body = section(host, { title: t("adv.land.aquifers.title"), kicker: t("adv.land.aquifers.kicker", { plan: doc.plan }),
    note: esc(t("adv.land.aquifers.note")) });
  body.insertAdjacentHTML("beforeend", tiles([
    { label: t("adv.land.aquifers.quant"), value: int(h.quant), sub: t("adv.land.aquifers.ofAll", { of: int(h.of) }), color: color("cuantitativo") },
    { label: t("adv.land.aquifers.chem"), value: int(h.chem), sub: t("adv.land.aquifers.ofAll", { of: int(h.of) }), color: color("quimico") },
    { label: t("adv.land.aquifers.landShare"), value: pct(h.share, 0), sub: t("adv.land.aquifers.landShareSub", { n: int(h.quantHexes), of: int(h.land) }), color: color("cuantitativo") },
  ]));
  const b = lensButton(app, LENS, t("adv.land.aquifers.lens"));
  if (b) {
    const row = document.createElement("div");
    row.className = "adv-row";
    row.appendChild(b);
    body.appendChild(row);
  }

  // --- districts ------------------------------------------------------------------------------------------------
  const dBody = section(host, { title: t("adv.land.aquifers.distTitle"), note: esc(t("adv.land.aquifers.distNote")) });
  barList(dBody, { rows: districtRows(doc).map((r) => ({ ...r, color: color("cuantitativo") })), rank: true, compact: true,
    ariaLabel: t("adv.land.aquifers.distTitle") });

  // --- the bodies in poor quantitative status ---------------------------------------------------------------------
  const rows = bodyRows(doc);
  const unknown = rows.filter((r) => r.conf === 0);
  const named = unknown.slice(0, 2).map((r) => r.name);
  const tBody = section(host, { title: t("adv.land.aquifers.tableTitle"), note: esc(t("adv.land.aquifers.tableNote", {
    n: int(unknown.length), of: int(rows.length), names: new Intl.ListFormat(lang(), { type: "conjunction" }).format(named),
  })) });
  const tableHost = document.createElement("div");
  tBody.appendChild(tableHost);
  const mark = (r) => ({ cells: new Set(r.cells), dimOthers: true, label: r.name, color: color("cuantitativo") });
  let pinned = null; // a clicked body stays lit until it is clicked again
  const table = createTable(tableHost, {
    caption: t("adv.land.aquifers.tableTitle"), rank: true, maxHeight: 340, rows,
    search: t("adv.land.aquifers.search"),
    // The district goes in the name's tooltip ("name, district"): six columns do not fit the panel.
    columns: [
      { key: "name", label: t("adv.land.aquifers.colBody"), value: (r) => r.name, text: (r) => r.name, align: "l", width: "1.7fr" },
      { key: "chem", label: t("adv.land.aquifers.colChem"), value: (r) => r.chem, text: (r) => r.chem, align: "l", width: "64px" },
      { key: "target", label: t("adv.land.aquifers.colTarget"), value: (r) => r.target, text: (r) => r.target, align: "l", width: "1.1fr" },
      { key: "conf", label: t("adv.land.aquifers.colConf"), value: (r) => r.conf, text: (r) => r.confText, align: "l", width: "1fr" },
      { key: "km2", label: t("adv.land.aquifers.colKm2"), value: (r) => r.km2, text: (r) => int(Math.round(r.km2)), align: "r", width: "56px" },
    ],
    sort: { key: "km2", dir: "desc" },
    onHover: (r) => link.hover(r && r.cells.length ? mark(r) : null),
    onClick: (r) => {
      pinned = r && r.key !== pinned && r.cells.length ? r.key : null;
      table.setSelected(pinned ? new Set([pinned]) : null);
      link.base(pinned ? mark(r) : null, { frame: !!pinned });
    },
  });

  host.insertAdjacentHTML("beforeend", sourcesHtml(data, [SOURCE], [
    t("adv.land.aquifers.c1"), t("adv.land.aquifers.c2"),
  ]));
}
