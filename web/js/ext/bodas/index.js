// «Bodas del mes» and its panel «Cuándo se casa España», on a map whose data has bodas.json and whose lenses have
// «Bodas religiosas» (Spain; pipeline/build/spain_bodas.py, DECISIONS A252, A253, E552-E555).
//
//   lens "bodas_mes" right after "religious_weddings", in its group: each land hex takes its province's weddings per
//     day of the month over the year's mean per day (model.index), on one log scale from half to double for every
//     month and form; a province with few weddings of the form shown has no colour (E553). The tooltip adds the
//     province's weddings that month and, month by month, its share of religious weddings.
//   mode "bodas" (app/lensPanel.js): the month strip of the month shared with the fiesta calendar and the climate
//     (ext/month.js; bars: Spain's weddings per day, the months under the year's mean in the map's cool colour), the tabs
//     All · Civil · Religious, the colour key on phones, the sentences (one rounded figure each, model.prose), the
//     three provinces at either end, more on a tie (a click flies to one), the links to the other pages of the month and a fold with
//     the exact figures, the rules and the source. No sentence ranks provinces by how religious they are (A253).
//   URL hash: #lens=bodas_mes&mes=9&bodas=religiosas; all weddings, the default, is left out
// bodas.json loads the first time the panel opens. A new month or form replaces the lens's `values` and repaints with
// refreshLens() only, so A18 and A26 stay intact. The rules live in model.js.
import { country } from "../../app/country.js";
import { flyToCells } from "../../app/flyToCells.js";
import { lensPanel, panelHead, panelKey } from "../../app/lensPanel.js";
import { lang, t } from "../../i18n.js";
import { esc, fixed, int, pct } from "../../format.js";
import { formatLensValue } from "../../ui/lenses.js";
import { monthLinks, monthName as nameOf, monthState, monthStrip } from "../month.js";
import * as M from "./model.js";

const FILE = "bodas";
const MODE = "bodas";
const LENS_ID = "bodas_mes";
const AFTER = "religious_weddings";
const KEY = "bodas";
const FLY_SCALE = 1.2; // css px per km at most when a province flies into view
// Cool where a month has few weddings, parchment at a mean day, warm where it has many (E552): the log scale puts 1 in
// the middle of [0.5, 2].
const RAMP = ["#1f3a5f", "#3f6c94", "#8fb3cc", "#efe6d2", "#e7b27a", "#c9683f", "#8a2f24"];

