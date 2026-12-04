// People working for the public administrations per 1,000 residents, by province, on a map whose data has
// empleo_publico.json (Spain; pipeline/build/spain_empleo_publico.py, DECISIONS A264, A265, E601-E567).
//
//   lens "empleo_publico" in the public finance group, after the payment period (or at the end of the group): each land
//     hex takes its province's rate in the chosen view, on that view's domain; its tooltip adds the province's people
//     and their split by administration (the core gives the province and the rate). In the local view Ceuta and
//     Melilla, with no local tier, read «no data» and say why
//   views: all the staff, the State, the community and the town halls and provincial councils. The universities have
//     none: the bulletin puts each one whole in one province (E601)
//   mode "empleo_publico" (app/lensPanel.js): the view chips, the colour key on phones, Spain's three sentences (one
//     rounded figure each, model.prose), the bars' colour key (shown on every width: the map legend has the ramp, not
//     the groups), the 52 provinces by name only with the view's rate and a stacked bar by administration (hover
//     lights one, a click flies to it and adds its sentence) and a fold with the exact figures, the rules, the
//     citation the licence asks for and the sources. No sentence names the provinces at either end and the list is
//     never sorted by figure (E565).
//   URL hash: #lens=empleo_publico&empleo_admin=estado; the default view is left out
// empleo_publico.json loads the first time the lens opens (the Economy advisor's section shares the request through
// app.loadData). A view switch replaces the lens's `values` and `domain` and repaints with refreshLens() only, so A18
// and A26 stay intact. The rules live in model.js.
import { country } from "../../app/country.js";
import { flyToCells } from "../../app/flyToCells.js";
import { lensPanel, panelHead, panelKey } from "../../app/lensPanel.js";
import { lang, t } from "../../i18n.js";
import { esc, fixed, int } from "../../format.js";
import * as M from "./model.js";

const FILE = "empleo_publico";
const MODE = "empleo_publico";
const LENS_ID = "empleo_publico";
const KEY = "empleo_admin";
const AFTER = "payment_period";
const GROUP = "hacienda";
const FLY_SCALE = 1.2; // css px per km at most when a province flies into view
const NOTES = ["workplace", "universities", "dates", "scope", "local_tgss", "ceuta_melilla", "abroad", "grouping",
  "denominator", "no_judgement"];
const LINKS = ["page", "zip", "pdf", "licence", "ecp"];

