// Land advisor, "Water scarcity" section (Spain; escasez.json from pipeline/build/spain_escasez.py, DECISIONS E420):
// the units in Emergencia and Alerta in the latest month of MITECO's report, one sentence on the hovered hex's unit,
// and the button to the lens. The lens reads the same file through the same cached loadData, so opening both costs
// one request (A136). Nothing shows on a map without the file. Copy as A128/A129: one rounded figure per sentence.
import { esc } from "../core/util.js";
import { int } from "../core/fmt.js";
import { createTable } from "../core/table.js";
import { section, tiles, lensButton, sourcesHtml } from "../core/view.js";
import { t, lang } from "../../../i18n.js";
import { country } from "../../../app/country.js";
import { monthText } from "../../trabajo/series.js";
import * as M from "../../escasez/model.js";

const FILE = "escasez";
const SOURCE = "miteco_escasez";

/** The section's figures for the latest month: {k, month, e, a, rows (Emergencia, then Alerta)}. */
export function summary(doc) {
  const k = doc.months.length - 1;
  const n = M.tally(doc, k);
  return { k, month: doc.months[k], e: n[M.EMERGENCIA], a: n[M.ALERTA], rows: M.worst(doc, k) };
}

/** The section's sentences: the headline and, with units in Alerta, the second line (the month is the kicker's). */
export function sentences(s) {
  if (!s.e && !s.a) return [t("adv.land.scarcity.none")];
  return [t("adv.land.scarcity.headline", { n: int(s.e) }), ...(s.a ? [t("adv.land.scarcity.alert", { n: int(s.a) })] : [])];
}

/** The sentence on the unit of hex `cell` in month k, or "" off every unit or without a scenario. The map has no
 *  boundary between the parts of a unit the 2026 plans split, so the sentence names the polygon and gives its most
 *  severe part (M.tip sorts them) with that part's own scenario and months. */
export function hereSentence(doc, unitOf, cell, k) {
  const u = cell >= 0 ? unitOf[cell] : -1;
  if (u < 0) return "";
  const f = M.tip(doc, u, k);
  const r = f.parts[0] ?? f;
  if (r.scenario == null) return "";
  const said = { scenario: doc.categories[r.scenario].name,
    months: t(r.atLeast ? "escasez.monthsAtLeast" : "escasez.months", { n: int(r.months) }) };
  return f.parts.length ? t("adv.land.scarcity.hereSplit", { name: f.name, part: r.name, ...said })
    : t("adv.land.scarcity.here", { name: r.name, ...said });
}

/** The sentence on the listed units that paint no hex (smaller than half a hex), or "". */
export function noHexSentence(doc, rows) {
  const names = rows.filter((r) => !doc.units[r.u].hexes).map((r) => r.name);
  return names.length ? t("adv.land.scarcity.noHex", { n: names.length,
    names: new Intl.ListFormat(lang(), { type: "conjunction" }).format(names) }) : "";
}

export async function mountScarcity(ctx) {
  const { app, el } = ctx;
  if (!country().data?.includes(FILE)) return; // only maps with the file
  const host = document.createElement("div"); // keeps the section's place while the file loads
  el.appendChild(host);
  const doc = await app.loadData(FILE).catch(() => null);
  try {
    if (!Array.isArray(doc?.months) || !Array.isArray(doc?.units)) throw new Error(`${FILE}.json without months or units`);
    render(ctx, host, doc);
  } catch (e) {
    console.warn("land advisor: no water scarcity section", e);
    host.remove();
  }
}

function render(ctx, host, doc) {
  const { app, data, link } = ctx;
  const s = summary(doc);
  const color = (k) => doc.categories[k].color;
  const body = section(host, { title: t("adv.land.scarcity.title"), note: t("adv.land.scarcity.note"),
    kicker: t("adv.land.scarcity.kicker", { month: monthText(s.month, country().locale) }) });
  body.insertAdjacentHTML("beforeend", tiles([
    { label: doc.categories[M.EMERGENCIA].name, value: int(s.e), color: color(M.EMERGENCIA) },
    { label: doc.categories[M.ALERTA].name, value: int(s.a), color: color(M.ALERTA) },
  ]));
  body.insertAdjacentHTML("beforeend", sentences(s).map((x) => `<p class="adv-note">${esc(x)}</p>`).join(""));
  const here = document.createElement("p");
  here.className = "adv-note";
  here.setAttribute("aria-live", "polite");
  body.appendChild(here);
  const b = lensButton(app, FILE, t("adv.land.scarcity.lens"));
  if (b) {
    const row = document.createElement("div");
    row.className = "adv-row";
    row.appendChild(b);
    body.appendChild(row);
  }
  const unitOf = M.unitIndex(doc, app.w.grid.size);
  // Through the advisor's lifecycle (ctx.on): the listener goes when the view closes.
  if (host.isConnected) ctx.on("hover", (h) => { here.textContent = hereSentence(doc, unitOf, h?.cell ?? -1, s.k); });
  if (s.rows.length) {
    const tableHost = document.createElement("div");
    body.appendChild(tableHost);
    // A unit smaller than half a hex paints none: its row is greyed and lights nothing (noHexSentence says why).
    const mark = (r) => (doc.units[r.u].hexes
      ? { cells: new Set(M.cellsOf(unitOf, r.u)), dimOthers: true, label: r.name, color: color(r.scenario) } : null);
    createTable(tableHost, {
      caption: t("adv.land.scarcity.title"), maxHeight: 300, rowH: 34,
      rows: s.rows.map((r) => ({ ...r, key: `${doc.units[r.u].code}:${r.part?.code ?? ""}`, district: doc.districts[doc.units[r.u].district] })),
      columns: [
        { key: "name", label: t("adv.land.scarcity.col.unit"), value: (r) => r.name, align: "l", width: "minmax(0,1fr)",
          tip: (r) => `${r.name}, ${r.district}`,
          html: (r) => (doc.units[r.u].hexes ? esc(r.name) : `<span class="muted">${esc(r.name)}</span>`) },
        { key: "scenario", label: t("adv.land.scarcity.col.scenario"), value: (r) => r.scenario, align: "l", width: "92px",
          html: (r) => `<span class="dot" style="background:${esc(color(r.scenario))}"></span>${esc(doc.categories[r.scenario].name)}` },
        { key: "months", label: t("adv.land.scarcity.col.months"), value: (r) => r.months,
          text: (r) => (r.atLeast ? `≥${int(r.months)}` : int(r.months)), align: "r", width: "56px" },
      ],
      sort: { key: "scenario", dir: "desc" },
      onHover: (r) => link.hover(r ? mark(r) : null),
      onClick: (r) => { const m = mark(r); if (m) link.base(m, { frame: true }); },
    });
    const off = noHexSentence(doc, s.rows);
    if (off) body.insertAdjacentHTML("beforeend", `<p class="adv-note">${esc(off)}</p>`);
  }
  host.insertAdjacentHTML("beforeend", sourcesHtml(data, [SOURCE], [esc(doc.note)]));
}
