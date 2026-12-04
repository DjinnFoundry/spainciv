// «Turistas del mes» and its panel «Turistas de cada mes», on a map whose data has turistas.json and whose lenses have
// «Turistas por vecino» (Spain; pipeline/build/spain_turistas.py, DECISIONS A379-A381, E689-E691).
//
//   lens "turistas_mes" right after "turistas", in its group: each hex takes the tourist trips of the month and tab
//     shown per resident (model.hexValues), on one log scale for every month and tab (turistas.json `domain`). The
//     tooltip adds the split between residents from other provinces and foreign visitors and the hex's peak month.
//   mode "turistas" (app/lensPanel.js): the fourth page of the month shared with the fiesta calendar, the climate and
//     the weddings (ext/month.js; bars: Spain's trips per day), the tabs All · From other provinces · From abroad, the
//     colour key on phones, the sentences (one rounded figure each, model.prose), the five municipalities with most
//     trips per resident (a click flies to one), the links to the other pages of the month and a fold with Spain's exact
//     figures, the trips INE hides, the rules and the sources.
//   URL hash: #lens=turistas_mes&mes=8&turistas=extranjero; all tourists, the default, is left out (A381)
// turistas.json loads the first time the panel opens. A new month or tab replaces the lens's `values` and repaints
// with refreshLens() only, so A18 and A26 stay intact. The rules live in model.js.
import { country } from "../../app/country.js";
import { flyToCells } from "../../app/flyToCells.js";
import { lensPanel, panelHead, panelKey } from "../../app/lensPanel.js";
import { lang, t } from "../../i18n.js";
import { esc, fixed, int, pct } from "../../format.js";
import { monthLinks, monthName as nameOf, monthState, monthStrip } from "../month.js";
import * as M from "./model.js";

const FILE = "turistas";
const MODE = "turistas";
const LENS_ID = "turistas_mes";
const AFTER = "turistas";
const KEY = "turistas";
const FLY_SCALE = 2; // css px per km at most when a municipality flies into view
const METHOD_PDF = "https://www.ine.es/experimental/turismo_moviles/exp_moviles_turismo_receptor.pdf";