export function install(app) {
  if (!country().data?.includes(FILE)) return;
  const { w } = app;
  const n = w.grid.size;
  const locale = country().locale;
  const provinceOf = (i) => (i >= 0 && w.raw.owner[i] >= 0 ? w.raw.states[w.raw.owner[i]].fips : null);
  const names = new Map(w.raw.states.map((s) => [s.fips, s.name]));
  const fmtDay = (iso) => new Intl.DateTimeFormat(locale, { day: "numeric", month: "long", year: "numeric", timeZone: "UTC" })
    .format(new Date(iso + "T00:00:00Z"));
  const anchor = app.lensById.get(AFTER);
  const group = anchor?.group ?? GROUP;
  const after = anchor?.id ?? [...app.lensById.values()].filter((l) => l.group === group).at(-1)?.id;
  const lens = {
    id: LENS_ID, group, name: t("empleo.lens"), emoji: "🏛️", format: "float", decimals: 1, round_ticks: true,
    scale: "linear", domain: null, higher_is: "neutral", unit: t("empleo.unit"), source: "epsap",
    touch_details: true, description: t("empleo.desc"), ramp: M.RAMP, values: new Array(n).fill(null),
    null_label: t("empleo.loading"),
  };
  app.addLens(lens, { after });
  const ours = () => app.state.lens === lens;

  let doc = null, codes = [], cells = null, byCode = new Map();
  let view = M.DEFAULT_VIEW, wanted = null, picked = null;
  let token = 0, el = {}, mark = null;

  // --- the lens ----------------------------------------------------------------------------------------------------
  lens.tip = (i) => {
    const code = provinceOf(i);
    const p = doc && code ? doc.provinces[code] : null;
    if (!p) return null;
    const lines = [t("empleo.tip.people", { n: p.total, count: int(p.total), province: names.get(code) ?? code }),
                   t("empleo.tip.split", Object.fromEntries(M.GROUPS.map((g) => [g, int(p.groups[g])])))];
    return M.rateOf(doc, code, view) == null ? [...lines, t("empleo.tip.noLocal")] : lines;
  };

  function paint() {
    // a province without a figure in this view (Ceuta and Melilla in the local one) reads «no data», not «no province»
    const blank = codes.filter((c) => M.rateOf(doc, c, view) == null).flatMap((c) => byCode.get(c));
    Object.assign(lens, {
      values: M.hexValues(doc, view, cells, codes), domain: doc.domain[view], null_label: t("empleo.none"),
      no_data: blank.length ? blank : null,
      heading: t("empleo.heading", { name: lens.name, view: t(`empleo.view.${view}`) }),
    });
    if (ours()) app.refreshLens();
  }

  function choose(next, { hash = true } = {}) {
    if (!doc || M.parseView(next, doc) == null) return;
    view = next;
    paint();
    render();
    if (hash) app.hash.update();
  }

  // --- the panel ---------------------------------------------------------------------------------------------------
  const message = (dock, key) => {
    dock.innerHTML = `${panelHead(t("empleo.panel"), t("empleo.close"))}<p class="muted">${esc(t(key))}</p>`;
  };
  const panel = lensPanel(app, lens, {
    mode: MODE, label: t("empleo.panel"),
    open(dock) {
      message(dock, "empleo.loading");
      load(++token);
    },
    close() {
      token++;
      unmark();
      el = {};
      wanted = null;
      picked = null;
    },
  });

  async function load(my) {
    const data = doc || await app.loadData(FILE).catch(() => null);
    if (my !== token) return;
    if (!data?.provinces || !data.spain || !Array.isArray(data.views)) return message(panel.dock, "empleo.loadError");
    if (!doc) {
      doc = data;
      codes = Object.keys(doc.provinces);
      cells = M.cellIndex(n, provinceOf, codes);
      byCode = new Map(codes.map((c) => [c, []]));
      cells.forEach((j, i) => j >= 0 && byCode.get(codes[j]).push(i));
    }
    view = M.parseView(wanted, doc) ?? M.DEFAULT_VIEW;
    wanted = null;
    paint();
    build();
    render();
    app.hash.update();
  }

  // A link's view opens the panel unless the link names another lens; a missing key is the default view while the link
  // names this lens, and nothing otherwise (Back and Forward set every key, a missing one to null).
  app.hash.register(KEY, {
    get() {
      if (!panel.dock) return null;
      if (!doc) return wanted;
      return M.hashOf(view);
    },
    set(v) {
      const l = app.hash.value("lens");
      if (l !== LENS_ID && (l != null || v == null)) return;
      if (!doc) {
        wanted = v;
        if (app.mode !== MODE) app.setMode(MODE);
        return;
      }
      const value = v == null ? M.DEFAULT_VIEW : M.parseView(v, doc);
      if (value == null) return app.hash.update(); // a view the file does not have: the link shows the one on screen
      if (app.mode !== MODE) app.setMode(MODE);
      if (value !== view) choose(value, { hash: false });
    },
  });

  // --- a province --------------------------------------------------------------------------------------------------
  function unmark() {
    if (mark && app.state.highlight === mark) app.setHighlight(null);
    mark = null;
  }
  function highlight(code, fly = false) {
    const list = code ? byCode.get(code) : null;
    if (!list?.length) return unmark();
    if (fly) mark = flyToCells(app, list, FLY_SCALE);
    else app.setHighlight((mark = { cells: new Set(list) }));
  }
  function pick(code) {
    picked = code;
    highlight(code, true);
    render();
    if (code && app.isMobile?.()) el.picked?.scrollIntoView?.({ block: "nearest" });
  }

  // --- the dock ----------------------------------------------------------------------------------------------------
  function build() {
    const dock = panel.dock;
    if (!dock || !doc) return;
    const chips = doc.views.map((v) => `<button type="button" class="wk-btn" data-view="${esc(v)}" aria-pressed="false">${esc(t(`empleo.view.${v}`))}</button>`).join("");
    const swatches = M.GROUPS.map((g) => `<span class="pk-cat"><i style="background:${g === "universidades" ? M.hatch(M.GROUP_COLORS[g]) : M.GROUP_COLORS[g]}"></i>${esc(t(`empleo.group.${g}`))}</span>`).join("");
    const links = LINKS.filter((k) => doc.links[k]).map((k) => `<a href="${esc(doc.links[k])}" target="_blank" rel="noopener">${esc(t(`empleo.link.${k}`))}</a>`).join(" · ");
    dock.innerHTML = `
      ${panelHead(t("empleo.panel"), t("empleo.close"))}
      <div class="wk-jumps av-ctl" role="group" aria-label="${esc(t("empleo.views"))}" data-views>${chips}</div>
      ${panelKey()}
      <div data-prose></div>
      <p data-picked></p>
      <div class="wk-jumps" data-unpick></div>
      <h3 class="wk-h3">${esc(t("empleo.provinces"))}</h3>
      <div class="pk-swatches" data-bar-key><div class="pk-ticks">${swatches}</div></div>
      <p class="muted wk-note">${esc(t("empleo.barsNote"))}</p>
      <ol class="wk-list" data-provinces></ol>
      <details class="mu-details">
        <summary>${esc(t("empleo.exact"))}</summary>
        <p class="muted wk-note">${esc(t("empleo.formula", { date: fmtDay(doc.population.date) }))}</p>
        <div data-exact></div>
        <h3 class="wk-h3">${esc(t("empleo.rules"))}</h3>
        <ul class="cv-list muted wk-note">${NOTES.filter((k) => doc.notes[k]).map((k) => `<li>${esc(doc.notes[k])}</li>`).join("")}</ul>
        <h3 class="wk-h3">${esc(t("empleo.credit"))}</h3>
        <p class="muted wk-note">${esc(doc.credit)}</p>
        <p class="muted wk-note">${esc(doc.vintage)}</p>
        <p class="muted wk-note">${links}</p>
      </details>`;
    const q = (s) => dock.querySelector(s);
    el = { title: q(".lens-panel-head h2"), views: q("[data-views]"), prose: q("[data-prose]"), picked: q("[data-picked]"),
      unpick: q("[data-unpick]"), provinces: q("[data-provinces]"), exact: q("[data-exact]") };
    el.views.onclick = (e) => {
      const b = e.target.closest("[data-view]");
      if (b) choose(b.dataset.view);
    };
    el.unpick.onclick = (e) => e.target.closest("[data-unpick-btn]") && pick(null);
    const codeAt = (e) => e.target.closest?.("[data-code]")?.dataset.code;
    el.provinces.onpointerover = (e) => codeAt(e) && highlight(codeAt(e));
    el.provinces.onfocusin = (e) => codeAt(e) && highlight(codeAt(e));
    el.provinces.onpointerleave = () => (mark && !picked ? unmark() : picked && highlight(picked));
    el.provinces.onclick = (e) => codeAt(e) && pick(codeAt(e));
  }

  // The provinces by name (never by figure, E565), each with the view's rate and its bar; render() redraws them when the
  // view changes.
  function rows() {
    const top = M.barTop(doc);
    return M.byName(doc, names, locale).map((c) => {
      const p = doc.provinces[c];
      const value = M.rateOf(doc, c, view);
      const segs = M.segments(p, top).map((s) => `<i style="flex:none;border-radius:0;width:${s.width.toFixed(2)}%;background:${s.group === "universidades"
        ? M.hatch(M.GROUP_COLORS[s.group]) : M.GROUP_COLORS[s.group]}"></i>`).join("");
      return `<li><button type="button" class="wk-row" data-code="${c}" aria-pressed="false" title="${esc(t("empleo.province.show"))}">
        <span class="wk-name">${esc(names.get(c) ?? c)}</span><span class="wk-val">${value == null ? "—" : esc(fixed(value, 1))}</span>
        <span class="wk-bar" style="display:flex">${segs}</span></button></li>`;
    }).join("");
  }

  // The exact figures of a block: its head line, its groups with their functions, its staff types.
  function exact(code, title) {
    const b = code === "ES" ? doc.spain : doc.provinces[code];
    const groups = M.groupRows(doc, b).map((r) => `<li class="wk-row wk-fixed"><span class="wk-name">${esc(t(`empleo.group.${r.group}`))}</span>
        <span class="wk-amt muted">${esc(int(r.n))}</span></li>${r.functions.map((f) => `<li class="wk-row wk-fixed" style="padding-left:1.2em">
        <span class="wk-name">${esc(t(`empleo.fn.${f.key}`))}</span><span class="wk-amt muted">${esc(int(f.n))}</span></li>`).join("")}`).join("");
    const types = Object.keys(b.types).map((k) => `<li class="wk-row wk-fixed"><span class="wk-name">${esc(t(`empleo.type.${k}`))}</span>
        <span class="wk-amt muted">${esc(int(b.types[k]))}</span></li>`).join("");
    return `<h3 class="wk-h3">${esc(t("empleo.exact.head", { name: title, total: int(b.total), pop: int(b.pop), rate: fixed(b.rate, 1) }))}</h3>
      <p class="muted wk-note">${esc(t("empleo.exact.groups"))}</p><ol class="wk-list">${groups}</ol>
      <p class="muted wk-note">${esc(t("empleo.exact.types"))}</p><ol class="wk-list">${types}</ol>`;
  }

  function render() {
    if (!doc || !el.views) return;
    el.title.textContent = t("empleo.heading", { name: t("empleo.panel"), view: t(`empleo.view.${view}`) });
    el.views.querySelectorAll("[data-view]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.view === view)));
    if (el.listView !== view) {
      el.provinces.innerHTML = rows();
      el.listView = view;
    }
    el.prose.innerHTML = M.prose(doc, lang(), locale).map((s) => `<p>${esc(s)}</p>`).join("");
    const name = picked ? names.get(picked) ?? picked : null;
    el.picked.textContent = picked ? M.provinceProse(doc, picked, name, lang()) : "";
    el.picked.hidden = !picked;
    el.unpick.innerHTML = name ? `<button type="button" class="wk-btn" data-unpick-btn>${esc(t("empleo.unpick", { name }))}</button>` : "";
    el.provinces.querySelectorAll("[data-code]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.code === picked)));
    el.exact.innerHTML = exact("ES", t("empleo.spainAbroad", { abroad: int(doc.abroad) })) + (picked ? exact(picked, name) : "");
    if (ours()) panel.updateKey(lens, lens.heading);
  }
}
