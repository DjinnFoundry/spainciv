// The noble titles that bear the name of a municipality, «Títulos con nombre de municipio» / "Titles named after a
// municipality", on a map whose data has titulos.json (Spain; DECISIONS E560-E563, A260-A261).
//
//   lens "titulos" in the heritage group, after the battles (after the castles on a map without them): each hex takes
//     the titles whose name is the name of a municipality with its capital on the hex (log ramp over a fixed domain;
//     a hex with none is grey); its tooltip gives each title's dignity, its cartas since 1960 and the latest year
//   lens "titulos_ultima": the year of the latest Carta de Sucesión among the hex's titles, over the fixed domain of
//     the window (1960 to the last summary read)
//   mode "titulos" (app/lensPanel.js, both lenses): the switch between the two, the colour key on phones, cartas per
//     year over every title (the first and last years marked as partial), the titles on the map with a search (the
//     first LIMIT rows until «show all»; a click flies to the hex; each carta links to its page in the BOE), and the
//     fold with the exact figures, how they are counted, what is left out and the citation
//   URL hash: #lens=titulos or #lens=titulos_ultima, and titulo=<slug> for one title (opens the panel on it)
// titulos.json loads the first time a lens or the panel opens. The lenses are painted once with refreshLens() only (A18
// and A26 stay intact). No person is named anywhere: the dignity, not the holder. The rules live in model.js.
import { country } from "../../app/country.js";
import { lensPanel, panelHead, panelKey } from "../../app/lensPanel.js";
import { t } from "../../i18n.js";
import { esc, int } from "../../format.js";
import { creditsBelowTopBar, FEW_SCALE, flyToCells } from "../../app/flyToCells.js";
import * as M from "./model.js";

const FILE = "titulos";
const MODE = "titulos";
const COUNT = "titulos";
const LAST = "titulos_ultima";
const KEY = "titulo";
const LIMIT = 50; // rows listed before «show all», so the fold stays within reach on a phone
const LAW_URL = (id) => `https://www.boe.es/buscar/act.php?id=${encodeURIComponent(id)}`;
// Pale gold to heraldic red for the count, so the hexes with one title (most of them) stand out on the dark map; deep
// violet to pale rose for the year, the latest years the lightest.
const RAMP = ["#f6e7a1", "#f2c45a", "#e8913a", "#d4572e", "#a8283a"];
const RAMP_YEAR = ["#2b1f4f", "#4a3479", "#70509c", "#9c77b6", "#c9a6cf", "#f3dfe9"];

