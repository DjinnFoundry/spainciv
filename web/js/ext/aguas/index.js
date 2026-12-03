// Bathing water: the Ministry of Health's 2025 class of every bathing-water sampling point, on a map whose data has
// aguas.json (Spain; DECISIONS A172, A173, E457-E460).
//
//   lens "aguas_bano" in the hazards group, after the last chimney lens: categorical (excellent, good, sufficient, poor,
//     not classified); each hex with points takes the worst class of its points, «sin clasificar» only when that is all
//     it has (a map convention, E457); every other hex stays empty and its tooltip names the nearest point
//   static layer "bathing_points" (z 69, only with this lens; ext/marks.js): every point at its published position in
//     its class's colour, a circle at sea and a square inland, with its own tooltip, which a tap on a touch screen
//     shows too; over the city banners from the region view in, as the air stations
//   mode "aguas" (app/lensPanel.js): the Todas / Mar / Interior chips, the colour key on phones, one rounded sentence per
//     class against the season before and the report's exact figures in a fold, the poor points (a click flies to one
//     and shows its tooltip above the list, scrolled into view), the points left off the map and the rule in a fold,
//     with its links
//   URL hash: #lens=aguas_bano&agua=mar (agua: todas, mar, interior; todas is left out)
// aguas.json loads the first time the lens opens; the values and the marks change only with the filter. The rules live
// in model.js.
import { country } from "../../app/country.js";
import { lensPanel, panelHead, panelKey } from "../../app/lensPanel.js";
import { t } from "../../i18n.js";
import { esc, localeNum } from "../../format.js";
import { pointMarks } from "../marks.js";
import * as M from "./model.js";

const FILE = "aguas";
const MODE = "aguas";
const LENS_ID = "aguas_bano";
const LAYER = "bathing_points";
const HASH_KEY = "agua";
const EMOJI = "🏊"; // 🏖️ is the Blue Flag beaches' lens and 🌊 «¿A cuánto la playa?»
const MARK_PX = 8; // a point's mark, css px across, from the region view in
const FAR_PX = 5; // and in the country view, where some 2,000 marks line the coast
const FAR_RPX = 7; // below this hex radius (css px) the marks are FAR_PX
const OVER_BANNERS_Z = 110; // as the air stations (ext/aire): the marks a city banner covers, drawn again over it
const OVER_BANNERS_RPX = 14;

