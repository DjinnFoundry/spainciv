// Night noise: the share of each hex where the official strategic noise maps give 55 dB or more at night, on a map
// whose data has ruido.json (Spain; pipeline/build/spain_ruido.py, DECISIONS A398, E707-E709).
//
//   lens "ruido" in the hazards group, after the bathing waters (or the air lenses): each land hex takes the step of
//     its share (a convention of this map, M.LOWER); a hex no map reaches has no value, a mapped hex without 55 dB is
//     0. Its tooltip gives the exact share, the source covering most of it and the units whose maps reach it, each
//     with its own official count of people (never added up), three at most and then «y n más»
//   mode "ruido" (app/lensPanel.js): what the maps cover, the rules, the units by kind and name (a click flies to the
//     hexes of one), a fold with the exact figures by band and the author of each map, and «Sin mapa»
//   URL hash: #lens=ruido&ruido=<unit key> (a unit the panel flew to)
// ruido.json loads the first time the lens opens. Its values swap in through refreshLens() only: no layer of its own,
// so A18 and A26 stay intact. The rules live in model.js.
import { country } from "../../app/country.js";
import { flyToCells } from "../../app/flyToCells.js";
import { lensPanel, panelHead, panelKey } from "../../app/lensPanel.js";
import { t } from "../../i18n.js";
import { esc, int } from "../../format.js";
import * as M from "./model.js";

const FILE = "ruido";
const MODE = "ruido";
const LENS_ID = "ruido";
const KEY = "ruido";
const SOURCE = "sica_ruido";
const FLY_SCALE = 2.4; // css px per km at most when a unit flies into view

