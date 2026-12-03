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
 *  deadline for good quantitative status (full and short), the confidence of the assessment (full and short), km² and
 *  the hexes where it counts (none when it covers a quarter of no hex). */
export function bodyRows(doc) {
  const cells = bodyCells(doc);
  return (doc?.bodies || []).flatMap((b, i) => (quantPoor(b) ? [{
    key: b.code, name: b.name, sub: doc.districts?.[b.district] ?? b.district, district: b.district,
    chemPoor: b.chem === POOR, chem: t(`adv.land.aquifers.status.${b.chem}`),
    target: t(`adv.land.aquifers.target.${b.quant_target}`), targetShort: t(`adv.land.aquifers.targetShort.${b.quant_target}`),
    conf: b.quant_conf, confText: t(`adv.land.aquifers.conf.${b.quant_conf}`),
    confShort: t(`adv.land.aquifers.confShort.${b.quant_conf}`), km2: b.km2, cells: cells.get(i) || [],
  }] : [])).sort((a, b) => b.km2 - a.km2 || a.name.localeCompare(b.name));
}

/** What the table's note says beyond its fixed text: the rows without a confidence («Sin información»), the district
 *  with most of them (its count, and how many of all its bodies have none, of all of them), and the rows that count
 *  on no hex. */
export function tableFacts(doc, rows) {
  const unknown = rows.filter((r) => r.conf === 0);
  const by = new Map();
  for (const r of unknown) by.set(r.district, (by.get(r.district) || 0) + 1);
  const [code, n] = [...by].sort((a, b) => b[1] - a[1] || String(a[0]).localeCompare(String(b[0])))[0] || [];
  const all = (doc?.bodies || []).filter((b) => b.district === code);
  return {
    unknown: unknown.length, of: rows.length, noHex: rows.filter((r) => !r.cells.length).length,
    top: code == null ? null : { code, label: doc.districts?.[code] ?? code, n, unknownAll: all.filter((b) => b.quant_conf === 0).length, of: all.length },
  };
}

/** One line with everything a row holds, in full: it sits under the table for the row hovered, tapped or pinned, so
 *  a phone (no hover, the confidence column hidden) reads the same as a desktop's tooltips. */
export function rowDetail(r) {
  return t("adv.land.aquifers.detail", { name: r.name, district: r.sub, chem: r.chem, target: r.target, conf: r.confText,
    km2: int(Math.round(r.km2)) }) + (r.cells.length ? "" : ` ${t("adv.land.aquifers.detailNoHex")}`);
}

/** The pinned row's key after a click on `row`: a row with hexes pins, or unpins when it is the pinned one; a row
 *  without hexes leaves the pin as it was. */
export function nextPin(pinned, row) {
  if (!row?.cells?.length) return pinned;
  return row.key !== pinned ? row.key : null;
}

/** The section note under the table, from tableFacts: fixed text, the confidence sentence when some row lacks one, the
 *  rows on no hex when there are any, and how to see a row on the map. */