export function install(app) {
  if (!country().data?.includes(FILE)) return;
  const { w } = app;
  const n = w.grid.size;
  const anchor = app.lensById.get("chimeneas_ch4") ?? app.lensById.get("aire_o3") ?? app.lensById.get("wildfires");
  const lens = {
    id: LENS_ID, group: anchor?.group ?? "hazards", name: t("aguas.lens"), emoji: EMOJI,
    format: "category", scale: "linear", domain: [0, M.CLASSES.length - 1], higher_is: "neutral", unit: "",
    source: "sanidad_aguas_bano", touch_details: true, description: t("aguas.desc"),
    categories: M.CLASSES.map((id, k) => ({ id, name: M.classTitle(k), color: M.COLORS[k] })), ramp: M.COLORS,
    values: new Array(n).fill(null), null_label: t("aguas.loading"),
  };
  app.addLens(lens, { after: anchor?.id });

  let doc = null, all = [], unplaced = []; // aguas.json once loaded, its points and the ones left off the map
  let filter = "todas", wanted = null; // wanted: a filter the URL named before the data arrived
  let visible = []; // the filter's points in drawing order
  let picked = null, mark = null, token = 0;

  // --- the lens --------------------------------------------------------------------------------------------------
  function paint() {
    const mine = M.shown(all, filter), cells = M.byCell(mine);
    visible = M.drawOrder(mine);
    Object.assign(lens, { values: M.hexValues(mine, n), description: doc.description, note: doc.note,
                          null_label: t(filter === "todas" ? "aguas.none" : `aguas.none.${filter}`), tip: (i) => M.hexTip(doc, all, cells, i, filter) });
    if (app.state.lens === lens) app.refreshLens();
    app.requestDraw?.();
  }

  // --- the point marks -------------------------------------------------------------------------------------------
  // In the cached static map (ext/marks.js): they change only with the filter and the picked point (sig).
  pointMarks(app, {
    id: LAYER, z: 69, // above the site icons (65-68), as the air stations
    list: () => visible, visible: () => !!doc && app.state.lens === lens, sig: () => `${filter}:${picked?.code ?? ""}`,
    shape: (p) => (p.kind === 0 ? "circle" : "square"), fill: (p) => M.COLORS[p.cls],
    picked: () => picked, tooltip: (p) => pointTip(p), strokePx: 1.2,
    markPx: (p, rpx) => (rpx >= FAR_RPX ? MARK_PX : FAR_PX), maxPx: MARK_PX,
    overBannersRpx: OVER_BANNERS_RPX, overBannersZ: OVER_BANNERS_Z,
  });

  function pointTip(p) {
    const [name, where, cls, ...rest] = M.markLines(doc, p).map(esc);
    const source = rest.pop(); // where the class comes from, or the rule an unclassified point misses
    return [`<b>${name}</b>`, `<span class="muted">${where}</span>`, `<b>${cls}</b>`, ...rest, `<span class="muted">${source}</span>`].join("<br>");
  }

  // --- the panel -------------------------------------------------------------------------------------------------
  const panel = lensPanel(app, lens, {
    mode: MODE, label: t("aguas.mode"),
    open(dock) {
      dock.innerHTML = `<p class="muted">${esc(t("aguas.loading"))}</p>`;
      load(++token);
    },
    close() {
      token++;
      unpick();
      wanted = null;
      if (filter !== "todas") { // the next opening starts on every point, whatever link opens it
        filter = "todas";
        if (doc) paint();
      }
    },
  });

  async function load(my) {
    const data = await app.loadData(FILE).catch(() => null);
    if (my !== token) return; // closed meanwhile
    const { dock } = panel;
    if (!data?.points?.code?.length) {
      dock.innerHTML = `<p class="muted">${esc(t("aguas.loadError"))}</p>`;
      lens.null_label = t("aguas.loadError"); // the hex tooltips stop saying «loading»
      if (app.state.lens === lens) app.refreshLens();
      return;
    }
    if (!doc) {
      doc = data;
      all = M.points(doc);
      unplaced = doc.unplaced.map((u) => ({ ...u, cls: u.class }));
    }
    if (wanted) filter = wanted;
    wanted = null;
    build(dock);
    paint();
    update();
    app.hash.update();
  }

  function unpick() {
    if (mark && app.state.highlight === mark) app.setHighlight(null);
    mark = picked = null;
    const card = panel.dock?.querySelector("[data-pick]");
    if (card) card.innerHTML = "";
    markRow();
  }

  // The row of the picked point in the list of poor points says it is the current one.
  function markRow() {
    panel.dock?.querySelector("[data-poor]")?.querySelectorAll("[data-code]").forEach((b) => {
      if (b.dataset.code === picked?.code) b.setAttribute("aria-current", "true");
      else b.removeAttribute("aria-current");
    });
  }

  function setFilter(f) {
    if (f === filter) return;
    filter = f;
    unpick();
    if (doc && panel.dock) {
      paint();
      update();
    }
    app.hash.update();
  }

  // A filter in a link opens the lens, unless the link names another lens. No filter is every point.
  app.hash.register(HASH_KEY, {
    get() {
      const f = !panel.dock ? null : doc ? filter : wanted ?? filter; // the link's, while loading
      return f === "todas" ? null : f;
    },
    set(v) {
      const f = v == null ? null : M.parseFilter(v);
      if (!f) { // no filter, or one this map does not have: every point
        wanted = null;
        if (doc) setFilter("todas");
        return;
      }
      const l = app.hash.value("lens");
      if (l != null && l !== LENS_ID) return;
      if (!doc) wanted = f;
      if (app.mode !== MODE) app.setMode(MODE);
      if (doc) setFilter(f);
    },
  });

  // A poor point of the list: ringed, flown to, and its tooltip above the list, scrolled into view.
  function show(p) {
    unpick();
    picked = p;
    mark = { cells: new Set([p.cell]) };
    app.setHighlight(mark);
    const R = w.grid.R * 3;
    app.fitBounds(p.x - R, p.y - R, p.x + R, p.y + R);
    const card = panel.dock?.querySelector("[data-pick]");
    if (card) {
      card.innerHTML = pointTip(p);
      card.scrollIntoView?.({ block: "nearest" });
    }
    markRow();
    app.requestDraw?.();
  }

  function build(dock) {
    const chips = M.FILTERS.map((f) => `<button type="button" class="wk-btn" data-f="${f}" aria-pressed="false">${esc(t(`aguas.filter.${f}`))}</button>`).join("");
    dock.innerHTML = `
      ${panelHead(t("aguas.title", { year: doc.season }), t("aguas.close"))}
      <div class="wk-jumps ab-kinds" role="group" aria-label="${esc(t("aguas.kinds"))}">${chips}</div>
      ${panelKey()}
      <div class="ab-counts" data-counts></div>
      <details class="ab-fold"><summary>${esc(t("aguas.ficha"))}</summary><div data-ficha></div></details>
      <h3 class="wk-h3">${esc(t("aguas.poor"))}</h3>
      <p class="ab-pick" data-pick aria-live="polite"></p>
      <ol class="wk-list ab-poor" data-poor></ol>
      <h3 class="wk-h3">${esc(t("aguas.unplaced"))}</h3>
      <ul class="ab-off muted" data-off></ul>
      <details class="ab-fold"><summary>${esc(t("aguas.rules"))}</summary><div data-rules></div></details>
      <p class="muted ab-credit">${esc(t("aguas.credit", { vintage: doc.vintage }))}</p>`;
    dock.querySelector(".ab-kinds").onclick = (e) => {
      const b = e.target.closest("[data-f]");
      if (b) setFilter(b.dataset.f);
    };
    dock.querySelector("[data-poor]").onclick = (e) => {
      const b = e.target.closest("[data-code]");
      const p = b && all.find((x) => x.code === b.dataset.code);
      if (p) show(p);
    };
    dock.querySelector("[data-ficha]").innerHTML = fichaHtml();
    dock.querySelector("[data-rules]").innerHTML = rulesHtml();
  }

  function fichaHtml() {
    const { rows, total } = M.ficha(doc), y = doc.season;
    const cells = (v) => v.map((x) => `<td>${esc(localeNum(x))}</td>`).join("");
    const head = [t("aguas.ficha.sea", { year: y }), t("aguas.ficha.inland", { year: y }), t("aguas.ficha.total", { year: y }),
      t("aguas.ficha.total", { year: y - 1 })].map((h) => `<th>${esc(h)}</th>`).join("");
    return `<table class="cl-table"><thead><tr><th></th>${head}</tr></thead><tbody>
      ${rows.map((r) => `<tr><th scope="row">${esc(M.classTitle(r.cls))}</th>${cells(r.values)}</tr>`).join("")}
      <tr><th scope="row">${esc(t("aguas.ficha.all"))}</th>${cells(total)}</tr></tbody></table>
      <p class="muted">${esc(t("aguas.ficha.source", { year: y }))}</p>`;
  }

  function rulesHtml() {
    const th = doc.rules.thresholds;
    const row = (scope) => M.CLASSES.slice(0, 3).map((c, k) => {
      const x = th[scope][c];
      return `<tr><th scope="row">${esc(M.classTitle(k))}</th><td>${esc(localeNum(x.ie))}</td><td>${esc(localeNum(x.ec))}</td><td>${esc(t("aguas.rule.p", { p: x.p }))}</td></tr>`;
    }).join("");
    const table = (scope) => `<table class="cl-table"><caption>${esc(t(`aguas.rule.${scope}`))}</caption>
      <thead><tr><th></th><th>${esc(t("aguas.rule.ie"))}</th><th>${esc(t("aguas.rule.ec"))}</th><th>${esc(t("aguas.rule.pct"))}</th></tr></thead>
      <tbody>${row(scope)}</tbody></table>`;
    return `${table("sea")}${table("inland")}<p class="muted">${esc(t("aguas.rule.units"))}</p>
      <p>${esc(doc.rules.text)}</p><p>${esc(doc.rules.position)}</p>
      <ul class="ab-links">${(doc.rules.links ?? []).map((l) => `<li><a href="${esc(l.url)}" target="_blank" rel="noopener">${esc(l.label)}</a></li>`).join("")}</ul>`;
  }

  function update() {
    const dock = panel.dock;
    if (!dock || !doc || !dock.querySelector("[data-poor]")) return;
    dock.querySelectorAll("[data-f]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.f === filter)));
    panel.updateKey(lens, t("aguas.key")); // not the lens's name, which the panel's title already says
    dock.querySelector("[data-counts]").innerHTML = M.countSentences(doc, filter).map((s) => `<p>${esc(s)}</p>`).join("");
    const poor = M.shown(all, filter).filter((p) => p.cls === M.POOR).sort((a, b) => a.place.localeCompare(b.place) || a.name.localeCompare(b.name));
    dock.querySelector("[data-poor]").innerHTML = poor.map((p) => `<li><button type="button" class="wk-row" data-code="${esc(p.code)}" title="${esc(t("aguas.poorShow"))}"${p === picked ? ' aria-current="true"' : ""}>
        <span class="wk-name">${esc(p.name)}</span><span class="wk-amt muted">${esc(p.place)}</span></button></li>`).join("")
      || `<li class="muted">${esc(t("aguas.poorNone"))}</li>`;
    const off = M.shown(unplaced, filter);
    dock.querySelector("[data-off]").innerHTML = off.map((u) => `<li>${esc(t("aguas.offLine", {
      name: u.name, place: u.municipality, cls: M.className(u.cls), why: M.whyText(doc, u.why) }))}</li>`).join("")
      || `<li>${esc(t("aguas.offNone"))}</li>`;
  }
}