export function install(app) {
  if (!country().data?.includes(FILE)) return;
  const religious = app.lensById.get(AFTER);
  if (!religious) return;
  const { w } = app;
  const n = w.grid.size;
  const locale = () => country().locale;
  const monthName = (m) => nameOf(m, locale());
  const codes = Array.from({ length: n }, (_, i) => (w.raw.owner[i] >= 0 ? w.raw.states[w.raw.owner[i]].fips : null));
  const names = new Map(w.raw.states.map((s) => [s.fips, s.name]));
  const lens = {
    id: LENS_ID, group: religious.group, name: t("bodas.lens"), icon: "l-faith", emoji: "💍", format: "float", decimals: 1,
    scale: "log", domain: null, higher_is: "neutral", unit: t("bodas.unit"), source: "ine_matrimonios",
    touch_details: true, description: t("bodas.desc"), note: t("bodas.note"), ramp: RAMP, values: new Array(n).fill(null),
    null_label: t("bodas.loading"),
  };
  app.addLens(lens, { after: AFTER });
  const ours = () => app.state.lens === lens;

  const ms = monthState(app);
  let doc = null, form = "total", token = 0, el = {}, mark = null;

  // --- the lens ----------------------------------------------------------------------------------------------------
  const what = (f, count) => t(`bodas.what.${f}`, { n: count });
  lens.tip = (i) => {
    const f = doc && codes[i] ? M.facts(doc, form, ms.month, codes[i]) : null;
    if (!f) return null;
    const lines = [t("bodas.tip.count", { count: int(f.n), what: what(form, f.n), month: monthName(ms.month), year: doc.year,
      share: f.share == null ? "–" : pct(f.share, 0) })];
    if (f.religious != null) lines.push(t("bodas.tip.religious", { share: pct(f.religious, 0) }));
    if (f.few) lines.push(t("bodas.tip.few", { min: int(doc.min_year) }));
    return lines;
  };

  function paint() {
    const m = ms.month;
    Object.assign(lens, {
      values: M.hexValues(doc, form, m, codes), domain: doc.domain, null_label: t("bodas.few.label"),
      note: M.lensNote(doc, form),
      heading: t("bodas.heading", { name: lens.name, form: t(`bodas.form.${form}`), month: monthName(m), year: doc.year }),
    });
    if (ours()) app.refreshLens();
  }

  function setForm(next) {
    if (next === form) return;
    form = next;
    if (doc) {
      paint();
      render();
    }
    app.hash.update();
  }

  // --- the panel ---------------------------------------------------------------------------------------------------
  const message = (dock, key) => {
    dock.innerHTML = `${panelHead(t("bodas.panel"), t("bodas.close"))}<p class="muted">${esc(t(key))}</p>`;
  };
  const panel = lensPanel(app, lens, {
    mode: MODE, label: t("bodas.panel"),
    open(dock) {
      message(dock, "bodas.loading");
      load(++token);
    },
    close() {
      token++;
      unmark();
      el = {};
      form = "total"; // a panel opened again shows all weddings, unless its link says otherwise
    },
  });

  async function load(my) {
    const data = doc || await app.loadData(FILE).catch(() => null);
    if (my !== token) return; // closed meanwhile
    if (!data?.provinces || !data.nation) {
      lens.null_label = t("bodas.loadError");
      return message(panel.dock, "bodas.loadError");
    }
    doc = data;
    paint();
    build();
    render();
  }

  ms.page({
    id: MODE, lensIds: [LENS_ID], active: () => app.mode === MODE, open: () => app.setMode(MODE),
    linkLabel: (m) => t("bodas.link", { month: monthName(m) }),
    onMonth() {
      unmark();
      if (doc && el.prose) {
        paint();
        render();
      }
    },
  });

  // A link's form applies when the link names this lens or no lens; without the key, all weddings.
  app.hash.register(KEY, {
    get: () => (app.mode === MODE ? M.formHash(form) : null),
    set(v) {
      const l = app.hash.value("lens");
      if (l != null && l !== LENS_ID) return;
      if (v == null && l == null) return;
      setForm(M.parseForm(v));
      if (app.mode !== MODE) app.setMode(MODE);
    },
  });

  // --- a province ----------------------------------------------------------------------------------------------------
  function unmark() {
    if (mark && app.state.highlight === mark) app.setHighlight(null);
    mark = null;
  }
  function fly(code) {
    const cells = [];
    codes.forEach((c, i) => c === code && cells.push(i));
    if (cells.length) mark = flyToCells(app, cells, FLY_SCALE);
  }

  // --- the dock ----------------------------------------------------------------------------------------------------
  function build() {
    const dock = panel.dock;
    if (!dock) return;
    const tabs = M.FORMS.map((f) => `<button type="button" class="cl-tab" role="tab" data-form="${f}">${esc(t(`bodas.form.${f}`))}</button>`).join("");
    const notes = ["residence", "denomination", "non_resident", "few", "saturdays"].filter((k) => doc.notes?.[k])
      .map((k) => `<li>${esc(doc.notes[k])}</li>`).join("");
    dock.innerHTML = `
      ${panelHead(t("bodas.panel"), t("bodas.close"))}
      <div class="ms-strip" aria-label="${esc(t("bodas.months"))}"></div>
      <div class="cl-tabs cl-tabs-3" role="tablist" aria-label="${esc(t("bodas.forms"))}">${tabs}</div>
      ${panelKey()}
      <div data-prose></div>
      <h3 class="wk-h3" data-top-h></h3>
      <ol class="wk-list" data-top></ol>
      <h3 class="wk-h3" data-bottom-h></h3>
      <ol class="wk-list" data-bottom></ol>
      <p class="muted wk-note" data-ext-note></p>
      <div data-links></div>
      <details class="mu-details bd-fold">
        <summary>${esc(t("bodas.exact"))}</summary>
        <table class="cl-table" data-table></table>
        <p class="muted wk-note">${esc(t("bodas.formula", { year: doc.year }))}</p>
        <p class="muted wk-note">${esc(t("bodas.domain"))}</p>
        <ul class="cv-list muted wk-note">${notes}</ul>
        <p class="muted wk-note">${esc(doc.vintage)} · <a href="${esc(doc.table_url)}" target="_blank" rel="noopener">${esc(t("bodas.source"))}</a></p>
        <p class="muted wk-note">${esc(t("bodas.licence"))}</p>
      </details>`;
    const q = (s) => dock.querySelector(s);
    el = { title: q(".lens-panel-head h2"), strip: q(".ms-strip"), tabs: q(".cl-tabs"), prose: q("[data-prose]"),
      topHead: q("[data-top-h]"), top: q("[data-top]"), bottomHead: q("[data-bottom-h]"), bottom: q("[data-bottom]"),
      extNote: q("[data-ext-note]"), links: q("[data-links]"), table: q("[data-table]") };
    el.tabs.onclick = (e) => {
      const b = e.target.closest?.("[data-form]");
      if (b) setForm(b.dataset.form);
    };
    el.tabs.onkeydown = (e) => {
      const step = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[e.key];
      if (!step) return;
      e.preventDefault();
      const next = M.FORMS[(M.FORMS.indexOf(form) + step + M.FORMS.length) % M.FORMS.length];
      setForm(next);
      el.tabs.querySelector(`[data-form="${next}"]`)?.focus();
    };
    el.links.onclick = ms.follow;
    const flyFrom = (e) => {
      const code = e.target.closest?.("[data-code]")?.dataset.code;
      if (code) fly(code);
    };
    el.top.onclick = flyFrom;
    el.bottom.onclick = flyFrom;
  }

  const ratio = (v) => formatLensValue(lens, v);

  function render() {
    if (!doc || !el.prose) return;
    const month = ms.month, m = monthName(month);
    el.title.textContent = t("bodas.panel");
    const bars = M.stripBars(doc, form);
    monthStrip(el.strip, {
      month, locale: locale(), bar: (k) => bars[k - 1].bar, tone: (k) => bars[k - 1].tone, onPick: (k) => ms.set(k),
      label: (k) => {
        const perDay = doc.nation[form][k - 1] / doc.days[k - 1];
        return t("bodas.month.bar", { month: monthName(k), count: int(perDay), what: what(form, Math.round(perDay)) });
      },
    });
    el.tabs.querySelectorAll("[data-form]").forEach((b) => {
      const on = b.dataset.form === form;
      b.classList.toggle("on", on);
      b.setAttribute("aria-selected", String(on));
      b.tabIndex = on ? 0 : -1;
    });
    el.prose.innerHTML = M.prose(doc, form, month, lang(), locale()).map((s) => `<p>${esc(s)}</p>`).join("");

    const ext = M.extremes(doc, form, month, names, locale());
    const row = (r) => `<li><button type="button" class="wk-row" data-code="${esc(r.code)}" title="${esc(t("bodas.province.show"))}">
      <span class="wk-name">${esc(names.get(r.code) ?? r.code)}</span><span class="wk-val">${esc(r.value === 0 ? t(`bodas.zero.${form}`) : ratio(r.value))}</span></button></li>`;
    el.topHead.textContent = t("bodas.top", { month: m });
    el.bottomHead.textContent = t("bodas.bottom", { month: m });
    el.top.innerHTML = ext.top.map(row).join("");
    el.bottom.innerHTML = ext.bottom.map(row).join("");
    // the grey's meaning here too: on a phone the panel covers the legend that carries the lens note
    el.extNote.textContent = t(`bodas.extremes.note${M.greyNote(doc, form) ? ".grey" : ""}`,
      { min: int(doc.min_year), what: what(form, doc.min_year) });
    el.links.innerHTML = monthLinks(ms, MODE);

    // Spain month by month: the three forms, the religious share and the index of the form shown
    const nat = doc.nation;
    const head = ["month", ...M.FORMS.map((f) => `form.${f}`), "share", "index"].map((k) => `<th scope="col">${esc(
      k === "month" ? t("bodas.col.month") : k === "share" ? t("bodas.col.share") : k === "index"
        ? t("bodas.col.index", { form: t(`bodas.form.${form}`).toLowerCase() }) : t(`bodas.${k}`))}</th>`).join("");
    const body = Array.from({ length: 12 }, (_, k) => `<tr${k + 1 === month ? ' aria-current="true"' : ""}><th scope="row">${esc(nameOf(k + 1, locale(), "short").replace(/\.$/, ""))}</th>${
      M.FORMS.map((f) => `<td>${esc(int(nat[f][k]))}</td>`).join("")}<td>${esc(pct(nat.religious[k] / nat.total[k], 1))}</td><td>${
      esc(fixed(M.index(nat[form], doc.days, k + 1), 2))}</td></tr>`).join("");
    el.table.innerHTML = `<caption>${esc(t("bodas.table.caption", { year: doc.year }))}</caption><thead><tr>${head}</tr></thead><tbody>${body}</tbody>`;
    if (ours()) panel.updateKey(lens, lens.heading);
  }
}