export function install(app) {
  if (!country().data?.includes(FILE)) return;
  const { w } = app;
  const n = w.grid.size;
  const owner = w.raw.owner;
  const anchor = app.lensById.get("aguas_bano") ?? app.lensById.get("aire_o3") ?? app.lensById.get("wildfires");
  const lens = {
    id: LENS_ID, group: anchor?.group ?? "hazards", name: t("ruido.lens"), emoji: "🌙",
    format: "category", scale: "linear", domain: [0, M.COLORS.length - 1], higher_is: "bad", unit: "",
    source: SOURCE, touch_details: true, description: t("ruido.loading"),
    categories: M.COLORS.map((color, k) => ({ id: `s${k}`, name: t(`ruido.step.${k}`), color })), ramp: M.COLORS,
    values: new Array(n).fill(null), null_label: t("ruido.loading"),
  };
  app.addLens(lens, { after: anchor?.id });
  const ours = () => app.state.lens === lens;

  let doc = null, mapped = new Set(), picked = null, wanted = null, token = 0, mark = null;
  const provinces = new Map(w.raw.states.map((st) => [st.fips, st.name]));
  const province = (code) => provinces.get(code) ?? code;
  const people = M.people;
  const unitName = (u) => M.unitName(u, province);
  const unitLine = (u) => M.unitLine(u, province);

  // --- the lens ----------------------------------------------------------------------------------------------------
  lens.tip = (i) => {
    if (!doc || owner[i] < 0) return null;
    const cell = doc.cells[i];
    if (!cell) return mapped.has(i) ? t("ruido.tip.quiet") : t("ruido.tip.none");
    const { shown, more } = M.hexUnits(doc, i);
    const src = M.mainSource(cell);
    return [M.shareLine(cell.share) + (src ? ` ${t(`ruido.tip.mostly.${src}`)}` : ""),
      ...shown.map(unitLine), more ? t("ruido.tip.more", { n: more }) : null];
  };

  function paint() {
    Object.assign(lens, { values: M.hexValues(doc, n, owner), null_label: t("ruido.none"), description: doc.description,
                          note: t("ruido.note") });
    if (ours()) app.refreshLens();
  }

  // --- the panel ---------------------------------------------------------------------------------------------------
  const message = (dock, key) => {
    dock.innerHTML = `${panelHead(t("ruido.panel"), t("ruido.close"))}<p class="muted">${esc(t(key))}</p>`;
  };
  const panel = lensPanel(app, lens, {
    mode: MODE, label: t("ruido.panel"),
    open(dock) {
      message(dock, "ruido.loading");
      load(++token);
    },
    close() {
      token++;
      unmark();
      picked = null;
      wanted = null;
    },
  });

  async function load(my) {
    const data = doc || await app.loadData(FILE).catch(() => null);
    if (my !== token) return;
    if (!data?.units || !data.cells) {
      Object.assign(lens, { description: t("ruido.loadError"), null_label: t("ruido.loadError") });
      if (ours()) app.refreshLens();
      return message(panel.dock, "ruido.loadError");
    }
    if (!doc) {
      doc = data;
      mapped = new Set(doc.mapped);
      paint();
    }
    render();
    if (wanted) fly(wanted, false);
    wanted = null;
  }

  app.hash.register(KEY, {
    get() {
      if (!panel.dock) return null;
      return doc ? picked : wanted;
    },
    set(v) {
      const lid = app.hash.value("lens");
      if (lid !== LENS_ID && (lid != null || v == null)) return;
      if (!doc) wanted = v;
      if (app.mode !== MODE) app.setMode(MODE);
      if (doc && v) fly(v, false);
    },
  });

  function unmark() {
    if (mark && app.state.highlight === mark) app.setHighlight(null);
    mark = null;
  }
  function fly(key, hash = true) {
    const u = M.unitByKey(doc, key);
    if (!u?.cells.length) return;
    unmark();
    picked = key;
    mark = flyToCells(app, u.cells, FLY_SCALE);
    if (!hash) return render(); // a link: the panel opens the unit's group and marks its row
    current();
    app.hash.update();
  }
  // The picked unit's row: marked and in view.
  function current() {
    panel.dock?.querySelectorAll("[data-unit]").forEach((b) => {
      if (b.dataset.unit !== picked) return b.removeAttribute("aria-current");
      b.setAttribute("aria-current", "true");
      b.scrollIntoView?.({ block: "nearest" });
    });
  }

  // --- the dock ----------------------------------------------------------------------------------------------------
  function render() {
    const dock = panel.dock;
    if (!dock || !doc) return;
    const loc = country().locale;
    const value = (u) => (u.people_55 == null ? t("ruido.noFigure") : t("ruido.people", { n: people(u) }));
    // A unit without a hex (no contour at all, or contours only on hexes off the map) has no button: nothing to fly to.
    const row = (u, label) => (u.cells.length
      ? `<li><button type="button" class="wk-row" data-unit="${esc(u.key)}" title="${esc(t(u.near ? "ruido.flyNear" : "ruido.flyTo"))}"${u.key === picked ? ' aria-current="true"' : ""}>
      <span class="wk-name">${esc(label)}</span><span class="wk-val">${esc(value(u))}</span></button></li>`
      : `<li class="wk-row wk-fixed"><span class="wk-name">${esc(label)} <span class="muted">· ${esc(t("ruido.noHex"))}</span></span>
      <span class="wk-val">${esc(value(u))}</span></li>`);
    const groups = M.KINDS.map((kind) => {
      const list = M.ofKind(doc, kind, loc);
      const names = M.labels(list, province);
      return list.length ? `<details class="mu-details"${list.some((u) => u.key === picked) ? " open" : ""}><summary>${esc(t(`ruido.kind.${kind}`, { n: list.length }))}</summary>
        <ol class="wk-list">${list.map((u, k) => row(u, names[k])).join("")}</ol></details>` : "";
    }).join("");
    const exact = M.rows(doc, loc).filter((u) => u.people).map((u) => `<li class="wk-row wk-fixed"><span class="wk-name">${esc(unitName(u))}
      <span class="muted">· ${esc(u.author)}</span></span><span class="wk-amt muted">${esc(t("ruido.fold.row", {
        a: int(u.people["5559"]), b: int(u.people["6064"]), c: int(u.people["6569"]), d: int(u.people["70"]) }))}</span></li>`).join("");
    const miss = doc.missing;
    const authorities = miss.authorities.map((a) => `${a.name} (${t(`ruido.kind.short.${a.kind}`)})`);
    const big = miss.big_municipalities.map((m) => m.name);
    dock.innerHTML = `
      ${panelHead(t("ruido.panel"), t("ruido.close"))}
      <p class="wk-big">${esc(t("ruido.coverage", { a: int(doc.coverage.agglomerations), b: int(doc.coverage.airports), c: int(doc.coverage.authorities) }))}</p>
      ${panelKey()}
      <p class="muted wk-note">${esc(doc.rules.missing)}</p>
      <p class="muted wk-note">${esc(doc.rules.units)}</p>
      <h3 class="wk-h3">${esc(t("ruido.units"))}</h3>
      ${groups}
      <h3 class="wk-h3">${esc(t("ruido.missing"))}</h3>
      <p>${esc(t("ruido.missing.agglomerations", { list: miss.agglomerations.join(", ") || "–" }))}</p>
      <p>${esc(t("ruido.missing.authorities", { list: authorities.join(", ") || "–" }))}</p>
      <p>${esc(t("ruido.missing.big", { list: big.join(", ") || "–", year: miss.padron_year }))}</p>
      ${miss.grown?.length ? `<p>${esc(t("ruido.missing.grown", { list: miss.grown.map((m) => m.name).join(", "), year: miss.grown[0].padron_year }))}</p>` : ""}
      <details class="mu-details">
        <summary>${esc(t("ruido.fold"))}</summary>
        <p class="muted wk-note">${esc(t("ruido.fold.columns"))}</p>
        <ol class="wk-list">${exact}</ol>
        <p class="muted wk-note">${esc(doc.rules.share)}</p>
        <p class="muted wk-note">${esc(doc.rules.threshold)}</p>
        <p class="muted wk-note">${esc(t("ruido.fold.skipped", { n: doc.skipped.length }))}</p>
      </details>
      <p class="muted wk-note">${t("ruido.source", { vintage: esc(doc.vintage), href: esc(doc.home) })}</p>`;
    dock.querySelectorAll("[data-unit]").forEach((b) => { b.onclick = () => fly(b.dataset.unit); });
    current();
    if (ours()) panel.updateKey(lens, lens.name);
  }
}