export function tableNote(f) {
  const parts = [t("adv.land.aquifers.tableNote")];
  if (f.unknown) {
    parts.push(t("adv.land.aquifers.unknown", { n: f.unknown, nTxt: int(f.unknown), of: int(f.of) }));
    if (f.top && f.top.n > 1) {
      const all = f.top.unknownAll === f.top.of;
      parts.push(t(all ? "adv.land.aquifers.unknownAll" : "adv.land.aquifers.unknownTop",
        { n: f.top.n, nTxt: int(f.top.n), district: f.top.label, of: int(f.top.of) }));
    }
  }
  if (f.noHex) parts.push(t("adv.land.aquifers.noHex", { n: f.noHex, nTxt: int(f.noHex) }));
  parts.push(t("adv.land.aquifers.tableHover"));
  return parts.join(" ");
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
  body.insertAdjacentHTML("beforeend", `<p class="adv-note">${esc(t("adv.land.aquifers.landShareNote"))}</p>`);
  const b = lensButton(app, LENS, t("adv.land.aquifers.lens"));
  if (b) {
    const row = document.createElement("div");
    row.className = "adv-row";
    row.appendChild(b);
    body.appendChild(row);
  }

  // --- districts ------------------------------------------------------------------------------------------------
  // Only the districts with some body in poor quantitative status get a bar; the rest go in one line under the bars.
  const dRows = districtRows(doc);
  const none = dRows.filter((r) => !r.poor).map((r) => r.label).sort((a, b) => String(a).localeCompare(String(b), lang()));
  const dBody = section(host, { title: t("adv.land.aquifers.distTitle"), note: esc(t("adv.land.aquifers.distNote")) });
  barList(dBody, { rows: dRows.filter((r) => r.poor).map((r) => ({ ...r, color: color("cuantitativo") })), rank: true,
    compact: true, ariaLabel: t("adv.land.aquifers.distTitle") });
  if (none.length) dBody.insertAdjacentHTML("beforeend", `<p class="adv-note">${esc(t("adv.land.aquifers.distNone", {
    names: new Intl.ListFormat(lang(), { type: "conjunction" }).format(none) }))}</p>`);

  // --- the bodies in poor quantitative status ---------------------------------------------------------------------
  const rows = bodyRows(doc);
  const tBody = section(host, { title: t("adv.land.aquifers.tableTitle"), note: esc(tableNote(tableFacts(doc, rows))) });
  const tableHost = document.createElement("div");
  tBody.appendChild(tableHost);
  const detail = document.createElement("p");
  detail.className = "adv-note";
  detail.setAttribute("aria-live", "polite");
  const byKey = new Map(rows.map((r) => [r.key, r]));
  const showDetail = (r) => { const d = r || byKey.get(pinned); detail.textContent = d ? rowDetail(d) : t("adv.land.aquifers.detailHint"); };
  const mark = (r) => ({ cells: new Set(r.cells), dimOthers: true, label: r.name, color: color("cuantitativo") });
  let pinned = null; // a clicked body stays lit until it is clicked again
  const table = createTable(tableHost, {
    caption: t("adv.land.aquifers.tableTitle"), rank: true, maxHeight: 340, rows,
    search: t("adv.land.aquifers.search"),
    // The name takes the width and wraps to two lines; the district goes in its tooltip. The other cells are short
    // codes the note explains, with the full text in their tooltip. A body on no hex reads dimmed.
    rowH: 34,
    columns: [
      { key: "name", label: t("adv.land.aquifers.colBody"), value: (r) => r.name, align: "l", width: "minmax(0,1fr)",
        html: (r) => `<span class="aq-name${r.cells.length ? "" : " off"}">${esc(r.name)}</span>`,
        tip: (r) => [r.name, r.sub, r.cells.length ? null : t("adv.land.aquifers.noHexTip")].filter(Boolean).join(", ") },
      { key: "chem", label: t("adv.land.aquifers.colChem"), short: esc(t("adv.land.aquifers.colChemShort")), value: (r) => r.chem,
        align: "l", width: "36px", tip: (r) => `${t("adv.land.aquifers.colChem")}: ${r.chem}`,
        html: (r) => `<span class="aq-dot${r.chemPoor ? "" : " ok"}" role="img" aria-label="${esc(r.chem)}" style="--dc:${esc(color("quimico") || "currentColor")}"></span>` },
      { key: "target", label: t("adv.land.aquifers.colTarget"), short: esc(t("adv.land.aquifers.colTargetShort")), value: (r) => r.target,
        text: (r) => r.targetShort, tip: (r) => r.target, align: "l", width: "44px" },
      { key: "conf", label: t("adv.land.aquifers.colConf"), short: esc(t("adv.land.aquifers.colConfShort")), value: (r) => r.conf,
        text: (r) => r.confShort, tip: (r) => `${t("adv.land.aquifers.colConf")}: ${r.confText}`, align: "l", width: "44px",
        hideBelow: 380 },
      { key: "km2", label: t("adv.land.aquifers.colKm2"), value: (r) => r.km2, text: (r) => int(Math.round(r.km2)), align: "r", width: "50px" },
    ],
    sort: { key: "km2", dir: "desc" },
    onHover: (r) => { link.hover(r && r.cells.length ? mark(r) : null); showDetail(r); },
    onClick: (r) => {
      const next = nextPin(pinned, r);
      showDetail(r);
      if (next === pinned) return; // a row without hexes: the pin stays
      pinned = next;
      table.setSelected(pinned ? new Set([pinned]) : null);
      link.base(pinned ? mark(r) : null, { frame: !!pinned });
    },
  });

  tBody.appendChild(detail);
  showDetail(null);

  host.insertAdjacentHTML("beforeend", sourcesHtml(data, [SOURCE], [
    t("adv.land.aquifers.c1"), t("adv.land.aquifers.c2"),
  ]));
}