export function install(app) {
  if (!country().data?.includes(FILE)) return;
  const n = app.w.raw.owner.length;
  const anchor = app.lensById.get("batallas") ?? app.lensById.get("castles");
  const shared = { group: anchor?.group ?? "heritage", emoji: "👑", source: "boe_titulos", higher_is: "neutral",
    values: new Array(n).fill(null), null_label: t("titulos.loading") };
  const countLens = { ...shared, id: COUNT, name: t("titulos.lens"), heading: t("titulos.heading"), format: "int",
    unit: t("titulos.unit"), unit_one: t("titulos.unitOne"), scale: "log", domain: [1, 2], bounded: true, ramp: RAMP,
    description: t("titulos.desc") };
  // Both domains are the values' own range (1 to the most on a hex; the window's years), so no ≤ / ≥ on the key.
  const lastLens = { ...shared, id: LAST, name: t("titulos.last.lens"), heading: t("titulos.last.heading"), format: "year",
    scale: "linear", domain: [1960, 2026], bounded: true, ramp: RAMP_YEAR, description: t("titulos.last.desc") };
  app.addLens(countLens, { after: anchor?.id });
  app.addLens(lastLens, { after: COUNT });
  const ours = (l) => l === countLens || l === lastLens;

  let doc = null, labels = null, slugs = null, sel = null, wanted = null, mark = null, token = 0, el = {}, all = false;

  const message = (dock, key) => {
    dock.innerHTML = `${panelHead(t("titulos.lens"), t("titulos.close"))}<p class="muted">${esc(t(key))}</p>`;
  };
  const panel = lensPanel(app, [countLens, lastLens], {
    mode: MODE, label: t("titulos.lens"),
    open(dock) {
      message(dock, "titulos.loading");
      load(++token);
    },
    close() {
      token++;
      unmark();
      sel = null;
      wanted = null;
      all = false;
      el = {};
    },
  });
  app.on("lens", (l) => { if (ours(l)) updateView(); });

  async function load(my) {
    const data = doc || await app.loadData(FILE).catch(() => null);
    if (my !== token) return; // closed meanwhile
    if (!data?.titles?.length) return message(panel.dock, "titulos.loadError");
    if (!doc) {
      doc = data;
      paint();
    }
    build();
    const k = wanted != null ? slugs.get(wanted) : undefined;
    wanted = null;
    if (k != null) show(k, false);
    app.hash.update();
  }

  function paint() {
    const layer = M.layers(doc.titles, n);
    labels = layer.labels;
    slugs = M.bySlug(doc.titles);
    const tip = (i) => M.tipLines(doc.titles, labels[i], t, int);
    Object.assign(countLens, { values: layer.count, domain: M.countDomain(layer.count), tip, null_label: t("titulos.none") });
    Object.assign(lastLens, { values: layer.last, domain: M.yearDomain(doc), tip, null_label: t("titulos.none") });
    if (ours(app.state.lens)) app.refreshLens();
  }

  // --- a title on the map --------------------------------------------------------------------------------------------
  function unmark() {
    if (mark && app.state.highlight === mark) app.setHighlight(null);
    mark = null;
  }
  /** Fly to title k's hex and mark its row (`write`: and put it in the URL). */
  function show(k, write = true) {
    sel = k;
    mark = flyToCells(app, [doc.titles[k].cell], FEW_SCALE, { padTop: 24 + creditsBelowTopBar(app) });
    panel.dock?.querySelectorAll("[data-k][aria-current]").forEach((r) => r.removeAttribute("aria-current"));
    if (el.list && !el.list.querySelector(`[data-k="${k}"]`)) {
      all = true; // a title past the first rows (a link to it): list them all
      list();
    }
    const row = panel.dock?.querySelector(`[data-k="${k}"]`);
    row?.setAttribute("aria-current", "true");
    row?.scrollIntoView?.({ block: "nearest" });
    if (write) app.hash.update();
  }

  app.hash.register(KEY, {
    get: () => (panel.dock && doc && sel != null ? doc.titles[sel].slug : panel.dock && wanted) || null,
    set(v) {
      const l = app.hash.value("lens");
      if (v == null || (l != null && l !== COUNT && l !== LAST)) return;
      if (!doc) {
        wanted = v;
        if (app.mode !== MODE) app.setMode(MODE);
        return;
      }
      if (app.mode !== MODE) app.setMode(MODE);
      const k = slugs.get(v);
      if (k != null) show(k, false);
      else app.hash.update(); // not a title on the map: the link shows what is on screen
    },
  });

  // --- the dock ------------------------------------------------------------------------------------------------------
  const kindText = (kind) => (kind === "sucesion" ? "" : ` (${t(`titulos.kind.${kind}`)})`);
  function row(k) {
    const x = doc.titles[k];
    const cartas = x.cartas.map(([day, id, kind]) =>
      `<a href="${esc(M.boeUrl(id))}" target="_blank" rel="noopener" title="${esc(`${id} · ${day}`)}">${esc(day.slice(0, 4))}${esc(kindText(kind))}</a>`).join(" · ");
    return `<li class="dk-item bt-row tt-row" data-k="${k}">
      <button type="button" class="bt-place dk-name" title="${esc(t("titulos.show"))}">${esc(x.name)}</button>
      <span class="dk-where">${esc(t("titulos.row", { muni: x.municipality, n: x.cartas.length, count: int(x.cartas.length), year: M.latestYear(x) }))}</span>
      <span class="dk-when tt-cartas">${cartas}</span></li>`;
  }

  function build() {
    const dock = panel.dock;
    if (!dock || !doc) return;
    const T = doc.totals, iv = doc.interval, years = M.bars(doc.per_year);
    const top = Math.max(1, ...years.map(([, c]) => c)), peak = years.find(([, c]) => c === top);
    const from = years[0][0], to = years[years.length - 1][0];
    const dateText = (iso, opts) => new Intl.DateTimeFormat(country().locale, { ...opts, timeZone: "UTC" }).format(new Date(iso + "T00:00:00Z"));
    const day = (iso) => dateText(iso, { day: "numeric", month: "long", year: "numeric" });
    const dayMonth = (iso) => dateText(iso, { day: "numeric", month: "long" });
    // The first and last years are partial (the window opens on 1 September 1960 and ends on the last summary read).
    const rects = years.map(([y, c], i) => (c ? `<rect x="${i}" y="${40 - (c / top) * 40}" width="0.9" height="${(c / top) * 40}"${
      i === 0 || i === years.length - 1 ? ' class="tt-part"' : ""}><title>${esc(t("titulos.bar", { year: y, n: c, count: int(c) }))}</title></rect>` : "")).join("");
    const names = (list) => list.map((x) => x.name).join(", ");
    const province = (code) => app.w.raw.states.find((s) => s.fips === code.slice(0, 2))?.name ?? code;
    const ambiguous = doc.ambiguous.map((a) => `${a.name} (${a.munis.map(province).join(", ")})`).join(", ");
    dock.innerHTML = `
      ${panelHead(t("titulos.lens"), t("titulos.close"))}
      <div class="tl-seg tl-view" role="group" aria-label="${esc(t("titulos.view"))}">
        <button type="button" class="tl-btn" data-lens="${COUNT}">${esc(t("titulos.view.count"))}</button><button type="button" class="tl-btn" data-lens="${LAST}">${esc(t("titulos.view.last"))}</button></div>
      ${panelKey()}
      <p class="tl-note">${esc(t("titulos.lead", { placed: int(T.placed), titles: int(T.titles) }))}</p>
      <p class="tl-note">${esc(t("titulos.exact.warning"))}</p>
      <h3 class="tl-h3">${esc(t("titulos.perYear"))}</h3>
      <div class="tl-strip tt-strip"><svg viewBox="0 0 ${years.length} 40" preserveAspectRatio="none" role="img"
        aria-label="${esc(t("titulos.strip", { from, to, peak: int(top), year: peak[0] }))}">${rects}</svg></div>
      <div class="tt-axis muted"><span>${esc(t("titulos.axisFrom", { year: from, day: dayMonth(doc.window.from) }))}</span><span>${esc(t("titulos.axisTo", { year: to, day: dayMonth(doc.window.to) }))}</span></div>
      <p class="tl-note muted">${esc(t("titulos.stripNote", { from, to, peak: int(top), year: peak[0], cartas: int(T.cartas) }))}</p>
      <h3 class="tl-h3">${esc(t("titulos.list"))}</h3>
      <div class="ap-row"><input type="search" data-search autocomplete="off" spellcheck="false"
        placeholder="${esc(t("titulos.search"))}" aria-label="${esc(t("titulos.search"))}"></div>
      <p class="tl-note muted" data-found aria-live="polite"></p>
      <ol class="dk-list" data-list></ol>
      <button type="button" class="tl-btn tt-all" data-all hidden></button>
      <details class="mu-details sl-fold"><summary>${esc(t("titulos.fold"))}</summary>
        <p class="tl-note">${esc(t("titulos.exact.orders", { orders: int(T.orders), parsed: int(T.parsed), overrides: int(T.overrides), cartas: int(T.cartas), titles: int(T.titles) }))}</p>
        <p class="tl-note">${esc(t("titulos.exact.placed", { titles: int(T.titles), suppressed: int(T.suppressed), placed: int(T.placed), ambiguous: int(T.ambiguous), none: int(T.no_place) }))}</p>
        ${doc.ambiguous.length ? `<p class="tl-note">${esc(t("titulos.exact.ambiguous", { list: ambiguous }))}</p>` : ""}
        ${doc.suppressed.length ? `<p class="tl-note">${esc(t("titulos.exact.suppressed", { n: doc.suppressed.length, count: int(doc.suppressed.length), list: names(doc.suppressed) }))}
          <a href="${esc(LAW_URL(doc.law))}" target="_blank" rel="noopener">${esc(t("titulos.exact.law"))}</a></p>` : ""}
        <p class="tl-note">${esc(t("titulos.exact.left", { corrections: int(T.corrections), solicitudes: int(T.solicitudes), rehabilitations: int(T.rehabilitations), cancellations: int(T.cancellations), dignities: int(T.dignities), other: int(T.other) }))}</p>
        ${iv.median != null ? `<p class="tl-note">${esc(t("titulos.exact.interval", { median: fmt(iv.median), q1: fmt(iv.q1), q3: fmt(iv.q3), n: int(iv.n), titles: int(iv.titles) }))}</p>` : ""}
        <p class="tl-note">${esc(t("titulos.exact.window", { from: day(doc.window.from), to: day(doc.window.to) }))}</p>
        <p class="tl-note">${esc(t("titulos.exact.match"))}</p>
        <p class="tl-note">${esc(t("titulos.exact.same"))}</p>
        <p class="tl-note muted">${esc(doc.citation)} <a href="https://www.boe.es" target="_blank" rel="noopener">www.boe.es</a> · ${esc(t("titulos.exact.retrieved", { day: day(doc.retrieved) }))}</p>
      </details>`;
    const q = (s) => dock.querySelector(s);
    el = { search: q("[data-search]"), found: q("[data-found]"), list: q("[data-list]"), all: q("[data-all]") };
    el.search.oninput = () => list();
    el.all.onclick = () => {
      all = true;
      list();
    };
    el.list.onclick = (e) => {
      if (e.target.closest?.("a")) return; // a carta's link opens the BOE
      const r = e.target.closest?.("[data-k]");
      if (r) show(+r.dataset.k);
    };
    dock.querySelectorAll("[data-lens]").forEach((b) => (b.onclick = () => app.setLens(b.dataset.lens)));
    list();
    updateView();
  }

  const fmt = (x) => new Intl.NumberFormat(country().locale, { maximumFractionDigits: 1 }).format(x);

  function list() {
    if (!el.list) return;
    const found = M.search(doc.titles, el.search.value || "");
    const whole = found.length === doc.titles.length, shown = all ? found : found.slice(0, LIMIT);
    el.found.textContent = whole ? t("titulos.order") : found.length ? t("titulos.found", { n: found.length, count: int(found.length) }) : "";
    el.found.hidden = !el.found.textContent;
    el.list.innerHTML = found.length ? shown.map(row).join("") : `<li class="muted">${esc(t("titulos.empty"))}</li>`;
    el.all.hidden = shown.length === found.length;
    el.all.textContent = t("titulos.all", { n: found.length, count: int(found.length) });
    if (sel != null) el.list.querySelector(`[data-k="${sel}"]`)?.setAttribute("aria-current", "true");
  }

  // The view switch and the phone key follow the lens.
  function updateView() {
    const l = app.state.lens;
    panel.dock?.querySelectorAll("[data-lens]").forEach((b) => b.setAttribute("aria-pressed", String(l?.id === b.dataset.lens)));
    if (doc && el.list && ours(l)) panel.updateKey(l, l === lastLens ? t("titulos.key.last") : t("titulos.key.count"));
  }
}