export function install(app) {
  if (!country().data?.includes(FILE)) return;
  const annual = app.lensById.get(AFTER);
  if (!annual) return;
  const n = app.w.grid.size;
  const locale = () => country().locale;
  const monthName = (m) => nameOf(m, locale());
  const lens = {
    id: LENS_ID, group: annual.group, name: t("turistas.lens"), icon: annual.icon, emoji: "🗓️", format: "float",
    max_decimals: 2, scale: "log", domain: null, higher_is: "neutral", unit: t("turistas.unit"), source: annual.source,
    touch_details: true, description: t("turistas.desc"), note: t("turistas.note"), ramp: annual.ramp,
    values: new Array(n).fill(null), null_label: t("turistas.loading"),
  };
  app.addLens(lens, { after: AFTER });
  const ours = () => app.state.lens === lens;

  const ms = monthState(app);
  let doc = null, tab = "all", token = 0, el = {}, mark = null, slot = new Map();

  // --- the lens ----------------------------------------------------------------------------------------------------
  lens.tip = (i) => {
    const j = doc ? slot.get(i) : undefined;
    if (j == null) return null;
    const f = M.facts(doc, tab, ms.month, j);
    const lines = [t("turistas.tip.value", { value: fixed(f.value, f.value < 10 ? 1 : 0), month: monthName(ms.month),
      tab: t(`turistas.tab.${tab}`).toLowerCase() })];
    lines.push(f.domestic == null ? t("turistas.tip.none") : t("turistas.tip.split", { domestic: pct(f.domestic, 0), foreign: pct(f.foreign, 0) }));
    if (f.peak) lines.push(t("turistas.tip.peak", { month: monthName(f.peak) }));
    return lines;
  };

  function paint() {
    const m = ms.month;
    Object.assign(lens, {
      values: M.hexValues(doc, tab, m, n), domain: doc.domain, null_label: null,
      heading: t("turistas.heading", { name: lens.name, tab: t(`turistas.tab.${tab}`), month: monthName(m), year: doc.year }),
    });
    if (ours()) app.refreshLens();
  }

  function setTab(next) {
    if (next === tab) return;
    tab = next;
    if (doc) {
      paint();
      render();
    }
    app.hash.update();
  }

  // --- the panel ---------------------------------------------------------------------------------------------------
  const message = (dock, key) => {
    dock.innerHTML = `${panelHead(t("turistas.panel"), t("turistas.close"))}<p class="muted">${esc(t(key))}</p>`;
  };
  const panel = lensPanel(app, lens, {
    mode: MODE, label: t("turistas.panel"),
    open(dock) {
      message(dock, "turistas.loading");
      load(++token);
    },
    close() {
      token++;
      unmark();
      el = {};
      tab = "all"; // a panel opened again shows all tourists, unless its link says otherwise
    },
  });

  async function load(my) {
    const data = doc || await app.loadData(FILE).catch(() => null);
    if (my !== token) return; // closed meanwhile
    if (!data?.cells || !data.nation) {
      lens.null_label = t("turistas.loadError");
      return message(panel.dock, "turistas.loadError");
    }
    doc = data;
    slot = new Map(doc.cells.map((c, j) => [c, j]));
    paint();
    build();
    render();
  }

  ms.page({
    id: MODE, lensIds: [LENS_ID], active: () => app.mode === MODE, open: () => app.setMode(MODE),
    linkLabel: (m) => t("turistas.link", { month: monthName(m) }),
    onMonth() {
      unmark();
      if (doc && el.prose) {
        paint();
        render();
      }
    },
  });

  // A link's tab applies when the link names this lens or no lens; a link with another lens leaves it alone (A381).
  app.hash.register(KEY, {
    get: () => (app.mode === MODE ? M.formatTab(tab) : null),
    set(v) {
      const l = app.hash.value("lens");
      if (l != null && l !== LENS_ID) return;
      if (v == null && l == null) return;
      setTab(M.parseTab(v));
      if (app.mode !== MODE) app.setMode(MODE);
    },
  });

  // --- a municipality --------------------------------------------------------------------------------------------
  function unmark() {
    if (mark && app.state.highlight === mark) app.setHighlight(null);
    mark = null;
  }

  // --- the dock ----------------------------------------------------------------------------------------------------
  function build() {
    const dock = panel.dock;
    if (!dock) return;
    const tabs = M.TABS.map((k) => `<button type="button" class="cl-tab" role="tab" data-tab="${k}">${esc(t(`turistas.tab.${k}`))}</button>`).join("");
    const notes = ["interprovincial", "main_destination", "month_end", "phones", "hidden", "weights", "domain", "border"]
      .filter((k) => doc.notes?.[k]).map((k) => `<li>${esc(doc.notes[k])}</li>`).join("");
    const link = (href, key) => `<a href="${esc(href)}" target="_blank" rel="noopener">${esc(t(key))}</a>`;
    dock.innerHTML = `
      ${panelHead(t("turistas.panel"), t("turistas.close"))}
      <div class="ms-strip" aria-label="${esc(t("turistas.months"))}"></div>
      <div class="cl-tabs cl-tabs-3" role="tablist" aria-label="${esc(t("turistas.tabs"))}">${tabs}</div>
      ${panelKey()}
      <div data-prose></div>
      <h3 class="wk-h3" data-top-h></h3>
      <ol class="wk-list" data-top></ol>
      <p class="muted wk-note">${esc(t("turistas.top.note", { floor: int(doc.floor) }))}</p>
      <div data-links></div>
      <details class="mu-details tu-fold">
        <summary>${esc(t("turistas.exact"))}</summary>
        <table class="cl-table" data-table></table>
        <p class="muted wk-note">${esc(t("turistas.formula", { padron: doc.padron_year }))}</p>
        <ul class="cv-list muted wk-note">${notes}</ul>
        <p class="muted wk-note">${esc(doc.vintage)} · ${link(doc.tables.domestic, "turistas.source.domestic")} ·
          ${link(doc.tables.foreign, "turistas.source.foreign")} · ${link(METHOD_PDF, "turistas.source.method")}</p>
        <p class="muted wk-note">${esc(t("turistas.licence"))}</p>
      </details>`;
    const q = (s) => dock.querySelector(s);
    el = { title: q(".lens-panel-head h2"), strip: q(".ms-strip"), tabs: q(".cl-tabs"), prose: q("[data-prose]"),
      topHead: q("[data-top-h]"), top: q("[data-top]"), links: q("[data-links]"), table: q("[data-table]") };
    el.tabs.onclick = (e) => {
      const b = e.target.closest?.("[data-tab]");
      if (b) setTab(b.dataset.tab);
    };
    el.tabs.onkeydown = (e) => {
      const step = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[e.key];
      if (!step) return;
      e.preventDefault();
      const next = M.TABS[(M.TABS.indexOf(tab) + step + M.TABS.length) % M.TABS.length];
      setTab(next);
      el.tabs.querySelector(`[data-tab="${next}"]`)?.focus();
    };
    el.links.onclick = ms.follow;
    el.top.onclick = (e) => {
      const k = e.target.closest?.("[data-row]")?.dataset.row;
      const row = k == null ? null : M.top(doc, tab, ms.month)[+k];
      if (row?.cells.length) mark = flyToCells(app, row.cells, FLY_SCALE);
    };
  }

  function render() {
    if (!doc || !el.prose) return;
    const month = ms.month, m = monthName(month);
    el.title.textContent = t("turistas.panel");
    const bars = M.stripBars(doc, tab);
    monthStrip(el.strip, {
      month, locale: locale(), bar: (k) => bars[k - 1], onPick: (k) => ms.set(k),
      label: (k) => t("turistas.month.bar", { month: monthName(k), count: int(M.nation(doc, tab, k) / doc.days[k - 1]) }),
    });
    el.tabs.querySelectorAll("[data-tab]").forEach((b) => {
      const on = b.dataset.tab === tab;
      b.classList.toggle("on", on);
      b.setAttribute("aria-selected", String(on));
      b.tabIndex = on ? 0 : -1;
    });
    el.prose.innerHTML = M.prose(doc, tab, month, lang(), locale()).map((s) => `<p>${esc(s)}</p>`).join("");
    el.topHead.textContent = t("turistas.top", { month: m });
    el.top.innerHTML = M.top(doc, tab, month).map((r, k) => `<li><button type="button" class="wk-row" data-row="${k}" title="${esc(t("turistas.place.show"))}">
      <span class="wk-name">${esc(r.name)} <span class="muted">${esc(r.province)}</span></span><span class="wk-val">${esc(t("turistas.top.value", { value: fixed(r.value, 1) }))}</span></button></li>`).join("");
    el.links.innerHTML = monthLinks(ms, MODE);

    // Spain in the month: each component's trips and the part INE hides
    const rows = ["domestic", "foreign"].map((c) => {
      const h = M.hidden(doc, c, month);
      return `<tr><th scope="row">${esc(t(`turistas.row.${c}`))}</th><td>${esc(int(doc.nation[c][month - 1]))}</td><td>${
        esc(t("turistas.hidden.share", { n: int(h.n), pct: pct(h.share, 2) }))}</td></tr>`;
    }).join("");
    const head = ["what", "trips", "hidden"].map((k) => `<th scope="col">${esc(t(`turistas.col.${k}`))}</th>`).join("");
    el.table.innerHTML = `<caption>${esc(t("turistas.table.caption", { month: m, year: doc.year }))}</caption><thead><tr>${head}</tr></thead><tbody>${rows}</tbody>`;
    if (ours()) panel.updateKey(lens, lens.heading);
  }
}
